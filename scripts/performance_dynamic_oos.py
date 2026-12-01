"""v3.9.8 linked ledger-as-of eligible-universe walk-forward research."""
import json
import math
import numpy as np
import pandas as pd
from scipy.optimize import linprog,minimize
from performance_oos_risk_budget import initial_weights,execution_target,metrics,METHODS
from performance_oos_coverage import eligible_cohort,inspect_marks
from performance_oos_extensions import ledger_universe
from performance_portfolio_risk import mark,CASH
from performance_calendar import required_session
from performance_currency_rebalance import CONFIG,OPT,GROUPS,group_risk
from run_constrained_optimizer import POLICY,constraint_matrix,feasibility
from cost_walk_forward import trade_cost

def eligible_at_signal(tx,market,train_dates):
    hs=ledger_universe(tx,train_dates[-1],market)
    hs,excluded=eligible_cohort(hs,market,train_dates)
    frame,issues,_=inspect_marks(hs,market,train_dates)
    # Explicit ex-ante minimum complete training requirement for ALL assets.
    # A missing historical mark is an eligibility exclusion only in this
    # independent dynamic experiment, never in the strict baseline.
    bad={e["ticker"] for e in issues}
    for t in sorted(bad):
        excluded.append({"ticker":t,"reason":"INCOMPLETE_TRAINING_HISTORY",
                         "missing_marks":sum(e["ticker"]==t for e in issues)})
    hs=[h for h in hs if h["ticker"] not in bad]
    cols=[h["ticker"] for h in hs]
    return hs,frame[cols].pct_change(fill_method=None).iloc[1:],excluded

def signal_target(hs,train,method,budget):
    cols=[h["ticker"] for h in hs];buckets={h["ticker"]:h["bucket"] for h in hs}
    start=initial_weights(cols,buckets)
    if method=="strategic_rebalance":return dict(zip(cols,map(float,start)))
    X=train[cols].to_numpy(dtype=float)
    if not np.isfinite(X).all():raise ValueError("Incomplete signal training")
    cov=np.atleast_2d(np.cov(X,rowvar=False,ddof=1))*52
    A,b,bounds,_=constraint_matrix(cols,buckets,POLICY)
    G=np.array([[buckets[t]==g for t in cols] for g in GROUPS],dtype=float)
    scale=max(float(np.max(np.abs(cov))),1e-12)
    def objective(w):
        if method=="minimum_variance":return float(w@cov@w/scale)
        try:_,shares=group_risk(cov,w,G);return float(np.sum((shares-budget)**2))
        except ValueError:return 1e6
    z=minimize(objective,start,method="SLSQP",bounds=bounds,
               constraints=[{"type":"eq","fun":lambda w:w.sum()-1.},{"type":"ineq","fun":lambda w:b-A@w}],
               options={"maxiter":700,"ftol":1e-11})
    if not z.success or not feasibility(z.x,A,b,bounds) or objective(z.x)>=1e6:
        raise ValueError("SIGNAL_OPTIMIZATION_FAILED")
    return dict(zip(cols,map(float,z.x)))

def state_for(w):
    return {"weights":dict(w),"nav":1.,"gross_nav":1.,"net":[],"gross":[],"groups":[],
            "cost":0.,"turnover":0.,"failed":0,"breach":0}

def transition(s,target,market,cap,rates_by_bucket):
    # Union of held + eligible; excluded holdings must be zero at target.
    # If forced exit exceeds cap, hold entire trade; never discard holdings.
    cols=sorted(set(s["weights"])|set(target))
    before=np.array([s["weights"].get(t,0.) for t in cols])
    desired=np.array([target.get(t,0.) for t in cols])
    buckets={t:"cash" if t==CASH else market["assets"][t]["bucket"] for t in cols}
    A,b,bounds,names=constraint_matrix(cols,buckets,POLICY)
    bounds=[v if t in target else (0.,0.) for t,v in zip(cols,bounds)]
    w,status,diag=execution_target(before,desired,cap,A,b,bounds,names,cols,mode="project")
    if w is None:return None,status,diag,0.,0.
    rates=np.array([0. if t==CASH else rates_by_bucket[buckets[t]]/10000 for t in cols])
    cost,_=trade_cost(before,w,rates)
    turn=float(np.abs(w-before).sum()/2)
    return dict(zip(cols,map(float,w))),status,diag,cost,turn

