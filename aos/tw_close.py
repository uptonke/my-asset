import argparse
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import sys
from time import sleep
from urllib.error import URLError
from uuid import UUID
from zoneinfo import ZoneInfo

from . import public_monitor as monitor
from .provider_contract import parse_json
from .public_monitor_reader import inspect_run, read_artifact, require

TASK = "tw-market-close"
CALENDAR = monitor.CALENDAR
INDEX = "TWSE_MI_INDEX"
LISTED = "TWSE_STOCK_DAY_ALL"
OTC = "TPEX_MAINBOARD_QUOTES"
NET = "TPEX_3INSTI_SUMMARY"
URLS = {
    CALENDAR: None,
    INDEX: "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=IND&response=json",
    LISTED: "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=ALLBUT0999&response=json",
    OTC: "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
    NET: "https://www.tpex.org.tw/openapi/v1/tpex_3insti_summary",
}
RWD_MISSING_STATS = {
    "很抱歉，沒有符合條件的資料!",
    "查詢日期大於今日，請重新查詢!",
}
RWD_INDEX_FIELDS = ["指數", "收盤指數"]
RWD_LISTED_FIELDS = ["證券代號", "證券名稱", "成交股數", "成交筆數", "成交金額", "開盤價", "最高價", "最低價", "收盤價"]
LIMIT = 2 * 1024 * 1024
TAIPEI = ZoneInfo("Asia/Taipei")


def source_url(source, day):
    if source == CALENDAR:
        return monitor.source_url(CALENDAR, day)
    target = date.fromisoformat(day)
    if target.isoformat() != day:
        raise ValueError("invalid market date")
    return URLS[source].format(ymd=day.replace("-", ""))


def download(source, day):
    url = source_url(source, day)
    for attempt in range(3):
        try:
            status, raw, retry = monitor._download(url, LIMIT)
        except (TimeoutError, ConnectionError, URLError):
            if attempt == 2:
                raise
            sleep(5 * 2**attempt)
            continue
        if status not in (429, 500, 502, 503, 504) or attempt == 2:
            return status, raw
        delay = 5 * 2**attempt
        if retry:
            try:
                seconds = int(retry) if retry.isdecimal() else (
                    parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                return status, raw
            if seconds > 120:
                return status, raw
            delay = max(delay, seconds)
        sleep(delay)


def unique_fields(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError()
    return row


def price(value):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,6})?", value) or not value.strip("0."):
        raise ValueError()
    return value


def _strip_grouped_int(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9]{1,18}|[1-9][0-9]{0,2}(?:,[0-9]{3})+)", value):
        raise ValueError()
    clean = value.replace(",", "")
    if not re.fullmatch("[0-9]{1,18}", clean):
        raise ValueError()
    return clean


def _strip_grouped_decimal(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"(?:[0-9]{1,9}|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:\.[0-9]{1,6})?", value):
        raise ValueError()
    return price(value.replace(",", ""))


def extract_rows(source, doc):
    if source in (OTC, NET):
        if not isinstance(doc, list):
            raise ValueError()
        return doc
    if source not in (INDEX, LISTED) or not isinstance(doc, dict):
        raise ValueError()
    if doc.get("stat") != "OK" or not isinstance(doc.get("date"), str) or not re.fullmatch("[0-9]{8}", doc["date"]):
        raise ValueError()
    ymd = doc["date"]
    observed = date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
    roc_title = f"{observed.year - 1911}年{observed.month:02d}月{observed.day:02d}日"
    tables = doc.get("tables")
    if not isinstance(tables, list):
        raise ValueError()
    if source == INDEX:
        table, = [t for t in tables if isinstance(t, dict)
                  and t.get("title") == f"{roc_title} 價格指數(臺灣證券交易所)"]
        if table.get("fields", [])[:2] != RWD_INDEX_FIELDS or not isinstance(table.get("data"), list):
            raise ValueError()
        rows = []
        for row in table["data"]:
            if not isinstance(row, list) or len(row) < 2 or not isinstance(row[0], str) or not isinstance(row[1], str):
                raise ValueError()
            value = _strip_grouped_decimal(row[1]) if row[0] == "發行量加權股價指數" else row[1]
            rows.append({"指數": row[0], "收盤指數": value})
        return rows
    table, = [t for t in tables if isinstance(t, dict)
              and isinstance(t.get("title"), str) and t["title"].startswith(f"{roc_title} 每日收盤行情(")]
    if table.get("fields", [])[:9] != RWD_LISTED_FIELDS or not isinstance(table.get("data"), list):
        raise ValueError()
    rows = []
    for row in table["data"]:
        if not isinstance(row, list) or len(row) < 9 or not all(isinstance(row[i], str) for i in (0, 2, 8)):
            raise ValueError()
        close_val = "" if row[8] == "--" else _strip_grouped_decimal(row[8])
        vol_val = "" if close_val == "" and row[2] == "" else _strip_grouped_int(row[2])
        rows.append({"Code": row[0], "TradeVolume": vol_val, "ClosingPrice": close_val})
    return rows


