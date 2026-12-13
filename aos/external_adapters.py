"""AOS 0.1.2: offline OpenAI Responses / Anthropic Messages mappings.

No SDK, HTTP, credentials, database, logging, tool execution or retries.
Payloads and replay are not authorization. A future trusted transport must bind
the exact submitted request and returned response, enforce policy and budgets.
"""
from copy import deepcopy
from .provider_contract import (
    VERSION, MAX_SAFE_INT, ContractError, parse_json, validate_request, validate_response,
)

PROVIDERS = ("openai", "anthropic")


def _require(ok, code):
    if not ok:
        raise ContractError(code)


def _dict(value):
    _require(type(value) is dict, "PROVIDER_OBJECT")
    return value


def _list(value):
    _require(type(value) is list, "PROVIDER_ARRAY")
    return value


def _string(value):
    _require(type(value) is str, "PROVIDER_STRING")
    return value


def _strict_schema(schema):
    # Conservative common subset: no optional object fields. Never silently
    # rewrite the requested schema to meet provider strict-mode restrictions.
    t = schema["type"]
    if t == "object":
        _require(set(schema["required"]) == set(schema["properties"]), "ADAPTER_OPTIONAL_FIELDS")
        for child in schema["properties"].values():
            _strict_schema(child)
    elif t == "array":
        _strict_schema(schema["items"])


def _request(request, provider):
    validate_request(request)
    _require(provider in PROVIDERS and request["model"]["provider"] == provider,
             "ADAPTER_PROVIDER")
    # API model strings do not independently attest a separate pinned version.
    _require(request["model"]["version"] is None, "ADAPTER_PIN_UNSUPPORTED")
    if request["output_schema"] is not None:
        _require(request["output_schema"]["type"] == "object", "ADAPTER_SCHEMA_ROOT")
        _strict_schema(request["output_schema"])
    for tool in request["tools"]:
        _strict_schema(tool["input_schema"])


def build_payload(request, provider):
    """Return a detached, inert JSON body, not a network request."""
    _request(request, provider)
    messages = deepcopy(request["messages"])
    tools = deepcopy(request["tools"])
    schema = deepcopy(request["output_schema"])
    model = request["model"]["id"]
    limit = request["max_output_tokens"]
    if provider == "openai":
        body = {"model": model, "input": messages, "max_output_tokens": limit,
                "store": False, "stream": False, "background": False}
        if schema is not None:
            body["text"] = {"format": {"type": "json_schema", "name": "aos_output",
                                       "schema": schema, "strict": True}}
        if tools:
            body["tools"] = [{"type": "function", "name": t["name"],
                              "description": t["description"], "parameters": t["input_schema"],
                              "strict": True} for t in tools]
        return body
    body = {"model": model, "max_tokens": limit, "stream": False}
    if messages[0]["role"] == "system":
        body["system"] = messages.pop(0)["content"]
    body["messages"] = messages
    if schema is not None:
        body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    if tools:
        body["tools"] = [{"name": t["name"], "description": t["description"],
                          "input_schema": t["input_schema"], "strict": True} for t in tools]
    return body


def _base(request, latency_ms):
    return {"contract": VERSION, "request_id": request["request_id"],
            "requested_model": deepcopy(request["model"]), "served_model": None,
            "status": "ERROR", "output": None, "tool_calls": [],
            "usage": dict.fromkeys(("input_tokens", "output_tokens", "reasoning_tokens",
                                    "cached_input_tokens", "total_tokens")),
            "cost": {"basis": "UNKNOWN", "usd_micros": None, "reference": None},
            "latency_ms": latency_ms,
            "error": {"code": "INVALID_RESPONSE", "billing_uncertain": None}}


def _failure(result, code, status="ERROR"):
    result.update(status=status, output=None, tool_calls=[],
                  error={"code": code, "billing_uncertain":
                         True if code in ("TRANSPORT_UNCERTAIN", "TIMEOUT") else None})


def _count(obj, key):
    n = obj.get(key)
    _require(n is None or (type(n) is int and 0 <= n <= MAX_SAFE_INT), "PROVIDER_USAGE")
    return n


