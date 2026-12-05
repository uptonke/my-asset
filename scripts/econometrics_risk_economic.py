"""1.5.16–1.5.19: prospective-at-origin risk controls on retrospective signals."""
from collections import Counter
import math
import numpy as np
from econometrics_panel_factor import HORIZONS,finite,contiguous
from econometrics_panel_oos import panel_inputs,run_protocol,REGIMES,MIN_REGIME_DATES
from econometrics_economic_extensions import CANDIDATES,inputs,schedule,simulate,risk_metrics
from econometrics_research_extensions import envelope

CASH="__TWD_CASH__"
COST=.0025
VOL_WINDOW=26
CAP=.15
TURNOVER_CAP=.10
MODES=("VOLATILITY","BETA","CONSTRAINED")
EXTENDED=104
TOL=1e-10

def cash_weights(w,scale):
    result={a:float(v*scale) for a,v in w.items() if v*scale>0}
    result[CASH]=float(1-sum(result.values()))
    return result

def risk_pair(mode,model,base,rows,dates,i):
    """Only observations through signal origin. Both legs scaled down to
    the lower positive risk estimate; never lever or short."""
    ids=sorted(set(model)|set(base))
    if mode=="VOLATILITY":
        window=dates[max(0,i-VOL_WINDOW+1):i+1]
        if len(window)!=VOL_WINDOW or not contiguous(window):return None
        r=[[rows.get((a,d),{}).get("twd_total_return_proxy") for a in ids] for d in window]
        if any(not finite(v) or v<=-1 for row in r for v in row):return None
        arr=np.asarray(r,float)
        estimate=lambda w:float(np.std(arr@np.array([w.get(a,0.) for a in ids]),ddof=1)*math.sqrt(52))
    else:
        beta={a:rows.get((a,dates[i]),{}).get("market_beta_52w") for a in ids}
        if any(not finite(v) for v in beta.values()):return None
        estimate=lambda w:float(sum(v*beta[a] for a,v in w.items()))
    a,b=estimate(model),estimate(base)
    if not finite(a) or not finite(b) or min(a,b)<=TOL:return None
    target=min(a,b)
    return cash_weights(model,target/a),cash_weights(base,target/b),{"model_raw":a,"base_raw":b,"target":target,
             "model_scale":target/a,"base_scale":target/b}

def cash_rebalance(old,wealth,target):
    """Cash has zero trading fee; risky buys and sells pay proportional cost."""
    ids=sorted((set(old)|set(target))-{CASH})
    w=np.array([target.get(a,0.) for a in ids],float)
    held=np.array([old.get(a,0.) for a in ids],float)
    if wealth<=0 or any(v<-TOL for v in target.values()) or abs(sum(target.values())-1)>TOL:
        raise ValueError("Invalid cash target")
    post=wealth
    for _ in range(16):post=float(wealth-COST*np.abs(post*w-held).sum())
    new=post*w;delta=new-held
    buy=float(np.maximum(delta,0).sum());sell=float(np.maximum(-delta,0).sum())
    fee=COST*(buy+sell)
    result={a:float(v) for a,v in zip(ids,new) if v>0}
    result[CASH]=float(post-sum(result.values()))
    if post<=0 or result[CASH]<-TOL or abs(post+fee-wealth)>TOL*wealth:raise ValueError("Cash self financing residual")
    return result,buy/wealth,sell/wealth,fee

