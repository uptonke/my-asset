"""Manual TWSE public monitoring and offline replay."""
import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, build_opener
from uuid import uuid4
from zoneinfo import ZoneInfo

from .provider_contract import MAX_JSON_BYTES, parse_json

VERSION = "AOS_RUN_EVENT_V1"
TASK = "twse-daily-index"
INDEX = "TWSE_FMTQIK"
CALENDAR = "TWSE_HOLIDAY_SCHEDULE"


def source_url(source, day):
    target = date.fromisoformat(day)
    if target.isoformat() != day:
        raise ValueError("invalid market date")
    if source == INDEX:
        return f"https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={day.replace('-', '')}&response=json"
    if source == CALENDAR:
        return f"https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json&date={day[:4]}0101"
    raise ValueError("invalid source")


URLS = {INDEX: source_url(INDEX, "2025-01-02"), CALENDAR: source_url(CALENDAR, "2025-01-01")}
SAMPLES = {
    "published": (INDEX, "2025-01-02", "index.json",
                  "291a9146b3c1c9c53ad42180a9536ab01d8678348bfe8adffc386fe9945054c9"),
    "closed": (CALENDAR, "2025-01-01", "calendar.json",
               "5c85396aa2c0bf45add08a257aa6343aac2d48f9d6bb54da17c7f88fefcb71f8"),
}
TRANSPORT = {"SOURCE_TIMEOUT", "SOURCE_HTTP_ERROR", "SOURCE_TRANSPORT_ERROR"}


def checksum(raw):
    return sha256(raw).hexdigest()


def sample(name):
    source, day, filename, pin = SAMPLES[name]
    body = (Path(__file__).resolve().parents[1] / "fixtures/aos_public_monitor" / filename).read_bytes()
    if checksum(body) != pin:
        raise ValueError("DIGEST_MISMATCH")
    return source, day, body


_CALENDAR_OPEN_OR_CONFLICT = re.compile(
    r"開始交易|最後交易|補行交易|恢復交易|正常交易|照常交易|特殊開市|照常開市|開市|"
    r"取消放假|取消休市|改為交易|不放假|不休市"
)
_CALENDAR_OFFICIAL_CLOSURE = re.compile(
    r"依規定(?:於.+?)?(?:放假|補假)|調整放假|不交易亦不交割|"
    r"於(?:[0-9]{2,3}年)?[0-9]{1,2}月[0-9]{1,2}日(?:（星期[一二三四五六日]）)?補假"
)
_CALENDAR_SETTLEMENT_ONLY = "市場無交易，僅辦理結算交割作業"


def _classify_calendar(doc, data, day, target):
    if "queryYear" in doc:
        query_year = doc["queryYear"]
        if type(query_year) is not int or query_year != target.year:
            return "UNAVAILABLE", "SOURCE_DATE_MISMATCH", None
    if "total" in doc:
        total = doc["total"]
        if type(total) is not int or total != len(data):
            raise ValueError()
    for row in data:
        if date.fromisoformat(row[0]).isoformat() != row[0]:
            raise ValueError()
    rows = [row for row in data if row[0] == day]
    if len(rows) > 1:
        raise ValueError()
    if rows:
        name, note = rows[0][1].strip(), rows[0][2].strip()
        if _CALENDAR_OPEN_OR_CONFLICT.search(name) or _CALENDAR_OPEN_OR_CONFLICT.search(note):
            return "UNAVAILABLE", "CALENDAR_UNVERIFIED", None
        if name.rstrip("。") == _CALENDAR_SETTLEMENT_ONLY:
            return "NO_PUBLICATION", "NO_SCHEDULED_PUBLICATION", "僅辦理結算交割，當日無交易指數發布。"
        # Preserve byte-exact historical finding for the pinned 2025-01-01 sample.
        if day.endswith("-01-01") and name == "中華民國開國紀念日" and note == "依規定放假1日。":
            return "NO_PUBLICATION", "MARKET_CLOSED", "中華民國開國紀念日，依證交所日曆休市。"
        if name and _CALENDAR_OFFICIAL_CLOSURE.search(note):
            return "NO_PUBLICATION", "MARKET_CLOSED", f"{name}，依證交所日曆休市。"
        return "UNAVAILABLE", "CALENDAR_UNVERIFIED", None
    # Regular weekend: closed only with a non-empty official schedule for this year
    # and without any cross-row note suggesting trading or ambiguous status.
    if data and target.weekday() >= 5:
        mention = re.compile(
            rf"(?:{re.escape(day)}|(?<!\d)0?{target.month}月0?{target.day}日(?!\d))"
        )
        for row in data:
            note = row[2].strip()
            if mention.search(note):
                if _CALENDAR_OPEN_OR_CONFLICT.search(note) or "不交易亦不交割" not in note:
                    return "UNAVAILABLE", "CALENDAR_UNVERIFIED", None
        weekday_zh = "六" if target.weekday() == 5 else "日"
        return (
            "NO_PUBLICATION",
            "MARKET_CLOSED",
            f"{day} 為例假日（星期{weekday_zh}），依證交所 {target.year} 年開休市日程未列特殊交易日，無交易指數發布。",
        )
    return "UNAVAILABLE", "CALENDAR_UNVERIFIED", None


