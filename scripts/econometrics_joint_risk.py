"""Joint ex-ante risk budget, same cash and fee contract as 1.5.19."""
from collections import Counter
import numpy as np
from econometrics_panel_factor import HORIZONS,finite,contiguous
from econometrics_economic_extensions import inputs,schedule,CANDIDATES
from econometrics_risk_economic import CASH,CAP,TURNOVER_CAP,TOL,VOL_WINDOW,cash_rebalance,pair_path
from econometrics_research_extensions import envelope

def beta_reason(rows,a,d):
    v=rows.get((a,d),{}).get("market_beta_52w")
    return None if finite(v) else "MISSING_52W_BETA"

def eligible_origins(dates,rows,origins):
    idx={d:i for i,d in enumerate(dates)}
    audit=[];out=[]
    for o in origins:
        d=o["feature_date"];i=idx[d];win=dates[max(0,i-VOL_WINDOW+1):i+1]
        candidates=[r for r in o["rows"] if all(finite(v) for p in r["predictions"] for v in p)]
        kept=[];rejected=[]
        for r in candidates:
            a=r["asset_id"];reason=beta_reason(rows,a,d)
            if reason is None and (len(win)!=VOL_WINDOW or not contiguous(win) or any(
                not finite(v) or v<=-1 for v in [rows.get((a,t),{}).get("twd_total_return_proxy") for t in win])):
                reason="MISSING_26W_RETURN_HISTORY"
            if reason:rejected.append({"asset_id":a,"reason":reason})
            else:kept.append(r)
        out.append({**o,"rows":kept})
        audit.append({"origin":d,"candidates":len(candidates),"eligible":len(kept),"excluded":rejected})
    return out,audit

def with_cash(w):
    w={a:float(v) for a,v in w.items() if a!=CASH and v>0}
    w[CASH]=float(1-sum(w.values()))
    return w

def joint_controller(desired,held,wealth,rows,dates,i,initial):
    legs=("MODEL","EQUAL_WEIGHT")
    ids=sorted((set(desired[0])|set(desired[1])|set(held["MODEL"])|set(held["EQUAL_WEIGHT"]))-{CASH})
    win=dates[max(0,i-VOL_WINDOW+1):i+1];d=dates[i]
    audit={"origin":d,"risk_assets":len(ids)}
    def fail(reason,**kw):return {"targets":None,"reason":reason,"audit":{**audit,**kw}}
    if len(win)!=VOL_WINDOW or not contiguous(win):return fail("MISSING_RISK_WINDOW")
    beta=[rows.get((a,d),{}).get("market_beta_52w") for a in ids]
    rr=[[rows.get((a,t),{}).get("twd_total_return_proxy") for a in ids] for t in win]
    missing=[a for k,a in enumerate(ids) if not finite(beta[k]) or any(not finite(v[k]) or v[k]<=-1 for v in rr)]
    if missing:return fail("MISSING_HELD_OR_TARGET_RISK",missing_assets=missing)
    x=np.asarray(rr,float);b=np.asarray(beta,float)
    def risk(w):
        v=np.array([w.get(a,0.) for a in ids])
        return float(np.std(x@v,ddof=1)*np.sqrt(52)),float(v@b)
    raw=[risk(w) for w in desired]
    vcap=min(r[0] for r in raw);bcap=min(r[1] for r in raw)
    if min(vcap,bcap)<=TOL:return fail("NONPOSITIVE_SHARED_RISK_BUDGET",raw=raw)
    audit.update(volatility_cap=vcap,beta_cap=bcap,raw=[list(r) for r in raw],legs={})
    def repair(w):
        z=with_cash({a:min(CAP,w.get(a,0.)) for a in ids})
        v,be=risk(z)
        if be<0:return None
        scale=min(1.,vcap/v if v>TOL else 1.,bcap/be if be>TOL else 1.)
        return with_cash({a:z.get(a,0.)*scale for a in ids})
    targets=[]
    for name,w in zip(legs,desired):
        target=repair(w)
        if target is None:return fail("NEGATIVE_BETA_TARGET",blocked_leg=name)
        if initial:chosen=target;lam=1.
        else:
            drift=repair({a:v/wealth[name] for a,v in held[name].items()})
            if drift is None:return fail("NEGATIVE_BETA_DRIFT",blocked_leg=name)
            chosen=None;lam=None
            # Fixed 101-point grid, never optimize using realized returns.
            # Includes repaired drift; no global feasibility claim.
            for k in range(100,-1,-1):
                q=k/100
                candidate=with_cash({a:(1-q)*drift.get(a,0.)+q*target.get(a,0.) for a in ids})
                _,buy,sell,_=cash_rebalance(held[name],wealth[name],candidate)
                if max(buy,sell)<=TURNOVER_CAP+TOL:
                    chosen=candidate;lam=q;break
            if chosen is None:return fail("NO_FEASIBLE_GRID_POINT",blocked_leg=name)
        v,be=risk(chosen)
        if v>vcap+TOL or be>bcap+TOL or be<-TOL or any(q>CAP+TOL for a,q in chosen.items() if a!=CASH):
            raise ValueError("Joint risk ceiling violation")
        audit["legs"][name]={"estimated_volatility":v,"estimated_beta":be,"movement_fraction":lam,
                             "cash_weight":chosen[CASH],"max_weight":max((q for a,q in chosen.items() if a!=CASH),default=0.)}
        targets.append(chosen)
    return {"targets":targets,"reason":"OK","audit":audit}

def build_joint(panel,oos):
    dates,rows,_,origins=inputs(panel,oos)
    eligible,audit=eligible_origins(dates,rows,origins)
    horizons=[]
    for h in HORIZONS:
        plans=schedule(dates,eligible,h,1,25)
        pairs=[pair_path(dates,rows,plans,n,"JOINT",joint_controller=joint_controller) for n in CANDIDATES]
        horizons.append({"weeks":h,"status":"RESEARCH_ONLY" if any(p["status"]=="RESEARCH_ONLY" for p in pairs) else "INSUFFICIENT_DATA","pairs":pairs})
    return {**envelope("1.5.18.1","RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in horizons) else "INSUFFICIENT_DATA"),
            "horizons":horizons,"eligibility_audit":audit,
            "excluded_reason_counts":dict(Counter(r["reason"] for o in audit for r in o["excluded"])),
            "notes":["Beta and volatility eligibility at signal date only; original 1.5.17 and 1.5.18 unchanged. Retained positions require their own valid risk history.",
                     "Both legs share upper risk budgets equal to the lower raw positive 26-week volatility and weighted 52-week beta. Actual risks may differ below these ceilings; not exact simultaneous matching.",
                     "Cap risky weights at 15%, hold zero-return cash, repair drift and use fixed 101-point segment grid with actual fee-inclusive buy/sell caps of 10% each; initial/terminal trade cap exempt. No global feasibility claim, no relaxations, no leverage.",
                     "Post-hoc research only; no model promotion. A blocked pair has no reported performance."]}

def validate_joint(value,panel,oos):
    if value!=build_joint(panel,oos):raise ValueError("Joint risk research mismatch")
    return True