def constrained_target(desired,old,wealth,initial):
    # Equal weight selected assets, capped at 15%; residual held in TWD cash.
    target={a:min(CAP,v) for a,v in desired.items()}
    target[CASH]=1-sum(target.values())
    if initial:return target,1.
    drift={a:v/wealth for a,v in old.items()}
    ids=sorted(set(drift)|set(target)|{CASH})
    # First repair any drift above the ceiling by moving excess to cash.
    # This prevents an unchanged capped constituent from forcing a full
    # rebalance merely because its weight drifted slightly above the cap.
    repair={a:min(CAP,drift.get(a,0.)) for a in ids if a!=CASH}
    repair[CASH]=1-sum(repair.values())
    def mix(lam):
        return {a:(1-lam)*repair.get(a,0.)+lam*target.get(a,0.) for a in ids}
    def feasible(lam):
        _,buy,sell,_=cash_rebalance(old,wealth,mix(lam))
        return max(buy,sell)<=TURNOVER_CAP+TOL
    if not feasible(0.):return None,None
    if feasible(1.):return target,1.
    lo,hi=0.,1.
    for _ in range(32):
        mid=(lo+hi)/2
        if feasible(mid):lo=mid
        else:hi=mid
    return mix(lo),float(lo)

def pair_path(dates,rows,plans,name,mode,*,joint_controller=None):
    out={"name":name,"status":"INSUFFICIENT_DATA","reason":"NO_BLOCKS","scheduled_blocks":len(plans),
         "completed_blocks":0,"first_entry":None,"last_exit":None,"controls":[],"models":[]}
    if not plans:return out
    out.update(first_entry=plans[0]["entry"],last_exit=plans[-1]["exit"])
    bad=next((p for p in plans if p["status"]!="READY"),None)
    if bad:return {**out,"reason":bad["status"],"blocked_origin":bad["origin"]}
    if any(a["exit"]!=b["entry"] for a,b in zip(plans,plans[1:])):return {**out,"reason":"NONCONTIGUOUS_BLOCKS"}
    legs=("MODEL","EQUAL_WEIGHT")
    held={n:{CASH:1.} for n in legs};wealth={n:1. for n in legs}
    paths={n:[] for n in legs};trades={n:[] for n in legs}
    index={d:i for i,d in enumerate(dates)}
    for j,p in enumerate(plans):
        desired=(p["targets"][name],p["targets"]["EQUAL_WEIGHT"])
        control={"origin":p["origin"],"entry":p["entry"],"exit":p["exit"],"legs":{}}
        if mode=="JOINT":
            if joint_controller is None:raise ValueError("Missing joint controller")
            matched=joint_controller(desired,held,wealth,rows,dates,index[p["origin"]],j==0)
            if matched["targets"] is None:
                return {**out,"reason":matched["reason"],"blocked_origin":p["origin"],"failure":matched["audit"]}
            targets=matched["targets"];control["risk"]=matched["audit"]
        elif mode in ("VOLATILITY","BETA"):
            matched=risk_pair(mode,*desired,rows,dates,index[p["origin"]])
            if matched is None:return {**out,"reason":"MISSING_OR_NONPOSITIVE_RISK_ESTIMATE","blocked_origin":p["origin"]}
            targets=matched[:2];control["risk"]=matched[2]
        else:targets=desired
        for n,target in zip(legs,targets):
            lam=None
            if mode=="CONSTRAINED":
                target,lam=constrained_target(target,held[n],wealth[n],j==0)
                if target is None:return {**out,"reason":"INFEASIBLE_ON_REPAIR_TO_TARGET_SEGMENT","blocked_origin":p["origin"],"blocked_leg":n}
            new,buy,sell,fee=cash_rebalance(held[n],wealth[n],target)
            if mode in ("CONSTRAINED","JOINT"):
                if any(v>CAP+TOL for a,v in target.items() if a!=CASH) or (j and max(buy,sell)>TURNOVER_CAP+TOL):
                    raise ValueError("Constraint violation")
            held[n]=new
            trades[n].append({"date":p["entry"],"kind":"INITIAL" if j==0 else "REBALANCE","buy":buy,"sell":sell,"fee":fee})
            control["legs"][n]={"cash_weight":target.get(CASH,0.),"max_weight":max((v for a,v in target.items() if a!=CASH),default=0.),
                                 "target_weights":target,"movement_fraction":lam,"buy":buy,"sell":sell}
        out["controls"].append(control)
        for i in range(p["entry_i"]+1,p["exit_i"]+1):
            d=dates[i]
            needed=sorted((set(held["MODEL"])|set(held["EQUAL_WEIGHT"]))-{CASH})
            rr={a:rows.get((a,d),{}).get("twd_total_return_proxy") for a in needed}
            if any(not finite(v) or v<=-1 for v in rr.values()):
                return {**out,"reason":"MISSING_COMMON_HOLDING_RETURN","blocked_date":d}
            rr[CASH]=0.
            last=j==len(plans)-1 and i==p["exit_i"]
            for n in legs:
                pre=wealth[n]
                after={a:v*(1+rr[a]) for a,v in held[n].items()}
                total=sum(after.values());terminal=COST*sum(v for a,v in after.items() if a!=CASH) if last else 0.
                if last:
                    trades[n].append({"date":d,"kind":"TERMINAL","buy":0.,"sell":sum(v for a,v in after.items() if a!=CASH)/total,"fee":terminal})
                post=total-terminal
                if post<=0:raise ValueError("Nonpositive wealth")
                held[n]=after;wealth[n]=post
                paths[n].append({"date":d,"return":float(post/pre-1),"nav":float(post)})
        out["completed_blocks"]+=1
    models=[]
    for n in legs:
        models.append({"name":n,"net_return":float(wealth[n]-1),"path":paths[n],"trades":trades[n],
                       "internal_one_way_turnover":float(sum((t["buy"]+t["sell"])/2 for t in trades[n] if t["kind"]=="REBALANCE")),
                       "fees_initial_capital":float(sum(t["fee"] for t in trades[n]))})
    out.update(status="RESEARCH_ONLY",reason="COMPLETE",models=models,
               excess=float(wealth["MODEL"]-wealth["EQUAL_WEIGHT"]),risk=[risk_metrics(m,models[1]) for m in models])
    # Realized active beta is a diagnostic, never used for scaling.
    dates_used=[r["date"] for r in paths["MODEL"]]
    market=[rows.get(("benchmark:global_equity",d),{}).get("twd_total_return_proxy") for d in dates_used]
    out["realized_active_beta"]=None
    if len(market)>=26 and all(finite(v) for v in market):
        x=np.asarray(market,float);y=np.asarray([a["return"]-b["return"] for a,b in zip(paths["MODEL"],paths["EQUAL_WEIGHT"])])
        var=float(np.var(x,ddof=1))
        if var>TOL:out["realized_active_beta"]=float(np.cov(x,y,ddof=1)[0,1]/var)
    return out