def classify(source, day, body, error=None):
    """Interpret only the dated TAIEX row or the explicit official closure."""
    if error is not None:
        if error not in TRANSPORT:
            raise ValueError("unknown transport error")
        return "UNAVAILABLE", error, None
    if body is None:
        raise ValueError("missing transport outcome")
    target = date.fromisoformat(day)
    try:
        doc = parse_json(body.decode("utf-8"))
        if not isinstance(doc, dict) or doc.get("stat", "").lower() != "ok":
            raise ValueError()
        fields, data = doc["fields"], doc["data"]
        expected = (["日期", "名稱", "說明"] if source == CALENDAR else
                    ["日期", "成交股數", "成交金額", "成交筆數", "發行量加權股價指數", "漲跌點數"])
        if fields != expected or not isinstance(data, list) or not all(
            isinstance(row, list) and len(row) == len(fields) and all(isinstance(v, str) for v in row)
            for row in data
        ):
            raise ValueError()
        if not re.fullmatch(r"[0-9]{8}", doc["date"]):
            raise ValueError()
        response_day = datetime.strptime(doc["date"], "%Y%m%d").date()
        if response_day.year != target.year or (source == INDEX and response_day.month != target.month):
            return "UNAVAILABLE", "SOURCE_DATE_MISMATCH", None
        if source == CALENDAR:
            return _classify_calendar(doc, data, day, target)
        key = f"{target.year - 1911}/{target:%m/%d}"
        rows = [row for row in data if row[0] == key]
        if len(rows) > 1:
            raise ValueError()
        if not rows:
            return "UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING", None
        level = rows[0][4]
        if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{2}", level):
            raise ValueError()
        return "PUBLISHED", None, f"發行量加權股價指數收盤為 **{level} 點**。"
    except (KeyError, AttributeError, ValueError, TypeError):
        return "UNAVAILABLE", "SOURCE_FORMAT_INVALID", None


def render_brief(event, finding):
    return (f"# 臺股公開市場監控簡報\n\n"
            f"市場日期（Asia/Taipei）：{event['market_date']}\n\n{finding}\n\n"
            f"來源：臺灣證券交易所 [{event['source_id']}]({event['url']})\n\n"
            f"run_id：`{event['run_id']}`\n\n"
            f"response_sha256：`{event['response_sha256']}`\n").encode()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def record(root, source, day, *, body, error=None):
    """Replay already captured bytes without contacting the source."""
    return _record(root, source, day, "REPLAY", lambda: (body, error))


def record_public_fetch(root, name, fetch):
    source, day, _, _ = SAMPLES[name]
    return fetch_day(root, source, day, fetch)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url):
    if not re.fullmatch(r"https://www\.twse\.com\.tw/rwd/zh/(?:afterTrading/FMTQIK\?date=[0-9]{8}&response=json"
                        r"|holidaySchedule/holidaySchedule\?response=json&date=[0-9]{4}0101)", url):
        raise ValueError("invalid public URL")
    return _download(url, MAX_JSON_BYTES)[0:2]


