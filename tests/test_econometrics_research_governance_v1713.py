import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_trial_registry_v1713 import *

def fixture():
    f={"first_origin":"2026-12-05","signal_weeks":52,"followup_weeks":12,
       "models":[{"name":m,"coefficients":[0]} for m in MODELS],"horizons":list(HORIZONS),"eligible":["A"]}
    implementation="a"*64;p=spec(digest(f),implementation)
    reg={"spec":p,"protocol_sha256":digest(p),"registered_at":"2026-12-13T12:00:00+00:00"}
    losses={"freeze_sha256":digest(f),"candidate_names":list(MODELS),"horizons":[{"horizon":h,"origins":[]} for h in HORIZONS]}
    return f,implementation,reg,losses

class RegistryTests(unittest.TestCase):
    def test_history_identity_and_failure(self):
        s={"candidate":"A","parameter":1}
        v={"commit":"b"*40,"source_panel_sha256":"c"*64,"trial_registry":{"trials":[
            {"trial_key":trial_key("b"*40,"c"*64,s),"specification":s,"status":"PARTIAL","fallback_or_hold_periods":2}]}}
        t={"trial_id":digest(s),"specification":s,"status":"HOLD_FAILED"}
        r=index_trials(v,{"optimizer":{"trials":[t]}})
        self.assertEqual(r["count"],2)
        self.assertEqual(r["families"][1]["status_counts"],{"HOLD_FAILED":1})
        self.assertIsNone(r["independent_trial_count"])
        with self.assertRaises(ValueError):index_trials(v,{"optimizer":{"trials":[t,t]}})
    def test_registration_pending_and_deadline(self):
        f,i,r,l=fixture()
        a=audit_forward(r,"2026-12-13T13:00:00Z",f,[],l,i)
        self.assertEqual(a["admission"],"COLLECTING")
        self.assertEqual(len(a["weeks"]),60)
        self.assertEqual(len(a["trial_definitions"]),15)
        self.assertEqual(len({t["trial_id"] for t in a["trial_definitions"]}),15)
        self.assertEqual(a["horizons"][0]["counts"],{"PENDING":48})
        self.assertFalse(a["inference_permission"])
        a=audit_forward(r,"2026-12-21T00:00:00Z",f,[],l,i)
        self.assertEqual(a["admission"],"BLOCKED_MISSING_MATURE_EVIDENCE")
        self.assertEqual(a["horizons"][0]["counts"]["MISSING_SIGNAL_FINAL"],1)
        r["registered_at"]="2026-12-19T00:00:00+08:00"
        with self.assertRaisesRegex(ValueError,"REGISTRATION_TIME"):audit_forward(r,"2026-12-21T00:00:00Z",f,[],l,i)
    def test_complete_no_promotion(self):
        f,i,r,l=fixture()
        records=[{"origin":plus(START,k),"recorded_at":boundary(plus(START,k)).isoformat(),
                  "payload_sha256":"a"*64} for k in range(60)]
        for h in l["horizons"]:
            h["origins"]=[{"origin":plus(START,k),"target":plus(START,k+h["horizon"]),
                          "asset_count":10,"losses":[.01]*5} for k in range(48)]
        a=audit_forward(r,"2028-03-01T00:00:00Z",f,records,l,i)
        self.assertEqual(a["admission"],"DATA_COMPLETE_RESEARCH_ONLY")
        self.assertTrue(a["complete_loss_family"])
        self.assertFalse(a["untouched_holdout_certified"])
        self.assertFalse(a["inference_permission"])
        records.pop(20)
        a=audit_forward(r,"2028-03-01T00:00:00Z",f,records,l,i)
        self.assertEqual(a["admission"],"BLOCKED_MISSING_MATURE_EVIDENCE")
        self.assertFalse(a["complete_loss_family"])
    def test_source_digest_and_time(self):
        f,i,r,l=fixture();o=f["first_origin"]
        obs=boundary(o).isoformat()
        p={"origin":o,"observed_at":obs,"freeze":f,"freeze_sha256":digest(f),
           "protocol":"PANEL_FIXED_COEFFICIENTS_1520_V1","research_only":True,"execution_permission":False,
           "rows":[{"asset_id":"A"}]}
        raw=canonical(p).decode()
        row={"origin":o,"observed_at":obs,"recorded_at":obs,"payload":raw,
             "payload_sha256":hashlib.sha256(raw.encode()).hexdigest()}
        self.assertEqual(source_records([row])[0],f)
        with self.assertRaisesRegex(ValueError,"SOURCE_DIGEST"):source_records([{**row,"payload_sha256":"b"*64}])
        with self.assertRaisesRegex(ValueError,"SOURCE_TIME"):source_records([{**row,"recorded_at":deadline(o).isoformat()}])
    def test_implementation_change(self):
        f,i,r,l=fixture()
        with self.assertRaisesRegex(ValueError,"REGISTERED_SPEC_MISMATCH"):
            audit_forward(r,"2026-12-13T13:00:00Z",f,[],l,"b"*64)
if __name__=="__main__":unittest.main()
