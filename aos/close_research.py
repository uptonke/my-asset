from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from . import tw_close
from .risk_alerts import risk_reminders
from .safe_function_calling import require


def quotes(payload, day, *, market=None):
    require(payload is not None, "MISSING_BATCH")
    require(payload["day"] == day, "WRONG_SESSION")
    raw = bytes.fromhex(payload["archive"])
    require(len(raw) <= 12582912 and sha256(raw).hexdigest() == payload["digest"], "ARCHIVE_MISMATCH")
    with TemporaryDirectory() as folder, ZipFile(BytesIO(raw)) as archive:
        root = Path(folder)
        names = archive.namelist()
        require(len(names) == len(set(names)) == 2 + 3 * len(tw_close.URLS), "ARCHIVE_LAYOUT")
        for info in archive.infolist():
            require(info.compress_type == ZIP_DEFLATED and info.file_size <= tw_close.LIMIT and re.fullmatch(
                r"manifest\.json|brief\.md|[a-f0-9-]{36}/(?:events\.jsonl|brief\.md|response\.json)",
                info.filename), "ARCHIVE_ENTRY")
            path = root / info.filename
            path.parent.mkdir(exist_ok=True)
            with archive.open(info) as stream:
                data = stream.read(tw_close.LIMIT + 1)
            require(len(data) <= tw_close.LIMIT, "ARCHIVE_ENTRY")
            path.write_bytes(data)
        require(tw_close.verify(root, payload["pin"]) == "PUBLISHED", "NOT_PUBLISHED")
        manifest = json.loads((root / "manifest.json").read_bytes())
        require(manifest["day"] == day, "WRONG_SESSION")
        result = {}
        for source, run in zip(tw_close.URLS, manifest["runs"], strict=True):
            if source == tw_close.CALENDAR:
                continue
            records = tw_close.extract_rows(source, json.loads((root / run["run_id"] / "response.json").read_bytes()))
            if market is not None:
                market.append(tw_close.summarize(source, records))
            if source == tw_close.LISTED:
                key, field, suffix = "Code", "ClosingPrice", ".TW"
            elif source == tw_close.OTC:
                key, field, suffix = "SecuritiesCompanyCode", "Close", ".TWO"
            else:
                continue
            for row in records:
                code, price = row[key], row[field]
                result[code] = None if code in result or price in ("", "----") else (code + suffix, Decimal(price))
        return result


@dataclass(frozen=True)
class Position:
    opening: Decimal
    previous: Decimal | None
    close: Decimal | None
    trades: tuple

    @property
    def opening_value(self):
        return self.opening * self.previous if self.opening else Decimal(0)

    @property
    def closing_value(self):
        return self.ending * self.close if self.ending else Decimal(0)

    @property
    def ending(self):
        return self.opening + sum(q for q, _ in self.trades)


