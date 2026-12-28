from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from . import tw_close
from .safe_function_calling import require


def quotes(payload, day):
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
            if source == tw_close.LISTED:
                key, field, suffix = "Code", "ClosingPrice", ".TW"
            elif source == tw_close.OTC:
                key, field, suffix = "SecuritiesCompanyCode", "Close", ".TWO"
            else:
                continue
            for row in json.loads((root / run["run_id"] / "response.json").read_bytes()):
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


def report(now, get_batch, get_ledger, progress):
    from performance_calendar import required_session
    from .orchestrator import coordinate_close

    today = now.date()
    require(required_session("XTAI", today).date() == today, "NOT_SESSION")
    previous = required_session("XTAI", today - timedelta(days=1)).date()
    after = quotes(get_batch(today.isoformat()), today.isoformat())
    before = quotes(get_batch(previous.isoformat()), previous.isoformat())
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
    return "\n".join(lines) + "\n", [previous.isoformat(), today.isoformat()]
