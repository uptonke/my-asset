"""Objective-preserving projection using only frozen signal training returns."""
import numpy as np
from scipy.optimize import minimize
from performance_dynamic_oos import transition
from performance_currency_rebalance import GROUPS,group_risk,CASH
from run_constrained_optimizer import POLICY,constraint_matrix,feasibility
from cost_walk_forward import trade_cost

def objective_transition(s,target,market,cap,rates,train,method,budget):
    base,status,d,cost,turn=transition(s,target,market,cap,rates)
    if base is None or method not in ("risk_budget","minimum_variance"):
        return base,status,d,cost,turn
    try:
        cols=sorted(set(s["weights"])|set(target));n=len(cols)
        before=np.array([s["weights"].get(t,0.) for t in cols])
        seed=np.array([base.get(t,0.) for t in cols])
        buckets={t:"cash" if t==CASH else market["assets"][t]["bucket"] for t in cols}
        A,b,bounds,_=constraint_matrix(cols,buckets,POLICY)
        bounds=[v if t in target else (0.,0.) for t,v in zip(cols,bounds)]
        ids=[i for i,t in enumerate(cols) if t in target]
        X=train[[cols[i] for i in ids]].to_numpy(dtype=float)
        if len(X)<2 or not np.isfinite(X).all():raise ValueError("Invalid frozen covariance")
        cov=np.atleast_2d(np.cov(X,rowvar=False,ddof=1))*52
        G=np.array([[buckets[cols[i]]==g for i in ids] for g in GROUPS],dtype=float)
        scale=max(float(np.max(np.abs(cov))),1e-12)
        def obj(w):
            v=w[ids]
            if method=="minimum_variance":return float(v@cov@v/scale)
            try:_,p=group_risk(cov,v,G);return float(np.sum((p-budget)**2))
            except ValueError:return 1e6
        val0=obj(seed)
        if not np.isfinite(val0) or val0>=1e6:raise ValueError("Invalid L1 objective")
        d.update(l1_objective=val0,executed_objective=val0)
        if status=="REBALANCED":return base,status,d,cost,turn
        I=np.eye(n)
        C=np.vstack([np.c_[A,np.zeros_like(A)],np.c_[I,-I],np.c_[-I,-I],
                     np.r_[np.zeros(n),np.ones(n)][None,:]])
        lim=np.r_[b,before,-before,2*cap]
        E=np.r_[np.ones(n),np.zeros(n)][None,:]
        z=minimize(lambda z:obj(z[:n]),np.r_[seed,np.abs(seed-before)],method="SLSQP",
            bounds=bounds+[(0.,1.)]*n,constraints=[{"type":"eq","fun":lambda z:E@z-1,"jac":lambda z:E},
            {"type":"ineq","fun":lambda z:lim-C@z,"jac":lambda z:-C}],options={"maxiter":700,"ftol":1e-11})
        w=z.x[:n];v=obj(w)
        if not z.success or not np.isfinite(w).all() or not np.isfinite(v) or not feasibility(w,A,b,bounds) or np.abs(w-before).sum()/2>cap+1e-7 or v>val0+1e-10:
            raise ValueError("Objective solver failed or worsened L1")
        if v>=val0-1e-10:return base,status,d,cost,turn
        r=np.array([0. if t==CASH else rates[buckets[t]]/10000 for t in cols])
        cost,_=trade_cost(before,w,r)
        d["executed_objective"]=v
        return dict(zip(cols,map(float,w))),"REBALANCED_OBJECTIVE_PROJECTED",d,cost,float(np.abs(w-before).sum()/2)
    except Exception as exc:
        d["reason_codes"].append("OBJECTIVE_FALLBACK_L1")
        d["objective_fallback_reason"]=str(exc)[:150]
        return base,status,d,cost,turn