def positions(rows, now, previous, before, after):
    from build_performance_attribution import parse_inputs
    from performance_calendar import required_session
    from performance_pit_nav import validate_snapshot

    require(type(rows) is list and len(rows) == 1 and type(rows[0]["id"]) is int and rows[0]["id"] == 1
            and type(rows[0]["ledger_data"]) is list, "SOURCE_MISMATCH")
    row = rows[0]
    nav, tx, categories = parse_inputs(row)
    latest = max(nav)
    record = next(h for h in row["history_data"] if h["date"] == latest.date().isoformat())
    require(record["valuation"]["version"] == "v2", "SNAPSHOT_VERSION")
    anchor = validate_snapshot(record, [x for x in tx if x["date"] < latest])
    age = now - datetime.fromisoformat(anchor["captured_at"].replace("Z", "+00:00"))
    require(anchor["quote_dates_verified"] and anchor["cutoff_date"] < now.date().isoformat()
            and timedelta(0) <= age <= timedelta(days=7), "ANCHOR_INVALID")
    opening = defaultdict(Decimal)
    historical = defaultdict(lambda: defaultdict(Decimal))
    trades = defaultdict(list)
    for x in tx:
        day, ticker = x["date"].date(), x["ticker"]
        require(day <= now.date() and x["type"] in ("buy", "sell", "income", "expense", "deposit", "withdraw"),
                "UNSUPPORTED_LEDGER")
        if not x["qty"] or categories[ticker] in ("基金", "美股", "加密貨幣"):
            continue
        require(categories[ticker] == "台股", "CATEGORY_CONFLICT")
        if x["date"] >= latest or day > previous:
            require(required_session("XTAI", day).date() == day, "OFF_SESSION")
        qty = Decimal(str(x["qty"]))
        if day <= previous:
            historical[ticker][day] += qty
        else:
            trades[ticker].append((qty, Decimal(str(x["flow"]))))
    for ticker, by_day in historical.items():
        for day in sorted(by_day):
            opening[ticker] += by_day[day]
            require(opening[ticker] >= 0, "NEGATIVE_POSITION")
    result = {}
    for ticker in sorted(opening.keys() | trades.keys()):
        if not opening[ticker] and not trades[ticker]:
            continue
        require(re.fullmatch(r"[0-9][A-Z0-9]{3,7}(?:\.TWO?)?", ticker), "INVALID_TICKER")
        code = ticker.split(".")[0]
        require(code not in result, "DUPLICATE_CODE")
        end = opening[ticker] + sum(q for q, _ in trades[ticker])
        require(end >= 0, "NEGATIVE_POSITION")
        old, new = before.get(code), after.get(code)
        require((not opening[ticker] or old) and (not end or new), "MISSING_PRICE")
        identity = anchor["holdings"].get(ticker, {}).get("instrument_id")
        ids = {item[0] for item in (old, new) if item}
        require(len(ids) == 1 and (not identity or identity in ids)
                and (ticker == code or ticker in ids), "MARKET_MISMATCH")
        result[code] = Position(opening[ticker], old[1] if old else None,
                                new[1] if new else None, tuple(trades[ticker]))
    return result


def morning_summary(row, now):
    if row is None:
        return "今日晨報未交付"
    require(type(row) is dict, "INVALID_MORNING")
    if set(row) == {"expired"}:
        expired = date.fromisoformat(row["expired"])
        require(expired < now.date() and expired.isoformat() == row["expired"], "INVALID_EXPIRY")
        return f"今日晨報未交付，最近一期已過期 {expired}"
    require(set(row) == {"version", "date", "at", "count", "headline", "limited"}
            and row["version"] == "AOS_MACRO_BRIEF_V1" and type(row["limited"]) is bool
            and type(row["at"]) is int and 0 < row["at"] <= int(now.timestamp() * 1000)
            and type(row["count"]) is int and 0 <= row["count"] <= 2147483647, "INVALID_MORNING")
    stamp = datetime.fromtimestamp(row["at"] / 1000, now.tzinfo)
    require(stamp.date() == now.date() and row["date"] == now.date().isoformat(), "MORNING_DATE")
    title = row["headline"]
    require((not row["count"] and title is None) or
            (row["count"] and isinstance(title, str) and title.strip() and len(title) <= 180
             and title.isprintable() and "<" not in title and ">" not in title), "INVALID_HEADLINE")
    summary = f"{stamp:%H:%M}（臺北） · {row['count']} 則"
    if title:
        summary += f" · 首則「{title}」"
    return summary + (" · 來源查核受限" if row["limited"] else "")


def morning_followup(source):
    if source is None:
        return "今日晨報未交付，待補件。"
    if "expired" in source:
        return f"晨報過期 {source['expired']}，待補當日資料。"
    note = "晨報來源查核受限，請核對原始來源。" if source["limited"] else ""
    return note + ("無法由同期新聞推定因果。" if source["count"] else "晨報為零則，無新聞可比對。")


def closing_risk(rows, result, rules, on_risk=None):
    from .orchestrator import coordinate_holdings

    held = [dict(ticker=code, currency="TWD", shares=float(p.ending), market_value_twd=float(p.closing_value))
            for code, p in rows.items() if p.ending]
    if not held:
        if on_risk:
            on_risk("UNVERIFIED")
        return ["收盤無台股持倉，無法核對配置門檻。"]
    checked = coordinate_holdings(held)
    require(abs(Decimal(str(checked["CIO"]["total_twd"])) - result["CRO"]["value"]) < Decimal("0.005"),
            "CLOSE_VALUE_MISMATCH")
    risk = checked["CRO"]
    weights = checked["CIO"]["weights"]
    lines = [f"前{min(3, len(held))}大持倉合計 {risk['top_three']:.2%} · 集中度 HHI {risk['hhi']:.4f}",
             "代號  股數  收盤價  市值（TWD）  台股權重  當日損益  單檔跌 1% 減少額（TWD）"]
    pnl = result["CIO"]["pnl"]
    for code in sorted(weights, key=lambda k: (-weights[k], k)):
        p = rows[code]
        lines.append(f"{code}  {p.ending:f}  {p.close:f}  {p.closing_value:.2f}  {weights[code]:.2%}  "
                     f"{pnl[code]:+.2f}  {risk['loss_twd_1pct'][code]:.2f}")
    if rules is None:
        if on_risk:
            on_risk("DISABLED")
        lines.append("台股風險提醒｜未啟用。可設定 <投資組合代號>.tw-close.alerts.json。")
    else:
        lines.extend(risk_reminders(checked, rules, on_risk=on_risk))
    return lines


