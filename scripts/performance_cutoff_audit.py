"""AUDT 4.9.5–8: validated endpoint P&L and source regression, no ledger writes."""
import math
import pandas as pd
from performance_actual_reconciliation import endpoint

FLAGS={"research_only":True,"execution_permission":False,"formal_attribution_permission":False}
TOL=.02

def cutoff_audit(nav,tx,categories,market,pit,reconciliation,valuation,window_pnl,close):
    loc=reconciliation.get("residual_localization",{})
    endpoints={e["date"]:e for e in loc.get("endpoints",[])}
    verified={e["date"]:e for e in valuation.get("endpoints",[]) if e.get("replay_status")=="ALIGNED_RESEARCH_ONLY"}
    snapshots={e["date"]:e["status"] for e in pit.get("snapshots",[])}
    results=[]
    for pair in valuation.get("pairs",[]):
        s,e=pair["start"],pair["end"]
        a,b=pd.Timestamp(s),pd.Timestamp(e)
        r={"start":s,"end":e,"status":"NOT_COMPARABLE"}
        results.append(r)
        if pair.get("status")!="RECONCILED_RESEARCH_ONLY" or s not in verified or e not in verified:continue
        marks={}
        for d,k in ((a,s),(b,e)):
            for z in verified[k]["rows"]:
                marks.setdefault(z["ticker"],{})[d]=(z["aligned_price"],z["aligned_fx"])
        # Do not mark an end-date trade using an earlier final quote.
        end_traded={x["ticker"] for x in tx if x["date"]==b and x["qty"]!=0}
        if any(z["ticker"] in end_traded and pd.Timestamp(z["captured_quote_date"])<b for z in verified[e]["rows"]):
            r["status"]="END_DATE_TRADE_TIMING_UNVERIFIED";continue
        w=window_pnl(nav,tx,categories,market,a,b,endpoint_quotes=marks)
        replay=pair.get("replay",{})
        expected=replay.get("after_residual_twd")
        if w["missing"] or expected is None:
            r.update(status="INCOMPLETE",missing=w["missing"]);continue
        error=w["unexplained_twd"]-expected
        r.update(status="RECONCILED_RESEARCH_ONLY" if abs(error)<=TOL else "IDENTITY_FAIL",
                 baseline_residual_twd=pair["baseline_residual_twd"],aligned_residual_twd=w["unexplained_twd"],
                 replay_identity_error_twd=error,materiality_twd=max(10.,nav[a]*.001),
                 material=abs(w["unexplained_twd"])>max(10.,nav[a]*.001),pnl=w)
    legacy=[]
    for d in sorted(nav):
        k=str(d.date())
        if snapshots.get(k)!="LEGACY":continue
        old=endpoints.get(k,{})
        r={"date":k,"scenario_cutoff":str((d-pd.Timedelta(days=1)).date()),"status":"INCOMPLETE"}
        legacy.append(r)
        if old.get("complete_endpoint_gap_twd") is None:continue
        scenario=endpoint(nav,tx,categories,market,d,close,valuation_date=d-pd.Timedelta(days=1))
        if scenario["complete_endpoint_gap_twd"] is None:
            r["missing"]=scenario["missing"];continue
        r.update(status="HYPOTHETICAL_RESEARCH_ONLY",baseline_gap_twd=old["complete_endpoint_gap_twd"],
                 scenario_gap_twd=scenario["complete_endpoint_gap_twd"],
                 gap_change_twd=scenario["complete_endpoint_gap_twd"]-old["complete_endpoint_gap_twd"])
    by={r["date"]:r for r in legacy if r["status"]=="HYPOTHETICAL_RESEARCH_ONLY"}
    sensitivity=[]
    for a,b in zip(sorted(nav)[:-1],sorted(nav)[1:]):
        s,e=str(a.date()),str(b.date())
        if s not in by or e not in by:continue
        x,y=by[s],by[e]
        before=y["baseline_gap_twd"]-x["baseline_gap_twd"]
        after=y["scenario_gap_twd"]-x["scenario_gap_twd"]
        sensitivity.append({"start":s,"end":e,"baseline_residual_twd":before,"scenario_residual_twd":after,
                            "absolute_residual_reduction_twd":abs(before)-abs(after)})
    return {"version":"v4.9.5–6",**FLAGS,"status":"RESEARCH_ONLY","validated_pair_pnl":results,
            "legacy_endpoints":legacy,"legacy_adjacent_sensitivity":sensitivity,
            "notes":["Validated capture dates affect only endpoint P&L; trade-date marks and cash flows unchanged. Baseline P&L remains separately available.",
                     "Legacy scenario changes valuation dates only, not inventory or cash. Prior-calendar-day marks are hypothetical, not certified original dates. No selection by residual."]}

