"""Mock transport only. No actual key, provider, DB, or paid call."""
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import unittest

from aos.provider_contract import ContractError
from aos.provider_probe_v110a import (Approval, prepare_probe, run_probe,
                                      _fixed_context, NAV, MISSION, MAX_OUTPUT_TOKENS)
from aos.dynamic_plan import VERSION as PLAN_VERSION
from aos.quant_tool_registry import TOOL_VERSION

NOW=datetime(2026,12,14,3,tzinfo=timezone.utc)
MODEL="fixture-model-20261201"
KEY="fixture-not-a-secret"


def approved(provider="openai"):
    p=prepare_probe(provider,MODEL)
    return Approval(provider,MODEL,p["request_sha256"],p["payload_sha256"],"a"*64,
                    "2026-12-14T04:00:00Z",4096,1000000,2000000,10000,True)


def plan():
    c,_=_fixed_context()
    return {"version":PLAN_VERSION,"plan_id":MISSION,
            "completion":"ALL_STEPS_ALL_METRICS_CANDIDATE",
            "steps":[{"id":"nav","tool":NAV,"depends_on":[],
                      "arguments":{"tool_version":TOOL_VERSION,"anchor_date":c.anchor_date,
                       "decision_at":c.decision_at,"source_manifest_sha256":c.expected_sha256,
                       "metric_ids":["PORT_NAV"]}}]}


