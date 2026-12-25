import sys
import unittest
from copy import deepcopy
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from performance_ops_v108 import annotate,base_stamp,reuse_report,source_hash,optimizer_refresh_requested,carry_verified_optimizer

class OpsTests(unittest.TestCase):
    def fixture(self):
        row={"ledger_data":[{"x":1}],"history_data":[{"x":2}],"attribution_benchmark_policy":None}
        detail={"version":"v1","status":"RESEARCH_ONLY","research_only":True,"execution_permission":False}
        old={"engine_version":"engine","generated_at":"2026-12-01T00:00:00+00:00","nav_as_of":"2026-11-28",
             "report_id":"old","production_diagnostics":{"source_fingerprint":source_hash(row)},
             "financial_econometrics":{"version":"v1"},"mc_optimizer_research":{"status":"PARTIAL_RESEARCH"},
             "monte_carlo_research":{"status":"RESEARCH_ONLY"}}
        row["performance_attribution"]=old
        return row,detail

    def test_reuse_and_rejection(self):
        row,detail=self.fixture()
        fresh=lambda row,now:None
        p=reuse_report(row,detail,"engine",fresh)
        self.assertEqual(p["financial_econometrics"],detail)
        self.assertEqual(p["monte_carlo_research"],row["performance_attribution"]["monte_carlo_research"])
        with self.assertRaisesRegex(ValueError,"STALE"):reuse_report(row,detail,"engine",lambda row,now:"stale")
        with self.assertRaisesRegex(ValueError,"ENGINE"):reuse_report(row,detail,"new",fresh)
        with self.assertRaisesRegex(ValueError,"DETAIL"):reuse_report(row,{**detail,"version":"v0"},"engine",fresh)
        row["ledger_data"][0]["x"]=2
        with self.assertRaisesRegex(ValueError,"SOURCE"):reuse_report(row,detail,"engine",fresh)
        row["performance_attribution"]=None
        with self.assertRaisesRegex(ValueError,"MISSING"):reuse_report(row,detail,"engine",fresh)

    def test_same_base_preserves_other_module_and_original_age(self):
        row,detail=self.fixture();old=row["performance_attribution"]
        p=reuse_report(row,detail,"engine",lambda row,now:None)
        p["mc_optimizer_research"]={"status":"RESEARCH_ONLY","new":True}
        annotate(p,old,"MC_OPT",reuse=True,updated=["mc_optimizer_research"],now="2026-12-03T00:00:00+00:00")
        p["generated_at"]="2026-12-03T00:00:00+00:00"
        self.assertEqual(base_stamp(p),old["generated_at"])
        m=p["ops_metadata"]["modules"]
        self.assertEqual(m["monte_carlo_research"]["state"],"RETAINED_SAME_BASE")
        self.assertEqual(m["monte_carlo_research"]["generated_at"],old["generated_at"])
        self.assertEqual(m["mc_optimizer_research"]["state"],"UPDATED")
        self.assertEqual(p["ops_retained_research"],{})
        self.assertEqual(old["mc_optimizer_research"]["status"],"PARTIAL_RESEARCH")

    def test_full_refresh_never_reattaches_stale_optional_results(self):
        row,detail=self.fixture();old=row["performance_attribution"]
        p={"nav_as_of":"2026-12-05","financial_econometrics":detail}
        annotate(p,old,"BASE",reuse=False,updated=[],now="2026-12-06T00:00:00+00:00")
        self.assertNotIn("monte_carlo_research",p)
        m=p["ops_retained_research"]["monte_carlo_research"]
        self.assertEqual(m["state"],"STALE_NOT_ACTIVE")
        self.assertEqual(m["result"],old["monte_carlo_research"])
        nxt={"nav_as_of":"2026-12-05","financial_econometrics":detail,"monte_carlo_research":{"new":True}}
        annotate(nxt,p,"ALL",reuse=False,updated=["monte_carlo_research"],now="2026-12-07T00:00:00+00:00")
        self.assertNotIn("monte_carlo_research",nxt["ops_retained_research"])
        self.assertIn("mc_optimizer_research",nxt["ops_retained_research"])

    def test_optimizer_lifecycle_rebuilds_previously_active_or_invalidated_lane(self):
        row,_=self.fixture();old=row["performance_attribution"]
        for mode in ("BASE","ECON","LEGACY"):
            self.assertTrue(optimizer_refresh_requested(mode,old))
            self.assertTrue(optimizer_refresh_requested(mode,{"ops_retained_research":{"mc_optimizer_research":{}}}))
            self.assertTrue(optimizer_refresh_requested(mode,None,prospective_enabled=True))
            self.assertFalse(optimizer_refresh_requested(mode,None))
        self.assertTrue(optimizer_refresh_requested("MC_OPT",None))
        self.assertFalse(optimizer_refresh_requested("DIAGNOSTICS",old,prospective_enabled=True))
        self.assertFalse(optimizer_refresh_requested("MC",old,prospective_enabled=True))

    def test_optimizer_carry_requires_active_exact_source_and_replay(self):
        row,detail=self.fixture();old=row["performance_attribution"]
        old["mc_optimizer_research"].update(research_only=True,execution_permission=False,
            optimizer_permission=False,trade_signal_enabled=False)
        base={k:deepcopy(old[k]) for k in ("nav_as_of","engine_version","production_diagnostics")}
        base["generated_at"]="2026-12-03T00:00:00+00:00"
        for bad in ({**base,"nav_as_of":"2026-12-05"},{**base,"engine_version":"new"},
                    {**base,"production_diagnostics":{"source_fingerprint":"0"*64}}):
            self.assertFalse(carry_verified_optimizer(bad,old,detail,verify=lambda *_:True))
            self.assertNotIn("mc_optimizer_research",bad)
        self.assertFalse(carry_verified_optimizer(base,old,detail,verify=lambda *_:False))
        def reject(*_):raise ValueError("mismatch")
        self.assertFalse(carry_verified_optimizer(base,old,detail,verify=reject))
        self.assertFalse(carry_verified_optimizer(base,{"ops_retained_research":{"mc_optimizer_research":{"result":old["mc_optimizer_research"]}}},detail,verify=lambda *_:True))
        self.assertTrue(carry_verified_optimizer(base,old,detail,verify=lambda p,d:p["mc_optimizer_research"]==old["mc_optimizer_research"] and d is detail))
        self.assertIsNot(base["mc_optimizer_research"],old["mc_optimizer_research"])
        annotate(base,old,"BASE",reuse=False,updated=[],now=base["generated_at"],verified_retained=["mc_optimizer_research"])
        m=base["ops_metadata"]["modules"]["mc_optimizer_research"]
        self.assertEqual(m["state"],"RETAINED_VERIFIED_SOURCE")
        self.assertEqual(m["generated_at"],old["generated_at"])
        self.assertNotIn("mc_optimizer_research",base["ops_retained_research"])

    def test_wrappers_and_lock_contract(self):
        root=Path(__file__).resolve().parents[1]/".github"/"workflows"
        for name,mode in (("update-financial-econometrics.yml","ECON"),("update-monte-carlo-research.yml","MC"),("update-mc-optimizer-research.yml","MC_OPT"),("update-all-private-research.yml","ALL"),("research-performance-diagnostics.yml","DIAGNOSTICS")):
            s=(root/name).read_text()
            self.assertIn("uses: ./.github/workflows/update-private-performance-attribution.yml",s)
            self.assertIn("mode: "+mode,s)
            self.assertIn("refs/heads/main",s)
            self.assertNotIn("group: private-performance-attribution",s)
        s=(root/"update-private-performance-attribution.yml").read_text()
        self.assertIn("group: private-performance-attribution",s)
        self.assertIn("workflow_call:",s)
        self.assertIn("workflow_dispatch:\n    inputs:\n      perf_control_request:",s)
        self.assertIn("  workflow_call:",s)
        self.assertIn("format('PERF control {0}', inputs.perf_control_request)",s)

    def test_exact_provenance_fields_and_safe_diagnostics(self):
        from unittest.mock import patch
        from econometrics_runtime import validate_reuse_metadata,safe_reuse_reason
        from performance_ops_v108 import reuse_failure_code
        valid={"revision":"v","source_signature":"a"*64,"numerical_probe":"b"*64,"series_fingerprints":{"x":"c"*64}}
        with patch("econometrics_runtime.reuse_metadata",return_value=valid):
            self.assertTrue(validate_reuse_metadata(valid,None,None))
            for key,code in (("revision","PROVENANCE_REVISION"),("source_signature","PROVENANCE_SOURCE_SIGNATURE"),
                             ("numerical_probe","PROVENANCE_NUMERICAL_PROBE"),("series_fingerprints","PROVENANCE_SERIES_FINGERPRINTS")):
                modified={**valid,key:"private-tampered-value"}
                with self.assertRaises(ValueError) as ctx:validate_reuse_metadata(modified,None,None)
                self.assertEqual(safe_reuse_reason(ctx.exception),code)
                self.assertEqual(reuse_failure_code(ctx.exception),code)
                self.assertNotIn("private-tampered-value",str(ctx.exception))
            with self.assertRaises(ValueError) as ctx:validate_reuse_metadata({},None,None)
            self.assertEqual(reuse_failure_code(ctx.exception),"PROVENANCE_SHAPE")

    def test_strict_prior_read_diagnostics(self):
        import hashlib,json,uuid
        from types import SimpleNamespace
        from unittest.mock import Mock
        from build_performance_attribution import read_prior_econometrics,ENGINE_VERSION
        from performance_ops_v108 import reuse_failure_code
        body=json.dumps({"version":"v","status":"RESEARCH_ONLY"})
        manifest={"detail_format":"CHUNKED_JSON_V1","research_only":True,"part_count":1,
                  "detail_bytes":len(body.encode()),"detail_sha256":hashlib.sha256(body.encode()).hexdigest(),
                  "report_id":str(uuid.uuid4()),"version":"v"}
        row={"performance_attribution":{"engine_version":ENGINE_VERSION,"financial_econometrics":manifest}}
        client=Mock()
        client.rpc.return_value.execute.return_value=SimpleNamespace(data=body)
        self.assertEqual(read_prior_econometrics(client,row,1,strict=True),json.loads(body))
        for data,code in ((None,"OPS_READ_CHUNK_MISSING"),(body+" ","OPS_READ_SIZE_MISMATCH"),
                          (body.replace("v","w",1),"OPS_READ_HASH_MISMATCH")):
            client.rpc.return_value.execute.return_value=SimpleNamespace(data=data)
            with self.assertRaises(ValueError) as ctx:read_prior_econometrics(client,row,1,strict=True)
            self.assertEqual(reuse_failure_code(ctx.exception),code)
            self.assertIsNone(read_prior_econometrics(client,row,1))

    def test_mc_innovation_diagnostics_workflow_opt_in(self):
        root=Path(__file__).resolve().parents[1]
        from perf_control_base_v103 import DISABLED
        self.assertIn("MC_INNOVATION_DIAGNOSTICS_ENABLED",DISABLED)
        wrapper=(root/".github/workflows/update-monte-carlo-research.yml").read_text()
        self.assertIn("innovation_diagnostics:",wrapper)
        self.assertIn("default: false",wrapper)
        self.assertIn("innovation_diagnostics: ${{ inputs.innovation_diagnostics && 'true' || 'false' }}",wrapper)
        canonical=(root/".github/workflows/update-private-performance-attribution.yml").read_text()
        self.assertIn("innovation_diagnostics:\n        type: string\n        default: 'false'",canonical)
        self.assertIn("MC_INNOVATION_DIAGNOSTICS_ENABLED: ${{ inputs.perf_control_request && 'false' || (inputs.innovation_diagnostics == 'true' && 'true' || 'false') }}",canonical)
        builder=(root/"scripts/build_performance_attribution.py").read_text()
        self.assertIn('os.getenv("MC_INNOVATION_DIAGNOSTICS_ENABLED","false").lower()=="true"',builder)
        self.assertIn("innovation_diagnostics=mc_innovation",builder)

if __name__=="__main__":
    unittest.main()