def summarize(source, rows):
    if source == INDEX:
        row, = [r for r in rows if r["指數"] == "發行量加權股價指數"]
        return f"加權指數收盤 {price(row['收盤指數'])} 點"
    if source == NET:
        row, = [r for r in rows if r["Investor"] == "三大法人合計*"]
        buy, sell, net = (row[k] for k in ("PurchaseAmount", "SaleAmount", "Net"))
        if not all(re.fullmatch("[0-9]{1,18}", x) for x in (buy, sell)) or str(int(buy) - int(sell)) != net:
            raise ValueError()
        return f"上櫃三大法人買賣超 {int(net):+,} 元"
    if source == LISTED:
        label, code, volume, close, missing = "上市", "Code", "TradeVolume", "ClosingPrice", ""
    else:
        label, code, volume, close, missing = "上櫃", "SecuritiesCompanyCode", "TradingShares", "Close", "----"
    seen = set()
    quotes = []
    for row in rows:
        symbol, shares, last = row[code], row[volume], row[close]
        if not re.fullmatch("[A-Z0-9]{4,8}", symbol) or symbol in seen:
            raise ValueError()
        seen.add(symbol)
        if last == missing:
            continue
        if not re.fullmatch("[0-9]{1,18}", shares):
            raise ValueError()
        quotes.append((int(shares), symbol, price(last)))
    shares, symbol, last = max(quotes)
    return (f"{label}共 {len(rows):,} 筆，缺收盤價 {len(rows)-len(quotes)} 筆。"
            f"有收盤價證券中成交量最高為 {symbol}（{shares:,} 股），收盤 {last} 元")


def classify(source, day, body, error=None):
    if error:
        return "UNAVAILABLE", error, None
    try:
        if source == CALENDAR:
            result = monitor.classify(CALENDAR, day, body)
            if result[1] != "CALENDAR_UNVERIFIED":
                return result
            target = date.fromisoformat(day)
            data = parse_json(body.decode())["data"]
            current = [row for row in data if row[0] == day]
            if current and (not re.search("開始交易日|最後交易日", current[0][1])
                            or current[0][1].strip().rstrip("。") == monitor._CALENDAR_SETTLEMENT_ONLY
                            or monitor._CALENDAR_OFFICIAL_CLOSURE.search(current[0][2])):
                return result
            if (data and target.weekday() < 5
                    and any(r[0].startswith(day[:4]) for r in data)
                    and all(abs(date.fromisoformat(r[0]).year - target.year) <= 1 for r in data)):
                return "PUBLISHED", None, "平日日曆未確認休市，交易日以各來源日期核對"
            return result
        if len(body) > LIMIT:
            raise ValueError()
        doc = json.loads(body.decode(), object_pairs_hook=unique_fields)
        if source in (INDEX, LISTED):
            if not isinstance(doc, dict) or not isinstance(doc.get("stat"), str):
                raise ValueError()
            if doc["stat"] in RWD_MISSING_STATS:
                return "UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING", None
            if doc["stat"] != "OK" or not isinstance(doc.get("date"), str) or not re.fullmatch("[0-9]{8}", doc["date"]):
                raise ValueError()
            ymd = doc["date"]
            observed = date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
            if observed.isoformat() < day:
                return "UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING", None
            if observed.isoformat() > day:
                return "UNAVAILABLE", "SOURCE_DATE_MISMATCH", None
            rows = extract_rows(source, doc)
            if not rows:
                return "UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING", None
            return "PUBLISHED", None, summarize(source, rows)
        if not isinstance(doc, list) or not doc:
            raise ValueError()
        stamp, = {row["Date"] for row in doc}
        if not re.fullmatch("[0-9]{7}", stamp):
            raise ValueError()
        observed = date(int(stamp[:3]) + 1911, int(stamp[3:5]), int(stamp[5:]))
        if observed.isoformat() < day:
            return "UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING", None
        if observed.isoformat() > day:
            return "UNAVAILABLE", "SOURCE_DATE_MISMATCH", None
        return "PUBLISHED", None, summarize(source, doc)
    except (TypeError, KeyError, ValueError, RecursionError):
        return "UNAVAILABLE", "SOURCE_FORMAT_INVALID", None


