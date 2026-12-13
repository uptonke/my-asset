import sys
import unittest
import copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_research_dashboard_v1711 import *
from econometrics_trial_registry_v1713 import index_trials
from econometrics_research_governance_v1745 import encode_sections,decode_sections
from econometrics_research_governance_v174 import trial_key

def fixture():
    v={"commit":"a"*40,"report_id":"00000000-0000-4000-8000-000000000001",
       "source_panel_sha256":"b"*64,"source_report_sections_sha256":"c"*64,
       "trial_registry":{"trials":[]}}
    for i in range(120):
        s={"parameter":i}
        v["trial_registry"]["trials"].append({"trial_key":trial_key(v["commit"],v["source_panel_sha256"],s),
                                              "specification":s,"status":"PARTIAL"})
    e={}
    e["trial_registry"]={"status":"READINESS_DIAGNOSTIC","historical_index":index_trials(v,e),"forward":None}
    return v,e

class DashboardTests(unittest.TestCase):
    def test_registered_implementation_fingerprint(self):
        from econometrics_trial_registry_v1713 import code_hash
        # Live 2026-12-13 registered protocol fingerprint. Any change must
        # receive an explicitly reviewed new protocol, not mutate the existing one.
        self.assertEqual(code_hash(),"8f0c19db5e536f098dda7c879bc29527db8ca5e85b6f279818e24185b7bc897d")

    def test_lossless_compact_index(self):
        v,e=fixture();original=copy.deepcopy(e)
        c,saved=compact_registry(v,e)
        self.assertGreater(saved,0)
        self.assertEqual(saved,encoded_size(e["trial_registry"])-encoded_size(c))
        self.assertEqual(expand_registry(v,e,c),e["trial_registry"])
        self.assertEqual(e,original)
        self.assertNotIn("records",c["historical_index"]["families"][0])
        sections={"metadata":{k:x for k,x in v.items() if k!="trial_registry"},
                  "registry":v["trial_registry"],"extra/trial_registry":c}
        refs,blocks=encode_sections(sections)
        self.assertEqual(expand_archived_sections(decode_sections(refs,blocks))["extra/trial_registry"],original["trial_registry"])
        self.assertEqual(expand_registry(v,e,e["trial_registry"]),e["trial_registry"])
        bad=copy.deepcopy(v);bad["trial_registry"]["trials"].pop()
        with self.assertRaisesRegex(ValueError,"DERIVED_INDEX_DIGEST"):expand_registry(bad,e,c)
        c["historical_index"]["count"]=999
        with self.assertRaisesRegex(ValueError,"DERIVED_INDEX_DIGEST"):expand_registry(v,e,c)
    def test_projection_is_aggregate_and_blocked(self):
        v,e=fixture()
        p=project(v,e)
        self.assertEqual(p["registry"]["count"],120)
        self.assertEqual(p["registry"]["families"][0]["status_counts"],{"PARTIAL":120})
        self.assertNotIn("records",p["registry"]["families"][0])
        self.assertIsNone(p["registry"]["independent_trial_count"])
        self.assertFalse(p["inference_permission"])
        self.assertFalse(p["model_promotion_permission"])
        self.assertEqual(p["forward"]["status"],"NOT_AVAILABLE")
        self.assertEqual(p["calendar"]["scenarios"],[])
    def test_projection_preserves_zero_null_and_diagnostic_basis(self):
        v,e=fixture()
        e["robustness"]={"status":"RETROSPECTIVE_DIAGNOSTIC","family":[{"horizon":1,"test":"RC","raw_p":0.,"holm_p":None}]}
        e["calendar_alignment"]={"status":"READINESS_DIAGNOSTIC","rate":{"status":"AVAILABLE"},
            "scenarios":[{"cost_multiplier":1.,"valid_excess_weeks":172,"conditional_pbo":0.,
                "conditional_status":"RETROSPECTIVE_PROXY_DIAGNOSTIC","partition_summaries":[{"blocks":8,"conditional_pbo":0.}],
                "conditional_dsr_grid":[{"method":"buy_hold","sensitivity":[
                    {"assumed_independent_trials":10,"dispersion_scale":1.,"conditional_dsr":.99},
                    {"assumed_independent_trials":10,"dispersion_scale":2.,"conditional_dsr":.95}]}]}]}
        p=project(v,e)
        self.assertEqual(p["robustness"]["tests"][0]["raw_p"],0.)
        self.assertIsNone(p["robustness"]["tests"][0]["holm_p"])
        self.assertEqual(p["calendar"]["scenarios"][0]["conditional_pbo"],0.)
        self.assertEqual(p["calendar"]["scenarios"][0]["dsr"][0]["grid"][0]["conditional_dsr"],.99)
        self.assertEqual(len(p["calendar"]["scenarios"][0]["dsr"][0]["grid"]),1)
if __name__=="__main__":unittest.main()
