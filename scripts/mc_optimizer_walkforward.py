"""MC OPT 2.0.7: chronological current-cohort replay, not historical PIT."""
from datetime import date,timedelta
import hashlib
import json
import math
import numpy as np
import mc_optimizer_research as opt
import mc_optimizer_robust as robust

TRAIN_WINDOWS=(26,52,104)
MAX_TEST=104
REBALANCE=4
MIN_DESCRIPTIVE=26
NAMES=("BUY_HOLD","PERIODIC_REBALANCE","MIN_VARIANCE","MAX_SHARPE_CANDIDATE",
       "MIN_EMPIRICAL_ES95_PLUS_COST","ROBUST_MINIMAX_VARIANCE")


def full_weights(w):
    w=np.asarray(w,dtype=float)
    if w.ndim!=1 or not np.isfinite(w).all() or np.any(w < -1e-10) or w.sum()>1+1e-10:
        raise ValueError("INVALID_WEIGHTS")
    w=np.maximum(w,0)
    return np.r_[w,max(0.,1-w.sum())]/max(1.,w.sum())


def execute(pre,target,cap=opt.CAP,rate=opt.COST):
    """Target is a post-fee NAV allocation. Solve fee against actual risky trades.
    Limit half gross traded risky notional / pretrade NAV, including fee effects.
    Cash trades themselves are not charged. Both legs use the same rate.
    """
    pre=np.asarray(pre,dtype=float);target=np.asarray(target,dtype=float)
    if (pre.shape!=target.shape or pre.ndim!=1 or not np.isfinite(pre).all() or not np.isfinite(target).all()
        or np.any(pre<0) or np.any(target<0) or abs(pre.sum()-1)>1e-10 or abs(target.sum()-1)>1e-10
        or not 0<=cap<=1 or not 0<=rate<=.1):raise ValueError("INVALID_EXECUTION_INPUT")
    def attempt(t):
        fee=0.
        for _ in range(30):
            trades=(1-fee)*t[:-1]-pre[:-1]
            nxt=rate*float(np.abs(trades).sum())
            if abs(nxt-fee)<1e-14:
                fee=nxt;break
            fee=nxt
        trades=(1-fee)*t[:-1]-pre[:-1]
        if not math.isclose(fee,rate*float(np.abs(trades).sum()),abs_tol=1e-12):
            raise ValueError("FEE_CLOSURE_FAILED")
        return fee,float(np.abs(trades).sum()/2),trades
    fee,turn,trades=attempt(target)
    clipped=turn>cap+1e-12
    if clipped:
        lo,hi=0.,1.
        for _ in range(50):
            mid=(lo+hi)/2
            if attempt(pre+mid*(target-pre))[1]<=cap:lo=mid
            else:hi=mid
        target=pre+lo*(target-pre)
        fee,turn,trades=attempt(target)
    cash_residual=float((1-fee)*target[-1]-(pre[-1]-trades.sum()-fee))
    if abs(cash_residual)>1e-10 or turn>cap+1e-10 or not 0<=fee<1:
        raise ValueError("TRADE_CLOSURE_FAILED")
    return target,fee,turn,clipped,cash_residual


def targets(train,pre,name,initial,*,rate=opt.COST):
    if name=="BUY_HOLD":return pre.copy()
    if name=="PERIODIC_REBALANCE":
        # Restore initial allocation only as far as grandfathered concentration permits.
        delta=initial-pre;upper=np.maximum(.2,pre[:-1]);up=delta[:-1]>0
        fraction=min(1.,float(np.min((upper[up]-pre[:-1][up])/delta[:-1][up]))) if np.any(up) else 1.
        return pre+max(0.,fraction)*delta
    w=pre[:-1]
    if w.sum()<=1e-12:raise ValueError("NO_RISKY_EXPOSURE")
    b=opt.solve(train,w,walk_forward=True,cost_per_side=rate)
    if name=="ROBUST_MINIMAX_VARIANCE":
        s=np.asarray(b["sample_covariance_weekly"])
        covs={str(a):robust.covariance(s,a) for a in robust.SHRINKAGES}
        rec=robust.minimax(train,w,covs)
        if rec["status"]=="RESEARCH_ONLY":
            known=[max(float(np.asarray(c["weights"])@v@np.asarray(c["weights"])) for v in covs.values())
                   for c in b["candidates"] if c["status"]=="RESEARCH_ONLY"]
            if rec["worst_variance_weekly"]>min(known)+1e-10:raise ValueError("MINIMAX_WORSE_THAN_FEASIBLE")
    else:
        rec=next(c for c in b["candidates"] if c["name"]==name)
    if rec["status"]!="RESEARCH_ONLY":raise ValueError("CANDIDATE_SOLVER_FAILED")
    return full_weights(rec["weights"])