def metrics(audit,reconciliation,gate):
    windows=audit.get("windows",{})
    loc=reconciliation.get("residual_localization",{})
    risk=audit.get("modules",{}).get("risk",{})
    return {"benchmark_eligible":gate.get("eligible_intervals"),"screen_pass":gate.get("screen_pass_intervals"),
            "complete_pnl_intervals":loc.get("complete_intervals"),
            "missing_fund_tickers":sorted({t for w in windows.values() for t in w.get("missing_tickers",[])}),
            "lookthrough_unmapped_pct":risk.get("lookthrough_unmapped_pct")}

def source_guard(previous,fingerprint,nav,audit,reconciliation,gate,historical,market,risk):
    from performance_fund_recovery import recovery_report
    current=metrics(audit,reconciliation,gate)
    prior_audit=previous.get("actual_portfolio_audit") or {}
    prev_guard=prior_audit.get("source_quality_guard") or {}
    same=(previous.get("production_diagnostics") or {}).get("source_fingerprint")==fingerprint and previous.get("nav_as_of")==str(max(nav).date())
    baseline=metrics(prior_audit,previous.get("actual_portfolio_reconciliation") or {},previous.get("attribution_quality_gate") or {})
    if same and prev_guard.get("status")=="SOURCE_REGRESSION" and prev_guard.get("baseline"):
        baseline=prev_guard["baseline"]
    regressions=[]
    if same:
        for k in ("benchmark_eligible","complete_pnl_intervals"):
            if isinstance(baseline.get(k),int) and (current.get(k) is None or current[k]<baseline[k]):
                regressions.append(k)
        if set(current["missing_fund_tickers"])-set(baseline["missing_fund_tickers"]):regressions.append("new_missing_assets")
        old,new=baseline["lookthrough_unmapped_pct"],current["lookthrough_unmapped_pct"]
        if old is not None and (new is None or new>old+1e-6):regressions.append("lookthrough_coverage")
    # New source problems are visible even without a comparable previous run.
    alerts=[]
    if historical.get("status")=="BENCHMARK_UNAVAILABLE":alerts.append("BENCHMARK_UNAVAILABLE")
    if current["missing_fund_tickers"]:alerts.append("MISSING_ASSET_PNL")
    lt=risk.get("combined_lookthrough") or {}
    return {"version":"v4.9.7–8",**FLAGS,"status":"SOURCE_REGRESSION" if regressions else "SOURCE_ALERT" if alerts else "NO_DETECTED_REGRESSION" if same else "NO_MATCHED_BASELINE",
            "matched_ledger_nav_policy":same,"baseline":baseline if same else None,"current":current,
            "regressions":regressions,"alerts":alerts,"benchmark_status":historical.get("status"),"benchmark_reason":historical.get("reason"),
            "fund_recovery":recovery_report(market),"lookthrough_unmapped":lt.get("unmapped",[]),
            "source_promotion_allowed":False,
            "notes":["Same stored ledger, NAV and policy only; live source observations may differ. Screen pass counts are descriptive, not source evidence.",
                     "Report publication remains diagnostic. Never carry old values forward or promote degraded data."]}

