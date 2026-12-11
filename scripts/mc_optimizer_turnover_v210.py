"""MC OPT 2.0.10: predeclared turnover-penalized variance research.
No model selection, execution, forward evidence or changes to existing candidates.
"""
import numpy as np
from scipy.optimize import minimize
import mc_optimizer_research as opt
import mc_optimizer_robust as robust
import mc_optimizer_walkforward as wf

PENALTIES=(0.,.01,.05,.20)
NAMES=("MIN_VARIANCE","ROBUST_MINIMAX_VARIANCE")

def solve_penalized(train,w0,name,penalty,*,diagnostics=None):
    """Minimize variance / max diagonal variance + penalty * one-way target turnover.
    For robust variance, minimize epigraph of worst of the three shrinkages.
    Penalty is dimensionless research regularization, not a transaction fee.
    """
    if name not in NAMES or penalty not in PENALTIES:raise ValueError("INVALID_PENALTY_SPEC")
    r=np.asarray(train,float);w0=np.asarray(w0,float)
    if r.ndim!=2 or r.shape[1]!=len(w0) or len(r) not in wf.TRAIN_WINDOWS or not np.isfinite(r).all():
        raise ValueError("INVALID_TRAIN")
    if not np.isfinite(w0).all() or np.any(w0<0) or not 0<w0.sum()<=1+1e-10:
        raise ValueError("INVALID_WEIGHTS")
    n=len(w0);sample=np.cov(r,rowvar=False,ddof=1)
    cs=[robust.covariance(sample,s) for s in (robust.SHRINKAGES if name==NAMES[1] else (opt.SHRINK,))]
    if any(np.linalg.eigvalsh(c).min()<=0 for c in cs):raise ValueError("INVALID_COVARIANCE")
    scale=max(float(np.diag(c).max()) for c in cs)
    cs=[c/scale for c in cs]
    cap=opt.CAP;upper=np.maximum(.2,w0);budget=w0.sum()
    a=np.vstack((np.c_[np.eye(n),-np.eye(n),np.zeros(n)],np.c_[-np.eye(n),-np.eye(n),np.zeros(n)],np.r_[np.zeros(n),np.ones(n),0.][None,:]))
    b=np.r_[w0,-w0,2*cap];eq=np.r_[np.ones(n),np.zeros(n+1)][None,:]
    risk=lambda w:max(float(w@c@w) for c in cs)
    x0=np.r_[w0,np.zeros(n),risk(w0)]
    obj=lambda x:float(x[-1]+penalty*np.sum(x[n:2*n])/2)
    grad=np.r_[np.zeros(n),np.full(n,penalty/2),1.]
    # The single-covariance objective is a convex quadratic with linear
    # constraints; avoid the unnecessary nonlinear epigraph in this lane.
    # Preserve the same objective, budget and execution tolerance.
    constraints=[{"type":"eq","fun":lambda x:eq@x-budget,"jac":lambda x:eq},
        {"type":"ineq","fun":lambda x:b-a@x,"jac":lambda x:-a}]
    epigraph={"type":"ineq","fun":lambda x:np.array([x[-1]-x[:n]@c@x[:n] for c in cs]),
        "jac":lambda x:np.array([np.r_[-2*c@x[:n],np.zeros(n),1.] for c in cs])}
    bounds=[(0,float(v)) for v in upper]+[(0,2*cap)]*n+[(0,None)]
    attempts=[]
    methods=("DIRECT_QP","EPIGRAPH") if len(cs)==1 else ("EPIGRAPH",)
    for method in methods:
        if method=="DIRECT_QP":
            c=cs[0]
            fun=lambda x:float(x[:n]@c@x[:n]+penalty*np.sum(x[n:2*n])/2)
            jac=lambda x:np.r_[2*c@x[:n],np.full(n,penalty/2),0.]
            bc=bounds[:-1]+[(0,0)]
            initial=x0.copy();initial[-1]=0.
            cons=constraints
        else:
            fun,jac,bc,initial,cons=obj,lambda x:grad,bounds,x0,constraints+[epigraph]
        try:
            res=minimize(fun,initial,jac=jac,method="SLSQP",bounds=bc,
                constraints=cons,options={"ftol":1e-12,"maxiter":500})
            x=np.asarray(res.x,float);w=x[:n]
            if not np.isfinite(x).all():
                attempts.append({"method":method,"reason":"NONFINITE_SOLUTION","solver_status":int(res.status)})
                continue
            turn=float(np.abs(w-w0).sum()/2);v=risk(w)
            checks={"SOLVER_STATUS":not res.success,
                    "BUDGET":abs(w.sum()-budget)>1e-10,
                    "LONG_ONLY":bool(np.any(w<0)),
                    "CONCENTRATION":bool(np.any(w>upper+opt.TOL)),
                    "TURNOVER":turn>cap+opt.TOL,
                    "LINEAR_CONSTRAINT":bool(np.any(a@x>b+opt.TOL)),
                    "EPIGRAPH":method=="EPIGRAPH" and abs(v-x[-1])>opt.TOL,
                    "OBJECTIVE":v+penalty*turn>risk(w0)+opt.TOL,
                    "ABS_TRADE":penalty>0 and abs(float(np.sum(x[n:2*n])/2)-turn)>opt.TOL}
            reasons=[k for k,vv in checks.items() if vv]
            if not reasons:
                target=wf.full_weights(w)
                if abs(target[-1]-(1-budget))>1e-10:reasons.append("CASH_BUDGET")
                else:
                    if diagnostics is not None:
                        diagnostics.update(method=method,attempts=attempts,solver_status=int(res.status))
                    return target
            attempts.append({"method":method,"reason":"+".join(reasons),"solver_status":int(res.status),
                "budget_residual":float(w.sum()-budget),"min_weight":float(w.min()),
                "turnover_excess":max(0.,turn-cap),"objective_excess":max(0.,v+penalty*turn-risk(w0))})
        except Exception:
            attempts.append({"method":method,"reason":"SOLVER_EXCEPTION"})
    if diagnostics is not None:diagnostics.update(attempts=attempts)
    raise ValueError("PENALIZED_SOLVE_FAILED")

