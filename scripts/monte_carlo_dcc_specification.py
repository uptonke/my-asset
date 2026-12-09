"""Predeclared shrinkage specification risk; no ex-post selection or promotion."""
import numpy as np
import monte_carlo_dcc as dcc
import monte_carlo_backtest as bt
from monte_carlo_dcc_diagnostics import FAMILIES, LEVELS, tail_delta

SHRINKAGES=(.1,.2,.4)
ORIGIN_CAP=26
PATH_CAP=5000
SEED_COUNT=3
SPECS=tuple((s,"S"+str(round(100*s))) for s in SHRINKAGES)
ERRORS=(ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError)


def variants(d):
    fits={}
    for s,label in SPECS:
        try:
            if s==dcc.SHRINK:
                fits[label]=d
            else:
                target,q,nxt,diag=dcc.fit_correlation(d["residuals"],shrink=s)
                fits[label]=dict(d,target=target,q=q,next=nxt,diag=diag)
        except ERRORS as exc:
            fits[label]=dcc.failure(exc)
    return fits


def risk_sensitivity(d,horizon,n_sims,seed):
    n=min(n_sims,PATH_CAP)
    seeds=[int(seed)+104729*i for i in range(SEED_COUNT)]
    rows=[];fits=variants(d)
    for s,label in SPECS:
        fit=fits[label]
        if isinstance(fit,str):
            rows.append({"spec":label,"shrinkage":s,"status":"UNAVAILABLE","reason":fit})
            continue
        runs=[dcc.run_models(fit,horizon,n,k) for k in seeds]
        for family in FAMILIES:
            fixed,dynamic="CCC_"+family,"DCC_"+family
            paired=[(v[fixed],v[dynamic]) for v in runs
                    if v[fixed]["status"]==v[dynamic]["status"]=="RESEARCH_ONLY"]
            for level in LEVELS:
                for metric in ("var_loss","es_loss"):
                    x=np.array([a["tail"][level][metric] for a,b in paired])
                    y=np.array([b["tail"][level][metric] for a,b in paired])
                    z=y-x
                    rows.append({"spec":label,"shrinkage":s,"family":family,"level":level,
                        "metric":metric,"status":"RESEARCH_ONLY" if len(z)==len(seeds) else "PARTIAL_RESEARCH",
                        "paired_seeds":len(z),"persistence":fit["diag"]["persistence"],
                        "ccc_mean":float(x.mean()) if len(x) else None,
                        "dcc_mean":float(y.mean()) if len(y) else None,
                        "delta_mean":float(z.mean()) if len(z) else None,
                        "delta_min":float(z.min()) if len(z) else None,
                        "delta_max":float(z.max()) if len(z) else None})
    comparisons=[]
    for family in FAMILIES:
        for level in LEVELS:
            for metric in ("var_loss","es_loss"):
                v=[p for p in rows if p.get("family")==family and p.get("level")==level
                   and p.get("metric")==metric and p["status"]=="RESEARCH_ONLY"]
                vals=[p["delta_mean"] for p in v]
                comparisons.append({"family":family,"level":level,"metric":metric,"complete_specs":len(vals),
                    "delta_min":min(vals) if vals else None,"delta_max":max(vals) if vals else None,
                    "all_positive":all(p["delta_min"]>0 for p in v) if len(v)==len(SPECS) else None})
    return {"status":"RESEARCH_ONLY" if all(p["status"]=="RESEARCH_ONLY" for p in rows) else "PARTIAL_RESEARCH",
            "paths_per_seed":n,"seeds":seeds,"rows":rows,"comparisons":comparisons,
            "basis":"PREDECLARED_SHRINKAGE_MATCHED_SEEDS_NOT_PARAMETER_CI"}


def fold(d,origin,realized,horizon,n,seed,baseline):
    out={"origin":origin,"realized_loss":realized,"forecasts":{},"failures":{}}
    fits=variants(d) if not isinstance(d,str) else {label:d for _,label in SPECS}
    for _,label in SPECS:
        v=fits[label]
        if isinstance(v,str):
            out["failures"].update({label+"_"+m:v for m in dcc.MODELS})
            continue
        records=baseline if label=="S20" else dcc.run_models(v,horizon,n,seed)
        for m in dcc.MODELS:
            key=label+"_"+m
            rec=records[m]
            if rec["status"]!="RESEARCH_ONLY":
                out["failures"][key]=rec["reason"];continue
            try:out["forecasts"][key]=bt.safe_forecast(rec["tail"])
            except (ValueError,ArithmeticError,KeyError):out["failures"][key]="INVALID_RISK_FORECAST"
    return out


def summarize(folds,horizon,n,eligible):
    groups={}
    for family in FAMILIES:
        names=[label+"_"+model+"_"+family for _,label in SPECS for model in ("CCC","DCC")]
        groups[family]=bt.summarize(folds,names)
        for name in names:
            from collections import Counter
            groups[family]["models"][name]["failure_reasons"]=dict(Counter(
                f["failures"].get(name,"FORECAST_MISSING") for f in folds if name not in f["forecasts"]))
    return {"status":"INSUFFICIENT_HISTORY" if not folds else
            "RESEARCH_ONLY" if all(g["matched_origins"]==len(folds) for g in groups.values()) else "PARTIAL_RESEARCH",
            "horizon_weeks":horizon,"paths":n,"origin_cap":ORIGIN_CAP,"eligible_core_origins":eligible,
            "planned_origins":len(folds),"groups":groups,
            "basis":"SAME_ORIGIN_SIX_MODEL_INTERSECTION_PER_FAMILY_CURRENT_WEIGHT_NOT_PIT_NO_SELECTION"}
