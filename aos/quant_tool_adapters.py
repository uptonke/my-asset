"""AOS 0.2.1: offline replay of captured quantitative evidence.

Reuse the existing AGENT Node evidence worker, not a new calculation engine.
Only synthetic owner-scoped manifests are supported. No live retrieval,
recomputation, DB, provider, publication, trade, or model promotion authority.
"""
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess

from .provider_contract import ContractError, parse_json
from .quant_tool_registry import catalog, validate_proposal

VERSION = "AOS_QUANT_ADAPTER_V021"
MANIFEST_VERSION = "AOS_SYNTHETIC_EVIDENCE_V021"
ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "scripts/agent_evidence_worker_v190.mjs"
OWNER = re.compile(r"fixture-[A-Za-z0-9_-]{1,64}")
DIGEST = re.compile(r"[a-f0-9]{64}")
INSTANT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
METRIC = re.compile(r"[A-Z][A-Z0-9_]{0,79}")


def _require(ok, code):
    if not ok:
        raise ContractError(code)


def _exact(value, fields):
    return type(value) is dict and set(value) == set(fields.split())


def _instant(value):
    _require(type(value) is str and INSTANT.fullmatch(value), "EVIDENCE_TIME")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ContractError("EVIDENCE_TIME") from None


def _day(value):
    _require(type(value) is str and DAY.fullmatch(value), "EVIDENCE_SAMPLE_DATE")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ContractError("EVIDENCE_SAMPLE_DATE") from None


def _digest(value):
    return type(value) is str and DIGEST.fullmatch(value) is not None


def _manifest(raw, arguments, expected_owner_scope, expected_manifest_sha256):
    packet = parse_json(raw)
    actual_digest = sha256(raw.encode("utf-8")).hexdigest()
    _require(_digest(expected_manifest_sha256)
             and actual_digest == expected_manifest_sha256 == arguments["source_manifest_sha256"],
             "EVIDENCE_MANIFEST_BINDING")
    _require(_exact(packet, "version owner_scope anchor_date available_at source_mode "
                            "canonical_version registry provenance"), "EVIDENCE_MANIFEST_FIELDS")
    _require(packet["version"] == MANIFEST_VERSION
             and packet["source_mode"] == "SYNTHETIC_CAPTURE"
             and packet["canonical_version"] == catalog()["canonical_registry"]["version"],
             "EVIDENCE_MANIFEST_VERSION")
    _require(type(expected_owner_scope) is str and OWNER.fullmatch(expected_owner_scope)
             and packet["owner_scope"] == expected_owner_scope, "EVIDENCE_OWNER_SCOPE")
    _require(packet["anchor_date"] == arguments["anchor_date"], "EVIDENCE_ANCHOR")
    available = _instant(packet["available_at"])
    decision = _instant(arguments["decision_at"])
    _require(available <= decision, "EVIDENCE_NOT_AVAILABLE_AT_DECISION")
    registry, provenance = packet["registry"], packet["provenance"]
    _require(type(registry) is dict and type(provenance) is dict
             and len(registry) <= 128 and set(provenance) <= set(registry)
             and all(METRIC.fullmatch(k) for k in registry), "EVIDENCE_INPUT")
    for fact in registry.values():
        _require(_exact(fact, "id value unit"), "EVIDENCE_FACT_FIELDS")
    for p in provenance.values():
        _require(type(p) is dict and set(p) <= {
            "as_of", "generated_at", "source_version", "source_sha256",
            "sample_start", "sample_end", "sample_weeks", "statistical_n",
        }, "EVIDENCE_SOURCE_FIELDS")
        # Optional sample metadata must not carry arbitrary nested content or
        # future dates; never invent absent endpoints or observation counts.
        start, end = p.get("sample_start"), p.get("sample_end")
        for value in (start, end):
            if value is not None:
                _require(_day(value) <= _day(packet["anchor_date"]), "EVIDENCE_FUTURE_SAMPLE")
        if start is not None and end is not None:
            _require(_day(start) <= _day(end), "EVIDENCE_SAMPLE_ORDER")
        for key in ("sample_weeks", "statistical_n"):
            value = p.get(key)
            _require(value is None or (type(value) is int and 0 <= value <= 5200),
                     "EVIDENCE_SAMPLE_COUNT")
        # A malformed generation timestamp is left for the existing validator
        # to block. A well-formed one later than capture invalidates the packet.
        try:
            generated = _instant(p.get("generated_at"))
        except ContractError:
            continue
        _require(generated <= available, "EVIDENCE_GENERATED_AFTER_CAPTURE")
    return packet


