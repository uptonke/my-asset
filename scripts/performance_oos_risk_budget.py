"""Walk-forward validation of v3.6 on a fixed retrospective universe."""
import json
import math
import numpy as np
import pandas as pd
from scipy.optimize import linprog, minimize
from performance_currency_rebalance import CONFIG,OPT,GROUPS,CASH,rebalancing
from run_constrained_optimizer import POLICY,constraint_matrix,feasibility
from cost_walk_forward import trade_cost

METHODS=("buy_hold","strategic_rebalance","minimum_variance","risk_budget")

def initial_weights(cols,buckets):
    # Deterministic equal-weight projection; never use today's actual weights.
    n=len(cols);A,b,bounds,_=constraint_matrix(cols,buckets,POLICY)
    I=np.eye(n);equal=np.full(n,1/n)
    C=np.vstack([np.c_[A,np.zeros_like(A)],np.c_[I,-I],np.c_[-I,-I]])
    result=linprog(np.r_[np.zeros(n),np.ones(n)],A_ub=C,b_ub=np.r_[b,equal,-equal],
        A_eq=np.r_[np.ones(n),np.zeros(n)][None,:],b_eq=[1.],bounds=bounds+[(0.,1.)]*n,method="highs")
    if not result.success or not feasibility(result.x[:n],A,b,bounds):raise ValueError("No feasible initial allocation")
    return result.x[:n]

def policy_violations(w, A, b, bounds, names, cols):
    """Signed inequality slack converted to positive violation in percentage points."""
    out=[]
    for name,excess in zip(names,A@w-b):
        if excess>1e-7:out.append({"constraint":name,"excess_pp":float(excess*100)})
    for t,value,(lo,hi) in zip(cols,w,bounds):
        if value<lo-1e-7:out.append({"constraint":t+"_single_min","excess_pp":float((lo-value)*100)})
        if value>hi+1e-7:out.append({"constraint":t+"_single_max","excess_pp":float((value-hi)*100)})
    return out


