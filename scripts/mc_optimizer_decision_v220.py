"""MC OPT 2.2: forward-only decision experiments, fixed 52-week rule.
Uses the existing append-only allocation archive and first-vintage observations.
No historical backfill, portfolio recommendation, trading or promotion.
"""
from datetime import date,timedelta
import hashlib
import json
import math
import numpy as np
from mc_optimizer_turnover_v210 import NAMES,PENALTIES,solve_penalized
import mc_optimizer_walkforward as wf
import mc_optimizer_research as opt
import mc_optimizer_governance as gov

VERSION="MC OPT 2.2.0"
PROTOCOL="MC_ALLOC_FIXED52_DECISION_V220"
START=date(2026,12,12)
TRAIN=52
LEAD=1
HORIZON=4
MIN_ORIGINS=26
KEYS=("CURRENT",)+tuple(n+":"+str(p) for n in NAMES for p in PENALTIES)
SEED=220
DRAWS=5000

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def flags():
    return {"research_only":True,"execution_permission":False,"optimizer_permission":False,
            "trade_signal_enabled":False,"promotion":"BLOCKED"}

def inputs(training,origin):
    dates=training["dates"];ids=training["assets"]
    r=np.asarray(training["returns"],float);pre=wf.full_weights(training["weights"])
    if (len(dates)!=TRAIN or dates[-1]!=origin or date.fromisoformat(origin)<START
        or (date.fromisoformat(origin)-START).days%(7*HORIZON)
        or any(date.fromisoformat(b)-date.fromisoformat(a)!=timedelta(weeks=1) for a,b in zip(dates,dates[1:]))
        or len(set(ids))!=len(ids) or r.shape!=(TRAIN,len(ids)) or len(ids)<2 or len(pre)!=len(ids)+1
        or not np.isfinite(r).all() or np.any(r<=-1)):
        raise ValueError("INVALID_FIXED52_INPUT")
    sample=np.cov(r,rowvar=False,ddof=1);cov=.8*sample+.2*np.diag(np.diag(sample))
    if not np.isfinite(cov).all() or np.linalg.eigvalsh(cov).min()<=0:raise ValueError("INVALID_COVARIANCE")
    return r,pre,cov

def capture(training):
    out={"version":VERSION,"protocol":PROTOCOL,"status":"BLOCKED",**flags(),
         "training_weeks":TRAIN,"lead_weeks":LEAD,"horizon_weeks":HORIZON,
         "cost_per_side":opt.COST,"turnover_cap":opt.CAP,"candidates":{}}
    try:
        origin=training["dates"][-1];r,pre,cov=inputs(training,origin)
        out["training_sha256"]=digest(training)
        candidates={"CURRENT":{"target_weights":pre.tolist(),"fee":0.,"turnover":0.}}
        for name in NAMES:
            for p in PENALTIES:
                desired=solve_penalized(r,pre[:-1],name,p)
                target,fee,turn,_,_=wf.execute(pre,desired)
                candidates[name+":"+str(p)]={"target_weights":target.tolist(),"fee":fee,"turnover":turn,
                    "risk_match":gov.match(pre,target,pre,cov)}
        out.update(status="RESEARCH_ONLY",candidates=candidates)
        validate(out,training,origin)
    except Exception:
        out.update(status="BLOCKED",candidates={},reason="FIXED52_CAPTURE_FAILED")
    return out

