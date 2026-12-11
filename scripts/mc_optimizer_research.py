"""MC OPT 2.0.2–5: independent, in-sample, fixed-cash research candidates."""
import hashlib
import json
import math
import numpy as np
from scipy.optimize import linprog, minimize

VERSION="MC OPT 2.0.9i"
TRAIN=104
SHORT_TRAIN=52
CAP=.10
COST=.0025
SHRINK=.20
LEVEL=.95
TOL=1e-7


def metrics(r,w,w0,cov,*,cost_per_side=COST):
    gross=r@w
    turnover=float(np.abs(w-w0).sum()/2)
    cost=2*cost_per_side*turnover
    vol=float(np.sqrt(w@cov@w))
    losses=np.sort(-gross)[::-1]
    mass=len(losses)*(1-LEVEL);k=int(np.floor(mass))
    es=float((losses[:k].sum()+(mass-k)*losses[k])/mass)
    mean=float(gross.mean())
    return {"mean_weekly":mean,"vol_weekly":vol,"annualized_vol":vol*np.sqrt(52),
            "annualized_arithmetic_mean":52*mean,
            "sharpe_zero_cash":mean/vol*np.sqrt(52) if vol>0 else None,
            "historical_es95_weekly":es,"es95_plus_oneoff_cost":es+cost,
            "turnover_oneway":turnover,"cost_fraction":cost,"mean_weekly_after_oneoff_cost":mean-cost}


