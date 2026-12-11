"""MC OPT 2.0.10d: additive forward-only penalty experiment on existing archive.
No extra table, historical backfill, live trade, or promotion permission.
"""
from datetime import date
import numpy as np
from mc_optimizer_turnover_v210 import NAMES,PENALTIES,solve_penalized
from mc_optimizer_penalty_validation_v210 import select_penalty,INNER,RISK_AVERSION
import mc_optimizer_walkforward as wf
import mc_optimizer_research as opt

PROTOCOL="MC_ALLOC_PENALTY_SHADOW_V1"
START=date(2026,12,12)
TRAIN=26
KEYS=tuple(name+":"+str(p) for name in NAMES for p in PENALTIES+("ADAPTIVE",))

def capture(training):
    out={"protocol":PROTOCOL,"status":"BLOCKED","training_weeks":TRAIN,"inner_weeks":INNER,
         "risk_aversion":RISK_AVERSION,"research_only":True,"execution_permission":False,
         "candidates":{},"selections":{}}
    try:
        dates=training["dates"];r=np.asarray(training["returns"],float)
        w=np.asarray(training["weights"],float);pre=wf.full_weights(w)
        if len(dates)!=len(r) or len(r)<TRAIN+INNER:raise ValueError("INSUFFICIENT_HISTORY")
        candidates={};selections={}
        for name in NAMES:
            chosen,receipt=select_penalty(dates,r,w,TRAIN,len(r),name)
            selections[name]=receipt
            for p in PENALTIES:
                used=p
                desired=solve_penalized(r[-TRAIN:],w,name,used)
                target,fee,turn,clip,_=wf.execute(pre,desired)
                candidates[name+":"+str(p)]={"target_weights":target.tolist(),"fee":fee,"turnover":turn,"penalty":used}
            candidates[name+":ADAPTIVE"]={**candidates[name+":"+str(chosen)]}
        out.update(status="RESEARCH_ONLY",candidates=candidates,selections=selections)
        validate(out,training,dates[-1])
    except Exception:
        out.update(status="BLOCKED",candidates={},selections={},reason="PENALTY_CAPTURE_FAILED")
    return out

def validate(p,training,origin):
    if (date.fromisoformat(origin)<START or p.get("protocol")!=PROTOCOL or p.get("research_only") is not True
        or p.get("execution_permission") is not False or (p.get("training_weeks"),p.get("inner_weeks"),p.get("risk_aversion"))!=(TRAIN,INNER,RISK_AVERSION)):
        raise ValueError("PENALTY_PROTOCOL_INVALID")
    if p["status"]=="BLOCKED":
        if p["candidates"] or p["selections"]:raise ValueError("PENALTY_BLOCKED_WITH_TARGETS")
        return
    if p["status"]!="RESEARCH_ONLY" or set(p["candidates"])!=set(KEYS) or set(p["selections"])!=set(NAMES):
        raise ValueError("PENALTY_CANDIDATES_INVALID")
    pre=wf.full_weights(training["weights"]);dates=training["dates"]
    for name in NAMES:
        e=p["selections"][name];scores=e["scores"]
        if (e["inner_start"]!=dates[-INNER] or e["inner_end"]!=origin or [x["penalty"] for x in scores]!=list(PENALTIES)
            or not all(np.isfinite(x["utility"]) for x in scores)
            or e["selected"]!=max(scores,key=lambda x:(x["utility"],-x["penalty"]))["penalty"]):
            raise ValueError("PENALTY_SELECTION_INVALID")
        for k in PENALTIES+("ADAPTIVE",):
            c=p["candidates"][name+":"+str(k)];w=np.asarray(c["target_weights"],float);fee=c["fee"];turn=c["turnover"]
            if (c["penalty"]!=(e["selected"] if k=="ADAPTIVE" else k) or w.shape!=pre.shape
                or not np.isfinite(w).all() or np.any(w<0) or abs(w.sum()-1)>1e-10
                or np.any(w[:-1]>np.maximum(.2,pre[:-1])+1e-7) or not 0<=turn<=opt.CAP+1e-10
                or not 0<=fee<1 or abs(fee-2*opt.COST*turn)>1e-10
                or abs(turn-np.abs((1-fee)*w[:-1]-pre[:-1]).sum()/2)>1e-10):
                raise ValueError("PENALTY_TRADE_INVALID")
        # Same origin, inputs, solver and fee rule: adaptive must equal its fixed counterpart.
        a=p["candidates"][name+":ADAPTIVE"];b=p["candidates"][name+":"+str(e["selected"])]
        if not np.allclose(a["target_weights"],b["target_weights"],rtol=0,atol=1e-10) or abs(a["fee"]-b["fee"])>1e-10:
            raise ValueError("PENALTY_ADAPTIVE_PARITY")

def settle(records,rows,pending):
    by={v["origin"]:v for v in records}
    outcomes=[]
    for row in rows:
        v=by.get(row["origin"],{});p=v.get("penalty_v210d")
        o={"origin":row["origin"],"end":row["end"],"status":"MISSING_OR_BLOCKED_PENALTY_ORIGIN"}
        if p and p["status"]=="RESEARCH_ONLY":
            if row["status"]=="MATURED":
                # Identical first-vintage realized gross vector already verified
                # by the original allocation archive. No new market download.
                gross=np.asarray(row["settlement_gross"],float)
                def net(c):
                    w=np.asarray(c["target_weights"],float)
                    return float((1-c["fee"])*(w[-1]+w[:-1]@gross)-1)
                o.update(status="MATURED",outcomes={k:net(c) for k,c in p["candidates"].items()},
                         selected={k:e["selected"] for k,e in p["selections"].items()})
            else:o["status"]=row["status"]
        outcomes.append(o)
    mature=[x for x in outcomes if x["status"]=="MATURED"]
    summary={}
    for k in KEYS:
        base=k.split(":")[0]+":0.0"
        summary[k]={"origins":len(mature),"mean_net":float(np.mean([x["outcomes"][k] for x in mature])) if mature else None,
                    "mean_excess_zero":float(np.mean([x["outcomes"][k]-x["outcomes"][base] for x in mature])) if mature else None}
    return {"version":"MC OPT 2.0.10d.1–d.2","protocol":PROTOCOL,"status":"DESCRIPTIVE_ONLY" if len(mature)>=26 else "INSUFFICIENT_MATURED_ORIGINS",
            "research_only":True,"execution_permission":False,"registered_origins":sum(v.get("penalty_v210d",{}).get("status")=="RESEARCH_ONLY" for v in records),
            "matured_origins":len(mature),"pending_origin_slots":pending,"minimum_matured_origins":26,"outcomes":outcomes,"summary":summary}
