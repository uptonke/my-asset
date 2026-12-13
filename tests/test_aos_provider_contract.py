"""Synthetic envelopes only: no provider calls, secrets, private data or network."""
import copy
import json
import unittest

from aos.provider_contract import (
    VERSION, ContractError, parse_json, validate_request, validate_response,
)


def obj(properties, required=None):
    return {"type": "object", "properties": properties,
            "required": list(properties) if required is None else required,
            "additionalProperties": False}


def request(provider="gemini"):
    return {"contract": VERSION, "request_id": "fixture-001",
            "model": {"provider": provider, "id": "synthetic-model", "version": None},
            "messages": [{"role": "user", "content": "Synthetic research task"}],
            "output_schema": obj({"decision": {"type": "string", "enum": ["review", "abstain"]}}),
            "tools": [{"name": "read_fixture", "description": "Read synthetic evidence",
                       "input_schema": obj({"count": {"type": "integer"}})}],
            "max_output_tokens": 128}


def response(req):
    return {"contract": VERSION, "request_id": req["request_id"],
            "requested_model": copy.deepcopy(req["model"]), "served_model": None,
            "status": "OK", "output": {"kind": "structured", "value": {"decision": "review"}},
            "tool_calls": [],
            "usage": dict.fromkeys(("input_tokens", "output_tokens", "reasoning_tokens",
                                    "cached_input_tokens", "total_tokens")),
            "cost": {"basis": "UNKNOWN", "usd_micros": None, "reference": None},
            "latency_ms": None, "error": None}