def solve(r,w0,*,shrink=SHRINK,cap=CAP,cost_per_side=COST,expected_mean=None,walk_forward=False):
    r=np.asarray(r,dtype=float);w0=np.asarray(w0,dtype=float)
    if r.ndim!=2 or r.shape[0] not in ((26,SHORT_TRAIN,TRAIN) if walk_forward else (SHORT_TRAIN,TRAIN)) or r.shape[1]!=len(w0) or len(w0)<2 or not np.isfinite(r).all() or np.any(r<=-1):
        raise ValueError("INVALID_COMMON_SAMPLE")
    if not np.isfinite(w0).all() or np.any(w0<0 if walk_forward else w0<=0) or not 0<w0.sum()<=1+1e-10:
        raise ValueError("INVALID_CURRENT_WEIGHTS")
    if not all(np.isfinite(v) for v in (shrink,cap,cost_per_side)) or not 0<=shrink<=1 or not 0<=cap<=1 or not 0<=cost_per_side<=.1:
        raise ValueError("INVALID_RESEARCH_SPECIFICATION")
    n=len(w0);m=len(r);budget=float(w0.sum())
    sample=np.cov(r,rowvar=False,ddof=1)
    if np.any(np.diag(sample)<=0):raise ValueError("NONPOSITIVE_ASSET_VARIANCE")
    cov=(1-shrink)*sample+shrink*np.diag(np.diag(sample))
    eig=np.linalg.eigvalsh(cov)
    if eig.min()<=0 or not np.isfinite(eig).all():raise ValueError("INVALID_COVARIANCE")
    mean=r.mean(axis=0) if expected_mean is None else np.asarray(expected_mean,dtype=float)
    if mean.shape!=(n,) or not np.isfinite(mean).all():raise ValueError("INVALID_EXPECTED_MEAN")
    upper=np.maximum(.20,w0) # retain feasibility without increasing already-concentrated holdings
    # x=[weights, absolute trade upper bounds]; no borrowing, shorts or cash changes.
    a=np.vstack((np.c_[np.eye(n),-np.eye(n)],np.c_[-np.eye(n),-np.eye(n)],
                 np.r_[np.zeros(n),np.ones(n)][None,:]))
    b=np.r_[w0,-w0,2*cap]
    eq=np.r_[np.ones(n),np.zeros(n)][None,:]
    bounds=[(0,float(v)) for v in upper]+[(0,2*cap)]*n
    x0=np.r_[w0,np.zeros(n)]
    def feasible(w):
        return (np.isfinite(w).all() and abs(w.sum()-budget)<=TOL and np.all(w>=-TOL)
                and np.all(w<=upper+TOL) and np.abs(w-w0).sum()/2<=cap+TOL)
    def record(name,w,status,reason=None):
        if w is None or not feasible(w):return {"name":name,"status":"BLOCKED","reason":reason or "CONSTRAINT_VIOLATION"}
        w=np.asarray(w,dtype=float)
        return {"name":name,"status":status,"weights":w.tolist(),**metrics(r,w,w0,cov,cost_per_side=cost_per_side)}
    results=[record("CURRENT",w0,"RESEARCH_ONLY")]
    if cap==0:
        results.extend(record(name,w0,"RESEARCH_ONLY") for name in ("MIN_VARIANCE","MAX_SHARPE_CANDIDATE","MIN_EMPIRICAL_ES95_PLUS_COST"))
        return {"covariance_weekly":cov.tolist(),"sample_covariance_weekly":sample.tolist(),
                "covariance_min_eigenvalue":float(eig.min()),"asset_caps":upper.tolist(),
                "cash_weight":max(0.,1-budget),"candidates":results}
    scale=max(float(np.diag(cov).max()),1e-12)
    cons=[{"type":"eq","fun":lambda x:eq@x-budget,"jac":lambda x:eq},
          {"type":"ineq","fun":lambda x:b-a@x,"jac":lambda x:-a}]
    def run(obj,jac,starts,name):
        best=None
        for start in starts:
            res=minimize(obj,start,jac=jac,method="SLSQP",bounds=bounds,constraints=cons,
                         options={"ftol":1e-12,"maxiter":500})
            if res.success and feasible(res.x[:n]) and np.all(a@res.x<=b+TOL):
                if best is None or res.fun<best.fun:best=res
        if best is None:return record(name,None,"BLOCKED","SOLVER_FAILED")
        return record(name,best.x[:n],"RESEARCH_ONLY")
    mv=run(lambda x:float(x[:n]@cov@x[:n]/scale),
           lambda x:np.r_[2*cov@x[:n]/scale,np.zeros(n)],[x0],"MIN_VARIANCE")
    results.append(mv)
    starts=[x0]
    if "weights" in mv:
        w=np.asarray(mv["weights"]);starts.append(np.r_[w,np.abs(w-w0)])
    def neg_sharpe(x):
        w=x[:n];v=float(w@cov@w)
        return -float(mean@w)/np.sqrt(v)
    def neg_sharpe_jac(x):
        w=x[:n];v=float(w@cov@w);u=float(mean@w)
        return np.r_[-mean/np.sqrt(v)+u*(cov@w)/v**1.5,np.zeros(n)]
    results.append(run(neg_sharpe,neg_sharpe_jac,starts,"MAX_SHARPE_CANDIDATE"))
    # Rockafellar-Uryasev empirical ES, including one-off gross traded cost.
    # x=[w,u,VaR threshold,nonnegative tail slacks]
    lp_a=np.vstack((np.c_[a,np.zeros((len(a),1+m))],
                   np.c_[-r,np.zeros((m,n)),-np.ones(m),-np.eye(m)]))
    lp_b=np.r_[b,np.zeros(m)]
    lp_eq=np.c_[eq,np.zeros((1,1+m))]
    obj=np.r_[np.zeros(n),np.full(n,cost_per_side),1.,np.full(m,1/(m*(1-LEVEL)))]
    lp=linprog(obj,A_ub=lp_a,b_ub=lp_b,A_eq=lp_eq,b_eq=[budget],
               bounds=bounds+[(None,None)]+[(0,None)]*m,method="highs")
    results.append(record("MIN_EMPIRICAL_ES95_PLUS_COST",lp.x[:n] if lp.success else None,
                          "RESEARCH_ONLY","LP_FAILED" if not lp.success else None))
    return {"covariance_weekly":cov.tolist(),"sample_covariance_weekly":sample.tolist(),
            "covariance_min_eigenvalue":float(eig.min()),"asset_caps":upper.tolist(),
            "cash_weight":max(0.,1-budget),"candidates":results}


