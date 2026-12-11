"""Predeclared matched penalty matrix, selection stability and multiplicity.
Research only; no selection of a production candidate from these results.
"""
import math
import numpy as np
import mc_optimizer_walkforward as wf
from mc_optimizer_turnover_v210 import NAMES,PENALTIES,replay
from mc_optimizer_comparison_v209 import BLOCKS

def metrics(rows):
    m=wf.summarize(rows)
    return {k:m[k] for k in ("net_cumulative","annualized_vol","sharpe_zero_cash","max_drawdown_weekly","total_turnover","cost_initial_nav")} if m else None

def matched(dates,r,w,train,start,adaptive_runs):
    runs=[]
    for name,a,b,receipts,f,g in adaptive_runs:
        runs.extend([(name,"ADAPTIVE",a,f),(name,0.,b,g)])
        for p in PENALTIES[1:]:
            z,h=replay(dates,r,w,train,start,name,p)
            runs.append((name,p,z,h))
    n=min((len(z) for _,_,z,_ in runs),default=0)
    ds=list(dates[start:start+n])
    rows=[]
    for name,p,z,f in runs:
        if [x["date"] for x in z[:n]]!=ds:raise ValueError("MATCHED_DATE_MISMATCH")
        rows.append({"strategy":name,"penalty":p,"failure":f,"metrics":metrics(z[:n])})
    return {"version":"MC OPT 2.0.10b.4","status":"PARTIAL_RESEARCH" if any(f for _,_,_,f in runs) else "DESCRIPTIVE_ONLY" if n>=26 else "INSUFFICIENT_SAMPLE","common_weeks":n,"start":ds[0] if n else None,"end":ds[-1] if n else None,"rows":rows,"research_only":True,"execution_permission":False}

def stability(adaptive_runs,dates,r,start,n):
    out=[]
    for name,a,b,receipts,f,g in adaptive_runs:
        chosen=[e for e in receipts if e["outer_date"] in dates[start:start+n]]
        states={}
        for e in chosen:
            i=dates.index(e["outer_date"])
            # Ex ante equal-weight current-cohort proxy; no fitted threshold.
            x=np.asarray(r[i-26:i]).mean(axis=1)
            state=("UP" if np.prod(1+x)>=1 else "DOWN")+"_"+("RISING_VOL" if x[13:].std(ddof=1)>x[:13].std(ddof=1) else "NONRISING_VOL")
            j=i-start;end=min(j+wf.REBALANCE,n)
            if end-j!=wf.REBALANCE:continue
            delta=math.prod(1+z["net_return"] for z in a[j:end])-math.prod(1+z["net_return"] for z in b[j:end])
            states.setdefault(state,[]).append(delta)
        margins=[sorted([s["utility"] for s in e["scores"]],reverse=True) for e in chosen]
        loo=[v==e["selected"] for e in chosen for v in e.get("leave_block_out",[])]
        out.append({"strategy":name,"origins":len(chosen),"selection_counts":{str(p):sum(e["selected"]==p for e in chosen) for p in PENALTIES},
            "switches":sum(x["selected"]!=y["selected"] for x,y in zip(chosen,chosen[1:])),
            "mean_top_two_utility_gap":float(np.mean([s[0]-s[1] for s in margins])) if margins else None,
            "leave_block_out_agreement":float(np.mean(loo)) if loo else None,"leave_block_out_trials":len(loo),
            "regimes":[{"state":k,"complete_origins":len(v),"mean_net_excess":float(np.mean(v))} for k,v in sorted(states.items())]})
    return {"version":"MC OPT 2.0.10b.5","status":"DESCRIPTIVE_ONLY" if n>=26 else "INSUFFICIENT_SAMPLE","basis":"EX_ANTE_EQUAL_WEIGHT_26W_DIRECTION_AND_13W_VOL_CHANGE_CONDITIONAL_LEAVE_BLOCK_OUT_NO_REFIT","rows":out,"research_only":True,"execution_permission":False}

def multiplicity(runs,n):
    """Bonferroni simultaneous percentile intervals for all 12 fixed contrasts.
    The bootstrap is conditional on realized policies; no claim of correcting
    all prior research or selecting a true winning strategy.
    """
    out={"version":"MC OPT 2.0.10b.6","status":"INSUFFICIENT_SAMPLE","family_size":12,"family_alpha":.05,"replications":10000,
         "basis":"BONFERRONI_CONDITIONAL_PERCENTILE_BLOCK_BOOTSTRAP_APPROXIMATE_NO_REFIT",
         "research_only":True,"execution_permission":False,"rows":[]}
    if n<26:return out
    by={(name,p):z[:n] for name,p,z,_ in runs}
    ref=[x["date"] for x in next(iter(by.values()))]
    if len(ref)!=n or any([x["date"] for x in z]!=ref for z in by.values()):raise ValueError("MULTIPLICITY_DATE_MISMATCH")
    arrays={k:np.array([x["net_return"] for x in v],float) for k,v in by.items()}
    if any(not np.isfinite(a).all() or np.any(a<=-1) for a in arrays.values()):raise ValueError("INVALID_RETURN")
    reps=out["replications"];tail=.05/(2*out["family_size"])
    for block in BLOCKS:
        rng=np.random.default_rng(2106+block)
        starts=rng.integers(0,n,size=(reps,(n+block-1)//block))
        ix=((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
        boot={k:np.prod(1+a[ix],axis=1) for k,a in arrays.items()}
        for name in NAMES:
            for p in PENALTIES[1:]:
                d=boot[name,p]-boot[name,0.]
                lo,hi=np.quantile(d,[tail,1-tail])
                out["rows"].append({"strategy":name,"penalty":p,"block_weeks":block,"weeks":n,
                    "observed_difference":float(np.prod(1+arrays[name,p])-np.prod(1+arrays[name,0.])),
                    "lower":float(lo),"upper":float(hi),"excludes_zero":bool(lo>0 or hi<0)})
    out["status"]="DESCRIPTIVE_ONLY"
    return out
