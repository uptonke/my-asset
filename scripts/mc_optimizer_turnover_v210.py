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

def solve_penalized(train,w0,name,penalty):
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
    res=minimize(obj,x0,jac=lambda x:grad,method="SLSQP",
        bounds=[(0,float(v)) for v in upper]+[(0,2*cap)]*n+[(0,None)],
        constraints=[{"type":"eq","fun":lambda x:eq@x-budget,"jac":lambda x:eq},
        {"type":"ineq","fun":lambda x:b-a@x,"jac":lambda x:-a},
        {"type":"ineq","fun":lambda x:np.array([x[-1]-x[:n]@c@x[:n] for c in cs]),
         "jac":lambda x:np.array([np.r_[-2*c@x[:n],np.zeros(n),1.] for c in cs])}],
        options={"ftol":1e-12,"maxiter":500})
    w=res.x[:n];turn=float(np.abs(w-w0).sum()/2);v=risk(w)
    if (not res.success or not np.isfinite(res.x).all() or abs(w.sum()-budget)>opt.TOL
        or np.any(w<0) or np.any(w>upper+opt.TOL) or turn>cap+opt.TOL or np.any(a@res.x>b+opt.TOL)
        or abs(v-res.x[-1])>opt.TOL or v+penalty*turn>risk(w0)+opt.TOL):
        raise ValueError("PENALIZED_SOLVE_FAILED")
    return wf.full_weights(w)

def replay(dates,r,w0,train_weeks,start,name,penalty):
    pre=wf.full_weights(w0);nav=1.;rows=[];failure=None
    for i in range(start,len(r)):
        rebal=(i-start)%wf.REBALANCE==0
        try:
            target=solve_penalized(r[i-train_weeks:i],pre[:-1],name,penalty) if rebal else pre.copy()
            target,fee,turn,clip,residual=wf.execute(pre,target) if rebal else (target,0.,0.,False,0.)
            gross=float(1+target[:-1]@r[i]);net=(1-fee)*gross
            end=target*np.r_[1+r[i],1.]/gross
            if not np.isfinite(end).all() or np.any(end<0) or abs(end.sum()-1)>1e-10 or not np.isfinite(net) or net<=0:
                raise ValueError("INVALID_WEALTH")
            rows.append({"date":dates[i],"training_end":dates[i-1],"net_return":net-1,"gross_return":gross-1,
                         "rebalance":rebal,"turnover":turn,"cost_initial_nav":fee*nav,"cap_adjusted":clip,
                         "target_weights":target.tolist(),"end_weights":end.tolist()})
            nav*=net;pre=end
        except Exception:
            failure={"date":dates[i],"reason":"SOLVE_OR_EXECUTION_FAILED"};break
    return rows,failure

def build(dates,r,w,lanes):
    eligible=[l for l in lanes if l["completed_weeks"]>=26 and l["failure"] is None]
    out={"version":"MC OPT 2.0.10b","status":"INSUFFICIENT_SAMPLE","research_only":True,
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
        out["rows"].append({"strategy":name,"penalty":p,"failure":f,"metrics":None if m is None else
            {key:m[key] for key in ("net_cumulative","annualized_vol","sharpe_zero_cash","max_drawdown_weekly","total_turnover","cost_initial_nav","rebalance_count","trade_count")}})
    return out

def history_diagnostic(audit):
    """Expose existing exact overlap and suffix diagnostics; never stitch or impute."""
    out={"version":"MC OPT 2.0.10a","status":"DESCRIPTIVE_ONLY","selected":audit.get("selected"),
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
                        "last_valid_return","first_blocking_date_backwards","source_quality","source_reason","classification")}
                      for a in lane["assets"]]})
    overlap=audit.get("overlap") or {}
    out["overlap"]={k:overlap.get(k) for k in ("paired_valid_returns","changed_pairs","availability_changes","minimum_paired_per_asset")}
    out["conflicts"]=[{k:a.get(k) for k in ("asset_id","status","changed_pairs","canonical_only","extended_only","max_abs_difference_bp","max_difference_date","conflict_classifications")}
                      for a in overlap.get("asset_details",[]) if a.get("status")!="MATCHED"]
    return out
