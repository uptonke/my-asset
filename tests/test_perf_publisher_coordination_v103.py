import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from perf_publisher_coordination_v103 import publisher_claim, identity, bind_report, record_verified_publication

class ClaimTests(unittest.TestCase):
    def setUp(self):
        self.env={"PUB_V135_ENABLED":"true","PERF_PUBLISHER_COORDINATION_V103":"true","GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main","GITHUB_SHA":"a"*40,"GITHUB_RUN_ID":"42","GITHUB_RUN_ATTEMPT":"1"}
        self.calls=[]
        self.result=True
    def connect(self):
        return self
    def rpc(self,name,args):
        self.calls.append((name,args))
        return self
    def execute(self):
        return SimpleNamespace(data=self.result)
    def head(self):return "a"*40
    def test_default_no_connection(self):
        with publisher_claim({},lambda:self.fail("unexpected connection"),self.head):pass
    def test_success_exact_identity(self):
        with publisher_claim(self.env,self.connect,self.head):
            self.assertEqual(len(self.calls),1)
        self.assertEqual([x[1]["p_action"] for x in self.calls],["claim","release"])
        self.assertEqual(self.calls[0][1]["p_run"],42)
        self.assertEqual(self.calls[1][1]["p_head"],self.head())
    def test_failed_execution_freezes(self):
        with self.assertRaisesRegex(RuntimeError,"synthetic"):
            with publisher_claim(self.env,self.connect,self.head):raise RuntimeError("synthetic")
        self.assertEqual(len(self.calls),1)
    def test_denied_or_ambiguous_claim_never_runs(self):
        for value in (False,None,1):
            self.result=value
            with self.assertRaises(RuntimeError):
                with publisher_claim(self.env,self.connect,self.head):self.fail("executed")
    def test_wrong_context(self):
        for key,value in (("GITHUB_REF","refs/heads/other"),("GITHUB_SHA","b"*40),("GITHUB_RUN_ID","0"),("GITHUB_RUN_ATTEMPT","01"),("GITHUB_ACTIONS","false")):
            with self.assertRaises(ValueError):identity({**self.env,key:value},self.head())
    def test_release_ambiguity_fails(self):
        with self.assertRaisesRegex(RuntimeError,"RELEASE_UNCONFIRMED"):
            with publisher_claim(self.env,self.connect,self.head):self.result=None
        self.assertEqual(len(self.calls),2)
    def test_source_integration(self):
        root=Path(__file__).resolve().parents[1]
        tail=(root/"scripts/build_performance_attribution.py").read_text().split('if __name__=="__main__":',1)[1]
        self.assertLess(tail.index("guard_controller(os.environ)"),tail.index("with publisher_claim("))
        self.assertIn("with publisher_claim(os.environ,connect_for_claim,checked_head):\n            run_with_cas_rebuild(",tail)

    def test_seal_required(self):
        with self.assertRaisesRegex(ValueError,"REQUIRES_SEAL"):
            with publisher_claim({**self.env,"PUB_V135_ENABLED":"false"},self.connect,self.head):self.fail("executed")
        self.assertEqual(self.calls,[])
    def test_receipt_binding(self):
        rid="12345678-1234-1234-1234-123456789abc"
        report={"commit_sha":self.head(),"report_id":rid,"production_diagnostics":{"source_fingerprint":"b"*64},"financial_econometrics":{"report_id":rid,"detail_sha256":"c"*64}}
        bind_report({},report);self.assertNotIn("perf_publication_v103",report)
        bind_report(self.env,report)
        record_verified_publication(self.env,self,report)
        name,args=self.calls[-1]
        self.assertEqual(name,"perf_record_publication_v103")
        self.assertEqual(args,{"p_run":42,"p_attempt":1,"p_head":self.head(),"p_request":None,"p_report":rid,"p_source":"b"*64,"p_detail":"c"*64})
        report["perf_publication_v103"]["attempt"]=2
        with self.assertRaisesRegex(RuntimeError,"RECEIPT_IDENTITY"):
            record_verified_publication(self.env,self,report)
        self.assertEqual(len(self.calls),1)
    def test_receipt_rejects_request_and_mismatch(self):
        report={"commit_sha":self.head(),"report_id":"12345678-1234-1234-1234-123456789abc","production_diagnostics":{"source_fingerprint":"b"*64},"financial_econometrics":{"report_id":"wrong","detail_sha256":"c"*64}}
        with self.assertRaisesRegex(RuntimeError,"CONTROLLER_DISABLED"):
            bind_report({**self.env,"PERF_CONTROL_REQUEST":"synthetic"},report)
        bind_report(self.env,report)
        with self.assertRaisesRegex(RuntimeError,"RECEIPT_MANIFEST"):
            record_verified_publication(self.env,self,report)
        self.assertEqual(self.calls,[])
    def test_receipt_after_readback_in_canonical_source(self):
        root=Path(__file__).resolve().parents[1]
        main=(root/"scripts/build_performance_attribution.py").read_text().split("def main():",1)[1]
        self.assertLess(main.index("bind_report(os.environ,report)"),main.index("summary,detail,parts=prepare_chunked_report"))
        self.assertLess(main.index("verify_published_readback(client,q.SUPABASE_TABLE"),main.index("record_verified_publication(os.environ,client,summary)"))