def build(parent,detail):
    from monte_carlo_acceptance import panel_inputs
    from monte_carlo_history import select_history
    out={"version":VERSION,"status":"BLOCKED","research_only":True,"execution_permission":False,
         "trade_signal_enabled":False,"optimizer_permission":False,
         "basis":"IN_SAMPLE_CURRENT_COHORT_TWD_SIMPLE_TOTAL_RETURN_PROXY_NOT_PIT",
         "training_weeks":TRAIN,"turnover_cap_oneway":CAP,"cost_per_side":COST,"shrinkage":SHRINK,
         "cash_return":0.,"level":LEVEL,"minimum_tail_mass":TRAIN*(1-LEVEL)}
    try:
        selected,audit=select_history(parent,detail,panel_inputs)
        out["history_source"]=audit["selected"]
        from mc_optimizer_turnover_v210 import history_diagnostic
        out["history_diagnostic_v210"]=history_diagnostic(audit)
        out["history_diagnostic_v210"]["open_gap_recovery"]=(parent.get("production_diagnostics") or {}).get("open_gap_recovery",{})
        if selected is None:raise ValueError("INSUFFICIENT_FULL_COHORT_HISTORY")
        panel,(dates,r,w,holdings,assets,ex)=selected
        if len(dates)<SHORT_TRAIN:raise ValueError("INSUFFICIENT_FULL_COHORT_HISTORY")
        train=TRAIN if len(dates)>=TRAIN else SHORT_TRAIN
        ids=[a["asset_id"] for a in assets];all_dates=list(dates);all_r=np.asarray(r,dtype=float)
        dates=all_dates[-train:];r=all_r[-train:];w=np.asarray(w)
        out.update(training_weeks=train,minimum_tail_mass=train*(1-LEVEL),sample_status="FULL_104" if train==TRAIN else "SHORT_52_DESCRIPTIVE_ONLY")
        out.update(assets=ids,as_of=dates[-1],start=dates[0],exposure_basis=ex["basis"],
                   observed_at=panel["observed_at"],
                   input_sha256=hashlib.sha256(json.dumps({"dates":dates,"assets":ids,"returns":r.tolist(),
                    "weights":w.tolist()},sort_keys=True,allow_nan=False).encode()).hexdigest())
        out.update(solve(r,w))
        out["status"]="RESEARCH_ONLY" if train==TRAIN and all(x["status"]=="RESEARCH_ONLY" for x in out["candidates"]) else "PARTIAL_RESEARCH"
        # Do not let an optional diagnostic failure erase the baseline.
        try:
            from mc_optimizer_robust import build_diagnostics
            out["robustness"]=build_diagnostics(r,w,out)
        except Exception:
            out["robustness"]={"status":"BLOCKED","reason":"ROBUST_DIAGNOSTICS_UNAVAILABLE"}
        if out["robustness"]["status"]!="RESEARCH_ONLY":out["status"]="PARTIAL_RESEARCH"
        try:
            from mc_optimizer_walkforward import build_walkforward
            out["walkforward"]=build_walkforward(all_dates,all_r,w,ids)
        except Exception:
            out["walkforward"]={"status":"BLOCKED","reason":"WALKFORWARD_UNAVAILABLE"}
        if out["walkforward"]["status"]!="RESEARCH_ONLY":out["status"]="PARTIAL_RESEARCH"
        try:
            from mc_optimizer_turnover_v210 import build as build_turnover
            out["turnover_v210"]=build_turnover(all_dates,all_r,w,out["walkforward"].get("lanes",[]))
        except Exception:
            out["turnover_v210"]={"version":"MC OPT 2.0.10b.1","status":"BLOCKED","reason":"TURNOVER_RESEARCH_UNAVAILABLE","rows":[],"research_only":True,"execution_permission":False}
        from mc_optimizer_governance import source_binding, historical, governance
        try:
            out["source_binding"]=source_binding(parent,panel,out,all_dates,all_r,w,ids)
            out["risk_matched"]=historical(all_dates,all_r,w,out["walkforward"])
        except Exception:
            out["source_binding"]={"status":"BLOCKED","reason":"SOURCE_OR_MATCH_UNAVAILABLE"}
            out["risk_matched"]={"status":"BLOCKED","reason":"SOURCE_OR_MATCH_UNAVAILABLE"}
        try:
            from mc_optimizer_risk_match import historical as matched_v209
            if out["source_binding"]["status"]!="MATCHED" or not out["walkforward"].get("lanes"):
                raise ValueError("SOURCE_OR_WALKFORWARD_UNAVAILABLE")
            out["risk_matched_v209"]=matched_v209(all_dates,all_r,w,out["walkforward"])
            if out["risk_matched_v209"]["status"]!="DESCRIPTIVE_ONLY":out["status"]="PARTIAL_RESEARCH"
        except Exception:
            out["risk_matched_v209"]={"status":"BLOCKED","reason":"RISK_MATCH_DIAGNOSTICS_UNAVAILABLE"}
            out["status"]="PARTIAL_RESEARCH"
        from mc_optimizer_cro_candidates_v211 import build as candidate_build, blocked as candidate_blocked
        try:out["candidate_evidence_v211"]=candidate_build(parent,panel,out,all_dates,all_r,w,holdings,assets,ex)
        except Exception:out["candidate_evidence_v211"]=candidate_blocked()
        out["governance"]=governance(out)

    except ValueError as exc:
        out["reason"]=str(exc) if str(exc) in ("INSUFFICIENT_FULL_COHORT_HISTORY","INVALID_COMMON_SAMPLE","INVALID_CURRENT_WEIGHTS","NONPOSITIVE_ASSET_VARIANCE","INVALID_COVARIANCE") else "INPUT_OR_SOLVER_UNAVAILABLE"
    except Exception:
        out["reason"]="INPUT_OR_SOLVER_UNAVAILABLE"
    return out