def validate(record,training,origin):
    if (record.get("version")!=VERSION or record.get("protocol")!=PROTOCOL
        or any(record.get(k)!=v or type(record.get(k))!=type(v) for k,v in flags().items())
        or (record.get("training_weeks"),record.get("lead_weeks"),record.get("horizon_weeks"))!=(TRAIN,LEAD,HORIZON)
        or record.get("cost_per_side")!=opt.COST or record.get("turnover_cap")!=opt.CAP):
        raise ValueError("FIXED52_PROTOCOL")
    if record["status"]=="BLOCKED":
        if record["candidates"]:raise ValueError("FIXED52_BLOCKED_TARGETS")
        return
    if record["status"]!="RESEARCH_ONLY" or set(record["candidates"])!=set(KEYS) or record.get("training_sha256")!=digest(training):
        raise ValueError("FIXED52_CANDIDATES")
    _,pre,cov=inputs(training,origin)
    def check(c):
        w=np.asarray(c["target_weights"],float);fee=c["fee"];turn=c["turnover"]
        if (w.shape!=pre.shape or not np.isfinite(w).all() or np.any(w<0) or abs(w.sum()-1)>1e-10
            or np.any(w[:-1]>np.maximum(.2,pre[:-1])+1e-7)
            or not 0<=turn<=opt.CAP+1e-10 or not 0<=fee<1
            or abs(fee-2*opt.COST*turn)>1e-10
            or abs(turn-np.abs((1-fee)*w[:-1]-pre[:-1]).sum()/2)>1e-10):
            raise ValueError("FIXED52_TRADE")
        return w
    for k,c in record["candidates"].items():
        w=check(c)
        if abs(w[-1]-pre[-1])>1e-9:raise ValueError("FIXED52_CASH")
        if k=="CURRENT":
            if c["fee"]!=0 or c["turnover"]!=0 or not np.allclose(w,pre,rtol=0,atol=1e-12):raise ValueError("FIXED52_CURRENT")
        else:
            # Recompute the risk comparator, not the historical optimizer target.
            from mc_optimizer_cro_candidates_v211 import close
            if not close(c.get("risk_match"),gov.match(pre,w,pre,cov)):raise ValueError("FIXED52_RISK_MATCH")
            if c["risk_match"]["status"]=="MATCHED":check(c["risk_match"])

def mean(xs):return float(np.mean(xs)) if xs else None

def evaluate(c,gross,cov):
    w=np.asarray(c["target_weights"],float);fee=float(c["fee"]);g=float(w[-1]+w[:-1]@gross)
    if not math.isfinite(g) or g<=0:raise ValueError("FIXED52_WEALTH")
    return {"gross":g-1,"net":(1-fee)*g-1,"fee_drag":fee*g,"fee":fee,"turnover":float(c["turnover"]),
            "ex_ante_annual_vol":float(np.sqrt(52*w[:-1]@cov@w[:-1]))}

def uncertainty(mature):
    # Joint moving-block resampling on contiguous non-overlapping origin slots.
    # Centered maximum absolute deviation gives an exploratory family band,
    # conditional on these realized decisions, not a refit or promotion test.
    n=len(mature)
    out={"status":"INSUFFICIENT_CONTIGUOUS_ORIGINS","minimum":MIN_ORIGINS,"origins":n,
         "basis":"CONDITIONAL_JOINT_CIRCULAR_BLOCK_MEAN_BAND_NOT_INDEPENDENT_VALIDATION","rows":[]}
    if n<MIN_ORIGINS or any(date.fromisoformat(b["origin"])-date.fromisoformat(a["origin"])!=timedelta(weeks=HORIZON) for a,b in zip(mature,mature[1:])):
        return out
    x=np.asarray([[v["candidates"][k]["net"]-v["candidates"]["CURRENT"]["net"] for k in KEYS[1:]] for v in mature])
    point=x.mean(axis=0);rows=[]
    for block in (2,4):
        rng=np.random.default_rng(SEED+block)
        starts=rng.integers(0,n,size=(DRAWS,math.ceil(n/block)))
        indexes=((starts[:,:,None]+np.arange(block))%n).reshape(DRAWS,-1)[:,:n]
        radius=float(np.quantile(np.max(np.abs(x[indexes].mean(axis=1)-point),axis=1),.95))
        rows.append({"block_origins":block,"draws":DRAWS,"family_size":len(KEYS)-1,
                     "comparisons":[{"id":k,"lower":float(p-radius),"upper":float(p+radius)} for k,p in zip(KEYS[1:],point)]})
    out.update(status="EXPLORATORY_ONLY",rows=rows)
    return out

