"""1.3.7.1 / 1.5.17.1–2: isolate failures without relaxing original research gates."""
from collections import Counter
import numpy as np
from econometrics_advanced_volatility import NAMES,positive,covariance_matrix
from econometrics_walkforward import grid_series,valid_return
from econometrics_panel_factor import HORIZONS,finite
from econometrics_economic_extensions import inputs,schedule,CANDIDATES
from econometrics_risk_economic import pair_path,TOL
from econometrics_research_extensions import envelope

def covariance_audit(panel,cross,advanced):
    cov=advanced["covariance"];ids=cov["asset_ids"];dates=advanced["target_dates"]
    by={r["asset_id"]:r for r in advanced["rows"]}
    values={m["asset_id"]:dict(zip(panel["timestamps"],v)) for m,v in grid_series(panel,cross)}
    rows=[]
    for j,name in enumerate(NAMES):
        original=next((r for r in cov["candidates"] if r["name"]==name),None)
        details=[];asset_counts=Counter();reason_counts=Counter()
        corr=np.asarray(cov["correlation"],float) if cov["correlation"] is not None else None
        weights=np.asarray(cov["weights"],float) if cov["weights"] is not None else None
        if original is not None:
            for i,d in enumerate(dates):
                missing_actual=[a for a in ids if not valid_return(values[a][d])]
                missing_variance=[]
                vs=[]
                for a in ids:
                    c=by[a]["candidates"][j];v=c["variance_pp2"][i];vs.append(v)
                    if positive(v):continue
                    fit=c["initial_fit"]
                    if fit is not None and fit["reason"] is not None:reason="INITIAL_FIT_FAILED"
                    elif any(not valid_return(values[a][t]) for t in dates[:i]):reason="PRIOR_RETURN_GAP"
                    else:reason="INVALID_OR_MISSING_VARIANCE"
                    missing_variance.append({"asset_id":a,"reason":reason})
                    asset_counts[a]+=1;reason_counts[reason]+=1
                matrix_reason=None
                if not missing_variance:
                    try:
                        matrix,_,_=covariance_matrix(corr,vs)
                        if not positive(float(weights@matrix@weights)):matrix_reason="INVALID_PORTFOLIO_VARIANCE"
                    except (ValueError,np.linalg.LinAlgError):matrix_reason="MATRIX_VALIDATION_FAILED"
                if missing_actual or missing_variance or matrix_reason:
                    details.append({"date":d,"missing_realized_assets":missing_actual,"missing_variance":missing_variance,"matrix_reason":matrix_reason})
                if missing_actual:reason_counts["MISSING_REALIZED_TARGET_WEEK"]+=1
                if matrix_reason:reason_counts[matrix_reason]+=1
            valid=len(dates)-len(details)
            if valid!=original["valid_targets"]:raise ValueError("Covariance audit target mismatch")
        else:valid=0
        rows.append({"name":name,"status":original["status"] if original else "INSUFFICIENT_DATA",
                     "scheduled_targets":len(dates),"valid_targets":valid,"reason_counts":dict(reason_counts),
                     "missing_variance_asset_counts":dict(asset_counts),"first_failed_target":details[0]["date"] if details else None,
                     "failed_targets":details,"initial_fit_failures":[{"asset_id":a,"reason":by[a]["candidates"][j]["initial_fit"]["reason"]}
                         for a in ids if by[a]["candidates"][j]["initial_fit"] is not None and by[a]["candidates"][j]["initial_fit"]["reason"] is not None]})
    return {**envelope("1.3.7.1","RESEARCH_ONLY" if cov["candidates"] else "INSUFFICIENT_DATA"),
            "original_status":cov["status"],"original_reason":cov["reason"],"cohort_size":len(ids),"candidates":rows,
            "notes":["Audit original fixed cohort and target dates. No dropped assets, gap bridging, PSD repair or refitting.",
                     "Counts of missing variance are asset-week counts; realized and matrix reasons are week counts. Initial fit errors are stored research diagnostics."]}

def beta_eligibility(dates,rows,origins):
    audit=[];eligible=[]
    for o in origins:
        d=o["feature_date"]
        candidates=[r for r in o["rows"] if all(finite(v) for p in r["predictions"] for v in p)]
        kept=[];excluded=[]
        for r in candidates:
            a=r["asset_id"];v=rows.get((a,d),{}).get("market_beta_52w")
            if finite(v):kept.append(r)
            else:excluded.append({"asset_id":a,"reason":"MISSING_52W_BETA"})
        eligible.append({**o,"rows":kept})
        audit.append({"origin":d,"candidates":len(candidates),"eligible":len(kept),"excluded":excluded})
    return eligible,audit

def beta_revalidation(panel,oos):
    dates,rows,_,origins=inputs(panel,oos)
    eligible,audit=beta_eligibility(dates,rows,origins)
    horizons=[]
    for h in HORIZONS:
        plans=schedule(dates,eligible,h,1,25)
        pairs=[pair_path(dates,rows,plans,n,"BETA") for n in CANDIDATES]
        # Diagnose nonpositive portfolio beta without changing sign or weights.
        for p in pairs:
            if p["reason"]!="MISSING_OR_NONPOSITIVE_RISK_ESTIMATE":continue
            plan=next(q for q in plans if q["origin"]==p["blocked_origin"])
            beta={a:rows.get((a,plan["origin"]),{}).get("market_beta_52w") for a in plan["targets"]["EQUAL_WEIGHT"]}
            missing=[a for a,v in beta.items() if not finite(v)]
            raw=None if missing else {n:float(sum(w*beta[a] for a,w in plan["targets"][n].items())) for n in (p["name"],"EQUAL_WEIGHT")}
            p["beta_failure"]={"missing_assets":missing,"raw_beta":raw}
        horizons.append({"weeks":h,"status":"RESEARCH_ONLY" if any(p["status"]=="RESEARCH_ONLY" for p in pairs) else "INSUFFICIENT_DATA","pairs":pairs})
    return {**envelope("1.5.17.2","RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in horizons) else "INSUFFICIENT_DATA"),
            "horizons":horizons,"notes":["Same original forecasts, dates and 52-week beta field. Filter finite beta before sorting both legs, never using future returns.",
              "Original 1.5.17 preserved. Same 25bp, one-week delay, top quartile, positive weighted beta and cash scaling. No imputation, shorting, leverage or selective prefix scoring."]},{
            **envelope("1.5.17.1","RESEARCH_ONLY" if audit else "INSUFFICIENT_DATA"),"origins":audit,
            "excluded_reason_counts":dict(Counter(r["reason"] for o in audit for r in o["excluded"])),
            "notes":["Common forecast-eligible universe at origin, before beta filtering. Negative finite individual beta is not excluded; positive portfolio beta remains required."]}

def build_repair_diagnostics(panel,cross,advanced,oos):
    beta,audit=beta_revalidation(panel,oos)
    return {"revision":"covariance-beta-v1","research_only":True,"execution_permission":False,"forecast_permission":False,
            "covariance":covariance_audit(panel,cross,advanced),"beta_coverage":audit,"beta_revalidation":beta}

def validate_repair_diagnostics(value,panel,cross,advanced,oos):
    if value!=build_repair_diagnostics(panel,cross,advanced,oos):raise ValueError("Repair diagnostics mismatch")
    return True
