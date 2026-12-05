"""Independent fixed-origin covariance experiments and cash root-cause audit.

No change to prior panels, model paths, NAV estimates or permission gates.
"""
from collections import Counter, defaultdict
import math
import numpy as np
from econometrics_historical_research import FLAGS, EPS
from econometrics_advanced_volatility import (TRAIN, NAMES, evaluate_series,
    build_covariance, positive)
from econometrics_walkforward import valid_return

def _eligible_assets(panel):
    return {a["asset_id"]:a for a in panel["assets"] if a["kind"]=="asset"
            and a.get("bucket") in ("global_equity","taiwan_equity")
            and not a.get("fund") and a.get("identity_status")=="VERIFIED_PROVIDER_ID"}

def _series(panel,assets):
    k=panel["columns"].index("twd_total_return_proxy")
    by=defaultdict(dict)
    for r in panel["rows"]:
        if r[0] in assets:by[r[0]][r[1]]=r[k]
    return {a:[by[a].get(d) for d in panel["timestamps"]] for a in assets}

def _summary(cov,dates):
    return {"status":cov["status"],"asset_ids":cov["asset_ids"],"reason":cov["reason"],
            "target_start":dates[0] if dates else None,"target_end":dates[-1] if dates else None,
            "scheduled_targets":len(dates),"candidates":[
              {"name":c["name"],"status":c["status"],"valid_targets":c["valid_targets"],
               "metrics":c["metrics"],"reason":c["reason"],"minimum_eigenvalue":c["minimum_eigenvalue"]}
              for c in cov["candidates"]]}

def _experiment(panel,assets,values,anchor,name,required=None,prior=None):
    dates=panel["timestamps"];targets=dates[anchor:]
    requested=sorted(assets if required is None else required)
    ids=[];excluded=[]
    for a in requested:
        train=values.get(a,[])[anchor-TRAIN:anchor] if anchor>=TRAIN else []
        if len(train)!=TRAIN or not all(valid_return(v) for v in train):
            excluded.append({"asset_id":a,"reason":"MISSING_INITIAL_104_WEEK_TRAIN"});continue
        ids.append(a)
    out={"name":name,"requested_asset_count":len(requested),"eligible_asset_ids":ids,
         "excluded_assets":excluded,"train_start":dates[anchor-TRAIN] if anchor>=TRAIN else None,
         "train_end":dates[anchor-1] if anchor>=TRAIN else None,"target_start":targets[0] if targets else None,
         "target_end":targets[-1] if targets else None,"scheduled_targets":len(targets),
         "status":"INSUFFICIENT_DATA","reason":None,"initial_fits":{},"candidates":[]}
    if required is not None and excluded:
        out["reason"]="ORIGINAL_COHORT_NOT_FULLY_ELIGIBLE";return out
    if len(ids)<2 or not targets:
        out["reason"]="INSUFFICIENT_INITIAL_COHORT";return out
    rows={};series={}
    for a in ids:
        initial=None if prior is None else prior["initial_fits"][a]
        r=evaluate_series(values[a],dates,anchor,initial)
        rows[a]=r
        series[a]=({"series":"twd_total_simple_return_proxy"},values[a])
        out["initial_fits"][a]={c["name"]:c["initial_fit"] for c in r["candidates"] if c["name"].startswith("GARCH")}
    cov=build_covariance(panel,series,rows,anchor)
    out.update(status=cov["status"],reason=cov["reason"])
    for j,c in enumerate(cov["candidates"]):
        bad_actual=[d for i,d in enumerate(targets) if any(not valid_return(values[a][anchor+i]) for a in ids)]
        failures=[{"asset_id":a,"reason":rows[a]["candidates"][j]["initial_fit"]["reason"]}
                  for a in ids if rows[a]["candidates"][j]["initial_fit"] is not None
                  and rows[a]["candidates"][j]["initial_fit"]["reason"] is not None]
        bad_variance=[d for i,d in enumerate(targets) if not positive(c["portfolio_variance_pp2"][i])]
        first=sorted(set(bad_actual)|set(bad_variance))
        out["candidates"].append({"name":c["name"],"status":c["status"],"valid_targets":c["valid_targets"],
            "metrics":c["metrics"],"minimum_eigenvalue":c["minimum_eigenvalue"],"reason":c["reason"],
            "initial_fit_failures":failures,"missing_realized_weeks":len(bad_actual),
            "missing_portfolio_variance_weeks":len(bad_variance),"first_failed_target":first[0] if first else None})
    return out

