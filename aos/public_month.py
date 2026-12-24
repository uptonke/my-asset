import argparse
from decimal import Decimal
import json
from pathlib import Path
import re

from .provider_contract import parse_json
from .public_monitor import checksum, record, sample
from .public_monitor_reader import inspect_run, read_artifact, require

JANUARY = (2, 3, 6, 7, 8, 9, 10, 13, 14, 15, 16, 17, 20, 21, 22)


def trading_days(rows):
    require(isinstance(rows, list) and len(rows) == len(JANUARY), "MONTH_INCOMPLETE")
    days = []
    previous = None
    for day, row in zip(JANUARY, rows):
        require(isinstance(row, list) and len(row) == 6 and row[0] == f"114/01/{day:02}",
                "TRADING_DATE_MISMATCH")
        level, change = row[4:]
        require(isinstance(level, str) and re.fullmatch(r"[0-9]{2},[0-9]{3}\.[0-9]{2}", level)
                and isinstance(change, str) and re.fullmatch(r"-?[0-9]{1,3}\.[0-9]{2}", change),
                "POINT_FORMAT_INVALID")
        close = Decimal(level.replace(",", ""))
        if previous is not None:
            require(close - previous == Decimal(change), "CHANGE_MISMATCH")
        previous = close
        days.append(f"2025-01-{day:02}")
    return days


def _schedule():
    index, _, prices = sample("published")
    calendar, holiday, dates = sample("closed")
    days = trading_days(parse_json(prices.decode())["data"])
    return ([(calendar, holiday, dates, "MARKET_CLOSED")]
            + [(index, day, prices, None) for day in days]
            + [(calendar, day, dates, "NO_SCHEDULED_PUBLICATION") for day in ("2025-01-23", "2025-01-24")])


def replay(root):
    schedule = _schedule()
    root.mkdir(parents=True)
    entries = []
    for source, day, body, _ in schedule:
        run, pin = record(root, source, day, body=body)
        entries.append(dict(market_date=day, run_id=run.name, events_sha256=pin))
    raw = json.dumps(entries, indent=2).encode() + b"\n"
    (root / "runs.json").write_bytes(raw)
    return checksum(raw)


def verify(root, pin):
    root = root.resolve()
    entries = parse_json(read_artifact(root, "runs.json", pin).decode())
    schedule = _schedule()
    require(isinstance(entries, list) and len(entries) == len(schedule), "MONTH_INCOMPLETE")
    counts = {None: 0, "MARKET_CLOSED": 0, "NO_SCHEDULED_PUBLICATION": 0}
    for entry, (source, day, body, reason) in zip(entries, schedule):
        require(isinstance(entry, dict) and set(entry) == {"market_date", "run_id", "events_sha256"}
                and entry["market_date"] == day and isinstance(entry["run_id"], str)
                and re.fullmatch("[a-f0-9-]{36}", entry["run_id"]), "MONTH_ENTRY_INVALID")
        run = root / entry["run_id"]
        require(not run.is_symlink(), "MONTH_ENTRY_INVALID")
        result = inspect_run(run, entry["events_sha256"])
        require(result == {"status": "COMPLETED", "reason_code": reason}, "MONTH_RUN_FAILED")
        raw = read_artifact(run, "events.jsonl", entry["events_sha256"])
        event = parse_json(raw.splitlines()[1].decode())
        require(event["run_id"] == entry["run_id"] and event["mode"] == "REPLAY"
                and event["market_date"] == day
                and event["source_id"] == source and event["response_sha256"] == checksum(body),
                "MONTH_SOURCE_MISMATCH")
        counts[reason] += 1
    return dict(mode="REPLAY", published=counts[None], closed=counts["MARKET_CLOSED"],
                settlement_only=counts["NO_SCHEDULED_PUBLICATION"], changes_checked=counts[None] - 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Replay frozen TWSE January 2025 responses")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--verify", metavar="RUNS_SHA256")
    args = parser.parse_args()
    try:
        pin = replay(args.directory) if args.verify is None else args.verify
        print(json.dumps(dict(verify(args.directory, pin), runs_sha256=pin)))
    except (OSError, ValueError) as error:
        parser.error(str(error))
