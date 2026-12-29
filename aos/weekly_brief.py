from datetime import datetime, timedelta
from hashlib import sha256
import json
import math
from zoneinfo import ZoneInfo

from .orchestrator import coordinate_holdings
from .weekly_compare import compare, fingerprint
from .weekly_alerts import assess


def market_return(panel, day):
    if panel["timestamps"][-1] != day:
        return None
    columns = panel["columns"]
    stamp, asset, proxy = map(columns.index, ("timestamp", "asset_id", "twd_total_return_proxy"))
    values = [r[proxy] for r in panel["rows"] if r[stamp] == day and r[asset] == "benchmark:global_equity"]
    if len(values) == 1 and type(values[0]) in (int, float) and math.isfinite(values[0]) and values[0] >= -1:
        return values[0]


def tail_summary(mc, econ, day):
    sim = mc["simulation"]
    model = sim["models"]["STUDENT_T_SHRINK"]
    if (mc["research_only"] is not True or model["status"] != "RESEARCH_ONLY"
            or any(x["status"] != "RESEARCH_ONLY" or x["execution_permission"] is not False
                   or x["trade_signal_enabled"] is not False for x in (mc, sim))
            or not sim["as_of"] == mc["source"]["end"] == mc["exposure"]["as_of"] == day
            or sim["horizon_weeks"] != 13 or sim["simulation_count"] != 20000):
        return None
    tail = model["tail"]["0.95"]
    var, es = tail["var_loss"], tail["es_loss"]
    if not all(type(v) in (float, int) and math.isfinite(v) for v in (var, es)) or not var <= es <= 1:
        return None
    for panel in (econ["panel"], (econ.get("extended_history") or {}).get("panel")):
        if panel and panel["timestamps"][-1] == day:
            digest = sha256(json.dumps(panel, sort_keys=True, allow_nan=False).encode()).hexdigest()
            if digest == mc["source"]["panel_sha256"]:
                return (f"Monte Carlo｜Student-t 收縮模型 · 13 週 · 20,000 次 · 95% 損失口徑\n"
                        f"VaR {var:.2%} · ES {es:.2%}。已核對面板、日期及口徑，未重跑模擬。")


def build(row, report):
    from build_performance_attribution import parse_inputs
    from performance_pit_nav import validate_snapshot

    day = report["nav_as_of"]
    brief = dict(version="AOS_WEEKLY_BRIEF_V1", nav_as_of=day, research_only=True, execution_permission=False)
    nav, tx, _ = parse_inputs(row)
    latest = max(nav).date()
    now = datetime.fromisoformat(report["generated_at"])
    today = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    if (row["id"] != 1 or latest.isoformat() != day or latest.weekday() != 5
            or not timedelta() <= today - latest <= timedelta(days=7)):
        return dict(brief, status="BLOCKED", body="無法核對本週 NAV 日期或來源。")
    current = next(h for h in row["history_data"] if h["date"] == day)
    if current["valuation"]["version"] != "v2":
        return dict(brief, status="BLOCKED", body="缺少週 NAV v2。")
    verified = validate_snapshot(current, tx)
    if datetime.fromisoformat(verified["captured_at"]) > now:
        return dict(brief, status="BLOCKED", body="估值擷取時間異常。")
    rows = [dict(ticker=t, currency=h["currency"], shares=float(h["shares"]), market_value_twd=h["market_value_twd"])
            for t, h in verified["holdings"].items()]
    if not rows:
        return dict(brief, status="BLOCKED", body="本期無持倉可供分析。")
    team = coordinate_holdings(rows)
    cio, cro = team["CIO"], team["CRO"]
    lead = cro["largest"]
    changes, comparison = compare(row["history_data"], tx, current, verified)
    econ = report["financial_econometrics"]
    market = tail = None
    if econ.get("status") == "RESEARCH_ONLY":
        try:
            market = market_return(econ["panel"], day)
        except (KeyError, IndexError, TypeError, ValueError):
            pass
        try:
            tail = tail_summary(report["monte_carlo_research"], econ, day)
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    gaps = [name for name, missing in (("跨週比較", changes is None), ("市場基準", market is None),
                                       ("Monte Carlo 尾部風險", tail is None)) if missing]
    allocation = "、".join(f"{k} {v:.2%}" for k, v in cio["currency_weights"].items())
    divergence = "分歧｜跨週資料不足，無法核對最大權重與集中度的方向。"
    if changes is not None:
        peak, concentration, _ = changes
        direction = "方向相反，需分開檢視。" if peak * concentration < 0 else "未見反向變動。"
        divergence = f"指標分歧｜CIO 最大持倉權重變動 {peak*100:+.4f} 個百分點，CRO 的 HHI 變動 {concentration:+.6f}。{direction}"
    lines = [
        f"週 NAV {day} · 行情截至 {verified['cutoff_date']} · portfolio_db/1",
        "協調器｜數據共識由研究稽核重算確認。未徵集交易意見。",
        divergence,
        "待關注｜" + ("無法核對 " + "、".join(gaps) if gaps else "最大持倉的集中度與尾部損失情境。"),
        "",
        f"CIO｜持倉 TWD {cio['total_twd']:,.2f}（不含現金） · 計價幣別 {allocation}，不代表匯率曝險。",
        f"全球股票基準本週台幣總報酬代理值 {market:+.2%}" if market is not None else "市場基準缺件或日期無法核對。",
        f"CRO｜HHI {cro['hhi']:.6f} · 最大持倉 {lead} 占 {cio['weights'][lead]:.2%}，"
        f"單獨下跌 1% 將減少 TWD {cro['loss_twd_1pct'][lead]:,.2f}，其餘價格與匯率固定。",
        tail or "本期無可核對的完整 Monte Carlo 結果。",
        f"研究稽核｜本期市值、權重、集中度與情境重算一致。估值 SHA-256 {fingerprint(current)}",
        "", comparison, "", "僅供研究，無交易或發布指令。",
    ]
    return dict(brief, alerts=assess(report, changes, gaps), status="PARTIAL" if gaps else "DELIVERED", body="\n".join(lines))
