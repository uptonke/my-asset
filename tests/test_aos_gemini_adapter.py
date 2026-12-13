"""Offline characterization, negative cases and cross-language synthetic fixture."""
import copy
import json
from pathlib import Path
import subprocess
import unittest

from aos.gemini_adapter import build_request, normalize_gateway_response, GeminiReplayAdapter
from aos.provider_contract import ContractError, validate_response

ROOT = Path(__file__).resolve().parents[1]


class GeminiAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Actual JS proxy with injected synthetic fetcher, not a provider call.
        cls.fixture = json.loads(subprocess.check_output(
            ["node", str(ROOT / "tests/aos_gemini_fixture.mjs")], text=True, cwd=ROOT))

    def setUp(self):
        self.f = copy.deepcopy(self.fixture)
        self.req = build_request("fixture-1", self.f["model"], self.f["rows"], self.f["unified"])

    def normalize(self, **overrides):
        f = self.f
        args = {"expected_audit_id": f["audit_id"], "audit_record": f["audit"]}
        args.update(overrides)
        return normalize_gateway_response(self.req, f["rows"], f["unified"],
                                          f["status"], f["raw"], **args)

    def test_actual_gateway_shape(self):
        r = self.normalize(latency_ms=0)
        validate_response(self.req, r)
        self.assertEqual(r["status"], "OK")
        self.assertEqual(r["output"]["value"], {"contract": "CRO_EVIDENCE_SELECTION_V120",
                         "focus_ids": ["RET_X", "TAIL_X"], "decision_draft": "DEFER", "scenario_draft": "NONE"})
        self.assertEqual(r["served_model"], {"provider": "gemini", "id": "gemini-fixture-version",
                                            "version": "gemini-fixture-version"})
        self.assertEqual(r["usage"], {"input_tokens": 10, "output_tokens": 3,
                         "reasoning_tokens": 2, "total_tokens": 15, "cached_input_tokens": None})
        self.assertEqual(r["cost"]["basis"], "UNKNOWN")
        self.assertIsNone(r["cost"]["usd_micros"])
        self.assertEqual(r["latency_ms"], 0)
        self.assertEqual(r["tool_calls"], [])

    def test_unknown_usage_and_model_not_zero(self):
        body = json.loads(self.f["raw"])
        body["usageMetadata"] = {"promptTokenCount": 0}
        self.f["raw"] = json.dumps(body)
        self.f["audit"].update(input_tokens=0, output_tokens=None, thought_tokens=None,
                               total_tokens=None, model_version=None)
        r = self.normalize()
        self.assertEqual(r["status"], "OK")
        self.assertEqual(r["usage"]["input_tokens"], 0)
        self.assertIsNone(r["usage"]["output_tokens"])
        self.assertIsNone(r["served_model"])
        self.assertIsNone(r["latency_ms"])

    def test_missing_or_mismatched_receipt(self):
        for context in ({"expected_audit_id": None}, {"expected_audit_id": "wrong"},
                        {"audit_record": None}, {"audit_record": {}},
                        {"audit_record": {**self.f["audit"], "result": "FAIL"}},
                        {"audit_record": {**self.f["audit"], "model": "other"}},
                        {"audit_record": {**self.f["audit"], "candidate_ids": []}},
                        {"audit_record": {**self.f["audit"], "unified": False}},
                        {"audit_record": {**self.f["audit"], "raw_state": "SENSITIVE_BLOCKED"}},
                        {"audit_record": {**self.f["audit"], "input_tokens": 11}},
                        {"audit_record": {**self.f["audit"], "input_tokens": True}}):
            with self.subTest(keys=list(context)):
                self.assertEqual(self.normalize(**context)["status"], "ERROR")

    def test_bad_selection_and_extra_parts(self):
        raw = self.f["raw"]
        for ids in (["RET_X"], ["RET_X", "RET_X"], ["RET_X", "NO_SUCH_ID"]):
            body = json.loads(raw)
            part = body["candidates"][0]["content"]["parts"][0]
            selection = json.loads(part["text"])
            selection["focus_ids"] = ids
            part["text"] = json.dumps(selection)
            self.f["raw"] = json.dumps(body)
            self.assertEqual(self.normalize()["status"], "ERROR")
        body = json.loads(raw)
        body["candidates"][0]["content"]["parts"].append({"functionCall": {"name": "write_ledger"}})
        self.f["raw"] = json.dumps(body)
        self.assertEqual(self.normalize()["status"], "ERROR")

    def test_valid_shape_but_different_archived_selection_rejected(self):
        raw = self.f["raw"]
        for change in ({"focus_ids": ["TAIL_X", "RET_X"]}, {"decision_draft": "NO_ACTION"}):
            body = json.loads(raw)
            part = body["candidates"][0]["content"]["parts"][0]
            selection = json.loads(part["text"])
            selection.update(change)
            part["text"] = json.dumps(selection)
            self.f["raw"] = json.dumps(body)
            self.assertEqual(self.normalize()["status"], "ERROR")
        self.f["raw"] = raw
        for archive in (None, "{}", "not json"):
            self.f["audit"]["raw_text"] = archive
            self.assertEqual(self.normalize()["status"], "ERROR")

    def test_non_stop_never_success(self):
        body = json.loads(self.f["raw"])
        for reason in ("MAX_TOKENS", "SAFETY", "UNKNOWN"):
            body["candidates"][0]["finishReason"] = reason
            self.f["raw"] = json.dumps(body)
            self.assertEqual(self.normalize()["error"]["code"], "INVALID_RESPONSE")

    def test_error_mapping_and_no_raw_error(self):
        for status, code, expected in (
            (429, "QUOTA_EXHAUSTED", "QUOTA_EXHAUSTED"), (429, "RATE_LIMIT", "RATE_LIMIT"),
            (403, "FORBIDDEN", "AUTH"), (502, "UPSTREAM_UNCERTAIN", "TRANSPORT_UNCERTAIN"),
            (422, "FACT_VALIDATION", "INVALID_RESPONSE"), (503, "AUDIT_UNAVAILABLE", "INTERNAL"),
            (502, "USAGE_UNCONFIRMED", "INTERNAL"), (200, "RATE_LIMIT", "INVALID_RESPONSE"),
            (400, "RATE_LIMIT", "INVALID_RESPONSE"), (502, "unrecognized raw text", "INVALID_RESPONSE")):
            self.f.update(status=status, raw=json.dumps({"code": code}))
            r = self.normalize()
            self.assertEqual(r["error"]["code"], expected)
            self.assertIsNone(r["output"])
            self.assertEqual(r["error"]["billing_uncertain"], True if expected == "TRANSPORT_UNCERTAIN" else None)
            self.assertIsNone(r["usage"]["total_tokens"])

    def test_malformed_json_and_usage(self):
        raw = self.f["raw"]
        for bad in ('{"x":1,"x":2}', '{"x":NaN}', "not json"):
            self.f["raw"] = bad
            self.assertEqual(self.normalize()["status"], "ERROR")
        for bad in (-1, True, None, "10", 10.0):
            body = json.loads(raw)
            body["usageMetadata"]["promptTokenCount"] = bad
            self.f["raw"] = json.dumps(body)
            self.assertEqual(self.normalize()["status"], "ERROR")

    def test_reject_arbitrary_request_and_unapproved_models(self):
        f = self.f
        with self.assertRaisesRegex(ContractError, "GEMINI_MODEL"):
            build_request("x", "not-approved", f["rows"], True)
        for change in ({"messages": [{"role": "user", "content": "arbitrary"}]},
                       {"max_output_tokens": 4096},
                       {"model": {"provider": "gemini", "id": f["model"], "version": "pinned"}},
                       {"output_schema": None}):
            original = self.req
            self.req = {**original, **change}
            with self.assertRaisesRegex(ContractError, "GEMINI_UNSUPPORTED_REQUEST"):
                self.normalize()
            self.req = original

    def test_replay_bound_request(self):
        f = self.f
        adapter = GeminiReplayAdapter(self.req, f["rows"], True, f["status"], f["raw"],
                                      expected_audit_id=f["audit_id"], audit_record=f["audit"])
        self.assertEqual(adapter.complete(self.req), self.normalize())
        with self.assertRaisesRegex(ContractError, "GEMINI_REPLAY_REQUEST_MISMATCH"):
            adapter.complete({**self.req, "request_id": "other"})
        self.assertEqual(adapter.complete(self.req), self.normalize())

    def test_nonunified_trade_receipt(self):
        self.f["unified"] = False
        self.req = build_request("fixture-trade", self.f["model"], self.f["rows"], False)
        self.f["audit"].update(unified=False, prompt_version="TRADE_EVIDENCE_PROMPT_V1854")
        archived = json.loads(self.f["audit"]["raw_text"])
        del archived["decision_draft"]
        del archived["scenario_draft"]
        self.f["audit"]["raw_text"] = json.dumps(archived)
        body = json.loads(self.f["raw"])
        body["candidates"][0]["content"]["parts"][0]["text"] = json.dumps({
            "contract": "CRO_EVIDENCE_SELECTION_V120", "focus_ids": ["RET_X", "TAIL_X"]})
        self.f["raw"] = json.dumps(body)
        self.assertEqual(self.normalize(lane="TRADE")["status"], "OK")
        self.assertEqual(self.normalize()["status"], "ERROR")

    def test_invalid_rows(self):
        for rows in ([], [["X", "UNKNOWN", "", 1, "%"]],
                     [["X", "RETURN", "", True, "%"]],
                     [["X", "RETURN", "", 1, "%"], ["X", "TAIL", "", 2, "%"]]):
            with self.assertRaises(ContractError):
                build_request("x", self.f["model"], rows, True)


if __name__ == "__main__":
    unittest.main()