def replay(dates,r,w0,train_weeks,start,name,penalty):
    pre=wf.full_weights(w0);nav=1.;rows=[];failure=None
    for i in range(start,len(r)):
        rebal=(i-start)%wf.REBALANCE==0
        diag={};stage="SOLVE"
        try:
            target=solve_penalized(r[i-train_weeks:i],pre[:-1],name,penalty,diagnostics=diag) if rebal else pre.copy()
            stage="EXECUTE"
            target,fee,turn,clip,residual=wf.execute(pre,target) if rebal else (target,0.,0.,False,0.)
            stage="WEALTH"
            gross=float(1+target[:-1]@r[i]);net=(1-fee)*gross
            end=target*np.r_[1+r[i],1.]/gross
            if not np.isfinite(end).all() or np.any(end<0) or abs(end.sum()-1)>1e-10 or not np.isfinite(net) or net<=0:
                raise ValueError("INVALID_WEALTH")
            rows.append({"date":dates[i],"training_end":dates[i-1],"net_return":net-1,"gross_return":gross-1,
                         "rebalance":rebal,"turnover":turn,"cost_initial_nav":fee*nav,"cap_adjusted":clip,
                         "target_weights":target.tolist(),"end_weights":end.tolist(),"solver_diagnostic":diag})
            nav*=net;pre=end
        except Exception as exc:
            reason=str(exc) if isinstance(exc,ValueError) and str(exc) in ("PENALIZED_SOLVE_FAILED","INVALID_TRAIN","INVALID_WEIGHTS","INVALID_COVARIANCE","INVALID_WEALTH","INVALID_EXECUTION_INPUT","FEE_CLOSURE_FAILED","TRADE_CLOSURE_FAILED") else "UNCLASSIFIED_FAILURE"
            failure={"date":dates[i],"reason":reason,"stage":stage,"solver_diagnostic":diag};break
    return rows,failure

