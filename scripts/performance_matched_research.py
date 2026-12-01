"""v3.9.9 / v3.10.1-3: matched research, policy universe, calendar execution, risk bridge.

No production allocation, order, or ledger mutation. Date-only close proxies;
not simultaneous executable prices, and not historical policy approval.
"""
import json
import math
import numpy as np
import pandas as pd
from performance_dynamic_oos import eligible_at_signal,signal_target,state_for,transition,week_returns,advance_dynamic
from performance_oos_coverage import inspect_marks
from performance_oos_risk_budget import initial_weights,metrics,METHODS
from performance_currency_rebalance import CONFIG,OPT,GROUPS,group_risk
from performance_portfolio_risk import mark,CASH
from performance_calendar import required_session
from run_constrained_optimizer import POLICY,constraint_matrix,feasibility

# Predeclared broad proxies, separate from actual portfolio and historical ledger.
PROXIES={"VOO":("美股","USD","global_equity"),"VEA":("美股","USD","global_equity"),
         "VWO":("美股","USD","global_equity"),"0050":("台股","TWD","taiwan_equity"),
         "BTC-USD":("加密貨幣","USD","crypto"),"GLDM":("美股","USD","gold"),
         "BIL":("美股","USD","cash")}

def research_market(market,earliest,loader=None):
    assets={}
    if loader is None:
        import update_stock_meta as q
        from performance_market_data import load_asset
        loader=lambda t,cat:load_asset(t,cat,earliest,q)
    for t,(cat,currency,bucket) in PROXIES.items():
        try:
            m=market["assets"].get(t)
            if not m or m.get("error") or m.get("currency")!=currency or m.get("bucket")!=bucket:
                m=loader(t,cat)
            if m.get("error") or m.get("currency")!=currency or m.get("bucket")!=bucket:
                raise ValueError("Research proxy identity/category mismatch")
            assets[t]=dict(m)
        except Exception as exc:assets[t]={"error":str(exc)[:150],"currency":currency,"bucket":bucket}
    return {"assets":assets,"fx":market["fx"]}

def proxy_holdings():
    return [{"ticker":t,"currency":c,"bucket":b} for t,(_,c,b) in PROXIES.items()]+[{"ticker":CASH,"currency":"TWD","bucket":"cash"}]

def static_train(hs,market,dates):
    frame,issues,_=inspect_marks(hs,market,dates)
    if issues:raise ValueError("TRAIN_MARK_MISSING: "+str(issues[0])[:160])
    return hs,frame.pct_change(fill_method=None).iloc[1:],[]

def scheduled_day(market,tickers,scheduled,weekly_end,mode):
    """Common calendar across relevant held/eligible assets, conservative.
    Calendar only, no price availability or next-period return screening.
    First common session <=6 days after nominal date, before next weekly mark.
    """
    if mode not in ("reject","defer"):raise ValueError("Unknown scheduling mode")
    calendars=set()
    for t in tickers:
        if t==CASH:continue
        m=market["assets"][t]
        if m.get("fund"):calendars.add("XTAI")
        elif m.get("calendar") in ("XTAI","XNYS"):calendars.add(m["calendar"])
        elif m.get("bucket")!="crypto":raise ValueError("Unknown execution calendar: "+t)
    for d in pd.date_range(scheduled,min(weekly_end-pd.Timedelta(days=1),scheduled+pd.Timedelta(days=6))):
        if all(required_session(c,d)==d for c in calendars):return d
        if mode=="reject":return None
    return None

def risk_shares(train,w,market):
    active={t:v for t,v in w.items() if abs(v)>1e-10}
    if not set(active)<=set(train.columns):return None
    cols=list(train.columns);X=train.to_numpy(dtype=float)
    if not np.isfinite(X).all():return None
    G=np.array([[(("cash" if t==CASH else market["assets"][t]["bucket"])==g) for t in cols] for g in GROUPS],dtype=float)
    try:_,shares=group_risk(np.atleast_2d(np.cov(X,rowvar=False,ddof=1))*52,
                            np.array([w.get(t,0.) for t in cols]),G)
    except ValueError:return None
    return shares

