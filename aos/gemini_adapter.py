"""AOS 0.1.1: offline replay adapter for the existing restricted Gemini gateway.

No HTTP client, credentials, DB access, arbitrary prompt, retries or execution.
A trusted caller must independently obtain and bind the gateway/audit receipts.
A matching receipt shape is not authentication or evidence of live deployment.
"""
from copy import deepcopy
import json
import math
import re
from uuid import UUID

from scripts.agent_gemini_model_v1862 import MODELS
from .provider_contract import (
    VERSION, ContractError, parse_json, validate_request, validate_response,
)

SELECTION = "CRO_EVIDENCE_SELECTION_V120"
GROUPS = ("RETURN", "EFFICIENCY", "XRAY", "REBALANCE", "CRISIS", "TAIL", "EVT")
DECISIONS = ("REVIEW_ONLY", "DEFER", "NO_ACTION")
SCENARIOS = ("NONE", "FIXED_TARGET")
ID = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
MODEL_VERSION = re.compile(r"[A-Za-z0-9._-]{1,100}")
USAGE = {
    "promptTokenCount": ("input_tokens", "input_tokens"),
    "candidatesTokenCount": ("output_tokens", "output_tokens"),
    "thoughtsTokenCount": ("reasoning_tokens", "thought_tokens"),
    "totalTokenCount": ("total_tokens", "total_tokens"),
}
# Actual gateway status/code pairs. Do not infer provider finish reason from
# FACT_VALIDATION, which collapses several distinct failures.
ERRORS = {
    (403, "FORBIDDEN"): "AUTH",
    (401, "NOT_AUTHENTICATED"): "AUTH",
    (502, "AUTH"): "AUTH",
    (404, "MODEL_UNAVAILABLE"): "MODEL_UNAVAILABLE",
    (502, "MODEL_UNAVAILABLE"): "MODEL_UNAVAILABLE",
    (429, "QUOTA_EXHAUSTED"): "QUOTA_EXHAUSTED",
    (429, "RATE_LIMIT"): "RATE_LIMIT",
    (502, "UPSTREAM_UNCERTAIN"): "TRANSPORT_UNCERTAIN",
    (422, "FACT_VALIDATION"): "INVALID_RESPONSE",
    (502, "INVALID_RESPONSE"): "INVALID_RESPONSE",
    (502, "USAGE_UNCONFIRMED"): "INTERNAL",
    (503, "AUDIT_UNAVAILABLE"): "INTERNAL",
    (503, "SERVER_NOT_CONFIGURED"): "INTERNAL",
    (503, "KEY_NOT_CONFIGURED"): "INTERNAL",
    (503, "SERVER_OR_QUOTA_UNAVAILABLE"): "INTERNAL",
    (502, "UPSTREAM"): "INTERNAL",
    (400, "REQUEST_REJECTED"): "UNSUPPORTED",
    (405, "METHOD"): "UNSUPPORTED",
}


def _require(ok, code):
    if not ok:
        raise ContractError(code)


def _exact(value, keys):
    return type(value) is dict and set(value) == set(keys.split())


def _uuid(value):
    if type(value) is not str:
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _count(v):
    return type(v) is int and 0 <= v <= 100000000


def _rows(rows):
    _require(type(rows) is list and 1 <= len(rows) <= 64, "GEMINI_ROWS")
    groups = {}
    for row in rows:
        _require(type(row) is list and len(row) == 5, "GEMINI_ROWS")
        i, g, label, value, unit = row
        _require(type(i) is str and ID.fullmatch(i) and i not in groups
                 and g in GROUPS and type(label) is str and len(label) <= 160
                 and type(unit) is str and len(unit) <= 24
                 and type(value) in (int, float)
                 and (type(value) is int or math.isfinite(value))
                 and abs(value) <= 2**53 - 1, "GEMINI_ROWS")
        groups[i] = g
    return groups