def build(dates,r,w,lanes):
    eligible=[l for l in lanes if l["completed_weeks"]>=26 and l["failure"] is None]
    out={"version":"MC OPT 2.0.10b.1","status":"INSUFFICIENT_SAMPLE","research_only":True,
         "execution_permission":False,"penalties":list(PENALTIES),"objective":"NORMALIZED_WEEKLY_VARIANCE_PLUS_L1_ONEWAY_TURNOVER",
         "cost_per_side":opt.COST,"rows":[],"common_weeks":0}
    if not eligible:return out
    k=max(l["training_weeks"] for l in eligible)
    start=max(k,len(r)-wf.MAX_TEST)
    runs=[(name,p,*replay(dates,r,w,k,start,name,p)) for name in NAMES for p in PENALTIES]
    n=min(len(rows) for _,_,rows,_ in runs)
    out.update(training_weeks=k,common_weeks=n,start=dates[start] if n else None,end=dates[start+n-1] if n else None,
               status="PARTIAL_RESEARCH" if any(f for _,_,_,f in runs) else "DESCRIPTIVE_ONLY" if n>=26 else "INSUFFICIENT_SAMPLE")
    for name,p,rows,f in runs:
        if [x["date"] for x in rows[:n]]!=list(dates[start:start+n]):raise ValueError("UNMATCHED_PREFIX")
        m=wf.summarize(rows[:n])
        out["rows"].append({"strategy":name,"penalty":p,"failure":f,"solver_methods":{method:sum(x["solver_diagnostic"].get("method")==method for x in rows[:n]) for method in ("DIRECT_QP","EPIGRAPH")},"metrics":None if m is None else
            {key:m[key] for key in ("net_cumulative","annualized_vol","sharpe_zero_cash","max_drawdown_weekly","total_turnover","cost_initial_nav","rebalance_count","trade_count")}})
    from mc_optimizer_penalty_validation_v210 import paired,nested
    try:
        out["paired_v210b2"]=paired(runs,n)
    except Exception:
        out["paired_v210b2"]={"version":"MC OPT 2.0.10b.2","status":"BLOCKED","reason":"PAIRED_VALIDATION_FAILED"}
    try:
        out["nested_v210b3"]=nested(dates,r,w,26)
    except Exception:
        out["nested_v210b3"]={"version":"MC OPT 2.0.10b.3","status":"BLOCKED","reason":"NESTED_VALIDATION_FAILED"}
    from mc_optimizer_penalty_robustness_v210 import multiplicity
    try:
        out["multiplicity_v210b6"]=multiplicity(runs,n)
    except Exception:
        out["multiplicity_v210b6"]={"version":"MC OPT 2.0.10b.6","status":"BLOCKED","reason":"MULTIPLICITY_VALIDATION_FAILED"}
    return out

def history_diagnostic(audit):
    """Expose existing exact overlap and suffix diagnostics; never stitch or impute."""
    out={"version":"MC OPT 2.0.10a.1–a.2","status":"DESCRIPTIVE_ONLY","selected":audit.get("selected"),
         "extended_status":audit.get("extended_status"),"extended_reason":audit.get("extended_reason"),
         "selection_rule":audit.get("selection_rule"),"lanes":[]}
    for name in ("canonical","extended"):
        lane=audit.get(name)
        if not isinstance(lane,dict):continue
        n=lane["common_contiguous_weeks"]
        out["lanes"].append({"source":name.upper(),"grid_weeks":lane["grid_weeks"],"common_weeks":n,
            "limiting_assets":lane["limiting_assets"],"weeks_to_104_training":max(0,104-n),
            "weeks_to_104_plus_26_test":max(0,130-n),
            "assets":[{k:a.get(k) for k in ("asset_id","weight","valid_weeks","latest_contiguous_weeks","first_valid_return",
                        "last_valid_return","first_blocking_date_backwards","source_quality","source_reason","classification","gap_endpoint_evidence")}
                      for a in lane["assets"]]})
    overlap=audit.get("overlap") or {}
    out["overlap"]={k:overlap.get(k) for k in ("paired_valid_returns","changed_pairs","availability_changes","minimum_paired_per_asset")}
    out["conflicts"]=[{k:a.get(k) for k in ("asset_id","status","changed_pairs","canonical_only","extended_only","max_abs_difference_bp","max_difference_date","conflict_classifications","precision_classifications","max_conflict_reconciliation")}
                      for a in overlap.get("asset_details",[]) if a.get("status")!="MATCHED"]
    return out