def _preview(packet, decision_at):
    # Fixed trusted repository path, bounded input, no shell, no dynamic
    # commands from arguments; strip inherited environment and never log I/O.
    node = shutil.which("node")
    _require(node is not None, "EVIDENCE_WORKER_UNAVAILABLE")
    payload = {"registry": packet["registry"], "provenance": packet["provenance"],
               "anchor": packet["anchor_date"], "now": decision_at}
    try:
        p = subprocess.run([node, str(WORKER)], input=json.dumps(payload, allow_nan=False),
                           capture_output=True, text=True, encoding="utf-8",
                           env={}, cwd=ROOT, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        raise ContractError("EVIDENCE_WORKER_BLOCKED") from None
    result = parse_json(p.stdout)
    _require(type(result) is dict and result.get("version") == packet["canonical_version"]
             and result.get("anchor") == packet["anchor_date"]
             and result.get("generated_at") == decision_at
             and result.get("research_only") is True
             and result.get("execution_permission") is False
             and result.get("ranking_rows") == []
             and type(result.get("rows")) is list, "EVIDENCE_PREVIEW_CONTRACT")
    rows = {}
    for row in result["rows"]:
        _require(type(row) is dict and type(row.get("id")) is str
                 and row["id"] not in rows, "EVIDENCE_PREVIEW_ROWS")
        rows[row["id"]] = row
    _require(set(packet["registry"]) <= set(rows), "EVIDENCE_UNKNOWN_METRIC")
    return rows


def read_captured_evidence(name, arguments, raw_manifest, *, approved_names=(),
                           now, expected_owner_scope=None, expected_manifest_sha256=None):
    """Replay a synthetic capture with independent trusted-context bindings.

    Caller supplies exact manifest digest and synthetic owner scope outside
    the model proposal. This is byte binding, not authentication, producer
    certification, actual PIT proof, or permission. No fallback/recompute.
    """
    validate_proposal(name, arguments, approved_names=approved_names, now=now)
    packet = _manifest(raw_manifest, arguments, expected_owner_scope, expected_manifest_sha256)
    rows = _preview(packet, arguments["decision_at"])
    spec = next(t for t in catalog()["tools"] if t["name"] == name)
    metadata = {m["id"]: m for m in spec["metrics"]}
    selected = []
    for mid in arguments["metric_ids"]:
        row, m = rows.get(mid), metadata[mid]
        _require(_exact(row, "id module unit value status reason basis quality dependency_family source")
                 and row["module"] == m["module"] and row["unit"] == m["unit"]
                 and row["basis"] == m["basis"] and row["dependency_family"] == m["family"],
                 "EVIDENCE_ROW_CONTRACT")
        status = row["status"]
        _require(status in ("CANDIDATE_ONLY", "BLOCKED", "UNAVAILABLE"),
                 "EVIDENCE_ROW_STATUS")
        if status == "CANDIDATE_ONLY":
            source = row["source"]
            _require(_exact(source, "as_of generated_at source_version source_sha256 "
                                    "sample_start sample_end sample_weeks statistical_n")
                     and source["as_of"] == packet["anchor_date"]
                     and source["source_version"] == m["version"]
                     and _digest(source["source_sha256"])
                     and row["quality"] == m["quality"]
                     and type(row["value"]) in (int, float)
                     and row["value"] == packet["registry"][mid]["value"],
                     "EVIDENCE_SOURCE_CONTRACT")
        else:
            _require(row["value"] is None and row["source"] is None and row["quality"] is None,
                     "EVIDENCE_FAILURE_VALUE")
        selected.append(row)
    n = sum(r["status"] == "CANDIDATE_ONLY" for r in selected)
    return {"version": VERSION, "mode": "SYNTHETIC_CAPTURE_REPLAY",
            "tool": name, "anchor_date": arguments["anchor_date"],
            "decision_at": arguments["decision_at"],
            "available_at": packet["available_at"],
            "source_manifest_sha256": expected_manifest_sha256,
            "status": "ALL_CANDIDATES" if n == len(selected) else
                      "PARTIAL_CANDIDATES" if n else "NO_CANDIDATE",
            "rows": selected, "candidate_count": n, "requested_count": len(selected),
            "manifest_bytes_matched": True, "source_authenticated": False,
            "pit_certified": False, "statistical_eligibility_certified": False,
            "recomputed": False, "provider_permission": False,
            "live_call_authorized": False, "execution_permission": False,
            "ledger_write_permission": False, "model_promotion_enabled": False}
