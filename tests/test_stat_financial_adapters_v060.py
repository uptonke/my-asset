import copy
import unittest
from scripts.stat_financial_adapters_v060 import adapt, digest, METHODS, OPT_FAMILY

DATE = "2027-01-01"
AVAILABLE = "2027-01-02T00:00:00Z"
DECISION = "2027-01-03T00:00:00Z"
SHA = "a"*64
ECON_SPEC = {"protocol":"ECON_PANEL_FORWARD_48_V1","start":"2026-12-19","signal_weeks":48,"followup_weeks":12,
             "models":["ZERO","TRAIN_MEAN","POOLED_OLS","ENTITY_FE","FAMA_MACBETH"],"horizons":[1,4,12],
             "baseline":"TRAIN_MEAN","loss":"MSE","min_assets":10,"missing_policy":"NO_BACKFILL_NO_FAVORABLE_SUBSET",
             "freeze_sha256":SHA,"implementation_sha256":"b"*64,"research_only":True,"inference_permission":False}
ECON_SHA = digest(ECON_SPEC)

def capture(module, payload):
    return dict(module=module, as_of=DATE, available_at=AVAILABLE, payload=payload)

def run(c, **kw):
    args=dict(expected_sha256=digest(c), decision_at=DECISION, max_age_days=7)
    args.update(kw)
    return adapt(c, **args)

def perf():
    row=dict(net_return_pct=0, max_drawdown_pct=-5, annualized_vol_pct=2)
    branches={k:dict(status="RESEARCH_ONLY", start="2026-12-18", end=DATE,
                     evaluation_weeks=2, planned_weeks=2, excluded_after_common_weeks=0,
                     stop_reason=None) for k in ("a","b")}
    return capture("PERF",dict(status="RESEARCH_ONLY",start="2026-12-18",end=DATE,
                 evaluation_weeks=2,branches=branches,initial_weights={"synthetic":1.0},
                 comparison={k:{m:dict(row) for m in METHODS} for k in branches}))

def mc():
    model=dict(status="RESEARCH_ONLY",tail={k:dict(var_loss=.1,es_loss=.2,expected_tail_count=1000*(1-float(k))) for k in ("0.95","0.975","0.99")},
               terminal_return_quantiles={"0.05":-.1,"0.5":0,"0.95":.3},
               max_drawdown_quantiles={"0.5":.1,"0.95":.2,"0.99":.3},loss_probability=.4)
    return capture("MC",dict(version="MC 2.4",status="RESEARCH_ONLY",execution_permission=False,
                   trade_signal_enabled=False,input_sha256=SHA,as_of=DATE,sample_weeks=104,minimum_weeks=104,
                   horizon_weeks=13,simulation_count=1000,basis="TWD_SIMPLE_INPUT_LOG_ASSET_PATH_WEEKLY_CONSTANT_WEIGHT_ZERO_CASH_RETURN",
                   models={"NORMAL_SAMPLE":model}))

def opt():
    metrics=dict(net_cumulative=0,annualized_vol=.2,sharpe_zero_cash=None,
                 max_drawdown_weekly=.1,total_turnover=.3,cost_initial_nav=.001)
    return capture("OPT",dict(version="MC OPT 2.0.10b.4",status="DESCRIPTIVE_ONLY",research_only=True,
                   execution_permission=False,common_weeks=26,start="2026-07-10",end=DATE,
                   rows=[dict(strategy=s,penalty=p,failure=None,metrics=dict(metrics)) for s,p in sorted(OPT_FAMILY,key=str)]))

def econ():
    from datetime import date,timedelta
    first=date(2026,12,19)
    horizons=[]
    for h in (1,4,12):
        rows=[dict(origin=(first+timedelta(weeks=i)).isoformat(),
                   target=(first+timedelta(weeks=i+h)).isoformat(),
                   status="MISSING_SIGNAL_FINAL" if i<2 else "PENDING",asset_count=0,losses=None) for i in range(48)]
        horizons.append(dict(horizon=h,scheduled=48,counts={"PENDING":46,"MISSING_SIGNAL_FINAL":2},origins=rows))
    archive=[dict(origin=(first+timedelta(weeks=i)).isoformat(),phase="SIGNAL" if i<48 else "FOLLOWUP",status="MISSING_FINAL" if i<2 else "PENDING",source_payload_sha256=None,recorded_at=None) for i in range(60)]
    definitions=[]
    for h in (1,4,12):
        for name in ECON_SPEC["models"]:
            spec=dict(protocol_sha256=ECON_SHA,model=name,horizon=h,parameter_sha256=digest(name))
            definitions.append(dict(trial_id=digest(spec),specification=spec))
    return capture("ECON",dict(version="ECON_1.7.13.1-1.7.13.7",status="READINESS_DIAGNOSTIC",
        inference_permission=False,formal_confirmation=False,forward=dict(
        registration={"protocol_sha256":ECON_SHA,"spec":copy.deepcopy(ECON_SPEC),"registered_at":"2026-12-13T12:00:00Z"},as_of="2027-01-01T12:00:00Z",horizons=horizons,trial_definitions=definitions,weeks=archive,scheduled_archive_weeks=60,admission="BLOCKED_MISSING_MATURE_EVIDENCE",
        complete_loss_family=False,full_followup_elapsed=False,inference_permission=False)))

