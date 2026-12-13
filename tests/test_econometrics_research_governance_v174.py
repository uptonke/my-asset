import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from econometrics_research_governance_v174 import build, capture, canonical

RID="00000000-0000-0000-0000-000000000001"
COMMIT="a"*40
D=["2026-11-28","2026-12-05","2026-12-12"]

def fixture():
    folds=[]
    for day,prev in zip(D,["2026-11-21",D[0],D[1]]):
        folds.append(dict(target_date=day,actual=.01,train_start="2025-01-04",train_end=prev,train_n=52,
                          forecasts=[dict(name="ZERO",value=0.,loss=1.,reason=None),
                                     dict(name="HISTORICAL_MEAN",value=.01,loss=0.,reason=None),
                                     dict(name="AR_1",value=None,loss=None,reason="FIT_FAILED")]))
    rows=[dict(asset_id="a",family="RETURN",window="EXPANDING",series="twd",folds=folds)]
    fs=[dict(signal_date=p,execution_date=e,target_date=t,status="OK",net_return=.01,gross_return=.01,cost_fraction=0.)
        for p,e,t in zip(["2026-11-21",D[0]],D,D[1:])]
    economic=dict(target_dates=D,methods=["EQUAL_WEIGHT","CVaR"],cost_multipliers=[1],asset_ids=["a"],
                  cost_bps_per_side={"global_equity":15},turnover_cap=.1,
                  simulations=[dict(method="EQUAL_WEIGHT",cost_multiplier=1,folds=fs,status="RESEARCH_ONLY")])
    return dict(status="RESEARCH_ONLY",execution_permission=False,panel={"observed_at":"2026-12-13T01:00:00Z","rows":[1]},
                walkforward=dict(target_dates=D,rows=rows,specs={"RETURN":{"names":["ZERO","HISTORICAL_MEAN","AR_1"],"min_train":52}}),
                economic_validation=economic)

class TestGovernance(unittest.TestCase):
    def test_capture_contract(self):
        r=build(fixture(),RID,COMMIT)
        self.assertEqual(len(r["trial_registry"]["trials"]),5)
        self.assertEqual(r["trial_registry"]["counts"],{"COMPLETE":3,"UNAVAILABLE":2})
        self.assertEqual(r["forecast_loss_matrix"]["matched_groups"][0]["common_weeks"],0)
        self.assertEqual(r["strategy_return_matrix"]["scenarios"][0]["net_returns"],[[.01,None],[.01,None]])
        self.assertEqual(r["holdout_audit"]["status"],"CONTAMINATED_HOLDOUT")
        self.assertFalse(r["holdout_audit"]["untouched_holdout_certified"])
        self.assertIsNone(r["trial_registry"]["independent_trial_count"])
        self.assertEqual(r["readiness"]["dsr"],"BLOCKED_INCOMPLETE_TRIAL_REGISTRY")
        self.assertEqual(canonical(r),canonical(build(fixture(),RID,COMMIT)))
    def test_repeat_input_identity(self):
        a=fixture(); b=copy.deepcopy(a);b["panel"]["observed_at"]="2026-12-13T02:00:00Z"
        x=build(a,RID,COMMIT);y=build(b,RID,COMMIT)
        self.assertEqual(x["source_panel_sha256"],y["source_panel_sha256"])
        self.assertEqual(x["trial_registry"],y["trial_registry"])
        self.assertNotEqual(canonical(x),canonical(y))
    def test_bad_loss_and_lookahead(self):
        a=fixture();a["walkforward"]["rows"][0]["folds"][0]["forecasts"][0]["loss"]=0.
        with self.assertRaisesRegex(ValueError,"LOSS_MISMATCH"):build(a,RID,COMMIT)
        a=fixture();a["walkforward"]["rows"][0]["folds"][0]["train_end"]=D[0]
        with self.assertRaisesRegex(ValueError,"TRAIN_LOOKAHEAD"):build(a,RID,COMMIT)
    def test_missing_candidate_and_gap(self):
        a=fixture();a["walkforward"]["rows"][0]["folds"][0]["forecasts"].pop()
        with self.assertRaisesRegex(ValueError,"INCOMPLETE_CANDIDATE_FAMILY"):build(a,RID,COMMIT)
        a=fixture();a["walkforward"]["target_dates"]=[D[0],D[2]]
        with self.assertRaisesRegex(ValueError,"NONCONTIGUOUS_WEEKS"):build(a,RID,COMMIT)
    def test_cost_identity(self):
        a=fixture();a["economic_validation"]["simulations"][0]["folds"][0]["net_return"]=.02
        with self.assertRaisesRegex(ValueError,"STRATEGY_COST_IDENTITY"):build(a,RID,COMMIT)
    def test_receipt(self):
        class Client:
            def rpc(self,name,args):
                self.data={"status":"ARCHIVED","report_id":args["p_report_id"],"payload_sha256":args["p_sha256"]}
                return self
            def execute(self):return self
        self.assertEqual(capture(Client(),fixture(),RID,COMMIT),"ARCHIVED")
        class Bad(Client):
            def execute(self):
                self.data["payload_sha256"]="wrong"
                return self
        self.assertEqual(capture(Bad(),fixture(),RID,COMMIT),"ARCHIVE_UNCONFIRMED")

if __name__=="__main__":unittest.main()