def _usage(body, provider):
    result = dict.fromkeys(("input_tokens", "output_tokens", "reasoning_tokens",
                            "cached_input_tokens", "total_tokens"))
    if body.get("usage") is None:
        return result
    u = _dict(body["usage"])
    result["output_tokens"] = _count(u, "output_tokens")
    if provider == "openai":
        result["input_tokens"] = _count(u, "input_tokens")
        result["total_tokens"] = _count(u, "total_tokens")
        for source, dest, key in (
            ("input_tokens_details", "cached_input_tokens", "cached_tokens"),
            ("output_tokens_details", "reasoning_tokens", "reasoning_tokens"),
        ):
            if u.get(source) is not None:
                result[dest] = _count(_dict(u[source]), key)
    else:
        # Claude input_tokens excludes cache read AND creation. Aggregate only
        # when all three explicit components are available, never impute zero.
        counts = [_count(u, k) for k in ("input_tokens", "cache_creation_input_tokens",
                                         "cache_read_input_tokens")]
        result["cached_input_tokens"] = counts[2]
        if all(n is not None for n in counts):
            total = sum(counts)
            _require(total <= MAX_SAFE_INT, "PROVIDER_USAGE")
            result["input_tokens"] = total
        # No independent total/reasoning counter in this supported envelope.
    return result


def _http_error(provider, status, body):
    e = body.get("error") if type(body) is dict else None
    kind = e.get("code") if type(e) is dict else None
    if status in (401, 403):
        return "AUTH"
    if status == 404:
        # Endpoint vs model not distinguishable for all error bodies.
        return "MODEL_UNAVAILABLE" if provider == "openai" and kind == "model_not_found" else "INTERNAL"
    if status == 429:
        return "QUOTA_EXHAUSTED" if provider == "openai" and kind == "insufficient_quota" else "RATE_LIMIT"
    if status in (408, 504):
        return "TIMEOUT"
    if status in (400, 413, 422):
        return "UNSUPPORTED"
    if 500 <= status <= 599:
        return "TRANSPORT_UNCERTAIN"
    return "INVALID_RESPONSE"


def _finish(request, result, texts, calls, refused=False):
    # V010 deliberately has no mixed text + calls or continuation semantics.
    if refused:
        _require(not calls and not texts, "PROVIDER_MIXED_REFUSAL")
        _failure(result, "REFUSED", "REFUSAL")
    elif calls:
        _require(not texts, "PROVIDER_MIXED_OUTPUT")
        result.update(status="TOOL_CALLS", tool_calls=calls, error=None)
    else:
        _require(bool(texts), "PROVIDER_EMPTY")
        text = "".join(texts)
        schema = request["output_schema"]
        result.update(status="OK", error=None, output={
            "kind": "text" if schema is None else "structured",
            "value": text if schema is None else parse_json(text),
        })


def _openai(request, body, result):
    status = body.get("status")
    if status == "incomplete":
        detail = _dict(body.get("incomplete_details")).get("reason")
        if detail == "max_output_tokens":
            _failure(result, "TRUNCATED", "INCOMPLETE")
        elif detail == "content_filter":
            _failure(result, "REFUSED", "REFUSAL")
        else:
            _failure(result, "INVALID_RESPONSE")
        return
    if status == "failed":
        _failure(result, "INTERNAL")
        return
    _require(status == "completed" and body.get("error") is None
             and body.get("incomplete_details") is None, "PROVIDER_NOT_COMPLETE")
    texts, calls, refused = [], [], False
    for item in _list(body.get("output")):
        item = _dict(item)
        t = item.get("type")
        if t == "reasoning":
            _require(item.get("status") in (None, "completed"), "PROVIDER_NOT_COMPLETE")
            continue  # never expose reasoning content or encrypted state
        _require(item.get("status") == "completed", "PROVIDER_NOT_COMPLETE")
        if t == "message":
            _require(item.get("role") == "assistant", "PROVIDER_ROLE")
            for part in _list(item.get("content")):
                part = _dict(part)
                if part.get("type") == "output_text":
                    _require(part.get("annotations") == [], "PROVIDER_ANNOTATIONS")
                    texts.append(_string(part.get("text")))
                elif part.get("type") == "refusal":
                    _string(part.get("refusal"))
                    refused = True
                else:
                    raise ContractError("PROVIDER_CONTENT")
        elif t == "function_call":
            calls.append({"id": item.get("call_id"), "name": item.get("name"),
                          "arguments": parse_json(_string(item.get("arguments")))})
        else:
            raise ContractError("PROVIDER_OUTPUT")
    _finish(request, result, texts, calls, refused)


