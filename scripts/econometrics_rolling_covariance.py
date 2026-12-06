"""Rolling covariance research on fixed cohorts, and source gap diagnostics."""
from collections import Counter, defaultdict
import math
import numpy as np
import pandas as pd
from econometrics_historical_research import FLAGS
from econometrics_extended_cov_cash import _eligible_assets,_series
from econometrics_advanced_volatility import TRAIN,NAMES,covariance_matrix,variance_metrics
from econometrics_volatility import baseline,positive,parameter_persistence
from econometrics_walkforward import valid_return
from performance_calendar import required_session

def _grid(p):
    return {(r[0],r[1]):dict(zip(p["columns"],r)) for r in p["rows"]}

def _mark_evidence(row):
    return {k:row.get(k) for k in ("raw_price","adjusted_price","fx_rate","price_date","fx_date","quality","reason")}

def _source_row(m,fx,d):
    cutoff=pd.Timestamp(d)-pd.Timedelta(days=1)
    cal=m.get("calendar");expected=None
    if cal:
        try:expected=required_session(cal,cutoff)
        except Exception:pass
    def info(s, session):
        if s is None or s.empty:return {"expected_present":None,"latest_date":None,"latest_value":None}
        before=s.loc[:cutoff];v=float(before.iloc[-1]) if len(before) else None
        return {"expected_present":bool(session in s.index) if session is not None else None,
                "latest_date":str(before.index[-1].date()) if len(before) else None,
                "latest_value":v if v is not None and math.isfinite(v) else None}
    return {"calendar":cal,"cutoff":str(cutoff.date()),"expected_session":str(expected.date()) if expected is not None else None,
            "raw":info(m.get("price"),expected),"adjusted":info(m.get("adjusted_price"),expected),
            "fx":info(fx,None) if m.get("foreign") else None}

def gap_source_evidence(history,revalidation,market):
    p=history["panel"]
    if p is None or market is None:return []
    assets=_eligible_assets(p);g=_grid(p);dates=p["timestamps"];keys=set()
    for x in revalidation["experiments"]:
        if not x["target_start"]:continue
        for a in x["eligible_asset_ids"]:
            for i in range(dates.index(x["target_start"]),len(dates)):
                if not valid_return(g.get((a,dates[i]),{}).get("twd_total_return_proxy")):
                    keys.add((a,dates[i]));keys.add((a,dates[i-1]))
    return [{"asset_id":a,"date":d,"source":_source_row(market.get("assets",{}).get(assets[a]["ticker"],{}),market.get("fx"),d)}
            for a,d in sorted(keys) if a in assets]

def gap_audit(history,revalidation,evidence):
    out={"version":"1.3.7.3",**FLAGS,"status":"UNAVAILABLE","experiments":[],"source_evidence":evidence,
         "notes":["Only missing realized returns in fixed cohorts; show both price endpoints and current-vintage quote availability. Calendar expectation is not evidence of actual exchange closure. No synthetic marks or calendar overrides."]}
    p=history["panel"]
    if p is None:return out
    g=_grid(p);dates=p["timestamps"];src={(r["asset_id"],r["date"]):r["source"] for r in evidence}
    for x in revalidation["experiments"]:
        missing=[];counts=Counter()
        if x["target_start"]:
            for i in range(dates.index(x["target_start"]),len(dates)):
                for a in x["eligible_asset_ids"]:
                    prev=g.get((a,dates[i-1]),{});cur=g.get((a,dates[i]),{})
                    if valid_return(cur.get("twd_total_return_proxy")):continue
                    reasons=[]
                    for label,row in (("PREVIOUS",prev),("CURRENT",cur)):
                        for key in ("raw_price","adjusted_price","fx_rate"):
                            if row.get(key) is None:reasons.append(label+"_"+key.upper()+"_MISSING")
                    if not reasons:reasons=["RETURN_UNAVAILABLE_WITH_MARKS"]
                    counts.update(reasons)
                    missing.append({"asset_id":a,"date":dates[i],"previous_date":dates[i-1],"reasons":reasons,
                        "previous":_mark_evidence(prev),"current":_mark_evidence(cur),
                        "previous_source":src.get((a,dates[i-1])),"current_source":src.get((a,dates[i]))})
        out["experiments"].append({"name":x["name"],"missing_asset_weeks":len(missing),"missing_weeks":len({r["date"] for r in missing}),
                                  "reason_counts":dict(counts),"missing":missing})
    out["status"]="RESEARCH_ONLY" if out["experiments"] else "INSUFFICIENT_DATA"
    return out