def settle(records,rows,pending,now):
    by={v["origin"]:v for v in records}
    outcomes=[]
    for row in rows:
        v=by.get(row["origin"],{});p=v.get("decision_v220")
        item={"origin":row["origin"],"end":row["end"],"status":"NO_FROZEN_V220_ORIGIN"}
        if p is not None:
            validate(p,v["training"],v["origin"])
            if p["status"]=="BLOCKED":item["status"]="FROZEN_CAPTURE_BLOCKED"
            elif row["status"]!="MATURED":item["status"]=row["status"]
            else:
                _,_,cov=inputs(v["training"],v["origin"])
                gross=np.asarray(row["settlement_gross"],float)
                if gross.shape!=(len(v["training"]["assets"]),) or not np.isfinite(gross).all() or np.any(gross<=0):raise ValueError("FIXED52_SETTLEMENT")
                results={}
                for k,c in p["candidates"].items():
                    m=evaluate(c,gross,cov)
                    match=c.get("risk_match")
                    m["risk_match_status"]=match["status"] if match else "BASELINE"
                    m["risk_match_excess"]=m["net"]-evaluate(match,gross,cov)["net"] if match and match["status"]=="MATCHED" else None
                    results[k]=m
                # Identical common origin and same realized asset vector.
                for m in results.values():m["excess_current"]=m["net"]-results["CURRENT"]["net"]
                item.update(status="MATURED",candidates=results)
        outcomes.append(item)
    mature=[x for x in outcomes if x["status"]=="MATURED"]
    common_risk=[x for x in mature if all(x["candidates"][k]["risk_match_status"]=="MATCHED" for k in KEYS[1:])]
    summaries=[]
    for k in KEYS:
        a=[v["candidates"][k] for v in mature];net=[m["net"] for m in a];ex=[m["excess_current"] for m in a]
        matched=[m["risk_match_excess"] for m in a if m["risk_match_excess"] is not None]
        summaries.append({"id":k,"origins":len(a),"mean_net":mean(net),"median_net":float(np.median(net)) if net else None,
            "mean_gross":mean([m["gross"] for m in a]),"mean_fee_drag":mean([m["fee_drag"] for m in a]),
            "mean_turnover":mean([m["turnover"] for m in a]),"mean_ex_ante_annual_vol":mean([m["ex_ante_annual_vol"] for m in a]),
            "realized_four_week_sd":float(np.std(net,ddof=1)) if len(net)>=2 else None,
            "mean_excess_current":mean(ex),"win_fraction":mean([float(x>1e-12) for x in ex]) if k!="CURRENT" else None,
            "risk_matched_origins":len(matched),"mean_risk_matched_excess":mean(matched),
            "common_risk_matched_excess":mean([x["candidates"][k]["risk_match_excess"] for x in common_risk]) if k!="CURRENT" else None})
    # Expose frozen-but-not-yet-settled origins independently of missing slots.
    registered=sum(v.get("decision_v220",{}).get("status")=="RESEARCH_ONLY" for v in records)
    return {"version":VERSION,"protocol":PROTOCOL,**flags(),"status":"DESCRIPTIVE_ONLY" if len(mature)>=MIN_ORIGINS else "INSUFFICIENT_MATURED_ORIGINS",
            "as_of":now.isoformat(),"archive_latest":records[-1]["origin"] if records else None,
            "archive_sha256":digest(records),"training_weeks":TRAIN,"lead_weeks":LEAD,"horizon_weeks":HORIZON,
            "registered_origins":registered,"matured_origins":len(mature),"pending_slots":pending,
            "missing_or_blocked_slots":len(outcomes)-len(mature),"minimum_matured_origins":MIN_ORIGINS,
            "common_risk_matched_origins":len(common_risk),"basis":"FIRST_VINTAGE_FROZEN_ORIGIN_WEIGHT_HYPOTHETICAL_BUY_HOLD_NOT_CONTINUOUS_NAV",
            "summary":summaries,"outcomes":outcomes,"uncertainty":uncertainty(mature)}

def blocked():
    return {"version":VERSION,"protocol":PROTOCOL,**flags(),"status":"BLOCKED","reason":"FIXED52_SETTLEMENT_UNAVAILABLE"}