def summarize(rows):
    n=len(rows)
    if not n:return None
    net=np.array([x["net_return"] for x in rows])
    gross=np.array([x["gross_return"] for x in rows])
    nav=np.r_[1.,np.cumprod(1+net)]
    sd=float(net.std(ddof=1)) if n>1 else 0.
    mass=n*.05;loss=np.sort(-net)[::-1];k=int(math.floor(mass))
    es=float((loss[:k].sum()+(mass-k)*loss[k])/mass)
    trades=[x for x in rows if x["rebalance"]]
    changes=[float(np.abs(np.asarray(b["target_weights"])-np.asarray(a["target_weights"])).sum()/2)
             for a,b in zip(trades,trades[1:])]
    return {"weeks":n,"net_cumulative":float(nav[-1]-1),"gross_same_targets_cumulative":float(np.prod(1+gross)-1),
            "fee_drag_cumulative":float(np.prod(1+gross)-nav[-1]),
            "annualized_vol":sd*math.sqrt(52) if n>1 else None,
            "sharpe_zero_cash":float(net.mean()/sd*math.sqrt(52)) if sd>0 else None,
            "max_drawdown_weekly":float(np.max(1-nav/np.maximum.accumulate(nav))),
            "es95_weekly":es,"tail_mass":mass,"total_turnover":sum(x["turnover"] for x in rows),
            "cost_initial_nav":sum(x["cost_initial_nav"] for x in rows),
            "rebalance_count":len(trades),"trade_count":sum(x["turnover"]>1e-10 for x in rows),
            "cap_adjustments":sum(x["cap_adjusted"] for x in rows),
            "mean_target_distance":float(np.mean(changes)) if changes else None,
            "max_target_distance":max(changes) if changes else None,
            "terminal_weights":rows[-1]["end_weights"]}