def _anthropic(request, body, result):
    _require(body.get("role") == "assistant", "PROVIDER_ROLE")
    stop = body.get("stop_reason")
    if stop in ("max_tokens", "model_context_window_exceeded"):
        _failure(result, "TRUNCATED", "INCOMPLETE")
        return
    if stop == "refusal":
        _failure(result, "REFUSED", "REFUSAL")
        return
    _require(stop in ("end_turn", "tool_use") and body.get("stop_sequence") is None,
             "PROVIDER_NOT_COMPLETE")
    texts, calls = [], []
    for block in _list(body.get("content")):
        block = _dict(block)
        t = block.get("type")
        if t in ("thinking", "redacted_thinking"):
            continue
        if t == "text":
            _require(block.get("citations") in (None, []), "PROVIDER_ANNOTATIONS")
            texts.append(_string(block.get("text")))
        elif t == "tool_use":
            calls.append({"id": block.get("id"), "name": block.get("name"),
                          "arguments": _dict(block.get("input"))})
        else:
            raise ContractError("PROVIDER_CONTENT")
    _require((stop == "tool_use") == bool(calls), "PROVIDER_STOP_MISMATCH")
    _finish(request, result, texts, calls)


def normalize_response(request, provider, http_status, raw_body, *,
                       expected_response_id=None, latency_ms=None):
    """Normalize captured response; caller must independently bind its identity.

    expected_response_id is from trusted capture context, never inferred here.
    ID equality does not authenticate the exchange or grant execution authority.
    """
    _request(request, provider)
    result = _base(request, latency_ms)
    validate_response(request, result)
    if http_status is None:  # explicit transport failure, not a retry instruction
        _failure(result, "TRANSPORT_UNCERTAIN")
        return result
    _require(type(http_status) is int and 100 <= http_status <= 599, "PROVIDER_HTTP_STATUS")
    if http_status != 200:
        try:
            body = parse_json(raw_body)
        except ContractError:
            body = None
        _failure(result, _http_error(provider, http_status, body))
        return result
    try:
        body = _dict(parse_json(raw_body))
        _require(body.get("object" if provider == "openai" else "type")
                 == ("response" if provider == "openai" else "message"), "PROVIDER_KIND")
        prefix = "resp_" if provider == "openai" else "msg_"
        rid = body.get("id")
        _require(type(rid) is str and rid.startswith(prefix) and len(rid) > len(prefix)
                 and len(rid) <= 128 and rid == expected_response_id, "PROVIDER_RECEIPT")
        observed = _string(body.get("model"))
        result["served_model"] = {"provider": provider, "id": observed, "version": None}
        result["usage"] = _usage(body, provider)
        # Validate accounting and identity before processing output.
        validate_response(request, result)
        if provider == "openai":
            _openai(request, body, result)
        else:
            _anthropic(request, body, result)
        validate_response(request, result)
        return result
    except ContractError:
        # Drop untrusted/inconsistent metadata together with unusable output.
        return _base(request, latency_ms)


class CapturedResponseAdapter:
    """A Provider.complete-compatible replay of one exact captured request."""
    def __init__(self, request, provider, http_status, raw_body, *,
                 expected_response_id=None, latency_ms=None):
        _request(request, provider)
        self._request = deepcopy(request)
        self._provider = provider
        self._status = http_status
        self._raw = raw_body
        self._expected = expected_response_id
        self._latency = latency_ms

    def complete(self, request):
        validate_request(request)
        _require(request == self._request, "ADAPTER_REPLAY_REQUEST_MISMATCH")
        return normalize_response(request, self._provider, self._status, self._raw,
                                  expected_response_id=self._expected, latency_ms=self._latency)


class OpenAIReplayAdapter(CapturedResponseAdapter):
    def __init__(self, request, http_status, raw_body, **context):
        super().__init__(request, "openai", http_status, raw_body, **context)


class AnthropicReplayAdapter(CapturedResponseAdapter):
    def __init__(self, request, http_status, raw_body, **context):
        super().__init__(request, "anthropic", http_status, raw_body, **context)