def execution_target(before, target, cap, A, b, bounds, names, cols, *, mode="reject"):
    """Research-only L1 nearest signal under unchanged hard policy and nominal turnover.

    Inputs contain the execution mark's drifted weights, never subsequent returns.
    First solve minimum required turnover, then nearest feasible target.
    """
    before=np.asarray(before,dtype=float)
    n=len(before)
    if mode not in ("reject","project") or not math.isfinite(cap) or cap<0:
        raise ValueError("Invalid execution policy")
    if before.shape!=(len(cols),) or not np.isfinite(before).all() or min(before)<-1e-7 or not np.isclose(before.sum(),1.,rtol=0,atol=1e-7):
        raise ValueError("Invalid execution weights")
    diag={"turnover_cap_pct":float(cap*100),"before_policy_violations":policy_violations(before,A,b,bounds,names,cols),
          "target_policy_violations":[],"target_turnover_pct":None,"turnover_excess_pp":None,
          "minimum_required_turnover_pct":None,"target_distance_pct":None,
          "executed_policy_violations":[],"reason_codes":[]}
    I=np.eye(n);Z=np.zeros_like(I)
    C=np.vstack([np.c_[A,np.zeros_like(A)],np.c_[I,-I],np.c_[-I,-I]])
    d=np.r_[b,before,-before]
    E=np.r_[np.ones(n),np.zeros(n)][None,:]
    lp=linprog(np.r_[np.zeros(n),np.ones(n)],A_ub=C,b_ub=d,A_eq=E,b_eq=[1.],
               bounds=bounds+[(0.,1.)]*n,method="highs")
    if lp.success and feasibility(lp.x[:n],A,b,bounds):
        required=float(np.abs(lp.x[:n]-before).sum()/2)
        diag["minimum_required_turnover_pct"]=required*100
    else:
        diag["reason_codes"].append("POLICY_INFEASIBLE" if lp.status==2 else "FEASIBILITY_SOLVER_FAILED")
        return None,"HOLD_NO_FEASIBLE_EXECUTION",diag
    if required>cap+1e-7:diag["reason_codes"].append("MINIMUM_TURNOVER_EXCEEDS_CAP")
    if target is None:
        diag["reason_codes"].append("NO_VALID_SIGNAL")
        return None,"HOLD_NO_SIGNAL",diag
    target=np.asarray(target,dtype=float)
    if target.shape!=before.shape or not np.isfinite(target).all() or min(target)<-1e-7 or not np.isclose(target.sum(),1.,rtol=0,atol=1e-7):
        diag["reason_codes"].append("INVALID_SIGNAL_WEIGHTS")
        return None,"HOLD_INVALID_SIGNAL",diag
    turn=float(np.abs(target-before).sum()/2)
    diag["target_turnover_pct"]=turn*100
    diag["turnover_excess_pp"]=max(0.,turn-cap)*100
    diag["target_policy_violations"]=policy_violations(target,A,b,bounds,names,cols)
    if turn>cap+1e-7:diag["reason_codes"].append("TARGET_TURNOVER_EXCEEDS_CAP")
    if not feasibility(target,A,b,bounds):diag["reason_codes"].append("TARGET_POLICY_VIOLATION")
    if turn<=cap+1e-7 and feasibility(target,A,b,bounds):
        diag["target_distance_pct"]=0.
        return target.copy(),"REBALANCED",diag
    if mode=="reject":return None,"HOLD_EXECUTION_CONSTRAINT",diag
    if required>cap+1e-7:return None,"HOLD_NO_FEASIBLE_EXECUTION",diag
    # z = [weights, abs(weights-before), abs(weights-target)].
    # Minimize total absolute tracking distance, not returns at execution.
    C2=np.vstack([np.c_[A,np.zeros_like(A),np.zeros_like(A)],
                  np.c_[I,-I,Z],np.c_[-I,-I,Z],
                  np.r_[np.zeros(n),np.ones(n),np.zeros(n)][None,:],
                  np.c_[I,Z,-I],np.c_[-I,Z,-I]])
    d2=np.r_[b,before,-before,2*cap,target,-target]
    E2=np.r_[np.ones(n),np.zeros(2*n)][None,:]
    result=linprog(np.r_[np.zeros(2*n),np.ones(n)],A_ub=C2,b_ub=d2,A_eq=E2,b_eq=[1.],
                   bounds=bounds+[(0.,1.)]*(2*n),method="highs")
    if not result.success:
        diag["reason_codes"].append("PROJECTION_SOLVER_FAILED")
        return None,"HOLD_PROJECTION_FAILED",diag
    w=result.x[:n]
    diag["executed_policy_violations"]=policy_violations(w,A,b,bounds,names,cols)
    if not feasibility(w,A,b,bounds) or np.abs(w-before).sum()/2>cap+1e-7:
        diag["reason_codes"].append("PROJECTED_TARGET_VALIDATION_FAILED")
        return None,"HOLD_PROJECTION_FAILED",diag
    diag["target_distance_pct"]=float(np.abs(w-target).sum()/2*100)
    return w,"REBALANCED_PROJECTED",diag


def advance(state,r,G,cost=0.,target=None):
    w=state["weights"] if target is None else target
    parts=G@(w*r)
    gross=float(parts.sum());net=(1-cost)*(1+gross)-1
    if not math.isfinite(net) or net<=-1:raise ValueError("Invalid return")
    state["nav"]*=1+net;state["gross_nav"]*=1+gross
    state["net"].append(net);state["gross"].append(gross);state["groups"].append(parts.tolist())
    state["weights"]=w*(1+r)/(1+gross)
    return net