def render_brief(event, finding):
    return (f"## [{event['source_id']}]({event['url']}) · {event['market_date']}\n\n"
            f"{finding}\n\nSHA-256 `{event['response_sha256']}`\n").encode()


def batch_result(root, day, runs):
    root = Path(root).resolve()
    parts = []
    require(1 <= len(runs) <= len(URLS))
    for source, item in zip(URLS, runs):
        name, pin = item["run_id"], item["sha256"]
        require(str(UUID(name)) == name and not (root / name).is_symlink())
        run = root / name
        result = inspect_run(run, pin, contract=sys.modules[__name__])
        require(result["status"] in ("COMPLETED", "FAILED"))
        log = read_artifact(run, "events.jsonl", pin).splitlines()
        event = parse_json(log[1].decode())
        require((event["mode"], event["market_date"], event["run_id"], event["source_id"]) ==
                ("PUBLIC_FETCH", day, name, source))
        if result["status"] == "FAILED":
            require(item == runs[-1])
            return "UNAVAILABLE", None
        parts.append(read_artifact(run, "brief.md", parse_json(log[2].decode())["report_sha256"]))
        if event["status"] == "NO_PUBLICATION":
            require(len(runs) == 1)
            return "NO_PUBLICATION", f"# {day} 台股休市\n\n".encode() + parts[0]
    require(len(parts) == len(URLS))
    header = f"# {day} 台股盤後報\n\n台北交易日 · 金額為新臺幣 · 含 ETF 等證券\n\n"
    return "PUBLISHED", header.encode() + b"\n".join(parts[1:])


def capture(root, day):
    target = date.fromisoformat(day)
    if target.isoformat() != day or target > datetime.now(TAIPEI).date():
        raise ValueError("invalid market date")
    root = Path(root).resolve()
    root.mkdir(parents=True)
    runs = []
    for source in URLS:
        if runs:
            sleep(3)

        def receive():
            try:
                status, raw = download(source, day)
            except TimeoutError:
                return None, "SOURCE_TIMEOUT"
            except OSError:
                return None, "SOURCE_TRANSPORT_ERROR"
            if status != 200:
                print(source, "HTTP", status, file=sys.stderr)
                return None, "SOURCE_HTTP_ERROR"
            return raw, None

        run, pin = monitor._record(root, source, day, "PUBLIC_FETCH", receive, contract=sys.modules[__name__])
        runs.append({"run_id": run.name, "sha256": pin})
        event = parse_json((run / "events.jsonl").read_bytes().splitlines()[1].decode())
        if event["status"] != "PUBLISHED":
            break
    status, report = batch_result(root, day, runs)
    if report:
        (root / "brief.md").write_bytes(report)
    manifest = dict(task=TASK, day=day, status=status, runs=runs,
                    report_sha256=monitor.checksum(report) if report else None)
    raw = json.dumps(manifest, indent=2).encode()
    (root / "manifest.json").write_bytes(raw)
    return monitor.checksum(raw)


def verify(root, pin):
    root = root.resolve()
    manifest = parse_json(read_artifact(root, "manifest.json", pin).decode())
    require(manifest["task"] == TASK)
    status, report = batch_result(root, manifest["day"], manifest["runs"])
    require(status == manifest["status"])
    if report:
        require(read_artifact(root, "brief.md", manifest["report_sha256"]) == report)
    else:
        require(manifest["report_sha256"] is None and not (root / "brief.md").exists())
    return status


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch")
    fetch.add_argument("directory", type=Path)
    fetch.add_argument("--day", default=datetime.now(TAIPEI).date().isoformat())
    replay = commands.add_parser("verify")
    replay.add_argument("directory", type=Path)
    replay.add_argument("sha256")
    args = parser.parse_args()
    pin = capture(args.directory, args.day) if args.command == "fetch" else args.sha256
    status = verify(args.directory, pin)
    print(status, pin)
    if status == "UNAVAILABLE":
        last = parse_json((args.directory / "manifest.json").read_text())["runs"][-1]
        log = (args.directory / last["run_id"] / "events.jsonl").read_bytes().splitlines()
        print(parse_json(log[1].decode())["source_id"], parse_json(log[2].decode())["reason_code"])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
