"""Verify one stopped or observed AOS public-monitor run and rebuild its brief."""
from datetime import date, datetime
import json
from pathlib import Path
import re

from .provider_contract import parse_json
from . import public_monitor
from .public_monitor import TRANSPORT, VERSION, checksum


class VerificationError(ValueError):
    pass


def require(ok, code="EVENT_LOG_INVALID"):
    if not ok:
        raise VerificationError(code)


def read_artifact(root, ref, expected):
    require(isinstance(ref, str) and ref and not Path(ref).is_absolute()
            and ".." not in Path(ref).parts)
    require(isinstance(expected, str) and re.fullmatch("[0-9a-f]{64}", expected))
    try:
        path = (root / ref).resolve()
        require(path.is_relative_to(root))
        require(path.is_file(), "ARTIFACT_MISSING")
        body = path.read_bytes()
    except (OSError, RuntimeError):
        raise VerificationError("ARTIFACT_MISSING") from None
    require(checksum(body) == expected, "DIGEST_MISMATCH")
    return body


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|\+00:00)", value))
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def cut_json_object(line):
    """Recognize an unfinished final object, never a complete malformed line."""
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError as exc:
        if exc.reason != "unexpected end of data":
            return False
        text = line[:exc.start].decode("utf-8")
    if not text.lstrip().startswith("{"):
        return False
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        tail = text[exc.pos:]
        if exc.pos == len(text) or exc.msg == "Unterminated string starting at":
            return True
        if exc.msg == "Expecting value":
            return any(token.startswith(tail) for token in ("null", "true", "false"))
        if exc.msg == "Invalid \\uXXXX escape":
            return bool(re.fullmatch(r"u[0-9a-fA-F]{0,3}", tail))
    return False


def source_finding(root, event, contract=public_monitor):
    source = event["source_id"]
    day = event["market_date"]
    require(source in contract.URLS)
    expected_url = contract.source_url(source, day) if event["mode"] == "PUBLIC_FETCH" else contract.URLS[source]
    require(event["url"] == expected_url)
    require(date.fromisoformat(day).isoformat() == day)
    require(timestamp(event["checked_at"]) <= timestamp(event["occurred_at"]))
    ref, pin, reason = event["response_ref"], event["response_sha256"], event["reason_code"]
    if ref is None:
        require(pin is None and reason in TRANSPORT)
        raw = None
    else:
        raw = read_artifact(root, ref, pin)
    status, derived, finding = contract.classify(source, day, raw, reason if reason in TRANSPORT else None)
    require((event["status"], reason) == (status, derived))
    return finding


def _inspect(root, raw, stopped, contract):
    lines = raw.split(b"\n")
    terminated_line = lines[-1] == b""
    if terminated_line:
        lines.pop()
    require(1 <= len(lines) <= 3)
    identity = source = previous = finding = None
    for i, line in enumerate(lines, 1):
        try:
            event = parse_json(line.decode("utf-8"))
        except ValueError:
            require(i == len(lines) and not terminated_line and cut_json_object(line))
            break
        require(isinstance(event, dict) and event["schema_version"] == VERSION
                and type(event["seq"]) is int and event["seq"] == i)
        require(isinstance(event["run_id"], str) and event["run_id"].strip()
                and event["task_id"] == contract.TASK and event["mode"] in ("REPLAY", "PUBLIC_FETCH"))
        current = (event["run_id"], event["mode"])
        when = timestamp(event["occurred_at"])
        require(previous is None or previous <= when)
        previous = when
        kind = event["event_type"]
        if i == 1:
            require(kind == "RUN_STARTED")
            identity = current
        elif i == 2:
            require(current == identity and kind == "SOURCE_CHECKED")
            finding = source_finding(root, event, contract)
            source = event
        else:
            require(current == identity)
            if kind == "RUN_FAILED":
                reason = event["reason_code"]
                if source["status"] == "UNAVAILABLE":
                    require(reason == source["reason_code"])
                else:
                    require(reason in ("REPORT_GENERATION_FAILED", "REPORT_WRITE_FAILED"))
                return {"status": "FAILED", "reason_code": reason}
            require(kind == "RUN_COMPLETED" and finding is not None
                    and type(event["source_seq"]) is int and event["source_seq"] == source["seq"])
            report = read_artifact(root, event["report_ref"], event["report_sha256"])
            require(report == contract.render_brief(source, finding), "DIGEST_MISMATCH")
            return {"status": "COMPLETED", "reason_code": source["reason_code"]}
    if stopped:
        return {"status": "INTERRUPTED", "reason_code": "TERMINAL_EVENT_MISSING"}
    return {"status": "RUNNING", "reason_code": None}


def inspect_run(directory, expected_log_sha256, *, stopped=True, contract=public_monitor):
    root = Path(directory).resolve()
    raw = read_artifact(root, "events.jsonl", expected_log_sha256)
    try:
        return _inspect(root, raw, stopped, contract)
    except VerificationError:
        raise
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise VerificationError("EVENT_LOG_INVALID") from None