def extended_covariance(history,advanced,prior=None):
    original=_summary(advanced["covariance"],advanced["target_dates"])
    result={"version":"1.3.7.2",**FLAGS,"status":"UNAVAILABLE","original":original,"experiments":[],
            "notes":["Original fixed cohort and results retained. Extended experiments use fixed calendar origins, 104 contiguous prior weekly returns and equal weights.",
              "EARLIEST and MIDPOINT are separate fixed-origin experiments; their target windows overlap and cohorts may differ. No cross-cohort ranking.",
              "ORIGINAL_MATCH uses original cohort and target dates, and blocks if any original asset lacks its training window. Not a new independent holdout.",
              "GARCH initial fits fixed; gaps stop recursion. No later inclusion, future completeness selection, imputation, covariance repair or live forecasts. Full-target metrics only."]}
    p=history["panel"]
    if p is None:return result
    assets=_eligible_assets(p);values=_series(p,assets);dates=p["timestamps"]
    plans=[("EARLIEST",TRAIN+1,None),("MIDPOINT",len(dates)//2,None)]
    if original["target_start"] in dates:
        i=dates.index(original["target_start"])
        if dates[i:]==advanced["target_dates"] and original["asset_ids"]:
            plans.append(("ORIGINAL_MATCH",i,original["asset_ids"]))
    previous={e["name"]:e for e in prior["experiments"]} if prior is not None else {}
    for name,anchor,required in plans:
        e=_experiment(p,assets,values,anchor,name,required,previous.get(name))
        result["experiments"].append(e)
    result["status"]="RESEARCH_ONLY" if any(e["status"]=="RESEARCH_ONLY" for e in result["experiments"]) else "PARTIAL"
    return result

def _episode(rows,events,offset,recovery):
    first,last=rows[0],rows[-1]
    ev=[e for e in events if first["date"]<=e["date"]<=last["date"]]
    by=defaultdict(list)
    for e in ev:by[e["type"]].append(e["amount_twd"])
    peak=max(rows,key=lambda r:r["deficit_twd"])
    return {"start":first["date"],"end":last["date"],"days":len(rows),"recovered_on":recovery,
            "start_implied_cash_twd":first["closing_implied_cash_twd"],"end_implied_cash_twd":last["closing_implied_cash_twd"],
            "peak_deficit_twd":peak["deficit_twd"],"peak_date":peak["date"],
            "raw_negative_days":sum(r["ledger_closing_twd"] < -EPS for r in rows),
            "start_raw_cash_twd":first["ledger_closing_twd"],"end_raw_cash_twd":last["ledger_closing_twd"],
            "flow_totals_twd":{k:math.fsum(v) for k,v in sorted(by.items())},
            "trigger_events":[e for e in ev if e["date"]==first["date"]]}

def capture_mark_evidence(captured):
    out=[]
    for d,c in sorted(captured.items()):
        if c.get("cash_twd") is None or c.get("nav") is None or not isinstance(c.get("holdings"),dict):continue
        out.append({"date":d,"captured_nav_twd":float(c["nav"]),"captured_cash_twd":float(c["cash_twd"]),
                    "captured_invested_twd":math.fsum(float(h["market_value_twd"]) for h in c["holdings"].values()),
                    "capture_mode":c.get("capture_mode"),"cutoff_date":c.get("cutoff_date"),
                    "fallback_count":int(c.get("fallback_count",0))})
    return out

def cash_root_audit(cash,evidence):
    rows=cash["rows"];events=cash["evidence"]["events"];offset=cash["opening_cash_offset_twd"]
    episodes=[];active=[]
    for r in rows:
        if r["closing_implied_cash_twd"] is not None and r["closing_implied_cash_twd"] < -EPS:active.append(r)
        elif active:
            episodes.append(_episode(active,events,offset,r["date"]));active=[]
    if active:episodes.append(_episode(active,events,offset,None))
    post=[r for r in rows if r["closing_implied_cash_twd"] is not None]
    raw_neg=[r for r in post if r["ledger_closing_twd"] < -EPS]
    caps={r["date"]:r for r in evidence};daily={r["date"]:r for r in rows};checks=[]
    for r in cash["snapshot_checks"]:
        d=r["date"];raw=daily[d]["ledger_closing_twd"];implied=r["ledger_implied_cash_twd"]
        clamp=max(0.,raw)-raw;candidate=r["nav_implied_cash_twd"]-max(0.,raw)
        cap=caps.get(d);decomp=None
        if cap is not None and implied is not None:
            rounding=r["recorded_nav_twd"]-cap["captured_nav_twd"]
            mark_delta=cap["captured_invested_twd"]-r["marked_assets_twd"]
            cash_delta=max(0.,cap["captured_cash_twd"])-implied
            cap_identity=cap["captured_nav_twd"]-cap["captured_invested_twd"]-max(0.,cap["captured_cash_twd"])
            decomp={"rounding_twd":rounding,"captured_vs_eod_assets_twd":mark_delta,"captured_cash_vs_implied_twd":cash_delta,
                    "captured_nav_identity_error_twd":cap_identity,
                    "decomposition_error_twd":r["cash_residual_twd"]-rounding-mark_delta-cash_delta-cap_identity}
        checks.append({"date":d,"cash_residual_twd":r["cash_residual_twd"],"raw_ledger_cash_twd":raw,
                       "raw_cash_clamp_amount_twd":clamp,"residual_after_raw_cash_floor_twd":candidate,
                       "implied_offset_component_twd":-offset if implied is not None else None,
                       "counterfactual_identity_error_twd":r["cash_residual_twd"]-(candidate+clamp-offset) if implied is not None else None,
                       "capture":cap,"capture_decomposition":decomp,"same_date_events":r["same_date_ledger_events"]})
    ranked=sorted((r for r in checks if r["cash_residual_twd"] is not None and r["date"]!=cash["anchor_date"]),
                  key=lambda r:(-abs(r["cash_residual_twd"]),r["date"]))
    return {"version":"1.0.11.2",**FLAGS,"status":"RESEARCH_ONLY" if post else "PARTIAL","root_cause_verified":False,
            "anchor_date":cash["anchor_date"],"offset_twd":offset,"negative_cash_episodes":episodes,
            "post_anchor_days":len(post),"zero_offset_negative_days":len(raw_neg),
            "zero_offset_max_deficit_twd":max((-r["ledger_closing_twd"] for r in raw_neg),default=0.) if post else None,
            "offset_only_negative_days":sum(r["closing_implied_cash_twd"] < -EPS and r["ledger_closing_twd"]>=-EPS for r in post),
            "snapshot_checks":checks,"largest_residuals":ranked[:5],"capture_evidence":evidence,
            "notes":["Zero-offset and raw cash floor are counterfactual diagnostics only; not replacement NAV or cash repair.",
              "Existing validated capture contract uses invested value plus max(0, ledger cash); legacy snapshot calculation is not established by this contract.",
              "For available validated captures, decompose recorded NAV residual into rounding, captured vs reconstructed market value, and captured floor cash vs implied cash, with explicit identity errors.",
              "No independent bank cash, native fill conversion or settlement records; no conclusion of missing deposits or actual borrowing. Date-level flows do not establish intraday order."]}
def validate_root_experiments(report):
    e=report["extended_covariance_revalidation"];c=report["cash_root_cause_audit"]
    if e!=extended_covariance(report["extended_history"],report["advanced_volatility"],e):
        raise ValueError("Extended covariance audit mismatch")
    if c!=cash_root_audit(report["historical_cash_audit"],c["capture_evidence"]):
        raise ValueError("Cash root cause audit mismatch")
    if len(c["negative_cash_episodes"])!=report["historical_cash_audit"]["negative_cash_episodes"]:
        raise ValueError("Negative cash episode count mismatch")
    for r in c["snapshot_checks"]:
        if r["counterfactual_identity_error_twd"] is not None and abs(r["counterfactual_identity_error_twd"])>.01:
            raise ValueError("Cash counterfactual identity mismatch")
        if r["capture_decomposition"] and abs(r["capture_decomposition"]["decomposition_error_twd"])>.01:
            raise ValueError("Captured cash decomposition mismatch")
    return True