def replay(dates,r,w0,train_weeks,*,common_start=None,rate=opt.COST):
    start=max(train_weeks,len(r)-MAX_TEST)
    if common_start is not None:
        if not start<=common_start<len(r):raise ValueError('INVALID_COMMON_START')
        start=common_start
    lane={"training_weeks":train_weeks,"planned_weeks":max(0,len(r)-start),
          "status":"INSUFFICIENT_HISTORY","completed_weeks":0,"rows":[],"strategies":{},"failure":None}
    if start>=len(r):return lane
    initial=full_weights(w0)
    states={n:{"weights":initial.copy(),"nav":1.,"rows":[]} for n in NAMES}
    for i in range(start,len(r)):
        scheduled=(i-start)%REBALANCE==0
        train=r[i-train_weeks:i]
        next_states={}
        # Stage every strategy for this week; commit only if all succeed.
        for name,st in states.items():
            pre=st["weights"];rebal=scheduled and name!="BUY_HOLD"
            try:
                target=(targets(train,pre,name,initial) if rate==opt.COST else targets(train,pre,name,initial,rate=rate)) if rebal else pre.copy()
                if rebal:
                    target,fee,turn,clipped,residual=execute(pre,target,rate=rate)
                else:fee,turn,clipped,residual=0.,0.,False,0.
                gross=float(1+target[:-1]@r[i])
                net=(1-fee)*gross
                end=target*np.r_[1+r[i],1.]/gross
                if not np.isfinite(end).all() or np.any(end<0) or not math.isclose(float(end.sum()),1.,abs_tol=1e-10) or not math.isfinite(net) or net<=0:
                    raise ValueError("INVALID_WEALTH")
                row={"date":dates[i],"training_start":dates[i-train_weeks],"training_end":dates[i-1],
                     "rebalance":rebal,"gross_return":gross-1,"net_return":net-1,
                     "turnover":turn,"fee_fraction":fee,"cost_initial_nav":fee*st["nav"],
                     "cap_adjusted":clipped,"cash_closure_residual":residual,"pre_weights":pre.tolist(),
                     "target_weights":target.tolist(),"end_weights":end.tolist(),"nav":st["nav"]*net}
                next_states[name]={"weights":end,"nav":row["nav"],"rows":st["rows"]+[row]}
            except Exception:
                lane["failure"]={"date":dates[i],"strategy":name,"reason":"SOLVE_OR_EXECUTION_FAILED"}
                break
        if lane["failure"]:break
        states=next_states
        lane["rows"].append({"date":dates[i],"nav":{n:s["nav"] for n,s in states.items()}})
    n=len(lane["rows"])
    lane["completed_weeks"]=n
    lane["status"]=("PARTIAL_RESEARCH" if lane["failure"] else
                    "DESCRIPTIVE_ONLY" if n>=MIN_DESCRIPTIVE else "INSUFFICIENT_SCORE_SAMPLE")
    lane["test_start"]=dates[start];lane["test_end"]=lane["rows"][-1]["date"] if n else None
    for name,st in states.items():
        lane["strategies"][name]={"metrics":summarize(st["rows"]),
            "weeks":[{k:v for k,v in row.items() if k not in ("pre_weights","target_weights","end_weights") or row["rebalance"]} for row in st["rows"]]}
    if n:
        bh=lane["strategies"]["BUY_HOLD"]["metrics"];rb=lane["strategies"]["PERIODIC_REBALANCE"]["metrics"]
        for s in lane["strategies"].values():
            m=s["metrics"]
            m["net_excess_vs_bh"]=m["net_cumulative"]-bh["net_cumulative"]
            m["net_excess_vs_rb"]=m["net_cumulative"]-rb["net_cumulative"]
    return lane


def build_walkforward(dates,r,w0,ids):
    r=np.asarray(r,dtype=float);w0=np.asarray(w0,dtype=float)
    if (r.ndim!=2 or r.shape!=(len(dates),len(ids)) or len(ids)!=len(w0) or
        len(set(ids))!=len(ids) or not np.isfinite(r).all() or np.any(r<=-1) or
        any(date.fromisoformat(b)-date.fromisoformat(a)!=timedelta(days=7) for a,b in zip(dates,dates[1:]))):
        raise ValueError("INVALID_WALKFORWARD_PANEL")
    full_weights(w0)
    lanes=[replay(dates,r,w0,k) for k in TRAIN_WINDOWS]
    status=("PARTIAL_RESEARCH" if any(l["failure"] for l in lanes) else
            "DESCRIPTIVE_ONLY" if any(l["completed_weeks"]>=MIN_DESCRIPTIVE for l in lanes) else "INSUFFICIENT_SCORE_SAMPLE")
    try:
        from mc_optimizer_comparison_v209 import build_comparison
        comparison=build_comparison(dates,r,w0,lanes)
    except Exception:
        # Optional diagnostics cannot invalidate the original matched replay.
        comparison={"version":"MC OPT 2.0.9a–c","status":"BLOCKED","reason":"COMPARISON_UNAVAILABLE",
                    "research_only":True,"execution_permission":False,
                    "common_window":{"status":"BLOCKED","dates":[],"lanes":[]},
                    "cost_sensitivity":{"status":"BLOCKED","dates":[],"scenarios":[]},"original_lane_intervals":[]}
    return {"status":status,"comparison_v209":comparison,"basis":"CURRENT_COHORT_AND_INITIAL_WEIGHTS_RETROSPECTIVE_NOT_PIT",
            "training_windows":list(TRAIN_WINDOWS),"max_test_weeks":MAX_TEST,"common_history_weeks":len(r),
            "rebalance_every_weeks":REBALANCE,"turnover_cap":opt.CAP,"cost_per_side":opt.COST,
            "input_sha256":hashlib.sha256(json.dumps({"dates":dates,"assets":ids,"returns":r.tolist(),"initial":w0.tolist()},sort_keys=True,allow_nan=False).encode()).hexdigest(),
            "lanes":lanes}