def metrics(s,budget):
    x=np.array(s["net"]);g=np.array(s["gross"]);n=len(x)
    curve=np.r_[1.,np.cumprod(1+x)]
    dd=float(np.min(curve/np.maximum.accumulate(curve)-1))
    out={"observations":n,"net_return_pct":float((curve[-1]-1)*100),"gross_return_pct":(s["gross_nav"]-1)*100,
         "annualized_vol_pct":float(np.std(x,ddof=1)*np.sqrt(52)*100) if n>=2 else None,
         "max_drawdown_pct":dd*100,"cost_pct_initial_nav":s["cost"]*100,"turnover_sum_pct":s["turnover"]*100,
         "failed_rebalances":s["failed"],"policy_breach_weeks":s["breach"]}
    # Realized gross group risk uses actual evolving start-of-week weights.
    # Do not attribute one-time execution cost to a security covariance component.
    if n>=20 and np.var(g,ddof=1)>1e-14:
        z=np.array(s["groups"])
        if not np.allclose(z.sum(axis=1),g,atol=1e-12):raise ValueError("Realized group identity")
        shares=np.cov(z.T,g,ddof=1)[:-1,-1]/np.var(g,ddof=1)
        if not np.isclose(shares.sum(),1.,atol=1e-9):raise ValueError("Realized risk identity")
        out.update(realized_gross_risk=[{"bucket":k,"risk_pct":float(v*100),"target_pct":float(t*100)} for k,v,t in zip(GROUPS,shares,budget)],
                   realized_budget_rmse_pp=float(np.sqrt(np.mean((shares-budget)**2))*100))
    return out