def closed_trade_tickers(before,after,cost,market,date):
    """A previous-session mark is valid for valuation, not an executable quote.

    Check cost-adjusted trade amounts, including funding changes.
    Mixed-market basket is rejected as a whole rather than assuming fills
    in a closed market or inventing a next-session execution price.
    """
    closed=[]
    for t in sorted(set(before)|set(after)):
        if t==CASH:continue
        change=(1-cost)*after.get(t,0.)-before.get(t,0.)
        if abs(change)<=1e-8:continue
        m=market["assets"].get(t,{})
        cal="XTAI" if m.get("fund") else m.get("calendar")
        if cal in ("XTAI","XNYS") and required_session(cal,date)!=date:
            closed.append(t)
    return closed

class HeldMarkError(ValueError):
    def __init__(self,ticker,requested,endpoint,owners,meta,exc):
        d=getattr(exc,"detail",{}) or {}
        self.diagnostic={"ticker":ticker,"requested_date":str(requested.date()),"endpoint":endpoint,
            "methods":owners,"code":d.get("code",type(exc).__name__),
            "expected_session":d.get("expected_session"),"last_on_or_before":d.get("last_on_or_before"),
            "source":d.get("source",meta.get("source")),"calendar":d.get("calendar",meta.get("calendar")),
            "reason":str(exc)[:240],
            "closure_recovery":[r for r in meta.get("closure_recovery",[]) if r.get("date")==str(requested.date())]}
        q=self.diagnostic
        super().__init__("HELD_MARK_MISSING: "+ticker+" "+q["requested_date"]+" | "+str(q["code"])+
                         " | expected="+str(q["expected_session"] or "—")+" | last="+str(q["last_on_or_before"] or "—")+" | "+q["reason"])

def week_returns(states,market,a,b):
    # Compute only actual positive-weight holdings, not all future symbols.
    tickers={t for s in states.values() for t,w in s["weights"].items() if w>0}
    ret={}
    for t in sorted(tickers):
        if t==CASH:ret[t]=0.;continue
        meta=market["assets"].get(t,{})
        owners=[m for m,s in states.items() if s["weights"].get(t,0.)>0]
        for endpoint,d in (("start",a),("end",b)):
            try:
                value=mark(t,meta,market["fx"],d)
                if not math.isfinite(value) or value<=0:raise ValueError("Invalid mark")
            except Exception as exc:raise HeldMarkError(t,d,endpoint,owners,meta,exc) from exc
            if endpoint=="start":p0=value
            else:p1=value
        r=p1/p0-1
        if not math.isfinite(r) or r<=-1:
            raise HeldMarkError(t,b,"return",owners,meta,ValueError("Invalid return"))
        ret[t]=r
    return ret

def advance_dynamic(s,ret,market,cost=0.):
    parts=np.zeros(len(GROUPS));new={}
    for t,w in s["weights"].items():
        if w==0:continue
        r=ret[t];bucket="cash" if t==CASH else market["assets"][t]["bucket"]
        parts[GROUPS.index(bucket)]+=w*r
        new[t]=w*(1+r)
    gross=float(parts.sum());net=(1-cost)*(1+gross)-1
    s["nav"]*=1+net;s["gross_nav"]*=1+gross
    s["net"].append(net);s["gross"].append(gross);s["groups"].append(parts.tolist())
    s["weights"]={t:w/(1+gross) for t,w in new.items()}
    cols=list(s["weights"])
    buckets={t:"cash" if t==CASH else market["assets"][t]["bucket"] for t in cols}
    A,b,bounds,_=constraint_matrix(cols,buckets,POLICY)
    if not feasibility(list(s["weights"].values()),A,b,bounds):s["breach"]+=1

