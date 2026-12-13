"""AOS 0.1.0: offline provider-neutral envelope; never invokes a provider.

Shape validation is not authorization, evidence verification or a financial claim.
No credentials, environment access, network, storage or tool execution here.
"""
import json
import math
import re
from typing import Protocol

VERSION = "AOS_PROVIDER_V010"
PROVIDERS = ("gemini", "openai", "anthropic")
MAX_JSON_BYTES = 262144
MAX_SAFE_INT = 2**53 - 1
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")
TOOL_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
ERROR_CODES = (
    "AUTH", "MODEL_UNAVAILABLE", "RATE_LIMIT", "QUOTA_EXHAUSTED",
    "TIMEOUT", "TRANSPORT_UNCERTAIN", "INVALID_RESPONSE", "UNSUPPORTED",
    "INTERNAL", "REFUSED", "TRUNCATED",
)


class ContractError(ValueError):
    """A bounded, non-payload error code; never echo provider text."""


class Provider(Protocol):
    """Future adapter seam only; callers must separately enforce authorization."""
    def complete(self, request: dict) -> dict: ...


def _require(ok, code):
    if not ok:
        raise ContractError(code)


def _fields(value, keys, code):
    _require(type(value) is dict and set(value) == set(keys.split()), code)


def _id(value, pattern=IDENT):
    return (type(value) is str and pattern.fullmatch(value) is not None
            and "://" not in value)


def _uint(value, *, nullable=False, maximum=MAX_SAFE_INT):
    return ((nullable and value is None)
            or (type(value) is int and 0 <= value <= maximum))


def _json(value):
    remaining = 8192
    remaining_text_bytes = MAX_JSON_BYTES

    def visit(v, depth):
        nonlocal remaining, remaining_text_bytes
        remaining -= 1
        _require(remaining >= 0 and depth <= 16, "JSON_LIMIT")
        if v is None or type(v) is bool:
            return
        if type(v) is int:
            _require(abs(v) <= MAX_SAFE_INT, "JSON_NUMBER")
        elif type(v) is float:
            _require(math.isfinite(v), "JSON_NUMBER")
        elif type(v) is str:
            _require(len(v) <= 65536, "JSON_STRING_LIMIT")
            try:
                remaining_text_bytes -= len(v.encode("utf-8"))
                _require(remaining_text_bytes >= 0, "JSON_LIMIT")
            except UnicodeError:
                raise ContractError("JSON_ENCODING") from None
        elif type(v) is list:
            for item in v:
                visit(item, depth + 1)
        elif type(v) is dict:
            for key, item in v.items():
                _require(type(key) is str, "JSON_KEY")
                visit(key, depth + 1)
                visit(item, depth + 1)
        else:
            raise ContractError("JSON_TYPE")

    visit(value, 0)
    _require(len(json.dumps(value, ensure_ascii=False, allow_nan=False,
                            separators=(",", ":")).encode("utf-8"))
             <= MAX_JSON_BYTES, "JSON_LIMIT")


def parse_json(raw):
    """Reject duplicate keys, nonfinite numbers and oversized wire payloads."""
    _require(type(raw) is str and len(raw) <= MAX_JSON_BYTES, "JSON_LIMIT")

    def pairs(items):
        out = {}
        for k, v in items:
            _require(k not in out, "DUPLICATE_JSON_KEY")
            out[k] = v
        return out

    def constant(_):
        raise ContractError("JSON_NUMBER")

    try:
        _require(len(raw.encode("utf-8")) <= MAX_JSON_BYTES, "JSON_LIMIT")
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)
    except ContractError:
        raise
    except (ValueError, RecursionError, UnicodeError):
        raise ContractError("INVALID_JSON") from None
    _json(value)
    return value


def _model(model):
    _fields(model, "provider id version", "MODEL_FIELDS")
    _require(model["provider"] in PROVIDERS and _id(model["id"])
             and (model["version"] is None or _id(model["version"])), "MODEL_ID")


def _schema(s, depth=0):
    """Deliberately small JSON Schema subset, not full JSON Schema."""
    _require(type(s) is dict and depth <= 8, "SCHEMA")
    t = s.get("type")
    if t == "object":
        _fields(s, "type properties required additionalProperties", "SCHEMA_FIELDS")
        p, r = s["properties"], s["required"]
        _require(type(p) is dict and type(r) is list and s["additionalProperties"] is False
                 and len(p) <= 64 and all(type(k) is str and k in p for k in r)
                 and len(set(r)) == len(r), "SCHEMA_OBJECT")
        for child in p.values():
            _schema(child, depth + 1)
    elif t == "array":
        _fields(s, "type items", "SCHEMA_FIELDS")
        _schema(s["items"], depth + 1)
    elif t == "string" and "enum" in s:
        _fields(s, "type enum", "SCHEMA_FIELDS")
        e = s["enum"]
        _require(type(e) is list and 0 < len(e) <= 64
                 and all(type(x) is str for x in e) and len(set(e)) == len(e), "SCHEMA_ENUM")
    else:
        _require(t in ("string", "integer", "number", "boolean", "null"), "SCHEMA_TYPE")
        _fields(s, "type", "SCHEMA_FIELDS")


def _match(value, schema):
    t = schema["type"]
    if t == "object":
        p = schema["properties"]
        _require(type(value) is dict and set(schema["required"]) <= set(value) <= set(p),
                 "OUTPUT_SCHEMA")
        for key, child in value.items():
            _match(child, p[key])
    elif t == "array":
        _require(type(value) is list, "OUTPUT_SCHEMA")
        for child in value:
            _match(child, schema["items"])
    elif t == "string":
        _require(type(value) is str and ("enum" not in schema or value in schema["enum"]),
                 "OUTPUT_SCHEMA")
    else:
        valid = {"integer": type(value) is int, "number": type(value) in (int, float),
                 "boolean": type(value) is bool, "null": value is None}
        _require(valid[t], "OUTPUT_SCHEMA")


