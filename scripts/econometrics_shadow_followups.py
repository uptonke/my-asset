"""1.6.9/10: dated private reference and predeclared sensitivity scenarios."""
import numpy as np
import pandas as pd
from econometrics_panel import decision
from econometrics_shadow_solver import solve_diagnostic,COST
from econometrics_prospective import digest

def synchronization(report,shadow,reference,comparison):
    p=report["panel"];origin=p["timestamps"][-1] if p["timestamps"] else None
    out={"version":"1.6.9","status":"UNAVAILABLE","origin":origin,"legacy_status":comparison["status"],
         "legacy_reason":comparison["reason"],"legacy_sample_end":None,"legacy_age_days":None,
         "legacy_generated_at":None,"legacy_snapshot_id":None,"refresh_required":False,
         "capture":{"status":"UNAVAILABLE","reason":None,"available_at":None,"matched_nav_fraction":None,
                    "weights":None,"evidence_sha256":None,"volatility_4w_by_risk_model":{},
                    "gross_return_4w_by_model":{},"turnover_vs_shadow":{}},
         "notes":["Legacy snapshot remains subject to seven-day freshness and 50% overlap. Refresh via Optimizer Lab all_optimizer_outputs before rebuilding private report; never relabel stale weights.",
                  "Separate synchronized comparator uses original verified same-week captured NAV weights only, not a refreshed legacy optimizer. Normalized matched sleeve, not whole-portfolio weights or actual trade turnover."]}
    r=reference["optimizer"]
    if r is not None:
        out.update(legacy_sample_end=r["sample_end"],legacy_generated_at=r["timestamp"],legacy_snapshot_id=r["snapshot_id"],
                   legacy_age_days=(pd.Timestamp(origin).date()-pd.Timestamp(r["sample_end"]).date()).days if origin else None)
    out["refresh_required"]=r is None or comparison["reason"]=="STALE_OR_FUTURE_REFERENCE"
    if not shadow or not shadow["risk_matrices"]:return out
    out["status"]="RESEARCH_ONLY" if comparison["status"]=="SLEEVE_ONLY" else "PARTIAL"
    c=out["capture"];m=shadow["inputs"]
    columns=p["columns"]
    required=("historical_weight","weight_available_at","captured_native_price","captured_price_available_at")
    if not all(k in columns for k in required):
        c["reason"]="CAPTURE_COLUMNS_UNAVAILABLE";return out
    rows={v[0]:dict(zip(columns,v)) for v in p["rows"] if v[1]==origin}
    weights=[];stamps=set()
    for a in m["asset_ids"]:
        row=rows.get(a,{});w=row.get("historical_weight");stamp=row.get("weight_available_at")
        if w is None or stamp is None or not np.isfinite(w) or not 0<=w<=1+1e-8:
            c["reason"]="MISSING_SAME_ORIGIN_CAPTURE";return out
        t=pd.Timestamp(stamp)
        if t.tzinfo is None or t>decision(origin) or t>pd.Timestamp(p["observed_at"]) or t.tz_convert("Asia/Taipei").date()!=pd.Timestamp(origin).date():
            c["reason"]="CAPTURE_TIMESTAMP_MISMATCH";return out
        if w>0 and (row.get("captured_native_price") is None or row.get("captured_price_available_at")!=stamp):
            c["reason"]="UNVERIFIED_HELD_IDENTITY";return out
        weights.append(float(w));stamps.add(stamp)
    if len(stamps)!=1:c["reason"]="MIXED_CAPTURE_TIMESTAMPS";return out
    coverage=float(sum(weights));c["matched_nav_fraction"]=coverage;c["available_at"]=next(iter(stamps))
    if coverage>1+1e-8:c["reason"]="INVALID_NAV_COVERAGE";return out
    if coverage<.5:
        c.update(status="INSUFFICIENT_OVERLAP",reason="MATCHED_NAV_BELOW_50_PERCENT")
    else:
        q=np.asarray(weights)/coverage
        c.update(status="SLEEVE_ONLY",weights=q.tolist(),
            evidence_sha256=digest({"origin":origin,"assets":m["asset_ids"],"weights":weights,"available_at":c["available_at"]}),
            volatility_4w_by_risk_model={k:float(np.sqrt(max(0,q@np.asarray(v)@q))) for k,v in shadow["risk_matrices"].items()},
            gross_return_4w_by_model={k:float(q@np.asarray(v)) for k,v in m["return_vectors"].items()},
            turnover_vs_shadow={v["name"]:float(np.abs(np.asarray(v["weights"])-q).sum()/2) for v in shadow["portfolios"] if v["weights"] is not None})
    out["status"]="RESEARCH_ONLY" if comparison["status"]=="SLEEVE_ONLY" or c["status"]=="SLEEVE_ONLY" else "PARTIAL"
    return out