def _record(reason,params=None,flag=None,v=None):
    return {"reason":reason,"params":params,"convergence_flag":flag,"variance_pp2":v}

# A separate diagnostic fit keeps rejected parameters, without admitting them as predictions.
# Intentionally not put into success-only cache used by the legacy estimation path.
def boundary_fit(train,name):
    from arch import arch_model
    scale=float(np.sqrt(np.mean(train**2)))
    if not positive(scale):return _record("ZERO_TRAINING_MOMENT")
    params=None;flag=None
    try:
        fit=arch_model(train/scale,mean="Zero",vol="GARCH",p=1,o=0,q=1,
                       dist="normal" if name=="GARCH_NORMAL" else "t",rescale=False).fit(
                       disp="off",show_warning=False,options={"maxiter":250})
        flag=int(fit.convergence_flag)
        params={str(k):float(v) for k,v in fit.params.items()}
        if not all(math.isfinite(v) for v in params.values()):return _record("NONFINITE_PARAMETERS",None,flag)
        if flag!=0:return _record("NOT_CONVERGED",params,flag)
        parameter_persistence(params,name)
        if not math.isfinite(fit.loglikelihood):return _record("INVALID_LIKELIHOOD",params,flag)
        v=float(fit.forecast(horizon=1,method="analytic",reindex=False).variance.iloc[-1,0])*scale**2
        if not positive(v):return _record("INVALID_VARIANCE",params,flag)
        return _record(None,params,flag,v)
    except Exception as exc:return _record(str(exc)[:160] or type(exc).__name__,params,flag)

def _validate_fit(r,name):
    p=r["params"];v=r["variance_pp2"]
    if r["reason"] is None:
        if r["convergence_flag"]!=0 or p is None or not positive(v):raise ValueError("Invalid rolling GARCH fit")
        parameter_persistence(p,name)
    else:
        if v is not None:raise ValueError("Rejected GARCH variance admitted")
        if r["reason"]=="NONSTATIONARY_VARIANCE":
            if p is None or p["alpha[1]"]+p["beta[1]"]<1:raise ValueError("Persistence failure mismatch")