class AdapterTests(unittest.TestCase):
    def test_perf_parity_and_partial(self):
        c=perf(); original=copy.deepcopy(c)
        out=run(c,expected_family=["a","b"])
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["context"]["comparison"],c["payload"]["comparison"])
        self.assertEqual(c,original)
        c["payload"]["branches"]["a"].update(planned_weeks=3,stop_reason="FAILED")
        c["payload"]["status"]="PARTIAL_RESEARCH_ONLY"
        self.assertEqual(run(c,expected_family=["a","b"])["status"],"INSUFFICIENT_EVIDENCE")

    def test_perf_family_and_calendar(self):
        c=perf()
        self.assertEqual(run(c,expected_family=["a","b","c"])["status"],"INSUFFICIENT_EVIDENCE")
        c["payload"]["evaluation_weeks"]=3
        self.assertEqual(run(c,expected_family=["a","b"])["status"],"INCOMPATIBLE")

    def test_mc_exact_metrics_no_pooling(self):
        c=mc(); out=run(c,expected_family=["NORMAL_SAMPLE"])
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["context"]["models"],c["payload"]["models"])
        self.assertFalse(out["inference_permission"])
        self.assertFalse(out["pooling_permission"])
        self.assertFalse(out["execution_permission"])
        c["payload"]["models"]["NORMAL_SAMPLE"]["tail"]["0.95"]["expected_tail_count"]=1
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INCOMPATIBLE")

    def test_mc_missing_and_order(self):
        c=mc()
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE","GARCH_T"])["status"],"INSUFFICIENT_EVIDENCE")
        c["payload"]["models"]["NORMAL_SAMPLE"]["terminal_return_quantiles"]["0.5"]=1
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INCOMPATIBLE")
        c=mc(); c["payload"]["models"]["NORMAL_SAMPLE"]={"status":"UNAVAILABLE","reason":"synthetic"}
        c["payload"]["status"]="PARTIAL_RESEARCH"
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INSUFFICIENT_EVIDENCE")

    def test_opt_parity_failure_and_duplicate(self):
        c=opt();out=run(c)
        self.assertEqual(out["status"],"DESCRIPTIVE_CONTEXT")
        self.assertEqual(out["context"]["rows"],c["payload"]["rows"])
        self.assertIsNone(out["context"]["rows"][0]["metrics"]["sharpe_zero_cash"])
        c["payload"]["rows"][0]["failure"]={"reason":"synthetic"}
        c["payload"]["status"]="PARTIAL_RESEARCH"
        self.assertEqual(run(c)["status"],"INSUFFICIENT_EVIDENCE")
        c["payload"]["rows"].append(copy.deepcopy(c["payload"]["rows"][0]))
        self.assertEqual(run(c)["status"],"INCOMPATIBLE")

    def test_econ_pending_and_counts(self):
        c=econ();out=run(c,expected_protocol_sha256=ECON_SHA)
        self.assertEqual(out["status"],"INSUFFICIENT_EVIDENCE")
        self.assertEqual(out["context"]["horizons"][0]["counts"],{"PENDING":46,"MISSING_SIGNAL_FINAL":2})
        self.assertNotIn("origins",out["context"]["horizons"][0])
        c["payload"]["forward"]["horizons"][0]["counts"]={"PENDING":47}
        self.assertEqual(run(c,expected_protocol_sha256=ECON_SHA)["status"],"INCOMPATIBLE")

    def test_econ_archive_and_protocol(self):
        c=econ(); self.assertEqual(run(c,expected_protocol_sha256="b"*64)["status"],"INCOMPATIBLE")
        c["payload"]["forward"]["weeks"][0]["status"]="PENDING"
        self.assertEqual(run(c,expected_protocol_sha256=ECON_SHA)["status"],"INCOMPATIBLE")
        c=econ(); c["payload"]["forward"]["weeks"].pop()
        self.assertEqual(run(c,expected_protocol_sha256=ECON_SHA)["status"],"INCOMPATIBLE")

    def test_binding_and_staleness(self):
        c=mc()
        for kw in (dict(expected_sha256="0"*64),dict(decision_at="2027-01-01T00:00:00Z"),
                   dict(max_age_days=0),dict(max_age_days=True)):
            self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"],**kw)["status"],"INCOMPATIBLE")
        c["available_at"]="2027-01-01T00:00:00Z"
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"],max_age_days=1)["status"],"INSUFFICIENT_EVIDENCE")

    def test_permission_and_null(self):
        c=mc();c["payload"]["execution_permission"]=True
        self.assertEqual(run(c,expected_family=["NORMAL_SAMPLE"])["status"],"INCOMPATIBLE")
        c=perf();c["payload"]["comparison"]["a"]["buy_hold"]["net_return_pct"]=None
        self.assertEqual(run(c,expected_family=["a","b"])["status"],"INSUFFICIENT_EVIDENCE")
        c=perf();c["payload"]["comparison"]["a"]["buy_hold"]["net_return_pct"]=True
        self.assertEqual(run(c,expected_family=["a","b"])["status"],"INCOMPATIBLE")

if __name__=="__main__":
    unittest.main()