def bridge_rows(rows,realized,budget):
    """Vector identity, not causal covariance-error attribution.
    Matched forecast pairs use same frozen training covariance. The residual
    includes time-varying covariance, realized risk weighting and sample noise.
    """
    valid=[r for r in rows if all(r.get(k) is not None for k in ("signal","execution","drift"))]
    if not valid or realized is None:return {"status":"INSUFFICIENT_MATCHED_RISK_SAMPLE","paired_weeks":len(valid),"observed_rows":len(rows)}
    sig,exe,drift=[np.mean([r[k] for r in valid],axis=0) for k in ("signal","execution","drift")]
    real=np.array([realized[g] for g in GROUPS])/100
    # Compare full-period realized against matched forecast average; when
    # coverage incomplete, label the residual as mixed coverage, not model error.
    pieces=[sig-budget,exe-sig,drift-exe,real-drift]
    err=real-budget-sum(pieces)
    if np.max(np.abs(err))>1e-10:raise ValueError("Risk vector identity")
    return {"status":"RESEARCH_ONLY" if len(valid)==len(rows) else "PARTIAL_RESEARCH_ONLY",
            "paired_weeks":len(valid),"observed_rows":len(rows),"identity_error_pp":float(np.max(np.abs(err))*100),
            "groups":[{"bucket":g,"budget_pct":float(budget[i]*100),"realized_pct":float(real[i]*100),
                       "signal_gap_pp":float(pieces[0][i]*100),"execution_gap_pp":float(pieces[1][i]*100),
                       "drift_gap_pp":float(pieces[2][i]*100),"realization_residual_pp":float(pieces[3][i]*100)}
                      for i,g in enumerate(GROUPS)],
            "notes":["Signed risk-share bridge; RMSE is nonlinear and is not added across components.",
                     "Equal-week forecast means versus full-sample realized covariance shares. Residual is not pure covariance forecast error; includes covariance changes, return weighting, timing, coverage and estimation noise."]}

def collapse_week(s,n):
    """Collapse at most two close-to-close legs to a single weekly observation."""
    if len(s["net"])-n!=2:return
    a,b=s["gross"][-2:];x,y=s["net"][-2:]
    z=np.array(s["groups"][-2])+ (1+a)*np.array(s["groups"][-1])
    gross=(1+a)*(1+b)-1
    if not math.isclose(float(z.sum()),gross,abs_tol=1e-10):raise ValueError("Weekly contribution identity")
    s["net"][-2:]=[(1+x)*(1+y)-1];s["gross"][-2:]=[gross];s["groups"][-2:]=[z.tolist()]
    # advance_dynamic records breach at every leg; caller counts only weekly marks.

def failure_detail(exc,phase,attempted,fold):
    return {"phase":phase,"attempted_date":str(pd.Timestamp(attempted).date()),
            "signal_date":fold["signal_date"],"code":type(exc).__name__,"reason":str(exc)[:500],
            "mark":getattr(exc,"diagnostic",None)}