def build_request(request_id, model, rows, unified):
    """Represent the fixed evidence-selection task, not a generic prompt API."""
    _require(type(model) is str and model in MODELS, "GEMINI_MODEL")
    _require(type(unified) is bool, "GEMINI_UNIFIED")
    groups = _rows(rows)
    props = {
        "contract": {"type": "string", "enum": [SELECTION]},
        "focus_ids": {"type": "array", "items": {"type": "string", "enum": list(groups)}},
    }
    if unified:
        props["decision_draft"] = {"type": "string", "enum": list(DECISIONS)}
        props["scenario_draft"] = {"type": "string", "enum": list(SCENARIOS)}
    try:
        payload = json.dumps({"task": SELECTION, "rows": rows, "unified": unified},
                             ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (ValueError, UnicodeError):
        raise ContractError("GEMINI_ROWS") from None
    request = {
        "contract": VERSION, "request_id": request_id,
        "model": {"provider": "gemini", "id": model, "version": None},
        "messages": [{"role": "user", "content": payload}],
        "output_schema": {"type": "object", "properties": props,
                          "required": list(props), "additionalProperties": False},
        "tools": [], "max_output_tokens": 2048,
    }
    validate_request(request)
    return request


def _base(request, latency_ms):
    return {
        "contract": VERSION, "request_id": request["request_id"],
        "requested_model": deepcopy(request["model"]), "served_model": None,
        "status": "ERROR", "output": None, "tool_calls": [],
        "usage": dict.fromkeys(("input_tokens", "output_tokens", "reasoning_tokens",
                                "cached_input_tokens", "total_tokens")),
        "cost": {"basis": "UNKNOWN", "usd_micros": None, "reference": None},
        "latency_ms": latency_ms,
        "error": {"code": "INVALID_RESPONSE", "billing_uncertain": None},
    }


def _error(request, latency_ms, code="INVALID_RESPONSE"):
    result = _base(request, latency_ms)
    result["error"] = {"code": code,
                       "billing_uncertain": True if code == "TRANSPORT_UNCERTAIN" else None}
    validate_response(request, result)
    return result


def _replay_archive(audit, groups, unified):
    """Reproduce the observed gateway ranking from its retained grouped result."""
    _require(audit.get("validator_version") == "1.8.0.12"
             and type(audit.get("raw_text")) is str and len(audit["raw_text"]) <= 24000,
             "GEMINI_ARCHIVE")
    raw = parse_json(audit["raw_text"])
    fields = "contract groups decision_draft scenario_draft" if unified else "contract groups"
    _require(_exact(raw, fields) and raw["contract"] == "CRO_GROUPED_EVIDENCE_V1806",
             "GEMINI_ARCHIVE")
    selected = raw["groups"]
    _require(type(selected) is dict and set(selected) == set(groups.values()),
             "GEMINI_ARCHIVE_GROUPS")
    ranked = []
    for group, choice in selected.items():
        _require(_exact(choice, "id priority") and type(choice["id"]) is str
                 and choice["id"] in groups and groups[choice["id"]] == group
                 and choice["priority"] in ("HIGH", "MEDIUM", "LOW"),
                 "GEMINI_ARCHIVE_CHOICE")
        ranked.append((("HIGH", "MEDIUM", "LOW").index(choice["priority"]),
                       GROUPS.index(group), choice["id"]))
    result = {"contract": SELECTION, "focus_ids": [r[2] for r in sorted(ranked)[:3]]}
    if unified:
        _require(raw["decision_draft"] in DECISIONS and raw["scenario_draft"] in SCENARIOS,
                 "GEMINI_ARCHIVE_DRAFT")
        result.update(decision_draft=raw["decision_draft"], scenario_draft=raw["scenario_draft"])
    return result


def normalize_gateway_response(request, rows, unified, http_status, raw_body, *,
                               expected_audit_id=None, audit_record=None,
                               latency_ms=None, lane="EVIDENCE"):
    """Normalize an already captured gateway response; no retrieval or invocation.

    expected_audit_id must come from the caller's independently bound context,
    not from the untrusted response being checked. audit_record must be obtained
    by that caller through existing authorized owner/service paths.
    """
    validate_request(request)
    expected = build_request(request["request_id"], request["model"]["id"], rows, unified)
    _require(request == expected, "GEMINI_UNSUPPORTED_REQUEST")
    _require(lane in ("EVIDENCE", "TRADE") and (lane != "TRADE" or not unified),
             "GEMINI_LANE")
    _require(latency_ms is None or (type(latency_ms) is int and 0 <= latency_ms <= 2**53-1),
             "GEMINI_LATENCY")
    if type(http_status) is not int:
        return _error(request, latency_ms)
    try:
        body = parse_json(raw_body)
        if http_status != 200:
            code = body.get("code") if _exact(body, "code") else None
            mapped = ERRORS.get((http_status, code), "INVALID_RESPONSE") if type(code) is str else "INVALID_RESPONSE"
            return _error(request, latency_ms, mapped)

        _require(_exact(body, "candidates usageMetadata audit_request_id"), "GEMINI_RESPONSE")
        aid = body["audit_request_id"]
        _require(_uuid(aid) and _uuid(expected_audit_id) and aid == expected_audit_id,
                 "GEMINI_AUDIT_ID")
        audit = audit_record
        _require(type(audit) is dict and audit.get("request_id") == aid
                 and audit.get("model") == request["model"]["id"]
                 and audit.get("unified") is unified
                 and audit.get("candidate_ids") == [r[:2] for r in rows]
                 and audit.get("contract_version") == "CRO_GROUPED_EVIDENCE_V1806"
                 and audit.get("prompt_version") == (
                     "TRADE_EVIDENCE_PROMPT_V1854" if lane == "TRADE" else "GROUPED_PROMPT_V1806")
                 and audit.get("result") == "PASS" and audit.get("reason") == "VALID"
                 and audit.get("raw_state") == "RETAINED", "GEMINI_AUDIT_BINDING")
        candidates = body["candidates"]
        _require(type(candidates) is list and len(candidates) == 1, "GEMINI_CANDIDATE")
        candidate = candidates[0]
        _require(_exact(candidate, "finishReason content") and candidate["finishReason"] == "STOP"
                 and _exact(candidate["content"], "parts"), "GEMINI_FINISH")
        parts = candidate["content"]["parts"]
        _require(type(parts) is list and len(parts) == 1 and _exact(parts[0], "text"),
                 "GEMINI_PARTS")
        selection = parse_json(parts[0]["text"])
        result = _base(request, latency_ms)
        result.update(status="OK", output={"kind": "structured", "value": selection}, error=None)
        # Shape is checked before semantic indexing.
        validate_response(request, result)
        groups = _rows(rows)
        ids = selection["focus_ids"]
        _require(len(ids) == min(3, len(set(groups.values())))
                 and len({groups[i] for i in ids}) == len(ids), "GEMINI_SELECTION")
        _require(selection == _replay_archive(audit, groups, unified), "GEMINI_ARCHIVE_MISMATCH")

        usage = body["usageMetadata"]
        _require(type(usage) is dict and set(usage) <= set(USAGE), "GEMINI_USAGE")
        for source, (target, archived) in USAGE.items():
            observed = usage.get(source)
            _require(source not in usage or _count(observed), "GEMINI_USAGE")
            _require(archived in audit and (audit[archived] is None or _count(audit[archived]))
                     and audit[archived] == observed, "GEMINI_USAGE_BINDING")
            result["usage"][target] = observed
        # This gateway omits cached input tokens, billed cost and actual latency.
        _require("model_version" in audit, "GEMINI_MODEL_VERSION")
        observed = audit["model_version"]
        _require(observed is None or (type(observed) is str and MODEL_VERSION.fullmatch(observed)),
                 "GEMINI_MODEL_VERSION")
        if observed is not None:
            # The only observed served identity is the provider-reported version
            # label; never substitute the requested alias for it.
            result["served_model"] = {"provider": "gemini", "id": observed, "version": observed}
        validate_response(request, result)
        return result
    except ContractError:
        return _error(request, latency_ms)


class GeminiReplayAdapter:
    """Provider.complete seam over exactly one captured exchange; never calls out."""

    def __init__(self, request, rows, unified, http_status, raw_body, **context):
        self._request = deepcopy(request)
        self._rows = deepcopy(rows)
        self._unified = unified
        self._http_status = http_status
        self._raw_body = raw_body
        self._context = deepcopy(context)

    def complete(self, request):
        validate_request(request)
        _require(request == self._request, "GEMINI_REPLAY_REQUEST_MISMATCH")
        return normalize_gateway_response(request, self._rows, self._unified,
                                          self._http_status, self._raw_body, **self._context)