def validate_oos(ex,returns,config=None,opt=None,*,training_weeks=52,holding_weeks=4,
                 turnover_cap=.10,cost_multiplier=1.,initial_method="equal_projection",
                 evaluation_offset=None,allow_partial_final=False,execution_mode="reject"):
    out={"version":"v3.9","status":"INSUFFICIENT_SAMPLE","execution_permission":False,"available":len(returns),"required":57,
        "notes":["Retrospective fixed current universe, not historical investable universe; selection/survivorship bias remains. Initial weights projected from equal weights, not current portfolio weights.",
                 "52 weekly training observations; one subsequent weekly mark for delayed execution; four following weeks holding. Execution-week return earned on old weights. Training targets never use execution or test returns.",
                 "At execution, reject if drifted weights would breach nominal turnover cap or target violates policy. Failed rebalance holds existing weights, which may remain out of policy.",
                 "Identical dates, initial allocation and one-time self-financing costs for each strategy. No final incomplete fold. Price-only TWD, no dividends. Fixed 10% nominal cap, v3.6 illustrative budgets; no hyperparameter selection.",
                 "Gross risk-share validation uses evolving holdings and gross realized group returns, minimum 20 weeks; net return includes costs. No annualized Sharpe or tail estimate on tiny samples. Not prospective certification."]}
    if execution_mode not in ("reject","project"):raise ValueError("Unknown execution mode")
    if execution_mode=="project":
        out["version"]="v3.9.3/v3.9.5"
    if training_weeks not in (26,52,104) or holding_weeks not in (4,8,12):
        raise ValueError("Unsupported research window")
    if not math.isfinite(cost_multiplier) or cost_multiplier<=0:
        raise ValueError("Invalid cost multiplier")
    offset=training_weeks if evaluation_offset is None else evaluation_offset
    if offset<training_weeks:raise ValueError("Evaluation before training")
    out["required"]=offset+1+(1 if allow_partial_final else holding_weeks)
    out["parameters"]={"training_weeks":training_weeks,"holding_weeks":holding_weeks,
                       "turnover_cap_pct":turnover_cap*100,"cost_multiplier":cost_multiplier,
                       "initial_method":initial_method,"partial_final_allowed":allow_partial_final,"execution_mode":execution_mode}
    if (training_weeks,holding_weeks,turnover_cap,cost_multiplier,initial_method,offset,allow_partial_final)!=(52,4,.10,1.,"equal_projection",52,False):
        out["notes"]=["Fixed current universe, retrospective selection bias. Common dates where explicitly supplied.",
                      "One-week delayed execution; initial allocation and each signal use training marks only.",
                      "Price-only TWD; estimated self-financing costs. No parameter selection or trade permission.",
                      "Final holding period may be truncated only for aligned sensitivity comparisons."]
    if execution_mode=="project":
        out["notes"]=[n for n in out["notes"] if not n.startswith("At execution, reject")]
        out["notes"].append("Execution projection uses drifted weights and frozen signal only; nearest L1 feasible target under unchanged nominal turnover and hard policy. Infeasible or missing signals hold. Research only.")
    if len(returns)<out["required"]:return out
    config=config or json.loads(CONFIG.read_text());opt=opt or json.loads(OPT.read_text())
    opt={**opt,"cost_bps_per_side":{k:v*cost_multiplier for k,v in opt["cost_bps_per_side"].items()}}
    cap=float(turnover_cap)
    if not math.isfinite(cap) or cap<=0:raise ValueError("Invalid turnover cap")
    if cap>opt["turnover_cap_pct"]/100+1e-9:raise ValueError("OOS turnover exceeds policy")
    config={**config,"turnover_caps":[cap]}
    hs=ex["holdings"];cols=[h["ticker"] for h in hs];buckets={h["ticker"]:h["bucket"] for h in hs}
    X=returns[cols].to_numpy(dtype=float)
    if not np.isfinite(X).all() or (X<=-1).any() or not (returns.index.to_series().diff().dropna()==pd.Timedelta(days=7)).all():
        raise ValueError("Invalid contiguous observations")
    G=np.array([[buckets[t]==g for t in cols] for g in GROUPS],dtype=float)
    budget=np.array([config["risk_budget"][g] for g in GROUPS],dtype=float)
    A,b,bounds,names=constraint_matrix(cols,buckets,POLICY)
    start=initial_weights(cols,buckets)
    if initial_method=="minimum_variance":
        initial_cov=np.atleast_2d(np.cov(X[offset-training_weeks:offset],rowvar=False,ddof=1))
        initial_cov=initial_cov/max(float(np.max(np.abs(initial_cov))),1e-12)
        z=minimize(lambda w:float(w@initial_cov@w),start,method="SLSQP",bounds=bounds,
                   constraints=[{"type":"eq","fun":lambda w:w.sum()-1.},
                                {"type":"ineq","fun":lambda w:b-A@w}],
                   options={"maxiter":700,"ftol":1e-11})
        if not z.success or not feasibility(z.x,A,b,bounds):raise ValueError("Initial min variance failed")
        start=z.x
    elif initial_method!="equal_projection":raise ValueError("Unknown initial allocation")
    rates=np.array([0. if t==CASH else opt["cost_bps_per_side"][buckets[t]]/10000 for t in cols])
    state={m:{"weights":start.copy(),"nav":1.,"gross_nav":1.,"net":[],"gross":[],"groups":[],"cost":0.,"turnover":0.,"failed":0,"breach":0} for m in METHODS}
    folds=[]
    for k in range(offset,len(X)-(1 if allow_partial_final else holding_weeks),holding_weeks+1):
        stop=min(k+holding_weeks,len(X)-1)
        if stop<=k:break
        # Isolate the signal input from execution/test values and memory layout.
        train=pd.DataFrame(np.array(returns.iloc[k-training_weeks:k][cols],dtype=np.float64,order="C",copy=True),
                           index=returns.index[k-training_weeks:k].copy(),columns=cols)
        fold={"train_start":str((train.index[0]-pd.Timedelta(days=7)).date()),"train_end":str(train.index[-1].date()),
              "execution_date":str(returns.index[k].date()),"test_start":str(returns.index[k+1].date()),"test_end":str(returns.index[stop].date()),"methods":{}}
        for m,s in state.items():
            before=s["weights"].copy();target=None;status="HOLD"
            if m=="strategic_rebalance":
                target=start.copy()
                if execution_mode=="reject" and np.abs(target-before).sum()/2>cap+1e-7:target=None;status="HOLD_TURNOVER"
            elif m in ("minimum_variance","risk_budget"):
                try:
                    e={"model_nav_twd":1.,"holdings":[{**h,"weight":float(before[i]),"market_value_twd":float(before[i])} for i,h in enumerate(hs)]}
                    report=rebalancing(e,train,[],config=config,opt=opt,training_weeks=training_weeks)
                    row=next(r for r in report["candidates"] if r["objective"]==m)
                    status=row["status"]
                    if status=="RESEARCH_ONLY":target=np.array([t["target_pct"]/100 for t in row["trades"]])
                except Exception:status="FAILED"
            target_at_signal=None if target is None else target.tolist()
            # One full observation between last training mark and execution.
            nav0=s["nav"]
            advance(s,X[k],G)
            if not feasibility(s["weights"],A,b,bounds):s["breach"]+=1
            cost=0.;turn=0.;actual_turn=0.;diagnostic=None
            signal_status=status
            if m!="buy_hold":
                target,decision,diagnostic=execution_target(s["weights"],target,cap,A,b,bounds,names,cols,mode=execution_mode)
                if target is not None:
                    turn=float(np.abs(target-s["weights"]).sum()/2)
                    cost,actual_turn=trade_cost(s["weights"],target,rates)
                    s["cost"]+=s["nav"]*cost;s["turnover"]+=turn
                    status=decision
                    # No change is not a successful trade.
                    if turn<=1e-8:status="HOLD_ALREADY_AT_TARGET"
                elif target_at_signal is not None:status=decision
                elif execution_mode=="project":status=decision if decision!="HOLD_NO_SIGNAL" else signal_status
                if target is None:s["failed"]+=1
            executed_weights=None if target is None else dict(zip(cols,map(float,target)))
            for j in range(k+1,stop+1):
                advance(s,X[j],G,cost=cost if j==k+1 else 0.,target=target if j==k+1 else None)
                if not feasibility(s["weights"],A,b,bounds):s["breach"]+=1
            fold["methods"][m]={"status":status,"signal_weights":dict(zip(cols,target_at_signal)) if target_at_signal is not None else None,
                "turnover_pct":turn*100,"cost_pct":cost*100,"net_return_pct":(s["nav"]/nav0-1)*100,
                "signal_status":signal_status,"execution_weights":executed_weights,
                "self_financing_turnover_pct":actual_turn*100,"execution_diagnostic":diagnostic}
        folds.append(fold)
    if not folds:return out
    end=folds[-1]["test_end"]
    if allow_partial_final and pd.Timestamp(end)<returns.index[-1]:
        # A lone final observation is a hold, not an execution without a test.
        if pd.Timestamp(end)!=returns.index[-2]:raise ValueError("Unexpected evaluation gap")
        for s in state.values():
            advance(s,X[-1],G)
            if not feasibility(s["weights"],A,b,bounds):s["breach"]+=1
        end=str(returns.index[-1].date())
    out.update(status="RESEARCH_ONLY",fold_count=len(folds),evaluation_weeks=len(state[METHODS[0]]["net"]),
        start=str(returns.index[offset-1].date()),end=end,initial_weights=dict(zip(cols,map(float,start))),
        aggregates={m:metrics(s,budget) for m,s in state.items()},folds=folds)
    for m in METHODS:
        agg=out["aggregates"][m]
        events=[f["methods"][m] for f in folds]
        agg["successful_rebalances"]=sum(e["status"] in ("REBALANCED","REBALANCED_PROJECTED") for e in events)
        agg["projected_rebalances"]=sum(e["status"]=="REBALANCED_PROJECTED" for e in events)
        agg["no_trade_at_target"]=sum(e["status"]=="HOLD_ALREADY_AT_TARGET" for e in events)
        agg["scheduled_rebalances"]=0 if m=="buy_hold" else len(events)
        agg["self_financing_turnover_sum_pct"]=sum(e["self_financing_turnover_pct"] for e in events)
    return out