def run_experiment(market,dates,start,initial,train_provider,*,training_weeks=52,mode="defer",projection="l1",detail=False):
    """One weekly linked NAV per strategy; fixed start and common calendar.
    Run to first missing held valuation; no restart or gap filling.
    """
    if projection not in ("l1","objective"):raise ValueError("Unknown projection")
    config=json.loads(CONFIG.read_text());opt=json.loads(OPT.read_text())
    cap=.10
    if cap>opt["turnover_cap_pct"]/100+1e-9:raise ValueError("Policy cap mismatch")
    budget=np.array([config["risk_budget"][g] for g in GROUPS],dtype=float)
    k0=dates.get_loc(pd.Timestamp(start))
    if k0<training_weeks:raise ValueError("Insufficient training prefix")
    states={m:state_for(initial) for m in METHODS}
    nav_path=[{"date":str(dates[k0].date()),**{m:1. for m in METHODS}}]
    folds=[];risk={m:[] for m in METHODS};stop=None;stop_detail=None
    planned_weeks=((len(dates)-1-k0)//5)*5
    planned_end=str(dates[k0+planned_weeks].date())
    phases=[];paired_risk={m:[] for m in METHODS}
    for k in range(k0,len(dates)-5,5):
        fold={"signal_date":str(dates[k].date()),"nominal_execution":str(dates[k+1].date()),"methods":{}}
        targets={};train=None;hs=[]
        try:
            hs,train,excluded=train_provider(dates[k-training_weeks:k+1])
            fold["eligible"]=[h["ticker"] for h in hs];fold["excluded"]=excluded
            for m in METHODS:
                if m=="buy_hold":continue
                try:targets[m]=signal_target(hs,train,m,budget)
                except Exception as exc:fold["methods"][m]={"status":"HOLD_NO_SIGNAL","reason":str(exc)[:150]}
        except Exception as exc:fold["reason"]=str(exc)[:180]
        # Waiting week belongs to old holdings.
        try:r=week_returns(states,market,dates[k],dates[k+1])
        except Exception as exc:
            stop=str(exc);stop_detail=failure_detail(exc,"waiting",dates[k+1],fold)
            fold["stop_detail"]=stop_detail;fold["completed_through"]=nav_path[-1]["date"];folds.append(fold);break
        waiting={m:dict(s["weights"]) for m,s in states.items()}
        for s in states.values():advance_dynamic(s,r,market)
        phases.append("waiting")
        for m,s in states.items():
            risk[m].append({"signal":None,"execution":None,"drift":None})
            if detail:
                target=waiting[m] if m=="buy_hold" else targets.get(m)
                paired_risk[m].append({"signal":risk_shares(train,target,market) if train is not None and target is not None else None,
                    "execution":risk_shares(train,waiting[m],market) if train is not None else None,
                    "drift":risk_shares(train,s["weights"],market) if train is not None else None})
        nav_path.append({"date":str(dates[k+1].date()),**{m:s["nav"] for m,s in states.items()}})
        relevant={t for s in states.values() for t,w in s["weights"].items() if w>0}|{t for target in targets.values() for t,w in target.items() if w>0}
        # Paired arms share the same conservative calendar, independently
        # of their evolving weights.
        if detail:
            relevant={t for t,m in market["assets"].items() if not m.get("error") and
                      (m.get("fund") or m.get("calendar") in ("XTAI","XNYS") or m.get("bucket")=="crypto")}
        try:actual=scheduled_day(market,relevant,dates[k+1],dates[k+2],mode) if targets else None
        except Exception as exc:
            stop=str(exc);stop_detail=failure_detail(exc,"calendar",dates[k+1],fold)
            fold["stop_detail"]=stop_detail;fold["completed_through"]=nav_path[-1]["date"];folds.append(fold);break
        fold["actual_execution"]=str(actual.date()) if actual is not None else None
        fold["delay_days"]=int((actual-dates[k+1]).days) if actual is not None else None
        # Use trial copies to atomically commit a complete weekly observation.
        # No future prices determine trade targets or whether to schedule.
        from copy import deepcopy
        trial=deepcopy(states);n=len(states["buy_hold"]["net"])
        exec_risk={};signal_risk={}
        phase="pre_execution";attempted=actual if actual is not None else dates[k+1]
        try:
            pre_exec={m:risk_shares(train,s["weights"],market) if train is not None else None for m,s in trial.items()}
            if actual is not None and actual>dates[k+1]:
                phase="deferred_wait"
                r=week_returns(trial,market,dates[k+1],actual)
                for s in trial.values():advance_dynamic(s,r,market)
            phase="execution"
            costs={}
            for m,s in trial.items():
                if m=="buy_hold":
                    target=s["weights"];fold["methods"][m]={"status":"HOLD"}
                else:target=targets.get(m)
                signal_risk[m]=risk_shares(train,target,market) if train is not None and target is not None else None
                if m!="buy_hold":
                    if target is None or actual is None:
                        s["failed"]+=1
                        fold["methods"].setdefault(m,{"status":"HOLD_MARKET_CLOSED" if actual is None and target is not None else "HOLD_NO_SIGNAL"})
                    else:
                        if projection=="objective":
                            from performance_objective_execution import objective_transition
                            w,status,d,cost,turn=objective_transition(s,target,market,cap,opt["cost_bps_per_side"],train,m,budget)
                        else:w,status,d,cost,turn=transition(s,target,market,cap,opt["cost_bps_per_side"])
                        if w is not None:
                            try:
                                for t,v in w.items():
                                    if v>0 and t!=CASH:mark(t,market["assets"][t],market["fx"],actual)
                            except Exception as exc:
                                w=None;status="HOLD_EXECUTION_MARK_MISSING";d["reason_codes"].append(str(exc)[:240])
                                d["execution_mark"]={"ticker":t,"date":str(actual.date()),"reason":str(exc)[:240],
                                                     "coverage":getattr(exc,"detail",None)}
                        if w is None:s["failed"]+=1;turn=cost=0.
                        else:
                            s["cost"]+=s["nav"]*cost;s["turnover"]+=turn;s["weights"]=w;costs[m]=cost
                        fold["methods"][m]={"status":status,"turnover_pct":turn*100,"cost_pct":cost*100,"reasons":d["reason_codes"],
                            **{key:d[key] for key in ("l1_objective","executed_objective","objective_fallback_reason","minimum_required_turnover_pct","target_turnover_pct","target_policy_violations","execution_mark") if key in d}}
                exec_risk[m]=risk_shares(train,s["weights"],market) if train is not None else None
            phase="post_execution";attempted=dates[k+2]
            r=week_returns(trial,market,actual if actual is not None else dates[k+1],dates[k+2])
            for m,s in trial.items():
                advance_dynamic(s,r,market,costs.get(m,0.))
                collapse_week(s,n)
                # Count policy breaches at weekly marks, not the interim leg.
                cols=list(s["weights"]);b={t:"cash" if t==CASH else market["assets"][t]["bucket"] for t in cols}
                A,lim,bounds,_=constraint_matrix(cols,b,POLICY)
                s["breach"]=states[m]["breach"]+int(not feasibility(list(s["weights"].values()),A,lim,bounds))
            states=trial
            phases.append("deferred" if actual is not None and actual>dates[k+1] else "execution")
            for m,s in states.items():
                # Drift after execution is a frozen-covariance estimate at
                # the next weekly boundary, not an exact realized-risk effect.
                row={"signal":signal_risk[m],"execution":exec_risk[m],
                     "drift":risk_shares(train,s["weights"],market) if train is not None else None}
                risk[m].append(row)
                if detail:
                    paired=dict(row)
                    if actual is not None and actual>dates[k+1]:
                        fraction=(actual-dates[k+1]).days/7
                        paired["execution"]=fraction*pre_exec[m]+(1-fraction)*exec_risk[m] if pre_exec[m] is not None and exec_risk[m] is not None else None
                    paired_risk[m].append(paired)
            nav_path.append({"date":str(dates[k+2].date()),**{m:s["nav"] for m,s in states.items()}})
        except Exception as exc:
            stop=str(exc);stop_detail=failure_detail(exc,phase,attempted,fold)
            fold["reason"]=stop;fold["stop_detail"]=stop_detail;fold["completed_through"]=nav_path[-1]["date"]
            # The trial is not included in a completed weekly observation.
            fold["trial_not_committed"]=True
            folds.append(fold);break
        for j in range(k+3,k+6):
            try:r=week_returns(states,market,dates[j-1],dates[j])
            except Exception as exc:
                stop=str(exc);stop_detail=failure_detail(exc,"holding",dates[j],fold);fold["stop_detail"]=stop_detail;break
            phases.append("holding")
            for m,s in states.items():
                advance_dynamic(s,r,market)
                row={"signal":signal_risk[m],"execution":exec_risk[m],
                     "drift":risk_shares(train,s["weights"],market) if train is not None else None}
                risk[m].append(row)
                if detail:paired_risk[m].append(row)
            nav_path.append({"date":str(dates[j].date()),**{m:s["nav"] for m,s in states.items()}})
        fold["completed_through"]=nav_path[-1]["date"];folds.append(fold)
        if stop:break
    n=len(states["buy_hold"]["net"])
    out={"status":"PARTIAL_RESEARCH_ONLY" if stop else "RESEARCH_ONLY" if n else "INSUFFICIENT_SAMPLE",
         "execution_permission":False,"start":nav_path[0]["date"],"end":nav_path[-1]["date"],
         "evaluation_weeks":n,"initial_weights":initial,"training_weeks":training_weeks,"schedule_mode":mode,
         "folds":folds,"nav_path":nav_path,"stop_reason":stop,"stop_detail":stop_detail,
         "planned_weeks":planned_weeks,"planned_end":planned_end,"uncompleted_weeks":planned_weeks-n,
         "cutoff":str(dates[-1].date()),"unused_tail_weeks":len(dates)-1-(k0+planned_weeks)}
    if not n:return out
    out["aggregates"]={m:metrics(s,budget) for m,s in states.items()}
    out["risk_bridge"]={}
    for m,s in states.items():
        if len(s["net"])!=n or len(risk[m])!=n or not math.isclose(out["aggregates"][m]["net_return_pct"],(s["nav"]-1)*100,abs_tol=1e-7):
            raise ValueError("Matched weekly NAV identity")
        realized=out["aggregates"][m].get("realized_gross_risk")
        out["risk_bridge"][m]=bridge_rows(risk[m],{r["bucket"]:r["risk_pct"] for r in realized} if realized else None,budget)
    if detail:
        out["projection"]=projection
        out["weekly_detail"]={}
        for m,s in states.items():
            if len(phases)!=n or len(paired_risk[m])!=n:raise ValueError("Weekly detail identity")
            out["weekly_detail"][m]=[{"date":nav_path[i+1]["date"],"phase":phases[i],
              "net":s["net"][i],"gross":s["gross"][i],"groups":s["groups"][i],
              **{key:None if v is None else list(map(float,v)) for key,v in paired_risk[m][i].items()}} for i in range(n)]
    return out

def matched_report(runs):
    """Compare only exact common completed prefixes, not mismatched full runs."""
    branches={k:{"status":v.get("status","UNAVAILABLE"),"start":v.get("start"),"end":v.get("end"),
        "evaluation_weeks":v.get("evaluation_weeks",0),"planned_weeks":v.get("planned_weeks"),
        "planned_end":v.get("planned_end"),"unused_tail_weeks":v.get("unused_tail_weeks"),
        "stop_reason":v.get("stop_reason") or v.get("reason"),"stop_detail":v.get("stop_detail")}
        for k,v in runs.items()}
    valid={k:v for k,v in runs.items() if v.get("evaluation_weeks",0)>0}
    if len(valid)!=len(runs) or not valid:return {"status":"UNAVAILABLE","reason":"A required branch has no completed sample","branches":branches}
    paths={k:{r["date"]:r for r in v["nav_path"]} for k,v in valid.items()}
    starts={v["start"] for v in valid.values()}
    if len(starts)!=1:raise ValueError("Matched starts differ")
    if any(v["initial_weights"]!=next(iter(valid.values()))["initial_weights"] for v in valid.values()):
        raise ValueError("Matched initial weights differ")
    common=sorted(set.intersection(*(set(p) for p in paths.values())))
    if len(common)<2:return {"status":"INSUFFICIENT_SAMPLE","branches":branches}
    for k,p in paths.items():
        if len(p)!=valid[k]["evaluation_weeks"]+1 or sorted(p)[0]!=valid[k]["start"]:
            raise ValueError("Branch NAV length or start mismatch")
        if [d for d in sorted(p) if d<=common[-1]]!=common:raise ValueError("Noncontiguous matched prefix")
        branches[k]["excluded_after_common_weeks"]=valid[k]["evaluation_weeks"]-(len(common)-1)
    if any((pd.Timestamp(b)-pd.Timestamp(a)).days!=7 for a,b in zip(common,common[1:])):
        raise ValueError("Nonweekly matched sample")
    rows={}
    for key,p in paths.items():
        rows[key]={}
        for m in METHODS:
            v=np.array([p[d][m] for d in common]);r=v[1:]/v[:-1]-1
            rows[key][m]={"net_return_pct":float((v[-1]/v[0]-1)*100),
                          "max_drawdown_pct":float(np.min(v/np.maximum.accumulate(v)-1)*100),
                          "annualized_vol_pct":float(np.std(r,ddof=1)*np.sqrt(52)*100) if len(r)>1 else None}
    partial=any(v.get("status")=="PARTIAL_RESEARCH_ONLY" or v.get("stop_reason") or
                v.get("evaluation_weeks",0)<(v.get("planned_weeks") or 0) or
                v["evaluation_weeks"]!=len(common)-1 for v in valid.values())
    return {"status":"PARTIAL_RESEARCH_ONLY" if partial else "RESEARCH_ONLY","start":common[0],"end":common[-1],"evaluation_weeks":len(common)-1,
            "branches":branches,"limiting_branches":[k for k,v in valid.items() if v["evaluation_weeks"]==len(common)-1],
            "initial_weights":next(iter(valid.values()))["initial_weights"],"comparison":rows,
            "notes":["Identical date prefix and initial weights. Each branch reports only returns, drawdown and volatility on the common sample; do not reuse full-period RMSE or costs on truncated prefix.",
                     "Dynamic vs fixed membership intentionally differs after start; policy proxy universe is a separate experiment, not ranked against ledger universe."]}

def objective_pair(market,dates,start,initial,provider,reference=None):
    from performance_statistical_research import paired_research
    cfg=json.loads(CONFIG.read_text())
    budget=np.array([cfg["risk_budget"][g] for g in GROUPS],dtype=float)
    runs={}
    for p in ("l1","objective"):
        try:runs[p]=run_experiment(market,dates,start,initial,provider,projection=p,detail=True)
        except Exception as exc:runs[p]={"status":"UNAVAILABLE","reason":str(exc)[:500],"projection":p}
    matched=matched_report(runs)
    paired=paired_research(runs["l1"],runs["objective"],budget)
    if reference:
        comparable=reference.get("start")==matched.get("start") and reference.get("initial_weights")==matched.get("initial_weights")
        matched["reference"]={"label":"v3.10.3 52-week defer (original calendar)","status":reference.get("status"),
            "start":reference.get("start"),"end":reference.get("end"),"weeks":reference.get("evaluation_weeks"),
            "comparable_initial":comparable,
            "weeks_difference":matched.get("evaluation_weeks",0)-reference.get("evaluation_weeks",0) if comparable else None}
        if comparable and matched["reference"]["weeks_difference"]<0 and matched["status"]=="RESEARCH_ONLY":
            matched["status"]="PARTIAL_RESEARCH_ONLY"
    for r in runs.values():r.pop("weekly_detail",None)
    return {"version":"v3.10.6a","status":matched["status"],"execution_permission":False,
            "comparison":matched,"runs":runs,"paired":paired,
            "notes":["Predeclared 52-week training, deferred execution, identical conservative calendar. No parameter selection."]}

def research_suite(ex,tx,market,legacy,proxy_market=None):
    out={"version":"v3.10.6a","execution_permission":False,"status":"PARTIAL_RESEARCH_ONLY"}
    cutoff=pd.Timestamp(ex["cutoff"]);dates=pd.date_range(cutoff-pd.Timedelta(weeks=208),cutoff,freq="7D")
    start=legacy.get("start");initial=legacy.get("initial_weights")
    if start and initial:
        hs=[{"ticker":t,"currency":"TWD" if t==CASH else market["assets"][t]["currency"],
             "bucket":"cash" if t==CASH else market["assets"][t]["bucket"]} for t in initial]
        dynamic=lambda d:eligible_at_signal(tx,market,d)
        fixed=lambda d:static_train(hs,market,d)
        runs={}
        for label,provider,mode in (("dynamic_defer",dynamic,"defer"),("fixed_defer",fixed,"defer"),("dynamic_reject",dynamic,"reject")):
            try:runs[label]=run_experiment(market,dates,start,initial,provider,mode=mode)
            except Exception as exc:runs[label]={"status":"UNAVAILABLE","reason":str(exc)[:180]}
        out["ledger_runs"]=runs
        out["matched_ledger"]=matched_report(runs)
        try:out["objective_ledger"]=objective_pair(market,dates,start,initial,dynamic,reference=runs.get("dynamic_defer"))
        except Exception as exc:out["objective_ledger"]={"status":"UNAVAILABLE","reason":str(exc)[:180]}
    else:out["matched_ledger"]={"status":"UNAVAILABLE","reason":"No feasible legacy initial allocation"}
    if proxy_market is None:return out
    hs=proxy_holdings();cols=[h["ticker"] for h in hs];buckets={h["ticker"]:h["bucket"] for h in hs}
    policy={"status":"INSUFFICIENT_SAMPLE","tickers":cols,"runs":{},"execution_permission":False}
    out["policy_universe"]=policy
    # Choose earliest predeclared 104-week signal with complete trailing
    # history, not based on future returns. If unavailable, disclose and
    # fall back to a separately labelled 52-week matched 26/52 experiment.
    init=dict(zip(cols,map(float,initial_weights(cols,buckets))))
    selected=None
    for required in (104,52):
        for k in range(required,len(dates)-5,5):
            try:static_train(hs,proxy_market,dates[k-required:k+1])
            except Exception:continue
            selected=(required,k);break
        if selected:break
    if not selected:
        policy["reason"]="NO_COMPLETE_POLICY_TRAINING_WINDOW";return out
    required,k=selected;policy["matched_training_weeks"]=[n for n in (26,52,104) if n<=required]
    policy["initial_signal"]=str(dates[k].date())
    for n in policy["matched_training_weeks"]:
        try:policy["runs"][str(n)]=run_experiment(proxy_market,dates,dates[k],init,
                              lambda d:static_train(hs,proxy_market,d),training_weeks=n)
        except Exception as exc:policy["runs"][str(n)]={"status":"UNAVAILABLE","reason":str(exc)[:180]}
    policy["matched"]=matched_report(policy["runs"])
    policy["status"]=policy["matched"]["status"]
    try:out["objective_policy"]=objective_pair(proxy_market,dates,dates[k],init,lambda d:static_train(hs,proxy_market,d),reference=policy["runs"].get("52"))
    except Exception as exc:out["objective_policy"]={"status":"UNAVAILABLE","reason":str(exc)[:180]}
    # Matched price and adjusted proxy, no substitution for securities.
    assets={};missing=[]
    for t,(_,c,b) in PROXIES.items():
        m=proxy_market["assets"][t]
        px=m.get("price") if b=="crypto" else m.get("adjusted_price") if m.get("adjusted_status")=="PROVIDER_ADJUSTED_PROXY" else None
        if px is None or len(px)==0:missing.append(t)
        assets[t]={**m,"price":px}
    if missing:policy["return_basis"]={"status":"UNAVAILABLE","missing":missing};return out
    adj={**proxy_market,"assets":assets}
    try:
        # Both return bases must have their full initial training window.
        # Do not compare a trained price strategy to an untrained adjusted
        # branch that merely held the common starting weights.
        static_train(hs,adj,dates[k-52:k+1])
        ar=run_experiment(adj,dates,dates[k],init,lambda d:static_train(hs,adj,d),training_weeks=52)
        policy["return_basis"]=matched_report({"price":policy["runs"]["52"],"adjusted_proxy":ar})
    except Exception as exc:policy["return_basis"]={"status":"UNAVAILABLE","reason":str(exc)[:180]}
    return out