def regime_scopes(panel,cross,oos):
    _,dates,x,y,g=panel_inputs(panel,cross)
    folds,_=run_protocol("PURGED_EXPANDING",dates,x,y,g,count_override=EXTENDED)
    extended={"walkforward":{"folds":folds}}
    scopes=[]
    for label,source in (("ORIGINAL_52",oos),("EXTENDED_104",extended)):
        dates,rows,meta,origins=inputs(panel,source)
        labels={o["feature_date"]:o.get("regime",{}).get("name","UNKNOWN") for o in origins}
        horizons=[]
        for h in HORIZONS:
            plans=schedule(dates,origins,h,1,25)
            result=simulate(dates,rows,meta,plans,25,detail=True)
            by={m["name"]:m for m in result["models"]}
            groups=[]
            for regime in REGIMES:
                selected=[p for p in plans if labels[p["origin"]]==regime]
                # Conditional weeks assigned by signal-time state, not future state.
                match={d for p in selected for d in dates[p["entry_i"]+1:p["exit_i"]+1]} if by else set()
                valid=len(selected) if by else 0
                enough=regime!="UNKNOWN" and valid>=MIN_REGIME_DATES
                metrics=[]
                if enough:
                    base={v["date"]:v["return"] for v in by["EQUAL_WEIGHT"]["path"] if v["date"] in match}
                    for name in CANDIDATES:
                        ret=[v["return"] for v in by[name]["path"] if v["date"] in match]
                        active=[v["return"]-base[v["date"]] for v in by[name]["path"] if v["date"] in match]
                        metrics.append({"name":name,"mean_weekly_net":float(np.mean(ret)),"mean_weekly_active":float(np.mean(active)),
                                        "weekly_active_vol":float(np.std(active,ddof=1)) if len(active)>1 else None})
                groups.append({"name":regime,"scheduled_blocks":len(selected),"matched_blocks":valid,"holding_weeks":len(match),
                               "status":"UNCLASSIFIED" if regime=="UNKNOWN" else "RESEARCH_ONLY" if enough else "INSUFFICIENT_DATA","models":metrics})
            horizons.append({"weeks":h,"status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in groups) else "INSUFFICIENT_DATA",
                             "path_status":result["status"],"reason":result["reason"],"groups":groups})
        scopes.append({"name":label,"origins":len(origins),"horizons":horizons})
    return scopes