def _download(url, limit, *, timeout=15):
    try:
        try:
            response = build_opener(NoRedirect()).open(url, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            if response.status == 206 or response.headers.get("Content-Range") is not None:
                raise OSError("partial response")
            length = response.headers.get("Content-Length")
            if length is not None and (not re.fullmatch("[0-9]{1,12}", length) or int(length) > limit):
                raise OSError("invalid response size")
            body = response.read(limit + 1)
            if len(body) > limit or (length is not None and len(body) != int(length)):
                raise OSError("incomplete response")
            return response.status, body, response.headers.get("Retry-After")
    except URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise TimeoutError() from error
        raise
    except HTTPException as error:
        raise OSError("invalid HTTP response") from error


def fetch_day(root, source, day, fetch=None, *, on_started=None):
    url = source_url(source, day)
    if date.fromisoformat(day) > datetime.now(ZoneInfo("Asia/Taipei")).date():
        raise ValueError("future market date")
    if fetch is None:
        fetch = download

    def receive():
        try:
            status, raw = fetch(url)
        except TimeoutError:
            return None, "SOURCE_TIMEOUT"
        except OSError:
            return None, "SOURCE_TRANSPORT_ERROR"
        if type(status) is not int or not 100 <= status <= 599 or not isinstance(raw, bytes):
            raise ValueError("invalid transport result")
        return raw, None if 200 <= status < 300 else "SOURCE_HTTP_ERROR"

    return _record(root, source, day, "PUBLIC_FETCH", receive, on_started)


def _record(root, source, day, mode, receive, on_started=None, *, contract=None):
    """Write the start before reading, and publish an external digest after each flush."""
    contract = contract or sys.modules[__name__]
    url = contract.source_url(source, day) if mode == "PUBLIC_FETCH" else contract.URLS[source]
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("invalid market date")
    run_id = str(uuid4())
    run = root / run_id
    run.mkdir(parents=True)
    pins = root / "pins"
    pins.mkdir(exist_ok=True)
    pin_file = pins / (run_id + ".sha256")
    log_hash = sha256()
    seq = 0

    def emit(kind, **fields):
        nonlocal seq
        seq += 1
        event = dict(schema_version=VERSION, run_id=run_id, seq=seq, task_id=contract.TASK,
                     mode=mode, occurred_at=now(), event_type=kind, **fields)
        line = (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        log.write(line)
        log.flush()
        os.fsync(log.fileno())
        log_hash.update(line)
        pending = pin_file.with_suffix(".tmp")
        pending.write_text(log_hash.hexdigest() + "\n", encoding="ascii")
        pending.replace(pin_file)
        return event

    with (run / "events.jsonl").open("xb") as log:
        emit("RUN_STARTED")
        if on_started is not None:
            on_started(run, log_hash.hexdigest())
        body, error = receive()
        status, reason, finding = contract.classify(source, day, body, error)
        response_ref = response_sha = None
        if body is not None:
            response_ref, response_sha = "response.json", checksum(body)
            (run / response_ref).write_bytes(body)
        event = emit("SOURCE_CHECKED", source_id=source, url=url, market_date=day,
                     checked_at=now(), status=status, reason_code=reason,
                     response_ref=response_ref, response_sha256=response_sha)
        if status == "UNAVAILABLE":
            emit("RUN_FAILED", reason_code=reason)
        else:
            try:
                report = contract.render_brief(event, finding)
            except Exception:
                emit("RUN_FAILED", reason_code="REPORT_GENERATION_FAILED")
            else:
                try:
                    (run / "brief.md").write_bytes(report)
                except OSError:
                    emit("RUN_FAILED", reason_code="REPORT_WRITE_FAILED")
                else:
                    emit("RUN_COMPLETED", report_ref="brief.md", report_sha256=checksum(report),
                         source_seq=event["seq"])
    return run, log_hash.hexdigest()


def main():
    from .public_monitor_reader import inspect_run

    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    run = actions.add_parser("run")
    run.add_argument("sample", choices=SAMPLES)
    run.add_argument("output", type=Path)
    fetch = actions.add_parser("fetch")
    fetch.add_argument("source", choices=("index", "calendar"))
    fetch.add_argument("day", help="Asia/Taipei YYYY-MM-DD")
    fetch.add_argument("output", type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("expected_log_sha256", help="digest from the trusted producer")
    verify.add_argument("--observing", action="store_true", help="producer may still be running")
    args = parser.parse_args()
    try:
        if args.action in ("run", "fetch"):
            if args.action == "fetch":
                source = INDEX if args.source == "index" else CALENDAR
                path, pin = fetch_day(args.output, source, args.day)
            else:
                source, day, body = sample(args.sample)
                path, pin = record(args.output, source, day, body=body)
            result = {**inspect_run(path, pin), "directory": str(path), "events_sha256": pin}
        else:
            result = inspect_run(args.directory, args.expected_log_sha256, stopped=not args.observing)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
