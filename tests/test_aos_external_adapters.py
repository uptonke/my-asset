"""Synthetic wire fixtures only; no transport, credentials or external SDK."""
from copy import deepcopy
import json
import unittest

from aos.provider_contract import VERSION, ContractError, validate_response
from aos.external_adapters import (
    build_payload, normalize_response, OpenAIReplayAdapter, AnthropicReplayAdapter,
)


def obj(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def req(provider, structured=True):
    return {"contract": VERSION, "request_id": "fixture-1",
            "model": {"provider": provider, "id": "synthetic-alias", "version": None},
            "messages": [{"role": "system", "content": "Research only"},
                         {"role": "user", "content": "Synthetic question"}],
            "output_schema": obj({"decision": {"type": "string"}}) if structured else None,
            "tools": [{"name": "read_fixture", "description": "Read fixture",
                       "input_schema": obj({"count": {"type": "integer"}})}],
            "max_output_tokens": 128}


def body(provider):
    if provider == "openai":
        return {"object": "response", "id": "resp_fixture", "model": "synthetic-served",
                "status": "completed", "error": None, "incomplete_details": None,
                "output": [{"type": "message", "role": "assistant", "status": "completed",
                            "content": [{"type": "output_text", "text": '{"decision":"review"}',
                                         "annotations": []}]}],
                "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15,
                          "input_tokens_details": {"cached_tokens": 4},
                          "output_tokens_details": {"reasoning_tokens": 2}}}
    return {"type": "message", "id": "msg_fixture", "model": "synthetic-served",
            "role": "assistant", "stop_reason": "end_turn", "stop_sequence": None,
            "content": [{"type": "text", "text": '{"decision":"review"}'}],
            "usage": {"input_tokens": 3, "cache_creation_input_tokens": 2,
                      "cache_read_input_tokens": 5, "output_tokens": 5}}


