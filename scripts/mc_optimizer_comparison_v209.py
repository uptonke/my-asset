"""MC OPT 2.0.9: matched retrospective comparisons, never promotion evidence."""
import numpy as np
import mc_optimizer_walkforward as wf
import mc_optimizer_research as opt

BLOCKS=(4,8)
REPS=2000
SEED=209
MIN_WEEKS=26

def paired_interval(a,b,block,*,seed=SEED,reps=REPS):
    """Paired circular block resampling of observed net returns, conditional on targets.
    Not a refit or a confidence interval for prospective alpha."""
    a=np.asarray(a,float);b=np.asarray(b,float)
    if (a.ndim!=1 or a.shape!=b.shape or not np.isfinite(a).all() or not np.isfinite(b).all()
        or np.any(a<=-1) or np.any(b<=-1) or block not in BLOCKS):
        raise ValueError("INVALID_PAIRED_RETURNS")
    n=len(a)
    if n<MIN_WEEKS:return {"status":"INSUFFICIENT_SAMPLE","weeks":n,"block_weeks":block}
    rng=np.random.default_rng(seed)
    starts=rng.integers(0,n,size=(reps,(n+block-1)//block))
    ix=((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
    delta=np.prod(1+a[ix],axis=1)-np.prod(1+b[ix],axis=1)
    lo,hi=np.quantile(delta,[.025,.975])
    return {"status":"DESCRIPTIVE_ONLY","weeks":n,"block_weeks":block,"replications":reps,
            "observed_difference":float(np.prod(1+a)-np.prod(1+b)),
            "lower":float(lo),"upper":float(hi)}

def prefix(lanes):
    """Use only the exact shared contiguous prefix; never skip a failed week."""
    n=min((l["completed_weeks"] for l in lanes),default=0)
    if not n:return []
    dates=[x["date"] for x in lanes[0]["rows"][:n]]
    if any([x["date"] for x in l["rows"][:n]]!=dates for l in lanes):
        raise ValueError("MATCHED_DATE_MISMATCH")
    return dates

def metrics(lane,dates,*,intervals=False):
    n=len(dates)
    if not n:return {}
    out={}
    for name in wf.NAMES:
        rows=lane["strategies"][name]["weeks"][:n]
        if [x["date"] for x in rows]!=dates:raise ValueError("MATCHED_STRATEGY_DATE_MISMATCH")
        # Avoid fabricating terminal weights: only return metrics needed in this section.
        normalized=[{**x,"end_weights":x.get("end_weights")} for x in rows]
        m=wf.summarize(normalized)
        out[name]={k:m[k] for k in ("net_cumulative","annualized_vol","sharpe_zero_cash","max_drawdown_weekly","total_turnover","cost_initial_nav")}
        if intervals:
            a=[x["net_return"] for x in rows]
            out[name]["paired_intervals"]={b:[paired_interval(a,[x["net_return"] for x in lane["strategies"][b]["weeks"][:n]],k) for k in BLOCKS] for b in ("BUY_HOLD","PERIODIC_REBALANCE","MIN_VARIANCE") if b!=name and (b!="MIN_VARIANCE" or name=="ROBUST_MINIMAX_VARIANCE")}
    return out

def build_comparison(dates,r,w,lanes):
    available=[l for l in lanes if l["planned_weeks"]>0]
    out={"version":"MC OPT 2.0.9a–c","status":"DESCRIPTIVE_ONLY","research_only":True,
         "execution_permission":False,"basis":"CURRENT_COHORT_NOT_PIT_CONDITIONAL_PAIRED_BLOCKS",
         "common_window":{"status":"INSUFFICIENT_WINDOWS","dates":[],"lanes":[]},
         "cost_sensitivity":{"status":"INSUFFICIENT_SAMPLE","dates":[],"scenarios":[]},
         "original_lane_intervals":[]}
    for l in available:
        ds=[x["date"] for x in l["rows"]]
        if ds:
            out["original_lane_intervals"].append({"training_weeks":l["training_weeks"],"weeks":len(ds),"metrics":metrics(l,ds,intervals=True)})
    if len(available)>=2:
        start=max(max(l["training_weeks"],len(r)-wf.MAX_TEST) for l in available)
        aligned=[l if l.get("test_start")==dates[start] else wf.replay(dates,r,w,l["training_weeks"],common_start=start) for l in available]
        ds=prefix(aligned)
        out["common_window"]={"status":"PARTIAL_RESEARCH" if any(l["failure"] for l in aligned) else ("DESCRIPTIVE_ONLY" if len(ds)>=MIN_WEEKS else "INSUFFICIENT_SCORE_SAMPLE"),
            "dates":ds,"same_initial_allocation":True,"lanes":[{"training_weeks":l["training_weeks"],"failure":l["failure"],"metrics":metrics(l,ds)} for l in aligned]}
    eligible=[l for l in available if not l["failure"] and l["completed_weeks"]>=MIN_WEEKS]
    if eligible:
        # Fixed rule: longest qualifying training lane. Reoptimize with stressed fee rates.
        base=max(eligible,key=lambda l:l["training_weeks"])
        k=base["training_weeks"]
        rates=(opt.COST,.005,.01)
        scenarios=[base]+[wf.replay(dates,r,w,k,rate=rate) for rate in rates[1:]]
        ds=prefix(scenarios)
        out["cost_sensitivity"]={"status":"PARTIAL_RESEARCH" if any(l["failure"] for l in scenarios) else "DESCRIPTIVE_ONLY",
            "training_weeks":k,"dates":ds,"scenarios":[{"cost_bps":int(round(rate*10000)),"failure":l["failure"],"metrics":metrics(l,ds)} for rate,l in zip(rates,scenarios)]}
    return out
