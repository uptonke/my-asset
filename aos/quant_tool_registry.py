"""AOS 0.2.0: offline catalog and proposal validation only.

The reviewed catalog contains proposed read-only capabilities, not executable
functions. No dynamic registration, dispatch, module import, network, DB or SQL.
Approval here permits an offline proposal check only, never a call.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
import re

from .provider_contract import VERSION, ContractError, parse_json, validate_request, validate_response

REGISTRY_VERSION = "AOS_QUANT_REGISTRY_V020"
TOOL_VERSION = "AOS_QUANT_TOOL_V020"
_CATALOG = Path(__file__).with_name("quant_tool_catalog_v020.json")
_SHA = re.compile(r"[0-9a-f]{64}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z")


def _require(ok, code):
    if not ok:
        raise ContractError(code)


def _load():
    data = parse_json(_CATALOG.read_text(encoding="utf-8"))
    _require(data["version"] == REGISTRY_VERSION, "REGISTRY_VERSION")
    tools = data["tools"]
    _require(len(tools) == len({t["name"] for t in tools}), "REGISTRY_DUPLICATE")
    return data


def catalog():
    """Fresh detached metadata; not a list of authorized provider tools."""
    data = _load()
    return {**data, "mode": "OFFLINE_CATALOG", "live_call_authorized": False,
            "execution_permission": False, "ledger_write_permission": False,
            "model_promotion_enabled": False}


def _tool(name):
    _require(type(name) is str, "TOOL_NOT_REGISTERED")
    item = next((t for t in _load()["tools"] if t["name"] == name), None)
    _require(item is not None, "TOOL_NOT_REGISTERED")
    return item


def _definition(item):
    ids = [m["id"] for m in item["metrics"]]
    _require(item["state"] == "PROPOSED_RECEIPT_READ" and ids, "TOOL_UNBOUND")
    props = {
        "tool_version": {"type": "string", "enum": [TOOL_VERSION]},
        "anchor_date": {"type": "string"},
        "decision_at": {"type": "string"},
        "source_manifest_sha256": {"type": "string"},
        "metric_ids": {"type": "array", "items": {"type": "string", "enum": ids}},
    }
    return {"name": item["name"], "description": item["description"],
            "input_schema": {"type": "object", "properties": props,
                             "required": list(props), "additionalProperties": False}}


def offline_definitions(approved_names=()):
    """Explicit exact names; default empty. Not approved for external transmission."""
    _require(type(approved_names) in (tuple, list) and len(approved_names) <= 32
             and all(type(n) is str for n in approved_names), "TOOL_APPROVAL")
    _require(len(set(approved_names)) == len(approved_names), "TOOL_APPROVAL")
    return [_definition(_tool(n)) for n in approved_names]


def validate_proposal(name, arguments, *, approved_names=(), now):
    """Validate synthetic proposal arguments, not source authenticity or execution.

    now is the trusted caller's supplied UTC evaluation time. Source manifest
    digest is a placeholder for a future independently verified manifest, not
    an existing per-metric source hash, report ID or ownership proof.
    """
    definitions = offline_definitions(approved_names)
    item = _tool(name)
    _require(item["state"] == "PROPOSED_RECEIPT_READ", "TOOL_UNBOUND")
    definition = next((d for d in definitions if d["name"] == name), None)
    _require(definition is not None, "TOOL_NOT_APPROVED")
    # Reuse V010 for strict schema/JSON bounds and types. No provider invocation.
    request = {"contract": VERSION, "request_id": "registry-probe",
               "model": {"provider": "gemini", "id": "synthetic-probe", "version": None},
               "messages": [{"role": "user", "content": "Synthetic registry check"}],
               "output_schema": None, "tools": [definition], "max_output_tokens": 1}
    validate_request(request)
    response = {"contract": VERSION, "request_id": request["request_id"],
                "requested_model": request["model"], "served_model": None,
                "status": "TOOL_CALLS", "output": None,
                "tool_calls": [{"id": "proposal", "name": name, "arguments": arguments}],
                "usage": dict.fromkeys(("input_tokens", "output_tokens", "reasoning_tokens",
                                        "cached_input_tokens", "total_tokens")),
                "cost": {"basis": "UNKNOWN", "usd_micros": None, "reference": None},
                "latency_ms": None, "error": None}
    validate_response(request, response)
    ids = arguments["metric_ids"]
    _require(1 <= len(ids) <= len(item["metrics"]) and len(set(ids)) == len(ids),
             "TOOL_METRIC_SELECTION")
    _require(_SHA.fullmatch(arguments["source_manifest_sha256"]) is not None,
             "TOOL_MANIFEST_ID")
    anchor, decision = arguments["anchor_date"], arguments["decision_at"]
    _require(_DAY.fullmatch(anchor) and _UTC.fullmatch(decision), "TOOL_DATE_FORMAT")
    try:
        anchor_day = date.fromisoformat(anchor)
        decision_time = datetime.fromisoformat(decision.replace("Z", "+00:00"))
    except ValueError:
        raise ContractError("TOOL_DATE_FORMAT") from None
    _require(isinstance(now, datetime) and now.tzinfo is not None
             and now.utcoffset() == timezone.utc.utcoffset(now), "TOOL_UTC_REQUIRED")
    _require(anchor_day <= decision_time.date() and decision_time <= now,
             "TOOL_FUTURE_SCOPE")
    return {"registry_version": REGISTRY_VERSION, "tool_version": TOOL_VERSION,
            "name": name, "arguments": deepcopy(arguments),
            "status": "PROPOSAL_VALIDATED_OFFLINE", "access": "READ_ONLY_PROPOSED",
            "source_verified": False, "live_call_authorized": False,
            "execution_permission": False, "ledger_write_permission": False,
            "model_promotion_enabled": False}