def validate_request(request):
    _json(request)
    _fields(request, "contract request_id model messages output_schema tools max_output_tokens",
            "REQUEST_FIELDS")
    _require(request["contract"] == VERSION and _id(request["request_id"]), "REQUEST_ID")
    _model(request["model"])
    messages = request["messages"]
    _require(type(messages) is list and 0 < len(messages) <= 64, "MESSAGES")
    for i, msg in enumerate(messages):
        _fields(msg, "role content", "MESSAGE_FIELDS")
        _require(msg["role"] in ("user", "assistant", "system")
                 and (msg["role"] != "system" or i == 0)
                 and type(msg["content"]) is str and bool(msg["content"].strip()), "MESSAGE")
    _require(any(m["role"] == "user" for m in messages), "MESSAGE_USER_REQUIRED")
    if request["output_schema"] is not None:
        _schema(request["output_schema"])
    tools = request["tools"]
    _require(type(tools) is list and len(tools) <= 32, "TOOLS")
    names = set()
    for tool in tools:
        _fields(tool, "name description input_schema", "TOOL_FIELDS")
        _require(_id(tool["name"], TOOL_NAME) and tool["name"] not in names
                 and type(tool["description"]) is str and 0 < len(tool["description"]) <= 1024,
                 "TOOL_DEFINITION")
        names.add(tool["name"])
        _schema(tool["input_schema"])
        _require(tool["input_schema"]["type"] == "object", "TOOL_SCHEMA")
    _require(_uint(request["max_output_tokens"], maximum=1000000)
             and request["max_output_tokens"] > 0, "OUTPUT_TOKEN_LIMIT")


def _accounting(response):
    u = response["usage"]
    keys = "input_tokens output_tokens reasoning_tokens cached_input_tokens total_tokens"
    _fields(u, keys, "USAGE_FIELDS")
    _require(all(_uint(u[k], nullable=True) for k in keys.split()), "USAGE_VALUE")
    # Provider totals and reasoning/cache semantics differ; never infer or add missing counts.
    c = response["cost"]
    _fields(c, "basis usd_micros reference", "COST_FIELDS")
    if c["basis"] == "UNKNOWN":
        _require(c["usd_micros"] is None and c["reference"] is None, "COST_VALUE")
    else:
        _require(c["basis"] in ("ESTIMATED", "REPORTED")
                 and _uint(c["usd_micros"]) and _id(c["reference"]), "COST_VALUE")
    _require(_uint(response["latency_ms"], nullable=True), "LATENCY_VALUE")


def validate_response(request, response):
    validate_request(request)
    _json(response)
    _fields(response, "contract request_id requested_model served_model status output tool_calls "
            "usage cost latency_ms error", "RESPONSE_FIELDS")
    _require(response["contract"] == VERSION and response["request_id"] == request["request_id"]
             and response["requested_model"] == request["model"], "RESPONSE_BINDING")
    actual = response["served_model"]
    if actual is not None:
        _model(actual)
        _require(actual["provider"] == request["model"]["provider"], "PROVIDER_MISMATCH")
    status = response["status"]
    _require(status in ("OK", "TOOL_CALLS", "ERROR", "REFUSAL", "INCOMPLETE"), "STATUS")
    _accounting(response)
    calls, output, error = response["tool_calls"], response["output"], response["error"]
    _require(type(calls) is list and len(calls) <= 32, "TOOL_CALLS")
    if status in ("OK", "TOOL_CALLS"):
        pinned = request["model"]["version"]
        _require(pinned is None or (actual is not None and actual["version"] == pinned),
                 "MODEL_VERSION_UNCONFIRMED")
        _require(error is None, "SUCCESS_WITH_ERROR")
        if status == "OK":
            _require(not calls, "OUTPUT_WITH_CALLS")
            _fields(output, "kind value", "OUTPUT_FIELDS")
            schema = request["output_schema"]
            if schema is None:
                _require(output["kind"] == "text" and type(output["value"]) is str
                         and bool(output["value"].strip()), "OUTPUT_TEXT")
            else:
                _require(output["kind"] == "structured", "OUTPUT_KIND")
                _match(output["value"], schema)
        else:
            _require(output is None and bool(calls), "TOOL_CALLS")
            declared = {t["name"]: t["input_schema"] for t in request["tools"]}
            seen = set()
            for call in calls:
                _fields(call, "id name arguments", "CALL_FIELDS")
                _require(_id(call["id"]) and call["id"] not in seen
                         and _id(call["name"], TOOL_NAME) and call["name"] in declared,
                         "CALL_ID_OR_NAME")
                seen.add(call["id"])
                _match(call["arguments"], declared[call["name"]])
    else:
        _require(output is None and not calls, "FAILURE_WITH_OUTPUT")
        _fields(error, "code billing_uncertain", "ERROR_FIELDS")
        code = error["code"]
        _require(code in ERROR_CODES and (error["billing_uncertain"] is None
                 or type(error["billing_uncertain"]) is bool), "ERROR_VALUE")
        _require((status == "REFUSAL" and code == "REFUSED")
                 or (status == "INCOMPLETE" and code == "TRUNCATED")
                 or (status == "ERROR" and code not in ("REFUSED", "TRUNCATED")), "ERROR_STATUS")
