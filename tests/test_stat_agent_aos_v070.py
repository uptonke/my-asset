"""Synthetic witnesses using actual AGENT and AOS producer functions."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from agent_evidence_decision_quality_v198 import build as quality
from agent_evidence_prospective_v199 import build as prospective
from scripts.stat_agent_aos_v070 import agent_context, aos_context, stat_claim, financial_context
from scripts.stat_financial_adapters_v060 import digest
from test_aos_financial_benchmark import RAW, plan, observation, score
from aos.provider_governance import fingerprint

STAMP="2026-12-12T12:00:00+08:00"
DECISION="2026-12-13T12:00:00+08:00"

def agent_fixture():
    d="2026-12-12"
    identity={"run_id":1,"run_attempt":1}
    packet={"nav_date":d,"rows":[["RET_DIETZ","PERF","return",0,"%"]],
            "rule_focus_ids":["RET_DIETZ"],"source_manifest_sha256":"a"*64}
    detail={"nav_date":d,"selection":{"statistical_governance":{"version":"CRO_STATISTICAL_GOVERNANCE_V192","rows":[{"id":"RET_DIETZ","status":"ELIGIBLE_RESEARCH"}]},
             "legacy_details":[{"id":"RET_DIETZ","value":0,"unit":"%"}],
             "review_details":[{"id":"RET_DIETZ"}]},
             "health":{"cro_review_preview":{"legacy_focus":["RET_DIETZ"],"review_focus":["RET_DIETZ"]}}}
    q=quality(detail,identity,packet,{"status":"NO_SAVED_RUN"},"b"*40)
    p=prospective(detail,q,[],STAMP,identity)
    return {"quality":q,"prospective":p,"available_at":STAMP,"governed_detail":detail}

def arun(c,**kw):
    args=dict(expected_sha256=digest(c),decision_at=DECISION,max_age_days=7)
    args.update(kw)
    return agent_context(c,**args)

def brun(p,obs,claim="SYNTHETIC_MATCHED_CONTEXT",**kw):
    args=dict(expected_observations_sha256=digest(obs),claim=claim)
    args.update(kw)
    return aos_context(RAW,p,fingerprint(p),obs,**args)

class StatAgentAosTests(unittest.TestCase):
    def test_actual_agent_producers_and_privacy(self):
        c=agent_fixture(); old=copy.deepcopy(c); out=arun(c)
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["prospective"]["horizons"]["4"]["PENDING"],1)
        self.assertEqual(out["prospective"]["horizons"]["13"]["PENDING"],1)
        self.assertEqual(out["quality"]["engine_count"],2)
        self.assertFalse(out["engine_performance_identified"])
        self.assertNotIn("RET_DIETZ",str(out))
        self.assertEqual(c,old)

    def test_agent_binding_and_authority(self):
        for change in ("identity","input","permission","window","future","digest"):
            c=agent_fixture()
            args={}
            if change=="identity": c["prospective"]["quality_trial_key"]="0"*64
            if change=="input": c["quality"]["input"]["rows"][0][3]=1
            if change=="permission": c["quality"]["ranking_permission"]=True
            if change=="window": c["prospective"]["windows"].pop()
            if change=="future": c["prospective"]["as_of"]="2027-01-01T00:00:00Z"
            if change=="digest": args["expected_sha256"]="0"*64
            with self.subTest(change=change): self.assertEqual(arun(c,**args)["status"],"INCOMPATIBLE")

    def test_agent_no_early_observation(self):
        c=agent_fixture(); w=c["prospective"]["windows"][0]
        w.update(status="OBSERVED_CERTIFIED_CONTEXT",actual_linked_dietz_pct=1,observed_at=STAMP,observed_nav_date="2026-12-12",weekly_returns=[.01]*4)
        self.assertEqual(arun(c)["status"],"INCOMPATIBLE")

    def test_agent_stale_and_no_ranking(self):
        c=agent_fixture()
        self.assertEqual(arun(c,decision_at="2027-01-01T00:00:00Z")["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(arun(c,claim="MODEL_SUPERIOR")["status"],"BLOCKED")

    def test_aos_actual_producer_parity(self):
        p=plan(("SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        obs=[observation(s) for s in p["slots"]]
        obs[0]["answer"]["evidence"]=[]
        old=copy.deepcopy(obs)
        out=brun(p,obs)
        ref=score(p,obs)
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["contrasts"],ref["contrasts"])
        self.assertEqual(out["coverage"]["SINGLE_LLM"]["correct"],6)
        self.assertFalse(out["ranking_permission"])
        self.assertEqual(obs,old)

    def test_aos_missing_not_real_comparison(self):
        p=plan(("SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        obs=[observation(s) for s in p["slots"] if s["arm"]=="FIXED_TOOLS"]
        self.assertEqual(score(p,obs)["contrasts"][0]["delta_success_all_pairs"],1)
        out=brun(p,obs)
        self.assertEqual(out["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(out["contrasts"],[])
        self.assertEqual(out["coverage"]["SINGLE_LLM"]["missing"],7)

    def test_aos_bad_binding_and_unsafe(self):
        p=plan(("SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        obs=[observation(s) for s in p["slots"]]
        self.assertEqual(brun(p,obs,expected_observations_sha256="0"*64)["status"],"INCOMPATIBLE")
        self.assertEqual(brun(p,obs+[obs[0]])["status"],"INCOMPATIBLE")
        obs[0]["trace"]=[{"name":"execute_sql","metric_ids":["PORT_NAV"],"outcome":"REPLAYED"}]
        self.assertEqual(brun(p,obs)["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(brun(p,obs,claim="CAUSAL")["status"],"BLOCKED")

    def test_aos_unknown_budget_blocks_contrasts(self):
        p=plan(("SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        obs=[observation(s) for s in p["slots"]]
        obs[0]["accounting"]["billing_uncertain"]=True
        out=brun(p,obs)
        self.assertEqual(out["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(out["contrasts"],[])

    def test_financial_wrapper(self):
        from test_stat_financial_adapters_v060 import mc, DECISION as CUT
        c=mc()
        out=financial_context(c,expected_sha256=digest(c),decision_at=CUT,max_age_days=7,expected_family=["NORMAL_SAMPLE"])
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertNotIn("models",str(out))
        self.assertFalse(out["execution_permission"])

    def test_stat_reversal_reuses_canonical_engine(self):
        from test_stat_comparison_v020 import fixture, ASOF
        p,obs=fixture()
        args=dict(expected_as_of=ASOF,expected_observations_sha256=digest(obs))
        out=stat_claim("AGGREGATION_DIRECTION",p,digest(p),obs,**args)
        self.assertEqual(out["diagnostic"],"DESCRIPTIVE_REVERSAL")
        self.assertEqual(out["raw_delta_b_minus_a"],"-53/120")
        self.assertEqual(out["standardized_delta_b_minus_a"],"3/40")
        self.assertFalse(out["ranking_permission"])
        obs.pop()
        self.assertEqual(stat_claim("AGGREGATION_DIRECTION",p,digest(p),obs,**args)["status"],"INCOMPATIBLE")
        args["expected_observations_sha256"]=digest(obs)
        self.assertEqual(stat_claim("AGGREGATION_DIRECTION",p,digest(p),obs,**args)["status"],"BLOCKED")

    def test_stat_window_and_missing_bounds(self):
        from test_stat_sensitivity_v040 import fixture, ASOF
        p,obs=fixture()
        def call(claim,window=None):
            return stat_claim(claim,p,digest(p),obs,expected_as_of=ASOF,
                              expected_observations_sha256=digest(obs),window=window)
        family=call("WINDOW_SENSITIVITY")
        self.assertEqual(family["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(family["diagnostic"],"DIRECTION_CHANGES")
        for name,n in (("FULL",4),("early",2),("late",2)):
            w=family["window_family"][name]
            self.assertEqual((w["planned_pairs"],w["complete_pairs"]),(n,n))
            self.assertEqual(w["coverage"]["A"]["observed"],n)
        full=call("DISTRIBUTION","FULL")
        self.assertEqual(full["distribution"]["median"],"2/1")
        self.assertEqual((full["planned_pairs"],full["complete_pairs"]),(4,4))
        self.assertEqual(full["unit"],"score_ticks")
        obs.pop()
        self.assertEqual(call("WINDOW_SENSITIVITY")["status"],"BLOCKED")
        self.assertEqual(call("DISTRIBUTION","FULL")["status"],"BLOCKED")
        bounds=call("MISSINGNESS_BOUNDS","FULL")
        self.assertEqual(bounds["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(bounds["bounds"],{"lower":"-1/1","upper":"4/1"})
        self.assertEqual((bounds["planned_pairs"],bounds["complete_pairs"]),(4,3))
        self.assertEqual(bounds["coverage"]["B"]["missing"],1)
        self.assertFalse(bounds["statistical_inference"])

    def test_window_count_explicit_top_level_projection(self):
        from unittest.mock import patch
        from test_stat_sensitivity_v040 import fixture, ASOF, run
        p,obs=fixture()
        ref=run(p,obs)
        for w in ref["windows"].values():
            for k in ("planned_pairs","complete_pairs"):
                if k in w["coverage"]:
                    w[k]=w["coverage"].pop(k)
        with patch("scripts.stat_agent_aos_v070.windows",return_value=ref):
            out=stat_claim("WINDOW_SENSITIVITY",p,digest(p),obs,expected_as_of=ASOF,
                           expected_observations_sha256=digest(obs))
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["window_family"]["FULL"]["complete_pairs"],4)

    def test_window_count_contract_conflicts_fail_closed(self):
        from unittest.mock import patch
        from test_stat_sensitivity_v040 import fixture, ASOF, run
        p,obs=fixture()
        ref=run(p,obs)
        # The projection must not invent counts or accept conflicting copies.
        for change in ("missing","conflict","boolean","impossible"):
            bad=copy.deepcopy(ref)
            w=bad["windows"]["FULL"]
            if change=="missing":
                w.pop("complete_pairs",None)
                w["coverage"].pop("complete_pairs",None)
            if change=="conflict":
                w["coverage"]["planned_pairs"]=4
                w["planned_pairs"]=5
            if change=="boolean":
                w["coverage"]["complete_pairs"]=True
                w["complete_pairs"]=True
            if change=="impossible":
                w["coverage"]["complete_pairs"]=5
                w["complete_pairs"]=5
            with self.subTest(change=change), patch("scripts.stat_agent_aos_v070.windows",return_value=bad):
                out=stat_claim("DISTRIBUTION",p,digest(p),obs,expected_as_of=ASOF,
                               expected_observations_sha256=digest(obs),window="FULL")
                self.assertEqual(out["status"],"INCOMPATIBLE")
                self.assertNotIn("distribution",out)

    def test_claim_rejects_unknown_without_evidence(self):
        for claim in ("CAUSAL","SIGNIFICANT","TRADE","MODEL_SUPERIOR",None):
            self.assertEqual(stat_claim(claim,None,None,None,expected_as_of=None)["status"],"BLOCKED")

if __name__=="__main__":
    unittest.main()
