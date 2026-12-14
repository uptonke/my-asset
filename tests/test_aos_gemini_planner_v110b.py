"""Cross-language fixed fixture and V010/V031 receipt binding; no network."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import unittest
from aos.provider_contract import ContractError
from aos.safe_function_calling import digest
from aos.gemini_planner_v110b import prepare_public, validate_public_receipt, build_payload, validate_bound_public_packet

MODEL="gemini-2.5-flash"
APPROVAL="00000000-0000-4000-8000-000000000002"


class GeminiPlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(__file__).resolve().parents[1]
        cls.fixture=json.loads(subprocess.check_output(
            ["node",str(root/"tests/aos_gemini_planner_fixture_v110b.mjs"),"emit"],
            text=True,timeout=15))

    def check(self,p=None,**kw):
        x=self.fixture["packet"] if p is None else p
        args={"expected_approval_id":APPROVAL,"expected_served_model":MODEL,
              "expected_receipt_sha256":self.fixture["stored"]["receipt_sha256"],
              "expected_input_upper":4096,"expected_output_upper":1024,"expected_reserved_micros":6144}
        args.update(kw)
        return validate_public_receipt(MODEL,x,**args)

    def test_exact_wire_and_request_parity(self):
        p=prepare_public(MODEL)
        for k in ("request","request_sha256","payload_sha256","wire"):
            self.assertEqual(p[k],self.fixture["prepared"][k])

    def test_v010_v031_admission_not_execution(self):
        r=self.check()
        self.assertEqual(r["response"]["status"],"OK")
        self.assertEqual(r["response"]["cost"]["basis"],"UNKNOWN")
        self.assertEqual(r["response"]["usage"]["reasoning_tokens"],10)
        self.assertEqual(r["admission"]["status"],"PLAN_VALIDATED_OFFLINE")
        self.assertFalse(r["receipt_authenticated"])
        self.assertFalse(r["execution_permission"])

    def test_readback_hash_and_identity(self):
        for args in ({"expected_receipt_sha256":"b"*64},
                     {"expected_approval_id":"00000000-0000-4000-8000-000000000003"},
                     {"expected_served_model":"other"},{"expected_input_upper":99},
                     {"expected_output_upper":511},{"expected_reserved_micros":1}):
            with self.assertRaises(ContractError):self.check(**args)

    def test_rehashed_tamper_still_blocks(self):
        for field,value in (("execution_permission",True),("billing_settled",True),
                            ("status","PROVIDER_ERROR"),("payload_sha256","b"*64)):
            p=deepcopy(self.fixture["packet"])
            r=p["receipt"];r[field]=value;r.pop("receipt_sha256")
            r["receipt_sha256"]=digest(r)
            with self.assertRaises(ContractError):
                self.check(p,expected_receipt_sha256=r["receipt_sha256"])
        p=deepcopy(self.fixture["packet"])
        p["plan"]["steps"][0]["depends_on"]=["nav"]
        r=p["receipt"];r["plan_sha256"]=digest(p["plan"]);r.pop("receipt_sha256")
        r["receipt_sha256"]=digest(r)
        with self.assertRaises(ContractError):self.check(p,expected_receipt_sha256=r["receipt_sha256"])

    def test_bound_gateway_packet_and_wire(self):
        root=Path(__file__).resolve().parents[1]
        x=json.loads(subprocess.check_output(["node",str(root/"tests/test_aos_gemini_audit_v110b5.mjs"),"emit-bound"],text=True,timeout=25))
        p=prepare_public("gemini-3.8-flash",thinking_low=True)
        for k in ("request","request_sha256","payload_sha256","wire"):
            self.assertEqual(p[k],x["prepared"][k])
        args=dict(expected_evidence=x["stored"],expected_evidence_sha256=x["stored"]["evidence_sha256"],
                  expected_execution_db_sha256=x["db_sha256"],expected_approval_id=APPROVAL,
                  expected_served_model=x["served_model"],expected_receipt_sha256=x["packet"]["receipt"]["receipt_sha256"],
                  expected_input_upper=4096,expected_output_upper=1024,expected_reserved_micros=6144)
        result=validate_bound_public_packet("gemini-3.8-flash",x["packet"],**args)
        self.assertFalse(result["execution_permission"])
        self.assertFalse(result["evidence_authenticated"])
        with self.assertRaises(ContractError):
            validate_bound_public_packet("gemini-3.8-flash",x["packet"],**{**args,"expected_execution_db_sha256":"f"*64})

    def test_no_generic_live_tools(self):
        r=prepare_public(MODEL)["request"]
        r["model"]["provider"]="openai"
        with self.assertRaises(ContractError):build_payload(r)
        with self.assertRaises(ContractError):prepare_public("unapproved")


if __name__=="__main__":
    unittest.main()
