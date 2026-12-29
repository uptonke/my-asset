"""Private, fixed-method comparison of adjacent weekly holdings snapshots."""
from datetime import date, timedelta
from hashlib import sha256
import json
import math

from .orchestrator import coordinate_holdings
from .weekly_alerts import largest_drift
from .research_auditor import audit_weekly_bridge


def bridge(before, after):
    def evaluate(marks, stage):
        rows = []
        for ticker, holding in marks.items():
            value = holding["market_value_twd"]
            shares = float(holding["shares"])
            if stage in (1, 2) and ticker in after:
                price = float(after[ticker]["native_price"])
                fx = holding["fx_to_twd"] if stage == 1 else after[ticker]["fx_to_twd"]
                value = shares * price * float(fx)
            rows.append(dict(ticker=ticker, shares=shares, currency=holding["currency"], market_value_twd=value))
        return coordinate_holdings(rows)

    stages = [evaluate(before, 0), evaluate(before, 1), evaluate(before, 2), evaluate(after, 3)]
    audit_weekly_bridge(before, after, stages)
    return stages


def fingerprint(record):
    raw = json.dumps(record["valuation"], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode()).hexdigest()


def twse_recovery_note(ticker, previous, current):
    from nav_capture_recovery_v246 import MIN_OVERLAP

    base = "yfinance Close (no dividend adjustment) + TWSE verified emergency-closure reconciliation"
    recovered = base + " + TWSE STOCK_DAY exact completed-session close"
    providers = previous["price_provider"], current["price_provider"]
    if providers == (recovered, base):
        mark, primary, period = previous, current, "前期"
    elif providers == (base, recovered):
        mark, primary, period = current, previous, "本期"
    else:
        return None
    if ("quote_recovery" in primary or mark["category"] != "台股" or mark["currency"] != "TWD"
            or mark["instrument_id"] != ticker + ".TW"):
        return None
    receipt = mark.get("quote_recovery")
    if not isinstance(receipt, dict):
        return None
    count = receipt.get("overlap_count")
    if type(count) is not int or not MIN_OVERLAP <= count <= 35:
        return None
    if receipt != dict(version="2.4.8", source="TWSE STOCK_DAY", currency="TWD",
                       basis="unadjusted_close_no_dividend_adjustment", instrument_id=mark["instrument_id"],
                       expected_session=mark["quote_as_of"], overlap_count=count):
        return None
    return (f"來源差異｜{ticker} {period}補價 {mark['quote_as_of']} TWSE STOCK_DAY（重疊 {count} 筆），"
            f"另一期 {primary['quote_as_of']} yfinance Close。已核對未調整股息收盤價回執，未另行查價。")


def weekly_report(history, tx, current, verified):
    return compare(history, tx, current, verified)[1]


def compare(history, tx, current, verified):
    from performance_pit_nav import validate_snapshot

    end = date.fromisoformat(verified["date"])
    start = (end - timedelta(days=7)).isoformat()
    title = f"跨週持倉比較｜{start} → {end} · portfolio_db/1"
    previous = next((h for h in history if h["date"] == start), None)
    if end.weekday() != 5:
        return None, title + "\n無法比較｜估值日非週六。"
    if not previous or previous.get("valuation") is None:
        return None, title + f"\n無法比較｜缺少 {start} 的估值快照。"
    old = previous["valuation"]
    if not isinstance(old, dict) or old.get("version") != "v2":
        return None, title + "\n無法比較｜估值版本不一致，僅接受 v2。"
    try:
        prior = validate_snapshot(previous, tx)
        before, after = prior["holdings"], verified["holdings"]
        if not before or not after:
            return None, title + "\n無法比較｜空倉無持倉權重。"
        notes = []
        fields = ("currency", "category", "instrument_id", "quote_kind", "calendar")
        if (old["fx_price_source"] != current["valuation"]["fx_price_source"] or
                any(before[t][k] != after[t][k] for t in before.keys() & after.keys() for k in fields)):
            return None, title + "\n無法比較｜標的或報價來源不一致。"
        for ticker in sorted(before.keys() & after.keys()):
            if before[ticker]["price_provider"] != after[ticker]["price_provider"]:
                note = twse_recovery_note(ticker, before[ticker], after[ticker])
                if not note:
                    return None, title + "\n無法比較｜報價來源不同且無法核實相同估值口徑。"
                notes.append(note)
        for h in [*before.values(), *after.values()]:
            mark = float(h["shares"]) * float(h["native_price"]) * float(h["fx_to_twd"])
            if not math.isclose(mark, h["market_value_twd"], rel_tol=1e-12, abs_tol=0):
                raise ValueError("MARK_MISMATCH")
        stages = bridge(before, after)
        fingerprints = [fingerprint(record) for record in (previous, current)]
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError):
        return None, title + "\n無法比較｜估值、交易紀錄或研究稽核核對失敗。"

    values = [s["CIO"]["total_twd"] for s in stages]
    hhi = [s["CRO"]["hhi"] for s in stages]
    first, last = stages[0]["CRO"], stages[-1]["CRO"]
    losses = [x["loss_twd_1pct"][x["largest"]] for x in (first, last)]
    additions = len(after.keys() - before.keys())
    exits = len(before.keys() - after.keys())
    lines = [
        title,
        f"行情截止 {prior['cutoff_date']} → {verified['cutoff_date']} · 週 NAV v2 · TWD，不含現金",
        *notes,
        f"CIO｜持倉市值 {values[0]:,.2f} → {values[-1]:,.2f}（{values[-1]-values[0]:+,.2f}）"
        f" · 新增 {additions} 檔、退出 {exits} 檔",
        f"CRO｜HHI {hhi[0]:.6f} → {hhi[-1]:.6f}（{hhi[-1]-hhi[0]:+.6f}）",
        f"各期最大持倉（{first['largest']} → {last['largest']}）單獨下跌 1% 的減少額 "
        f"{losses[0]:,.2f} → {losses[1]:,.2f}",
        "依序替換｜市值變動（TWD） · HHI 變動",
    ]
    for i, label in enumerate(("價格", "匯率", "數量"), 1):
        lines.append(f"{label} {values[i]-values[i-1]:+,.2f} · {hhi[i]-hhi[i-1]:+.6f}")
    delta = hhi[-1] - hhi[0]
    if abs(delta) >= 0.000001:
        changes = [hhi[i+1] - hhi[i] for i in range(3)]
        direction = "上升" if delta > 0 else "下降"
        impact = max(changes) if delta > 0 else min(changes)
        drivers = "、".join(label for label, change in zip(("價格", "匯率", "數量"), changes)
                           if abs(change - impact) < 1e-12)
        lines.append(f"依此替換順序，集中度{direction}的最大同向影響來自{drivers}。")
    lines.extend([
        "交互影響歸後項，新增與退出歸數量。市值變動不等於投資損益。",
        "研究稽核｜兩期及中間情境的市值、權重與集中度均已重算。僅比較集中度與固定情境，未推論整體風險。",
        f"估值 SHA-256（前期）{fingerprints[0]}",
        f"估值 SHA-256（本期）{fingerprints[1]}",
    ])
    peak_change = max(stages[-1]["CIO"]["weights"].values()) - max(stages[0]["CIO"]["weights"].values())
    drift = largest_drift(stages[0]["CIO"]["weights"], stages[-1]["CIO"]["weights"])
    return (peak_change, delta, drift), "\n".join(lines)