def rolling_covariance(history,revalidation,prior=None):
    out={"version":"1.3.7.4",**FLAGS,"status":"UNAVAILABLE","training_weeks":TRAIN,"experiments":[],
        "notes":["Fixed cohorts from 1.3.7.2. Rolling 104 contiguous weeks strictly before target; no future completeness selection or imputation.",
                 "EARLIEST covers long-history baselines; ORIGINAL_MATCH covers all four candidates over original 104 targets. MIDPOINT is retained in fixed-fit 1.3.7.2, not refit here.",
                 "Each target independently re-estimates covariance and can recover after a full clean window. GARCH fit failures block only that target, never fallback. Full-target loss only; matched subset descriptive coverage, no model ranking."]}
    p=history["panel"]
    if p is None:return out
    values=_series(p,_eligible_assets(p));dates=p["timestamps"]
    from econometrics_rolling_perf import Planner
    planner=Planner(history,revalidation) if prior is None else None
    old={x["name"]:x for x in prior["experiments"]} if prior is not None else {}
    for x in revalidation["experiments"]:
        if x["name"] not in ("EARLIEST","ORIGINAL_MATCH"):continue
        ids=x["eligible_asset_ids"];names=list(NAMES if x["name"]=="ORIGINAL_MATCH" else NAMES[:2])
        e={"name":x["name"],"asset_ids":ids,"candidate_names":names,"scheduled_targets":x["scheduled_targets"],"folds":[],"candidates":[],"status":"INSUFFICIENT_DATA"}
        if len(ids)<2 or x["reason"]=="ORIGINAL_COHORT_NOT_FULLY_ELIGIBLE" or not x["target_start"]:
            out["experiments"].append(e);continue
        old_folds={f["date"]:f for f in old.get(x["name"],{}).get("folds",[])}
        w=np.ones(len(ids))/len(ids)
        for i in range(dates.index(x["target_start"]),len(dates)):
            train=[values[a][i-TRAIN:i] for a in ids]
            invalid=[a for a,v in zip(ids,train) if len(v)!=TRAIN or not all(valid_return(z) for z in v)]
            actuals=[values[a][i] for a in ids]
            actual=float((w@np.asarray(actuals,float)*100)**2) if all(valid_return(z) for z in actuals) else None
            f={"date":dates[i],"train_start":dates[i-TRAIN],"train_end":dates[i-1],"missing_train_assets":invalid,
                "realized_pp2":actual,"fit_records":{},"forecasts":[]}
            corr=None;reason=None
            if invalid:reason="INCOMPLETE_ROLLING_TRAIN"
            else:
                z=np.asarray(train,float)*100
                if np.any(np.std(z,axis=1)<=1e-12):reason="CONSTANT_TRAINING_SERIES"
                else:
                    corr=np.corrcoef(z)
                    try:covariance_matrix(corr,np.ones(len(ids)))
                    except (ValueError,np.linalg.LinAlgError):reason="INVALID_CORRELATION"
            for name in names:
                pred=None;why=reason
                if why is None:
                    if name.startswith("GARCH"):
                        records={}
                        for a,t in zip(ids,z):
                            rec=planner.fit((dates[i],name,a),t) if prior is None else old_folds[dates[i]]["fit_records"][name][a]
                            _validate_fit(rec,name);records[a]=rec
                        f["fit_records"][name]=records
                        vs=[records[a]["variance_pp2"] for a in ids]
                    else:vs=[baseline(t,name) for t in z]
                    if not all(positive(v) for v in vs):why="MISSING_COMPONENT_VARIANCE"
                    else:
                        try:
                            cov,_,_=covariance_matrix(corr,vs);v=float(w@cov@w)
                            if not positive(v):raise ValueError("INVALID_PORTFOLIO_VARIANCE")
                            pred=v
                        except (ValueError,np.linalg.LinAlgError):why="INVALID_COVARIANCE"
                f["forecasts"].append({"name":name,"variance_pp2":pred,"reason":why})
            e["folds"].append(f)
        for j,name in enumerate(names):
            pred=[f["forecasts"][j]["variance_pp2"] for f in e["folds"]];actual=[f["realized_pp2"] for f in e["folds"]]
            valid=[k for k,(v,y) in enumerate(zip(pred,actual)) if positive(v) and y is not None]
            m=variance_metrics(pred,actual)
            failures=[k for k in range(len(pred)) if k not in set(valid)]
            recovered=next((e["folds"][k]["date"] for k in valid if failures and k>failures[0]),None)
            e["candidates"].append({"name":name,"status":"RESEARCH_ONLY" if m else "INCOMPLETE","valid_targets":len(valid),"metrics":m,
                "first_failure":e["folds"][failures[0]]["date"] if failures else None,"first_recovered":recovered,
                "reason_counts":dict(Counter(f["forecasts"][j]["reason"] or "MISSING_REALIZED" for f in e["folds"] if f["forecasts"][j]["reason"] or f["realized_pp2"] is None))})
        e["status"]="RESEARCH_ONLY" if any(c["metrics"] for c in e["candidates"]) else "PARTIAL"
        out["experiments"].append(e)
    out["status"]="RESEARCH_ONLY" if any(e["status"]=="RESEARCH_ONLY" for e in out["experiments"]) else "PARTIAL"
    return out

def persistence_audit(rolling):
    groups=defaultdict(list)
    for e in rolling["experiments"]:
        for f in e["folds"]:
            for name,rs in f["fit_records"].items():
                for a,r in rs.items():groups[(e["name"],name,a)].append((f["date"],r))
    rows=[]
    for (experiment,name,a),rs in sorted(groups.items()):
        ps=[(d,r["params"]) for d,r in rs if r["params"] is not None and "alpha[1]" in r["params"] and "beta[1]" in r["params"]]
        persist=[p["alpha[1]"]+p["beta[1]"] for d,p in ps]
        rejected=[{"date":d,"reason":r["reason"],"params":r["params"],"convergence_flag":r["convergence_flag"]} for d,r in rs if r["reason"]]
        rows.append({"experiment":experiment,"name":name,"asset_id":a,"attempts":len(rs),"accepted":len(rs)-len(rejected),
            "reason_counts":dict(Counter(r["reason"] for d,r in rs if r["reason"])),"persistence_min":min(persist,default=None),
            "persistence_max":max(persist,default=None),"near_boundary_099_to_1":sum(.99<=v<1 for v in persist),
            "at_or_above_one":sum(v>=1 for v in persist),"rejected":rejected})
    return {"version":"1.3.7.5",**FLAGS,"status":"RESEARCH_ONLY" if rows else "INSUFFICIENT_DATA","rows":rows,
            "notes":["Parameters from rolling attempts, including rejected finite estimates; alpha+beta >=1 remains rejected. Nonconvergence distinct from nonstationarity. No numerical boundary adjustment."]}