class ExternalAdapterTests(unittest.TestCase):
    def norm(self, provider, b=None, request=None, **kwargs):
        b = body(provider) if b is None else b
        request = req(provider) if request is None else request
        args = {"expected_response_id": body(provider)["id"]}
        args.update(kwargs)
        result = normalize_response(request, provider, 200, json.dumps(b), **args)
        validate_response(request, result)
        return result

    def test_payload_mapping_and_no_mutation(self):
        for p in ("openai", "anthropic"):
            r = req(p)
            before = deepcopy(r)
            b = build_payload(r, p)
            self.assertEqual(r, before)
            self.assertFalse(b["stream"])
            self.assertNotIn("api_key", b)
            if p == "openai":
                self.assertFalse(b["store"])
                self.assertFalse(b["background"])
                self.assertEqual(b["input"], r["messages"])
                self.assertEqual(b["text"]["format"]["schema"], r["output_schema"])
                self.assertEqual(b["tools"][0]["parameters"], r["tools"][0]["input_schema"])
                self.assertEqual(b["max_output_tokens"], 128)
            else:
                self.assertEqual(b["system"], "Research only")
                self.assertEqual(b["messages"], r["messages"][1:])
                self.assertEqual(b["output_config"]["format"]["schema"], r["output_schema"])
                self.assertEqual(b["max_tokens"], 128)
            b["tools"][0]["description"] = "changed"
            self.assertEqual(r, before)

    def test_unsupported_schema_and_pin_fail_before_payload(self):
        for p in ("openai", "anthropic"):
            r = req(p)
            r["output_schema"]["required"] = []
            with self.assertRaisesRegex(ContractError, "ADAPTER_OPTIONAL_FIELDS"):
                build_payload(r, p)
            r = req(p)
            r["output_schema"] = {"type": "string"}
            with self.assertRaisesRegex(ContractError, "ADAPTER_SCHEMA_ROOT"):
                build_payload(r, p)
            r = req(p)
            r["model"]["version"] = "fixture-version"
            with self.assertRaisesRegex(ContractError, "ADAPTER_PIN_UNSUPPORTED"):
                build_payload(r, p)
        with self.assertRaisesRegex(ContractError, "ADAPTER_PROVIDER"):
            build_payload(req("openai"), "anthropic")

    def test_structured_and_accounting(self):
        for p in ("openai", "anthropic"):
            r = self.norm(p, latency_ms=0)
            self.assertEqual(r["status"], "OK")
            self.assertEqual(r["output"]["value"], {"decision": "review"})
            self.assertEqual(r["served_model"], {"provider": p, "id": "synthetic-served", "version": None})
            self.assertEqual(r["usage"]["input_tokens"], 10)
            self.assertEqual(r["usage"]["output_tokens"], 5)
            self.assertIsNone(r["cost"]["usd_micros"])
            self.assertEqual(r["latency_ms"], 0)
            self.assertEqual(r["usage"]["cached_input_tokens"], 4 if p == "openai" else 5)
            self.assertEqual(r["usage"]["reasoning_tokens"], 2 if p == "openai" else None)
            self.assertEqual(r["usage"]["total_tokens"], 15 if p == "openai" else None)

    def test_missing_not_zero_and_invalid_counts(self):
        for p in ("openai", "anthropic"):
            b = body(p)
            b["usage"] = {"input_tokens": 0, "output_tokens": 0}
            r = self.norm(p, b)
            self.assertEqual(r["status"], "OK")
            self.assertEqual(r["usage"]["input_tokens"], 0 if p == "openai" else None)
            self.assertEqual(r["usage"]["output_tokens"], 0)
            self.assertIsNone(r["usage"]["cached_input_tokens"])
            for invalid in (-1, True, "1", 1.5):
                b["usage"]["output_tokens"] = invalid
                self.assertEqual(self.norm(p, b)["status"], "ERROR")

    def test_text_and_reasoning_not_exposed(self):
        for p in ("openai", "anthropic"):
            b = body(p)
            if p == "openai":
                b["output"].insert(0, {"type": "reasoning", "summary": [{"text": "hidden-fixture"}]})
                b["output"][1]["content"][0]["text"] = "review"
            else:
                b["content"].insert(0, {"type": "thinking", "thinking": "hidden-fixture"})
                b["content"][1]["text"] = "review"
            r = self.norm(p, b, req(p, False))
            self.assertEqual(r["output"], {"kind": "text", "value": "review"})
            self.assertNotIn("hidden-fixture", json.dumps(r))

    def tool_body(self, p):
        b = body(p)
        if p == "openai":
            b["output"] = [{"type": "function_call", "status": "completed", "call_id": "call_1",
                            "name": "read_fixture", "arguments": '{"count":0}'}]
        else:
            b.update(stop_reason="tool_use", content=[{"type": "tool_use", "id": "call_1",
                      "name": "read_fixture", "input": {"count": 0}}])
        return b

    def test_tool_proposals_only(self):
        for p in ("openai", "anthropic"):
            b = self.tool_body(p)
            r = self.norm(p, b)
            self.assertEqual(r["status"], "TOOL_CALLS")
            self.assertEqual(r["tool_calls"], [{"id": "call_1", "name": "read_fixture", "arguments": {"count": 0}}])
            self.assertIsNone(r["output"])
            key = "output" if p == "openai" else "content"
            b[key][0]["name"] = "write_ledger"
            self.assertEqual(self.norm(p, b)["status"], "ERROR")
            b = self.tool_body(p)
            b[key].append(deepcopy(b[key][0]))
            self.assertEqual(self.norm(p, b)["status"], "ERROR")
            b = self.tool_body(p)
            b[key][0]["arguments" if p == "openai" else "input"] = '{"count":true}' if p == "openai" else {"count": True}
            self.assertEqual(self.norm(p, b)["status"], "ERROR")

    def test_mixed_or_unknown_content_rejected(self):
        for p in ("openai", "anthropic"):
            b = self.tool_body(p)
            key = "output" if p == "openai" else "content"
            b[key].extend(body(p)[key])
            self.assertEqual(self.norm(p, b)["status"], "ERROR")
            b = body(p)
            b[key].append({"type": "server_tool_use", "status": "completed"})
            self.assertEqual(self.norm(p, b)["status"], "ERROR")

    def test_refusal_and_truncation_no_partial_output(self):
        b = body("openai")
        b["output"][0]["content"] = [{"type": "refusal", "refusal": "fixture"}]
        self.assertEqual(self.norm("openai", b)["status"], "REFUSAL")
        b.update(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
        r = self.norm("openai", b)
        self.assertEqual(r["status"], "INCOMPLETE")
        self.assertIsNone(r["output"])
        for stop, status in (("refusal", "REFUSAL"), ("max_tokens", "INCOMPLETE"),
                             ("pause_turn", "ERROR"), ("stop_sequence", "ERROR")):
            b = body("anthropic")
            b["stop_reason"] = stop
            r = self.norm("anthropic", b)
            self.assertEqual(r["status"], status)
            self.assertIsNone(r["output"])

    def test_receipt_and_invalid_success(self):
        for p in ("openai", "anthropic"):
            self.assertEqual(self.norm(p, expected_response_id=None)["status"], "ERROR")
            self.assertEqual(self.norm(p, expected_response_id="wrong")["status"], "ERROR")
            b = body(p)
            b["model"] = ""
            self.assertEqual(self.norm(p, b)["status"], "ERROR")
            b = body(p)
            if p == "openai":
                b["output"][0]["content"][0]["text"] = '{"decision":"a","decision":"b"}'
            else:
                b["content"][0]["text"] = '{"decision":"a","decision":"b"}'
            self.assertEqual(self.norm(p, b)["status"], "ERROR")

    def test_transport_and_http_errors(self):
        for p in ("openai", "anthropic"):
            r = req(p)
            for http, expected in ((None, "TRANSPORT_UNCERTAIN"), (401, "AUTH"), (429, "RATE_LIMIT"),
                                   (504, "TIMEOUT"), (529, "TRANSPORT_UNCERTAIN"), (400, "UNSUPPORTED")):
                result = normalize_response(r, p, http, '{"error":{"message":"untrusted fixture"}}')
                validate_response(r, result)
                self.assertEqual(result["error"]["code"], expected)
                self.assertIsNone(result["output"])
                self.assertNotIn("untrusted fixture", json.dumps(result))
            self.assertEqual(normalize_response(r, p, 200, '{"id":1,"id":2}')["status"], "ERROR")
        self.assertEqual(normalize_response(req("openai"), "openai", 429,
                         '{"error":{"code":"insufficient_quota"}}')["error"]["code"], "QUOTA_EXHAUSTED")

    def test_exact_request_bound_replay(self):
        for p, cls in (("openai", OpenAIReplayAdapter), ("anthropic", AnthropicReplayAdapter)):
            r, b = req(p), body(p)
            a = cls(r, 200, json.dumps(b), expected_response_id=b["id"])
            self.assertEqual(a.complete(r), self.norm(p, b))
            with self.assertRaisesRegex(ContractError, "ADAPTER_REPLAY_REQUEST_MISMATCH"):
                a.complete({**r, "request_id": "other"})
            self.assertEqual(a.complete(r), self.norm(p, b))


if __name__ == "__main__":
    unittest.main()