class ProviderContractTests(unittest.TestCase):
    def test_three_providers_same_envelope(self):
        for provider in ("gemini", "openai", "anthropic"):
            with self.subTest(provider=provider):
                req = request(provider)
                validate_request(req)
                validate_response(req, response(req))

    def test_no_mutation_and_unknown_not_zero(self):
        req = request()
        res = response(req)
        before = copy.deepcopy((req, res))
        validate_response(req, res)
        self.assertEqual((req, res), before)
        self.assertIsNone(res["usage"]["reasoning_tokens"])
        self.assertIsNone(res["cost"]["usd_micros"])

    def test_known_zero_and_independent_usage(self):
        req = request()
        res = response(req)
        res["usage"].update(input_tokens=10, output_tokens=3, reasoning_tokens=2,
                            cached_input_tokens=0, total_tokens=13)
        res["cost"] = {"basis": "REPORTED", "usd_micros": 0, "reference": "fixture-bill"}
        res["latency_ms"] = 0
        validate_response(req, res)

    def test_estimated_cost(self):
        req = request()
        res = response(req)
        res["cost"] = {"basis": "ESTIMATED", "usd_micros": 125, "reference": "fixture-price-v1"}
        validate_response(req, res)

    def test_text_mode(self):
        req = request()
        req["output_schema"] = None
        res = response(req)
        res["output"] = {"kind": "text", "value": "Research only"}
        validate_response(req, res)

    def test_nested_optional_and_null(self):
        req = request()
        req["output_schema"] = obj({"values": {"type": "array", "items": {"type": "number"}},
                                    "unknown": {"type": "null"}}, ["values"])
        res = response(req)
        res["output"]["value"] = {"values": [0, 0.25]}
        validate_response(req, res)
        res["output"]["value"]["unknown"] = None
        validate_response(req, res)

    def test_tool_proposal_only(self):
        req = request()
        res = response(req)
        res.update(status="TOOL_CALLS", output=None, tool_calls=[
            {"id": "call-1", "name": "read_fixture", "arguments": {"count": 0}}])
        validate_response(req, res)
        for change in ({"name": "write_ledger"}, {"arguments": {"count": True}},
                       {"arguments": {"count": 1, "extra": 2}}, {"arguments": {}}):
            bad = copy.deepcopy(res)
            bad["tool_calls"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_response(req, bad)
        res["tool_calls"].append(copy.deepcopy(res["tool_calls"][0]))
        with self.assertRaisesRegex(ContractError, "CALL_ID_OR_NAME"):
            validate_response(req, res)

    def test_error_and_uncertain_billing(self):
        req = request()
        for status, code in (("ERROR", "TRANSPORT_UNCERTAIN"), ("REFUSAL", "REFUSED"),
                             ("INCOMPLETE", "TRUNCATED")):
            res = response(req)
            res.update(status=status, output=None, error={"code": code, "billing_uncertain": None})
            validate_response(req, res)
            res["output"] = {"kind": "text", "value": "not a success"}
            with self.assertRaisesRegex(ContractError, "FAILURE_WITH_OUTPUT"):
                validate_response(req, res)

    def test_request_rejects_unknown_fields_and_invalid_limits(self):
        for change in ({"api_key": "synthetic"}, {"contract": "old"}, {"max_output_tokens": 0},
                       {"max_output_tokens": True}, {"messages": []}, {"tools": [{}]},
                       {"model": {"provider": "other", "id": "m", "version": None}}):
            req = request()
            req.update(change)
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_request(req)

    def test_schema_rejects_open_objects_and_unsupported_keywords(self):
        for schema in ({"type": "object", "properties": {}, "required": [], "additionalProperties": True},
                       {"type": "string", "pattern": "x"}, {"type": "object"},
                       obj({"a": {"type": "string"}}, ["missing"])):
            req = request()
            req["output_schema"] = schema
            with self.subTest(schema=schema), self.assertRaises(ContractError):
                validate_request(req)

    def test_response_binding(self):
        req = request()
        for change in ({"request_id": "different"}, {"contract": "old"},
                       {"requested_model": request("openai")["model"]},
                       {"served_model": request("anthropic")["model"]}):
            res = response(req)
            res.update(change)
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_response(req, res)

    def test_pinned_version_unknown_or_wrong_fails(self):
        req = request()
        req["model"]["version"] = "v1"
        res = response(req)
        with self.assertRaisesRegex(ContractError, "MODEL_VERSION_UNCONFIRMED"):
            validate_response(req, res)
        res["served_model"] = {"provider": "gemini", "id": "resolved", "version": "v2"}
        with self.assertRaisesRegex(ContractError, "MODEL_VERSION_UNCONFIRMED"):
            validate_response(req, res)
        res["served_model"]["version"] = "v1"
        validate_response(req, res)

    def test_structured_output_failures(self):
        req = request()
        for value in ({}, {"decision": "invented"}, {"decision": True},
                      {"decision": "review", "extra": 1}, None):
            res = response(req)
            res["output"]["value"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ContractError, "OUTPUT_SCHEMA"):
                validate_response(req, res)

    def test_invalid_accounting_not_coerced(self):
        req = request()
        for value in (-1, True, 0.5, "0", float("nan")):
            res = response(req)
            res["usage"]["input_tokens"] = value
            with self.subTest(value=value), self.assertRaises(ContractError):
                validate_response(req, res)
        for cost in ({"basis": "UNKNOWN", "usd_micros": 0, "reference": None},
                     {"basis": "ESTIMATED", "usd_micros": 0, "reference": None},
                     {"basis": "REPORTED", "usd_micros": -1, "reference": "fixture"}):
            res = response(req)
            res["cost"] = cost
            with self.subTest(cost=cost), self.assertRaises(ContractError):
                validate_response(req, res)

    def test_wire_json_duplicate_and_nonfinite(self):
        self.assertEqual(parse_json('{"x":0}'), {"x": 0})
        for raw in ('{"x":0,"x":1}', '{"x":NaN}', '{"x":1e309}', '{"x":9007199254740992}',
                    "[" * 20 + "0" + "]" * 20, '"\\ud800"', '{"x":'):
            with self.subTest(raw=raw), self.assertRaises(ContractError):
                parse_json(raw)

    def test_no_raw_error_or_execution_claims(self):
        req = request()
        res = response(req)
        res.update(status="ERROR", output=None,
                   error={"code": "INTERNAL", "billing_uncertain": True, "message": "raw"})
        with self.assertRaisesRegex(ContractError, "ERROR_FIELDS"):
            validate_response(req, res)
        res = response(req)
        res["execution_permission"] = True
        with self.assertRaisesRegex(ContractError, "RESPONSE_FIELDS"):
            validate_response(req, res)

    def test_bounds(self):
        req = request()
        req["messages"][0]["content"] = "x" * 65537
        with self.assertRaisesRegex(ContractError, "JSON_STRING_LIMIT"):
            validate_request(req)
        with self.assertRaisesRegex(ContractError, "JSON_LIMIT"):
            parse_json(json.dumps(["x"] * 8193))
        req["messages"] = [{"role": "user", "content": "x" * 65536} for _ in range(5)]
        with self.assertRaisesRegex(ContractError, "JSON_LIMIT"):
            validate_request(req)


if __name__ == "__main__":
    unittest.main()
