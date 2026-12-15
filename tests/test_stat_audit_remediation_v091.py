"""Regression witnesses for independent STAT audit H01–H06, M03–M05 and L02."""
import copy
import unittest
from test_stat_comparison_v020 import fixture as binary, bind as bind_binary, run as compare
from test_stat_sensitivity_v040 import fixture as paired, bind as bind_paired, run as windows, ASOF
from test_stat_financial_adapters_v060 import mc, econ, perf, run
from test_stat_agent_aos_v070 import agent_fixture, arun, quality, prospective, STAMP, brun, plan, observation
from scripts.stat_agent_aos_v070 import stat_claim
from scripts.stat_financial_adapters_v060 import digest

class AuditRegressions(unittest.TestCase):
    def test_h03_failure_direction_and_all_failed(self):
        p,o=binary()
        p.update(direction="lower",failure_policy="FAILED_AS_ZERO",metric="synthetic_adverse_v1")
        self.assertEqual(compare(*bind_binary(p,o))["status"],"INCOMPATIBLE")
        p,o=binary()
        p["failure_policy"]="FAILED_AS_ZERO"
        for row in o:
            if row["id"].startswith("B:"):
                row.update(status="FAILED",value=None)
        self.assertEqual(compare(*bind_binary(p,o))["status"],"INSUFFICIENT_EVIDENCE")

    def test_h04_non_arithmetic_metric_identity(self):
        for name in ("SHARPE_RATIO","TWR","VAR","unknown"):
            p,o=binary();p["metric"]=name
            self.assertEqual(compare(*bind_binary(p,o))["status"],"NOT_APPLICABLE")
        for name in ("COMPOUNDED_RETURN","XIRR","ES","unknown"):
            p,o=paired();p["metric"]=name
            self.assertEqual(windows(*bind_paired(p,o))["status"],"NOT_APPLICABLE")

    def test_h05_tail_order(self):
        for field in ("es_loss","var_loss"):
            c=mc()
            c["payload"]["models"]["NORMAL_SAMPLE"]["tail"]["0.95"][field]=.9
            self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INCOMPATIBLE")
        c=mc()
        for q in c["payload"]["models"]["NORMAL_SAMPLE"]["tail"].values():
            q.update(var_loss=-.05,es_loss=-.03)
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"DESCRIPTIVE_CONTEXT")

    def test_h06_missing_trial_family(self):
        c=econ();f=c["payload"]["forward"];protocol=f["registration"]["protocol_sha256"]
        f["trial_definitions"]=[]
        self.assertEqual(run(c,expected_protocol_sha256=protocol)["status"],"INCOMPATIBLE")

    def test_h06_trial_identity_mutations(self):
        for change in ("duplicate","wrong_id","wrong_parameter"):
            c=econ();f=c["payload"]["forward"];trials=f["trial_definitions"]
            if change=="duplicate": trials[-1]=copy.deepcopy(trials[0])
            if change=="wrong_id": trials[0]["trial_id"]="0"*64
            if change=="wrong_parameter":
                spec=trials[0]["specification"];spec["parameter_sha256"]="c"*64
                trials[0]["trial_id"]=digest(spec)
            self.assertEqual(run(c,expected_protocol_sha256=f["registration"]["protocol_sha256"])["status"],"INCOMPATIBLE")

    def test_h01_governed_universe(self):
        c=agent_fixture();q=c["quality"];p=q["input"]
        focus=["ALOC_LIMIT_BREACH_COUNT","AUDT_OPEN_CASE_COUNT","OPT_CURRENT_T_ES95"]
        detail=copy.deepcopy(c["governed_detail"])
        detail["selection"]["review_details"]=[dict(id=i) for i in focus]
        detail["health"]["cro_review_preview"]["review_focus"]=focus
        identity={"run_id":q["run_id"],"run_attempt":q["run_attempt"]}
        q=quality(detail,identity,p,q["gemini"],q["commit"])
        v=prospective(detail,q,[],STAMP,identity)
        c=dict(quality=q,prospective=v,available_at=STAMP,governed_detail=detail)
        self.assertEqual(arun(c)["status"],"DESCRIPTIVE_CONTEXT")
        detail["selection"]["review_details"].pop()
        self.assertEqual(arun(c)["status"],"INCOMPATIBLE")

    def test_h02_invalid_gemini_receipt(self):
        c=agent_fixture();q=c["quality"]
        q["gemini"]={"status":"MATCHED_LEGACY_INPUT","selection":{"focus_ids":["RET_DIETZ"]}}
        q["scores"].append(dict(engine="GEMINI",scope="LEGACY_NATIVE",focus_ids=["RET_DIETZ"],
                          contract_valid=True,statistical_blocked_ids=[],statistical_gate_pass=True,policy_focus_count=0))
        q["pairs"].append(dict(left="RULE_V3",right="GEMINI",basis="EXACT_LEGACY_INPUT",overlap=1))
        self.assertEqual(arun(c)["status"],"INCOMPATIBLE")

    def test_h02_canonical_saved_gemini(self):
        c=agent_fixture();old=c["quality"];detail=c["governed_detail"]
        receipt=dict(status="MATCHED_LEGACY_INPUT",run_id="00000000-0000-4000-8000-000000000001",
                     audit_request_id="00000000-0000-4000-8000-000000000002",model="synthetic-model",source_hash="c"*64,
                     selection=dict(contract="CRO_EVIDENCE_SELECTION_V120",focus_ids=["RET_DIETZ"],decision_draft="REVIEW_ONLY",scenario_draft="NONE"))
        identity=dict(run_id=old["run_id"],run_attempt=old["run_attempt"])
        q=quality(detail,identity,old["input"],receipt,old["commit"])
        self.assertIsNotNone(q)
        c.update(quality=q,prospective=prospective(detail,q,[],STAMP,identity))
        self.assertTrue(arun(c)["quality"]["gemini_same_input_reported"])
        c["quality"]["gemini"]["audit_request_id"]="invalid"
        self.assertEqual(arun(c)["status"],"INCOMPATIBLE")

    def test_h02_mature_observation(self):
        from agent_evidence_decision_quality_v198 import sha
        c=agent_fixture();old=c["prospective"];q=c["quality"];detail=c["governed_detail"]
        now="2027-01-31T12:00:00+08:00";nav="2027-01-30"
        detail["nav_date"]=q["nav_date"]=q["input"]["nav_date"]=nav
        q["run_id"]=2;q["input_sha256"]=sha(q["input"])
        q["trial_key"]=sha(dict(commit=q["commit"],input=q["input"],gemini_run=None))
        detail["health"]["nav_research_lanes"]={"rows":[[d,.01] for d in ("2026-12-26","2027-01-02","2027-01-09","2027-01-16")]}
        p=prospective(detail,q,[dict(run_id=1,run_attempt=1,finished_at=STAMP,prospective_v199=old)],now,dict(run_id=2,run_attempt=1))
        c.update(prospective=p,available_at=now)
        w=next(x for x in p["windows"] if x["status"]=="OBSERVED_CERTIFIED_CONTEXT")
        self.assertAlmostEqual(w["actual_linked_dietz_pct"],4.060401)
        self.assertEqual(arun(c,decision_at=now)["status"],"DESCRIPTIVE_CONTEXT")
        w["actual_linked_dietz_pct"]=-999
        self.assertEqual(arun(c,decision_at=now)["status"],"INCOMPATIBLE")

    def prospective_capture(self, now, nav, panel=None, history=None, run_id=2):
        """Use canonical V198/V199 with actual dates, no live data or receipt retrieval."""
        c=agent_fixture()
        old=copy.deepcopy(c["prospective"])
        q=c["quality"]; detail=c["governed_detail"]
        detail["nav_date"]=nav
        packet=copy.deepcopy(q["input"]); packet["nav_date"]=nav
        if panel is not None:
            detail["health"]["nav_research_lanes"]={"rows":panel}
        identity=dict(run_id=run_id,run_attempt=1)
        q=quality(detail,identity,packet,q["gemini"],q["commit"])
        prior=[dict(run_id=1,run_attempt=1,finished_at=STAMP,prospective_v199=old)]
        p=prospective(detail,q,prior+(history or []),now,identity)
        return dict(quality=q,prospective=p,available_at=now,governed_detail=detail)

    def test_v093_h02_historical_future_nav_rejected(self):
        panel=[[d,.01] for d in ("2026-12-26","2027-01-02","2027-01-09","2027-01-16")]
        now="2027-01-31T12:00:00+08:00"
        c=self.prospective_capture(now,"2027-01-30",panel)
        p=c["prospective"]
        w=next(x for x in p["windows"] if x["status"]=="OBSERVED_CERTIFIED_CONTEXT")
        p["new_observations"]=[]
        w["observed_at"]="2027-01-24T12:00:00+08:00"
        self.assertEqual(arun(c,decision_at=now)["status"],"INCOMPATIBLE")

    def test_v093_h02_waiting_cannot_hide_complete_panel(self):
        from datetime import date,timedelta
        for h,now,nav in ((4,"2027-01-24T00:00:00+08:00","2027-01-23"),
                          (13,"2027-03-28T00:00:00+08:00","2027-03-27")):
            panel=[[(date(2026,12,19)+timedelta(weeks=i)).isoformat(),.01] for i in range(1,h+1)]
            c=self.prospective_capture(now,nav,panel)
            self.assertEqual(arun(c,decision_at=now)["status"],"DESCRIPTIVE_CONTEXT")
            p=c["prospective"]
            w=next(x for x in p["windows"] if x["cohort_nav_date"]=="2026-12-12" and x["horizon_weeks"]==h)
            self.assertEqual(w["status"],"OBSERVED_CERTIFIED_CONTEXT")
            p["new_observations"]=[z for z in p["new_observations"] if not (z["cohort_nav_date"]==w["cohort_nav_date"] and z["horizon_weeks"]==h)]
            w.update(status="MATURE_WAITING_CERTIFIED_PANEL",actual_linked_dietz_pct=None)
            for key in ("observed_at","observed_nav_date","weekly_returns"):
                w.pop(key)
            self.assertEqual(arun(c,decision_at=now)["status"],"INCOMPATIBLE")
            incomplete=self.prospective_capture(now,nav,panel[:-1])
            out=arun(incomplete,decision_at=now)
            self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
            self.assertEqual(out["prospective"]["horizons"][str(h)]["MATURE_WAITING_CERTIFIED_PANEL"],1)

    def test_v093_h02_legitimate_waiting_and_sealed_history(self):
        panel=[[d,.01] for d in ("2026-12-26","2027-01-02","2027-01-09","2027-01-16")]
        boundary="2027-01-24T00:00:00+08:00"
        for incomplete in (None,panel[:-1]):
            c=self.prospective_capture(boundary,"2027-01-23",incomplete)
            x=arun(c,decision_at=boundary)
            self.assertEqual(x["status"],"DESCRIPTIVE_CONTEXT")
            self.assertEqual(x["prospective"]["horizons"]["4"]["MATURE_WAITING_CERTIFIED_PANEL"],1)
            self.assertEqual(x["prospective"]["horizons"]["13"]["PENDING"],2)
        # An authentic synthetic producer history: later panel need not retain old rows.
        first=self.prospective_capture(boundary,"2027-01-23",panel)
        hist=[dict(run_id=2,run_attempt=1,finished_at=boundary,prospective_v199=first["prospective"])]
        now="2027-01-31T12:00:00+08:00"
        c=self.prospective_capture(now,"2027-01-30",None,hist,run_id=3)
        x=arun(c,decision_at=now)
        self.assertEqual(x["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(x["prospective"]["horizons"]["4"]["OBSERVED_CERTIFIED_CONTEXT"],1)
        self.assertFalse(x["source_authenticated"])

    def test_v093_h02_same_day_nav_historical_boundary(self):
        panel=[[d,.01] for d in ("2026-12-26","2027-01-02","2027-01-09","2027-01-16")]
        first_stamp="2027-01-30T12:00:00+08:00"
        first=self.prospective_capture(first_stamp,"2027-01-30",panel)
        self.assertEqual(arun(first,decision_at=first_stamp)["status"],"DESCRIPTIVE_CONTEXT")
        hist=[dict(run_id=2,run_attempt=1,finished_at=first_stamp,prospective_v199=first["prospective"])]
        now="2027-02-06T12:00:00+08:00"
        c=self.prospective_capture(now,"2027-02-06",None,hist,run_id=3)
        self.assertEqual(arun(c,decision_at=now)["prospective"]["horizons"]["4"]["OBSERVED_CERTIFIED_CONTEXT"],1)

    def test_v095_f01_unique_weekly_panel(self):
        dates=("2026-12-26","2027-01-02","2027-01-09","2027-01-16")
        panel=[[d,.01] for d in dates]
        now="2027-01-24T00:00:00+08:00"
        good=self.prospective_capture(now,"2027-01-23",panel)
        self.assertAlmostEqual(good["prospective"]["new_observations"][0]["actual_linked_dietz_pct"],4.060401)
        self.assertEqual(arun(good,decision_at=now)["status"],"DESCRIPTIVE_CONTEXT")
        # Producer still computes last-row-wins for a contradictory capture;
        # STAT must refuse both orderings and identical duplicate observations.
        for bad in (panel+[[dates[0],.50]], [[dates[0],.50]]+panel,
                    panel+[[dates[0],.01]], panel+[["2027-01-17",.01]],
                    panel+[["2027-01-30",.01]]):
            with self.subTest(panel=bad):
                c=self.prospective_capture(now,"2027-01-23",bad)
                self.assertEqual(arun(c,decision_at=now)["status"],"INCOMPATIBLE")
        # Legitimate missing week remains waiting rather than incompatible.
        c=self.prospective_capture(now,"2027-01-23",panel[:-1])
        self.assertEqual(arun(c,decision_at=now)["prospective"]["horizons"]["4"]["MATURE_WAITING_CERTIFIED_PANEL"],1)

    def test_v093_m03_unknown_basis_explicitly_blocks_comparison(self):
        c=perf()
        x=run(c,expected_family=["a","b"],expected_initial_weights_sha256=digest(c["payload"]["initial_weights"]))
        self.assertEqual(x["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(x["context"]["comparison"],c["payload"]["comparison"])
        self.assertEqual(x["context"]["comparison_basis_status"],"UNVERIFIED_PRODUCER_CONTEXT_ONLY")
        self.assertFalse(x["cross_basis_comparison_permission"])
        # A caller-provided extension cannot manufacture verified lane or cost authority.
        c["payload"].update(currency="TWD",cost_basis="NET",hold_coverage=1,comparison_basis_status="VERIFIED",cross_basis_comparison_permission=True)
        x=run(c,expected_family=["a","b"])
        self.assertFalse(x["cross_basis_comparison_permission"])
        self.assertEqual(x["context"]["currency"],"NOT_ATTESTED_BY_MATCHED_SUMMARY")
        from scripts.stat_agent_aos_v070 import financial_context
        x=financial_context(c,expected_family=["a","b"],expected_sha256=digest(c),
                            decision_at="2027-01-03T00:00:00Z",max_age_days=7)
        self.assertFalse(x["cross_basis_comparison_permission"])

    def test_m03_negative_weights(self):
        c=perf();c["payload"]["initial_weights"]={"synthetic":-8}
        self.assertEqual(run(c,expected_family=["a","b"])["status"],"INCOMPATIBLE")

    def test_m03_weight_identity(self):
        c=perf();h=digest(c["payload"]["initial_weights"])
        x=run(c,expected_family=["a","b"],expected_initial_weights_sha256=h)
        self.assertEqual(x["context"]["initial_weights_binding"],"CALLER_DIGEST_MATCH")
        self.assertEqual(x["context"]["hold_coverage"],"UNKNOWN")
        self.assertEqual(run(c,expected_family=["a","b"],expected_initial_weights_sha256="0"*64)["status"],"INCOMPATIBLE")

    def test_m04_fact_context(self):
        p,o=paired()
        x=stat_claim("DISTRIBUTION",p,digest(p),o,expected_as_of=ASOF,expected_observations_sha256=digest(o),window="FULL")
        self.assertEqual(x["metric"],p["metric"])
        self.assertEqual(x["unit"],p["unit"])
        self.assertEqual(x["window"],"FULL")
        self.assertEqual(x["plan_sha256"],digest(p))
        self.assertEqual(x["coverage"]["A"]["observed"],4)

    def test_m05_large_extension(self):
        c=mc();c["payload"]["unused_note"]="x"*1000000
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INCOMPATIBLE")

    def test_l03_check_does_not_write_status(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess,sys,shutil
        with TemporaryDirectory() as d:
            root=Path(d); (root/"scripts").mkdir()
            script=root/"scripts/build_frontend_bundle.py"
            shutil.copyfile(Path(__file__).resolve().parents[1]/"scripts/build_frontend_bundle.py",script)
            (root/"assets/js/src").mkdir(parents=True)
            for file in ("assets/js/src/app.bundle.source.js","assets/js/app.bundle.js"):
                (root/file).write_text("const sample=1;\\n")
            args=[sys.executable,str(script),"--check","--skip-node-check"]
            subprocess.run(args,check=True,capture_output=True)
            self.assertFalse((root/"data").exists())
            subprocess.run(args+["--write-status"],check=True,capture_output=True)
            self.assertTrue((root/"data/repo_architecture/frontend_build_status_latest.json").is_file())
            (root/"assets/js/app.bundle.js").write_text("const sample=2;\\n")
            bad=subprocess.run(args,capture_output=True)
            self.assertNotEqual(bad.returncode,0)
            self.assertEqual((root/"assets/js/app.bundle.js").read_text(),"const sample=2;\\n")

    def test_l02_completion_counts(self):
        p=plan(("SINGLE_LLM","FIXED_TOOLS"),repeats=1)
        o=[observation(s) for s in p["slots"]]
        x=brun(p,o)
        self.assertEqual(x["coverage"]["SINGLE_LLM"]["completed"],7)

if __name__=="__main__":
    unittest.main()