def sensitivity(shadow):
    out={"version":"1.6.10","status":"INSUFFICIENT_DATA","scenarios":[],"cross_risk":[],"notes":[
        "Fixed EWMA covariance, identical 4-week cohort and constraints; risk aversion 1/3/6, forecast deviations from cross-sectional mean scaled 0/0.5/1/1.5 (not confidence intervals). One factor changes at a time.",
        "All variants scored on unperturbed original model and EWMA covariance. No model selection, no realized returns, no official allocation.",
        "Cross-risk dispersion compares the four original risk models for each same return objective; blocked solutions are excluded and counted."]}
    if not shadow or not shadow["risk_matrices"]:return out
    covs={k:np.asarray(v,float) for k,v in shadow["risk_matrices"].items()}
    mus={k:np.asarray(v,float) for k,v in shadow["inputs"]["return_vectors"].items()}
    ports={p["name"]:p for p in shadow["portfolios"]}
    n=len(shadow["inputs"]["asset_ids"]);w0=np.full(n,1/n)
    for model in ("MIN_VARIANCE",*mus):
        rows=[ports.get(k+"__"+model) for k in covs]
        ws=[np.asarray(r["weights"]) for r in rows if r and r["weights"] is not None]
        out["cross_risk"].append({"model":model,"valid":len(ws),"expected":len(covs),
            "max_pairwise_one_way":max(float(np.abs(a-b).sum()/2) for a in ws for b in ws) if len(ws)>=2 else None,
            "max_asset_weight_range":float(np.ptp(np.array(ws),axis=0).max()) if len(ws)>=2 else None})
    for name,mu in mus.items():
        base=ports["EWMA__"+name]["weights"]
        if base is None:continue
        base=np.asarray(base);center=float(mu.mean())
        for label,lam,scale in (("RISK_1",1.,1.),("RISK_6",6.,1.),("FORECAST_ZERO_SPREAD",3.,0.),
                                ("FORECAST_HALF_SPREAD",3.,.5),("FORECAST_150_SPREAD",3.,1.5)):
            w,diag=solve_diagnostic(covs["EWMA"],center+scale*(mu-center),w0,lam)
            row={"model":name,"scenario":label,"risk_aversion":lam,"forecast_spread_scale":scale,
                 "status":"SHADOW_ONLY" if w is not None else "SOLVER_BLOCKED","diagnostic":diag,
                 "weights":None,"turnover_vs_original":None,"turnover_vs_equal_weight":None,
                 "ewma_volatility_4w":None,"net_return_proxy_4w_original_model":None}
            if w is not None:
                turn=float(np.abs(w-w0).sum()/2)
                row.update(weights=w.tolist(),turnover_vs_original=float(np.abs(w-base).sum()/2),
                    turnover_vs_equal_weight=turn,ewma_volatility_4w=float(np.sqrt(max(0,w@covs["EWMA"]@w))),
                    net_return_proxy_4w_original_model=float(w@mu-2*COST*turn))
            out["scenarios"].append(row)
    if out["cross_risk"]:
        out["status"]="RESEARCH_ONLY" if len(out["scenarios"])==15 and all(r["status"]=="SHADOW_ONLY" for r in out["scenarios"]) and all(r["valid"]==r["expected"] for r in out["cross_risk"]) else "PARTIAL"
    return out