def dynamic_oos(ex,tx,market,*,weeks=208,training_weeks=52):
    if training_weeks not in (26,52,104):raise ValueError("Invalid training window")
    out={"version":"v3.9.8","status":"INSUFFICIENT_SAMPLE","execution_permission":False,
         "training_weeks":training_weeks,"folds":[],"prestart_skips":[],
         "notes":["Historical active ledger membership, not complete investable universe. Training-only quote eligibility, current retrospective data and policy; no future-return screening.",
                  "One linked NAV per method; start at first signal with feasible common initial weights. One-week delay, four-week hold, 10% nominal cap. Signal objectives use eligible training only; execution projection handles turnover and exits.",
                  "Strategic target resets to eligible-universe constrained equal allocation; buy_hold retains initial assets. Removed positions may persist when mandatory exit infeasible. No free liquidation.",
                  "Missing held marks stop ALL methods at last common completed mark, no restart or gap bridge. Missing proposed-entry execution quote or closed market for a nonzero trade cancels that method's entire trade; no automatic next-session rescheduling. Price-only TWD; simulated mutual-fund execution timing and fees are proxies."]}
    config=json.loads(CONFIG.read_text());opt=json.loads(OPT.read_text())
    cap=.10
    if cap>opt["turnover_cap_pct"]/100+1e-9:raise ValueError("Policy cap mismatch")
    budget=np.array([config["risk_budget"][g] for g in GROUPS],dtype=float)
    cutoff=pd.Timestamp(ex["cutoff"])
    dates=pd.date_range(cutoff-pd.Timedelta(weeks=weeks),cutoff,freq="7D")
    first=min((pd.Timestamp(x["date"]) for x in tx if x.get("type") in ("buy","sell")),default=cutoff)
    states=None;start=None;end=None;stop=None;nav_path=[]
    for k in range(training_weeks,len(dates)-5,5):
        signal=dates[k]
        if signal<=first:continue
        fold={"signal_date":str(signal.date()),"execution_date":str(dates[k+1].date()),
              "test_end":str(dates[k+5].date()),"eligible":[],"excluded":[],"methods":{}}
        targets={}
        try:
            hs,train,excluded=eligible_at_signal(tx,market,dates[k-training_weeks:k+1])
            fold["eligible"]=[h["ticker"] for h in hs];fold["excluded"]=excluded
            cols=fold["eligible"];buckets={h["ticker"]:h["bucket"] for h in hs}
            # Explain structural infeasibility without relaxing policy.
            A,b,bounds,names=constraint_matrix(cols,buckets,POLICY)
            upper=np.array([hi for _,hi in bounds])
            lower=np.array([lo for lo,_ in bounds])
            blockers=[]
            for name,row,limit in zip(names,A,b):
                best=float(np.where(row>=0,row*lower,row*upper).sum())
                if best>limit+1e-7:blockers.append(name+" shortfall "+format((best-limit)*100,".3f")+" pp")
            if upper.sum()<1.-1e-7:blockers.append("TOTAL_WEIGHT_CAPACITY shortfall "+format((1.-upper.sum())*100,".3f")+" pp")
            if blockers:raise ValueError("INITIAL_POLICY_INFEASIBLE: "+"; ".join(blockers))
            initial=dict(zip(cols,map(float,initial_weights(cols,buckets))))
            if states is None:
                states={m:state_for(initial) for m in METHODS}
                start=str(signal.date());end=start
                out["initial_weights"]=initial
                nav_path.append({"date":start,**{m:1. for m in METHODS}})
            for m in METHODS:
                if m=="buy_hold":continue
                try:targets[m]=signal_target(hs,train,m,budget)
                except Exception as exc:fold["methods"][m]={"status":"HOLD_NO_SIGNAL","reason":str(exc)[:150]}
        except Exception as exc:
            fold["reason"]=str(exc)[:150]
            if states is None:
                out["prestart_skips"].append(fold);continue
        if states is None:continue
        # First earn execution-week return on old positions for all methods.
        try:r=week_returns(states,market,dates[k],dates[k+1])
        except Exception as exc:stop=str(exc);break
        for s in states.values():advance_dynamic(s,r,market)
        end=str(dates[k+1].date())
        nav_path.append({"date":end,**{m:s["nav"] for m,s in states.items()}})
        # Prepare trades without mutating state until every held return for
        # the next week has been validated. On failure rollback pending trades.
        pending={}
        for m,s in states.items():
            if m=="buy_hold":
                fold["methods"][m]={"status":"HOLD"};continue
            target=targets.get(m)
            if target is None:
                s["failed"]+=1
                fold["methods"].setdefault(m,{"status":"HOLD_NO_SIGNAL"});continue
            try:
                w,status,d,cost,turn=transition(s,target,market,cap,opt["cost_bps_per_side"])
                if w is not None:
                    for t,v in w.items():
                        if v>0 and t!=CASH:mark(t,market["assets"][t],market["fx"],dates[k+1])
                    closed=closed_trade_tickers(s["weights"],w,cost,market,dates[k+1])
                    if closed:
                        s["failed"]+=1
                        fold["methods"][m]={"status":"HOLD_EXECUTION_MARKET_CLOSED",
                            "closed_tickers":closed,"turnover_pct":0.,"cost_pct":0.,
                            "reason":"Scheduled execution market closed: "+", ".join(closed)}
                        continue
                    if turn>1e-8:pending[m]=(w,cost,turn)
                    else:status="HOLD_ALREADY_AT_TARGET"
                else:s["failed"]+=1
                fold["methods"][m]={"status":status,"turnover_pct":turn*100,"cost_pct":cost*100,
                                     "minimum_required_turnover_pct":d["minimum_required_turnover_pct"],
                                     "reasons":d["reason_codes"]}
            except Exception as exc:
                s["failed"]+=1;fold["methods"][m]={"status":"HOLD_EXECUTION_MARK_OR_SOLVER","reason":str(exc)[:150]}
        # Execution marks are known; no next-week prices influence targets.
        for j in range(k+2,k+6):
            trial={m:{**s,"weights":pending[m][0] if j==k+2 and m in pending else s["weights"]} for m,s in states.items()}
            try:r=week_returns(trial,market,dates[j-1],dates[j])
            except Exception as exc:
                stop=str(exc)
                # A trade already executed at previous mark is still charged,
                # even if the next mark cannot be valued. Report terminal NAV
                # after cost at last common mark, not a fabricated return.
                if j==k+2:
                    for m,(w,cost,turn) in pending.items():
                        s=states[m]
                        s["cost"]+=s["nav"]*cost;s["turnover"]+=turn
                        s["weights"]=w
                        s["nav"]*=1-cost
                        # Attach known execution cost to the last observed week.
                        s["net"][-1]=(1+s["net"][-1])*(1-cost)-1
                    nav_path[-1].update({m:s["nav"] for m,s in states.items()})
                break
            for m,s in states.items():
                cost=0.
                if j==k+2 and m in pending:
                    w,cost,turn=pending[m];s["cost"]+=s["nav"]*cost;s["turnover"]+=turn;s["weights"]=w
                advance_dynamic(s,r,market,cost)
            end=str(dates[j].date())
            nav_path.append({"date":end,**{m:s["nav"] for m,s in states.items()}})
        fold["completed_through"]=end;out["folds"].append(fold)
        if stop:break
    if states is None or not states["buy_hold"]["net"]:return out
    out.update(status="PARTIAL_RESEARCH_ONLY" if stop or out["prestart_skips"] else "RESEARCH_ONLY",
               start=start,end=end,evaluation_weeks=len(states["buy_hold"]["net"]),stop_reason=stop,
               nav_path=nav_path,aggregates={m:metrics(s,budget) for m,s in states.items()},
               ending_weights={m:s["weights"] for m,s in states.items()})
    for m,s in states.items():
        if not math.isclose(out["aggregates"][m]["net_return_pct"],(s["nav"]-1)*100,abs_tol=1e-7):
            raise ValueError("LINKED_NAV_IDENTITY_FAILED")
    return out