def build_risk_economic(panel,cross,oos):
    dates,rows,_,origins=inputs(panel,oos)
    out={"revision":"1.5.19","research_only":True,"execution_permission":False,"forecast_permission":False}
    specs=(("volatility","1.5.16","VOLATILITY"),("beta","1.5.17","BETA"),("constrained","1.5.18","CONSTRAINED"))
    for key,version,mode in specs:
        horizons=[]
        for h in HORIZONS:
            plans=schedule(dates,origins,h,1,25)
            pairs=[pair_path(dates,rows,plans,n,mode) for n in CANDIDATES]
            horizons.append({"weeks":h,"status":"RESEARCH_ONLY" if any(p["status"]=="RESEARCH_ONLY" for p in pairs) else "INSUFFICIENT_DATA","pairs":pairs})
        out[key]={**envelope(version,"RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in horizons) else "INSUFFICIENT_DATA"),"horizons":horizons}
    scopes=regime_scopes(panel,cross,oos)
    out["regime"]={**envelope("1.5.19","RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for s in scopes for h in s["horizons"]) else "INSUFFICIENT_DATA"),"scopes":scopes}
    out["settings"]={"cost_bps_per_side":25,"delay_weeks":1,"group_percent":25,"vol_window":VOL_WINDOW,"max_asset_weight":CAP,
                     "internal_max_buy_or_sell":TURNOVER_CAP,"minimum_regime_blocks":MIN_REGIME_DATES,"cash_return":0.}
    out["notes"]=["Same original 52 purged forecasts, fixed 25bp per side, one-week delay, top quartile; no selection by outcome.",
      "Volatility: trailing 26 common weekly TWD returns through signal date; estimated annual portfolio volatility of fixed target weights. Scale both legs to the lower positive estimate with zero-return TWD cash. Realized volatility need not match.",
      "Beta: same signal-date 52-week market beta estimates; scale both legs to lower positive weighted beta. Relative ex-ante beta matching, not market-neutral or realized beta guarantee. No shorts or leverage.",
      "Constraints: 15% maximum risky asset target weight and 10% maximum buy or sell notional / pretrade NAV at internal trades; initial/terminal exempt from turnover. Cash allowed. First cap drifted holdings into cash, then move along repaired-holdings-to-target segment as far as feasible; retain prior assets as needed. Infeasibility on this fixed segment blocks the pair; this is not proof of global infeasibility. No constraint relaxation; market drift between trades not capped.",
      "Each pair uses its own matched equal-weight comparator under the same control. Full paths only, no missing-return substitution. Cash assumed zero return, no cash interest, no certified fills.",
      "Regime: original 52 and fixed extended 104 purged forecasts, unchanged unconstrained turnover-aware paths. Assign all holding weeks to signal-time state. At least 12 matched signal blocks per group; no linking disjoint periods, annualization, significance or regime switching.",
      "Retrospective current-vintage only; no new PIT, forecast, optimizer or execution permissions."]
    return out

def validate_risk_economic(value,panel,cross,oos):
    if value!=build_risk_economic(panel,cross,oos):raise ValueError("Risk economic contract mismatch")
    return True