def body(provider):
    text=json.dumps(plan())
    if provider=="openai":
        return {"object":"response","id":"resp_fixture","model":MODEL,"status":"completed",
                "error":None,"incomplete_details":None,
                "output":[{"type":"message","role":"assistant","status":"completed",
                           "content":[{"type":"output_text","text":text,"annotations":[]}]}],
                "usage":{"input_tokens":100,"output_tokens":50,"total_tokens":150}}
    return {"type":"message","id":"msg_fixture","model":MODEL,"role":"assistant",
            "stop_reason":"end_turn","stop_sequence":None,
            "content":[{"type":"text","text":text}],
            "usage":{"input_tokens":100,"output_tokens":50,
                     "cache_creation_input_tokens":0,"cache_read_input_tokens":0}}


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir=Path(self.tmp.name)
        self.clock=patch("aos.provider_probe_v110a._now",return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def call(self,provider="openai",a=None,**kw):
        args={"approval":approved(provider) if a is None else a,
              "enabled":True,"receipt_dir":self.dir,"api_key":KEY}
        args.update(kw)
        return run_probe(provider,MODEL,**args)

    def test_prepared_public_fixed_shape(self):
        for p in ("openai","anthropic"):
            req=prepare_probe(p,MODEL)
            self.assertEqual(req["request"]["tools"],[])
            self.assertEqual(req["request"]["max_output_tokens"],MAX_OUTPUT_TOKENS)
            self.assertEqual(req,prepare_probe(p,MODEL))
            self.assertNotIn(KEY,req["wire"].decode())
        for p,m in (("gemini",MODEL),("openai","https://example.com"),("openai","sk-fixture")):
            with self.assertRaises(ContractError):prepare_probe(p,m)

    def test_default_deny_and_approval_mismatch(self):
        with patch("aos.provider_probe_v110a._send") as send:
            for change in ({"approved":False},{"payload_sha256":"b"*64},
                           {"request_sha256":"b"*64},{"model":"different"},
                           {"expires_at":"2026-12-14T03:00:00Z"},
                           {"expires_at":"2026-12-16T03:00:00Z"},
                           {"rate_card_sha256":"unknown"},{"max_cost_usd_micros":1},
                           {"input_rate_usd_micros_per_million":0}):
                with self.assertRaises(ContractError):
                    self.call(a=replace(approved(),**change))
            with self.assertRaises(ContractError):self.call(enabled=False)
            with self.assertRaises(ContractError):self.call(api_key="line\nbreak")
            send.assert_not_called()
        self.assertEqual(list(self.dir.iterdir()),[])

    def test_real_transport_shape_with_mock_tls(self):
        for p in ("openai","anthropic"):
            with TemporaryDirectory() as d:
                with patch("aos.provider_probe_v110a.http.client.HTTPSConnection") as C:
                    conn=C.return_value
                    response=conn.getresponse.return_value
                    response.status=200
                    response.getheader.return_value=None
                    response.read.return_value=json.dumps(body(p)).encode()
                    out=self.call(p,receipt_dir=d)
                    host,path=("api.openai.com","/v1/responses") if p=="openai" else ("api.anthropic.com","/v1/messages")
                    self.assertEqual(C.call_args.args,(host,))
                    self.assertEqual(conn.request.call_args.args,("POST",path))
                    self.assertEqual(conn.request.call_args.kwargs["body"],prepare_probe(p,MODEL)["wire"])
                    headers=conn.request.call_args.kwargs["headers"]
                    if p=="openai":self.assertEqual(headers["Authorization"],"Bearer "+KEY)
                    else:
                        self.assertEqual(headers["x-api-key"],KEY)
                        self.assertEqual(headers["anthropic-version"],"2023-06-01")
                    conn.close.assert_called_once()
                    self.assertEqual(out["status"],"PUBLIC_PLAN_VALIDATED")
                    self.assertEqual(out["reserved_assumed_usd_micros"],5120)
                    self.assertIsNone(out["actual_billed_usd_micros"])
                    self.assertFalse(out["execution_permission"])
                    self.assertFalse(out["private_data_authorized"])
                    for f in Path(d).iterdir():
                        self.assertNotIn(KEY,f.read_text())
                        self.assertNotIn("raw_body",f.read_text())
                        self.assertEqual(f.stat().st_mode&0o777,0o600)

    def test_claim_precedes_send_and_no_retry(self):
        def timeout(*_):
            self.assertTrue((self.dir/"claim.json").is_file())
            raise TimeoutError("fixture secret")
        with patch("aos.provider_probe_v110a._send",side_effect=timeout) as send:
            out=self.call()
            self.assertEqual(out["status"],"TRANSPORT_UNCERTAIN")
            self.assertTrue(out["network_attempted"])
            self.assertFalse(out["billing_settled"])
            with self.assertRaisesRegex(ContractError,"PROBE_RECORD_EXISTS"):
                self.call()
            send.assert_called_once()
        self.assertNotIn("fixture secret",(self.dir/"result.json").read_text())

    def test_storage_denial_before_network(self):
        self.dir.chmod(0o755)
        try:
            with patch("aos.provider_probe_v110a._send") as send:
                with self.assertRaisesRegex(ContractError,"PROBE_PRIVATE_DIRECTORY"):self.call()
                send.assert_not_called()
        finally:
            self.dir.chmod(0o700)

    def test_unknown_usage_mismatch_overrun_and_invalid_plan(self):
        for case,expected in (("missing","ACCOUNTING_UNKNOWN"),("model","MODEL_MISMATCH"),
                              ("over","ACCOUNTING_LIMIT_EXCEEDED"),("bad_plan","PLAN_REJECTED")):
            b=body("openai")
            if case=="missing":b.pop("usage")
            elif case=="model":b["model"]="different"
            elif case=="over":b["usage"]["input_tokens"]=4097
            else:
                p=plan();p["steps"][0]["depends_on"]=["nav"]
                b["output"][0]["content"][0]["text"]=json.dumps(p)
            with TemporaryDirectory() as d:
                with patch("aos.provider_probe_v110a._send",return_value=(200,json.dumps(b))):
                    out=self.call(receipt_dir=d)
                    self.assertEqual(out["status"],expected)
                    self.assertIsNone(out["plan_sha256"])
                    self.assertIsNone(out["actual_billed_usd_micros"])

    def test_redirect_never_followed_and_body_limit(self):
        with patch("aos.provider_probe_v110a.http.client.HTTPSConnection") as C:
            conn=C.return_value
            r=conn.getresponse.return_value
            r.status=302
            r.getheader.return_value=None
            r.read.return_value=b"{}"
            out=self.call()
            self.assertEqual(out["status"],"PROVIDER_ERROR")
            conn.request.assert_called_once()
        with TemporaryDirectory() as d:
            with patch("aos.provider_probe_v110a.http.client.HTTPSConnection") as C:
                r=C.return_value.getresponse.return_value
                r.status=200;r.getheader.return_value=None
                r.read.return_value=b"x"*262145
                self.assertEqual(self.call(receipt_dir=d)["status"],"TRANSPORT_UNCERTAIN")

    def test_existing_result_and_claim_write_fault_block_network(self):
        with patch("aos.provider_probe_v110a._send") as send:
            with patch("aos.provider_probe_v110a.os.fsync",side_effect=OSError("fixture")):
                with self.assertRaisesRegex(ContractError,"PROBE_RECORD_EXISTS"):
                    self.call()
            self.assertTrue((self.dir/"claim.json").exists())
            with TemporaryDirectory() as d:
                (Path(d)/"result.json").write_text("{}")
                with self.assertRaisesRegex(ContractError,"PROBE_RECORD_EXISTS"):
                    self.call(receipt_dir=d)
            send.assert_not_called()

    def test_expiry_after_claim_consumes_attempt_without_network(self):
        self.clock.stop()
        with patch("aos.provider_probe_v110a._now",
                   side_effect=[NOW,datetime(2026,12,14,4,tzinfo=timezone.utc)]):
            with patch("aos.provider_probe_v110a._send") as send:
                out=self.call()
                self.assertEqual(out["status"],"APPROVAL_EXPIRED_AFTER_CLAIM")
                self.assertFalse(out["network_attempted"])
                send.assert_not_called()
        self.assertTrue((self.dir/"claim.json").exists())


if __name__=="__main__":
    unittest.main()
