import sys, unittest
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from agent_evidence_research_v190 import market,econ_and_opt,policy_audit,history
from agent_evidence_sources_v190 import utc
class ResearchAdapters(unittest.TestCase):
    def setUp(self):
        self.d="2026-12-05";self.capture=utc("2026-12-05T12:00:00Z");self.now=utc("2026-12-06T12:00:00Z")
        self.out={}
    def add(self,id,v,*args):self.out[id]=v
    def test_market_anchor(self):
        m={"version":"phase3_adjusted_fred_yahoo_v3","date":self.d,"updated_at":"2026-12-05T18:00:00+08:00",
           "adjusted_score":60,"modules":{"trend":{"score":80},"credit":{"score":70}},"data_quality":{"overall":"OK","fred_status":"ON","yahoo_status":"OK","credit_quality":"FULL","missing_core_yahoo":[],"missing_core_fred":[]}}
        row={"macro_meta":{"market_compass":m}}
        market(row,self.d,self.capture,self.add,utc)
        self.assertEqual(self.out["MKT_COMPASS_SCORE"],60)
        self.out.clear();m["updated_at"]="2026-12-05T23:00:00+08:00"
        market(row,self.d,self.capture,self.add,utc);self.assertEqual(self.out,{})
    def test_econ_opt_replay(self):
        sha="a"*64
        report={"nav_as_of":self.d,"financial_econometrics":{"version":"1.5.20","detail_sha256":sha}}
        model={"research_only":True,"execution_permission":False,"forecast_permission":False,"rows":[{"status":"RESEARCH_ONLY"},{"status":"INSUFFICIENT_DATA"}],"status_counts":{"RESEARCH_ONLY":1,"INSUFFICIENT_DATA":1}}
        detail={"version":"1.5.20","status":"RESEARCH_ONLY","research_only":True,**{k:False for k in ("execution_permission","trade_signal_enabled","production_optimizer_enabled","official_expected_returns_enabled","model_promotion_enabled")},
            "panel":{"nav_as_of":self.d,"observed_at":"2026-12-05T13:00:00Z","research_only":True,"execution_permission":False,
            "assets":[{"kind":"asset"}],"timestamps":[self.d],"coverage":{"asset_count":1,"balanced_total_return_dates":[self.d]}},
            "time_series_models":model,"volatility_models":model}
        replay={"status":"RESEARCH_ONLY","reason":"OPTIMIZER_PENALTY_REPLAY_MATCH","input_sha256":sha,"result_sha256":sha,
            "comparison":[{"id":"CURRENT","risk":{"STUDENT_T_SHRINK":{"var95_loss":.1,"es95_loss":.15,"median_return":.02}}},{"id":"X"}]}
        gov={"MC_ALLOC_PENALTY_SHADOW":replay}
        econ_and_opt(report,detail,gov,self.d,self.capture,self.now,self.add,utc)
        self.assertEqual(self.out["ECON_TS_RESEARCH_SERIES"],1)
        self.assertEqual(self.out["OPT_REPLAY_CANDIDATE_COUNT"],1)
        self.assertAlmostEqual(self.out["OPT_CURRENT_T_ES95"],15)
        self.out.clear();replay["reason"]="NOT_VERIFIED"
        econ_and_opt(report,detail,gov,self.d,self.capture,self.now,self.add,utc)
        self.assertNotIn("OPT_CURRENT_T_ES95",self.out)
        self.out.clear();detail["panel"]["nav_as_of"]="2026-12-06"
        econ_and_opt(report,detail,gov,self.d,self.capture,self.now,self.add,utc)
        self.assertEqual(self.out,{})
    def test_history_zero_and_future(self):
        history({"decisions":[],"human_cf":[],"shadow_cf":[]},self.d,self.capture,self.add,utc)
        self.assertEqual(self.out["AGENT_HUMAN_DECISION_COUNT"],0)
        self.assertEqual(self.out["AGENT_SHADOW_CF13_COUNT"],0)
        self.out.clear()
        history({"decisions":[{"decision":"NO_ACTION","recorded_at":"2026-12-06T00:00:00Z","review_client_generated_at":"2026-12-05T00:00:00Z"}]},self.d,self.capture,self.add,utc)
        self.assertEqual(self.out,{})
    def test_policy_and_audit(self):
        p={"version":"v4.4","as_of":self.d,"execution_permission":False,"formal_compliance_permission":False,"exposure_status":"CAPTURED_RESEARCH_ONLY","model_nav_twd":100,
           "active_policy":{"approved":True,"effective_date":"2026-12-01","targets":{"x":1},"limits":{"x":50}},
           "rows":[{"bucket":"x","band_status":"WITHIN_BAND"}],"limit_checks":[{"metric":"x","status":"UNAVAILABLE"}]}
        report={"portfolio_policy_monitoring":p,"actual_portfolio_audit":{"remediation":{"version":"v4.9.18","status":"REVIEW_REQUIRED","cases":[{"resolution_state":"RESEARCH_RECONCILED_LEGACY_OPEN"}],"closeout":{"status":"RESEARCH_CLOSEOUT_ONLY","execution_permission":False,"formal_attribution_permission":False,"legacy_open_count":1,"research_reconciled_count":1}}}}
        policy_audit(report,self.d,100,self.add)
        self.assertEqual(self.out["ALOC_LIMIT_UNKNOWN_COUNT"],1)
        self.assertEqual(self.out["AUDT_OPEN_CASE_COUNT"],1)
        self.assertEqual(self.out["AUDT_RESEARCH_RECONCILED_COUNT"],1)
        self.out.clear();p["active_policy"]["approved"]=False
        policy_audit(report,self.d,100,self.add)
        self.assertNotIn("ALOC_BAND_BREACH_COUNT",self.out)
if __name__=="__main__":unittest.main()