def report(now, get_batch, get_ledger, progress, *, get_morning=None, rules=None, on_risk=None, questions=False):
    from performance_calendar import required_session
    from .orchestrator import chair_summary, coordinate_close, question_close

    today = now.date()
    require(required_session("XTAI", today).date() == today, "NOT_SESSION")
    previous = required_session("XTAI", today - timedelta(days=1)).date()
    market = [] if get_morning else None
    after = quotes(get_batch(today.isoformat()), today.isoformat(), market=market)
    before = quotes(get_batch(previous.isoformat()), previous.isoformat())
    risk = []
    source = None
    if get_morning:
        source = get_morning()
        morning = morning_summary(source, now)
    rows = positions(get_ledger(), now, previous, before, after)
    result = coordinate_close(rows, progress=progress)
    cio, cro = result["CIO"], result["CRO"]
    lines = [
        f"台股盤後損益歸因（TWD）｜{previous} → {today}｜TWSE、TPEx 與 Portfolio Terminal",
        f"CIO｜價格與買賣損益合計 {cio['total']:+.2f}",
        *(f"{code}  {amount:+.2f}" for code, amount in cio["pnl"].items()),
        f"CRO｜收盤市值 {cro['value']:.2f}，負貢獻合計 {cro['loss']:.2f}，全體下跌 1% 情境減少 {cro['shock']:.2f}",
        "研究稽核｜逐檔重算與總額核對通過。",
        "依已入帳買賣淨現金流與未還原收盤價計算。未調整除權息或分割，不含股利、出入金與非台股，非全帳戶報酬。",
    ]
    if get_morning:
        pnl = cio["pnl"]
        highlights = [f"台股損益 TWD {cio['total']:+.2f} · 收盤市值 TWD {cro['value']:.2f}"]
        for label, sign in (("最大正貢獻", 1), ("最大負貢獻", -1)):
            amount = max(pnl.values(), key=lambda value: sign * value)
            if sign * amount > 0:
                codes = "、".join(code for code, value in pnl.items() if value == amount)
                highlights.append(f"{label} {codes}（每檔 TWD {amount:+.2f}）")
        lines = [f"個人研究日報｜{today}（臺北）", *highlights, "",
                 "一、Muse 國際新聞晨報", morning, "僅供市場背景參考，未推定新聞與個股損益的因果關係。",
                 "", "二、台股收盤行情｜TWSE、TPEx", *market,
                 "", "三、個人損益", *lines,
                 "", "四、收盤持倉與風險提醒｜僅計台股，不含現金及其他資產",
                 *closing_risk(rows, result, rules, risk.append if questions else on_risk), "情境金額不代表損失機率。僅供研究，不構成交易指示。"]
    if questions:
        lines.extend(["", question_close(rows, result)])
        status = None
        if get_morning:
            status, = risk
            if on_risk:
                on_risk(status)
        consensus = f"台股淨損益 TWD {cio['total']:+.2f}，負貢獻 TWD {cro['loss']:+.2f}。"
        distinction = ("正負貢獻互抵，淨額未呈現全部虧損部位。" if cro["loss"] and cio["total"] > cro["loss"]
                       else "本期無正負互抵，收盤壓力情境另計。")
        pending = morning_followup(source) if get_morning else "若要評估總報酬，須另核對股利與分割。"
        lines[1:1] = chair_summary(result, consensus, distinction, pending, status)
    return "\n".join(lines) + "\n", [previous.isoformat(), today.isoformat()]
