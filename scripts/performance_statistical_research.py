"""Matched risk-share bridge and conditional paired circular block bootstrap."""
import math
import numpy as np
import pandas as pd
from performance_currency_rebalance import GROUPS
from performance_oos_risk_budget import METHODS

def aligned(a,b,method,other=None):
    if a.get("start")!=b.get("start") or a.get("initial_weights")!=b.get("initial_weights"):
        raise ValueError("Paired initial conditions differ")
    x=a.get("weekly_detail",{}).get(method,[]);y=b.get("weekly_detail",{}).get(other or method,[])
    n=min(len(x),len(y));x=x[:n];y=y[:n]
    if [r["date"] for r in x]!=[r["date"] for r in y]:raise ValueError("Paired dates differ")
    if any((pd.Timestamp(v["date"])-pd.Timestamp(u["date"])).days!=7 for u,v in zip(x,x[1:])):raise ValueError("Noncontiguous weeks")
    return x,y

def realized(rows):
    z=np.array([r["groups"] for r in rows]);g=np.array([r["gross"] for r in rows])
    if len(rows)<20 or np.var(g,ddof=1)<=1e-14:return None
    if not np.allclose(z.sum(axis=1),g,atol=1e-10):raise ValueError("Gross identity")
    v=np.cov(z.T,g,ddof=1)[:-1,-1]/np.var(g,ddof=1)
    if not np.isfinite(v).all() or not np.isclose(v.sum(),1.,atol=1e-8):raise ValueError("Risk identity")
    return v

def risk_bridge(a,b,budget):
    out={"status":"INSUFFICIENT_SAMPLE","observed_weeks":len(a),"phases":{}}
    for phase in ("all","waiting","execution","deferred","holding"):
        pairs=[(x,y) for x,y in zip(a,b) if (phase=="all" or x["phase"]==y["phase"]==phase)
            and all(r.get(k) is not None for r in (x,y) for k in ("signal","execution","drift"))]
        row={"paired_weeks":len(pairs),"status":"INSUFFICIENT_SAMPLE"};out["phases"][phase]=row
        if len(pairs)<20:continue
        for j,label in enumerate(("l1","objective")):
            rows=[p[j] for p in pairs];real=realized(rows)
            if real is None:break
            sig,exe,drift=[np.mean([r[k] for r in rows],axis=0) for k in ("signal","execution","drift")]
            pieces=[sig-budget,exe-sig,drift-exe,real-drift]
            err=float(np.max(np.abs(real-budget-sum(pieces)))*100)
            if err>1e-7:raise ValueError("Risk bridge identity")
            row[label]={"rmse_pp":float(np.sqrt(np.mean((real-budget)**2))*100),"identity_error_pp":err,
                "groups":[{"bucket":g,"budget_pct":float(budget[i]*100),"realized_pct":float(real[i]*100),
                 **{k:float(v[i]*100) for k,v in zip(("signal_gap_pp","execution_gap_pp","drift_gap_pp","realization_residual_pp"),pieces)}}
                 for i,g in enumerate(GROUPS)]}
        if "l1" in row and "objective" in row:row["status"]="RESEARCH_ONLY"
    out["status"]=out["phases"]["all"]["status"]
    return out

def bootstrap_pair(a,b,budget,*,draws=1000,seed=3106,blocks=(4,8,13)):
    n=len(a);out={"status":"INSUFFICIENT_SAMPLE","weeks":n,"draws":draws,"seed":seed,"blocks":[]}
    if n<52:return out
    X=np.array([r["net"] for r in a]);Y=np.array([r["net"] for r in b])
    A=np.array([r["groups"] for r in a]);B=np.array([r["groups"] for r in b])
    if not np.isfinite(X).all() or not np.isfinite(Y).all() or min(X.min(),Y.min())<=-1:raise ValueError("Invalid returns")
    def rmse(z):
        g=z.sum(axis=-1);c=g-g.mean(axis=-1,keepdims=True);den=(c*c).sum(axis=-1)
        num=(z*c[...,None]).sum(axis=-2)
        share=np.divide(num,den[...,None],out=np.full_like(num,np.nan),where=den[...,None]>1e-14)
        return np.sqrt(np.mean((share-budget)**2,axis=-1))*100
    v=float(rmse(B)-rmse(A))
    out.update(status="RESEARCH_ONLY",return_delta_pp=float((np.prod(1+Y)-np.prod(1+X))*100),rmse_delta_pp=v if math.isfinite(v) else None)
    for size in blocks:
        rng=np.random.default_rng(seed+size)
        starts=rng.integers(0,n,size=(draws,math.ceil(n/size)))
        idx=((starts[...,None]+np.arange(size))%n).reshape(draws,-1)[:,:n]
        rd=(np.prod(1+Y[idx],axis=1)-np.prod(1+X[idx],axis=1))*100
        md=rmse(B[idx])-rmse(A[idx]);finite=md[np.isfinite(md)]
        out["blocks"].append({"block_weeks":size,"return_delta_ci95_pp":list(map(float,np.percentile(rd,[2.5,97.5]))),
            "rmse_delta_ci95_pp":list(map(float,np.percentile(finite,[2.5,97.5]))) if len(finite)>=.95*draws else None,"rmse_valid_draws":len(finite)})
    return out

def regimes(a,b,bh):
    out={}
    for label in ("positive_prior_13w","nonpositive_prior_13w"):
        ids=[i for i in range(13,len(a)) if (np.prod([1+r["net"] for r in bh[i-13:i]])>1)==(label=="positive_prior_13w")]
        out[label]={"weeks":len(ids),"mean_weekly_excess_pp":float(np.mean([b[i]["net"]-a[i]["net"] for i in ids])*100) if ids else None}
    return out

def paired_research(l1,objective,budget):
    out={"status":"UNAVAILABLE","execution_permission":False,"methods":{}}
    if not l1.get("evaluation_weeks") or not objective.get("evaluation_weeks"):return out
    for m in METHODS:
        a,b=aligned(l1,objective,m);bh=objective["weekly_detail"]["buy_hold"][:len(a)]
        if not a:continue
        if [r["date"] for r in bh]!=[r["date"] for r in b]:raise ValueError("Benchmark dates")
        out["methods"][m]={"weeks":len(a),"start":l1["start"],"end":a[-1]["date"],
            "net_delta_pp":float((np.prod([1+r["net"] for r in b])-np.prod([1+r["net"] for r in a]))*100),
            "risk_bridge":risk_bridge(a,b,budget),"objective_vs_l1":bootstrap_pair(a,b,budget),
            "objective_vs_buy_hold":bootstrap_pair(bh,b,budget),"regimes_vs_buy_hold":regimes(bh,b,bh)}
    out["status"]=("PARTIAL_RESEARCH_ONLY" if any(r.get("status")=="PARTIAL_RESEARCH_ONLY" or r.get("stop_reason") for r in (l1,objective))
        or l1.get("evaluation_weeks")!=objective.get("evaluation_weeks") else "RESEARCH_ONLY") if out["methods"] else "UNAVAILABLE"
    return out
