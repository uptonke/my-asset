"""Research-only risk-matched allocation counterfactuals and governance."""
import hashlib
import json
import math
import numpy as np
import mc_optimizer_research as opt
import mc_optimizer_walkforward as wf

VERSION="MC OPT 2.0.8f"
PROTOCOL="MC_ALLOC_SHADOW_V1"
MODELS=tuple(n for n in wf.NAMES if n not in ("BUY_HOLD","PERIODIC_REBALANCE"))
MATCH_TOL=.01

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()

def risk(w,c):
    return float(np.sqrt(w[:-1]@c@w[:-1]))

def match(pre,target,initial,c):
    """Scale original risky mix against zero-return cash, never leverage.
    Same pretrade allocation, fee/cap/concentration; refuse unattainable matches.
    """
    pre=np.asarray(pre);target=np.asarray(target);initial=np.asarray(initial)
    desired=risk(target,c);base=risk(initial,c)
    if desired<=0 or base<=0:return {"status":"UNMATCHED","reason":"ZERO_RISK"}
    scaled=initial[:-1]*desired/base
    if scaled.sum()>1+1e-12:return {"status":"UNMATCHED","reason":"LEVERAGE_REQUIRED"}
    if np.any(scaled>np.maximum(.2,pre[:-1])+1e-10):
        return {"status":"UNMATCHED","reason":"ASSET_CAP"}
    b,fee,turn,clipped,_=wf.execute(pre,wf.full_weights(scaled))
    achieved=risk(b,c);gap=(achieved-desired)/desired
    return {"status":"MATCHED" if abs(gap)<=MATCH_TOL else "UNMATCHED",
            "reason":None if abs(gap)<=MATCH_TOL else "TURNOVER_OR_RISK_GAP",
            "target_weights":b.tolist(),"fee":fee,"turnover":turn,"cap_adjusted":clipped,
            "candidate_risk":desired,"benchmark_risk":achieved,"relative_risk_gap":gap}

def historical(dates,r,w,walk):
    """One-week paired decision-event outcomes, not continuous portfolio paths."""
    index={d:i for i,d in enumerate(dates)};initial=wf.full_weights(w);lanes=[]
    for lane in walk.get("lanes",[]):
        groups={}
        for name in MODELS:
            rows=[]
            for row in lane.get("strategies",{}).get(name,{}).get("weeks",[]):
                if not row["rebalance"]:continue
                i=index[row["date"]];train=r[i-lane["training_weeks"]:i]
                if dates[i-1]!=row["training_end"]:raise ValueError("CHRONOLOGY_MISMATCH")
                s=np.cov(train,rowvar=False,ddof=1);c=.8*s+.2*np.diag(np.diag(s))
                m=match(row["pre_weights"],row["target_weights"],initial,c)
                entry={"date":row["date"],"training_end":row["training_end"],**m}
                if m["status"]=="MATCHED":
                    net=(1-m["fee"])*(1+np.asarray(m["target_weights"][:-1])@r[i])-1
                    entry.update(candidate_net=row["net_return"],benchmark_net=float(net),
                                 excess=float(row["net_return"]-net))
                rows.append(entry)
            paired=[x for x in rows if x["status"]=="MATCHED"]
            groups[name]={"planned":len(rows),"matched":len(paired),"mean_excess":float(np.mean([x["excess"] for x in paired])) if paired else None,"events":rows}
        lanes.append({"training_weeks":lane["training_weeks"],"groups":groups})
    return {"status":"DESCRIPTIVE_ONLY","basis":"PAIRED_ONE_WEEK_DECISION_EVENTS_NOT_CONTINUOUS_NAV",
            "relative_risk_tolerance":MATCH_TOL,"lanes":lanes}

def governance(o,prospective=None):
    p=prospective or {};n=p.get("matched_origins",0)
    reasons=["NO_OWNER_PROMOTION_APPROVAL","HISTORICAL_UNIVERSE_NOT_PIT","NO_INDEPENDENT_EXECUTION_PARITY"]
    if o.get("training_weeks",0)<104:reasons.append("SHORT_TRAINING_SAMPLE")
    if n<26:reasons.append("INSUFFICIENT_PROSPECTIVE_ORIGINS")
    return {"version":VERSION,"status":"BLOCKED","research_only":True,"execution_permission":False,
            "trade_signal_enabled":False,"optimizer_permission":False,"reasons":reasons,
            "prospective_matched_origins":n,"descriptive_origins_threshold":26,
            "comparison_roles":{"MIN_VARIANCE":"REFERENCE","ROBUST_MINIMAX_VARIANCE":"CHALLENGER"}}

def source_binding(parent,panel,o,dates,r,w,ids):
    """Independent reconstruction of v205 input digest; no historical PIT claim."""
    n=o["training_weeks"]
    expected=hashlib.sha256(json.dumps({"dates":list(dates[-n:]),"assets":ids,
        "returns":np.asarray(r[-n:]).tolist(),"weights":np.asarray(w).tolist()},
        sort_keys=True,allow_nan=False).encode()).hexdigest()
    if (o.get("input_sha256")!=expected or o.get("assets")!=ids or
        o.get("as_of")!=parent.get("nav_as_of") or o.get("observed_at")!=panel["observed_at"] or
        o.get("exposure_basis")!="VALID_AUTOMATED_CAPTURE"):
        raise ValueError("SOURCE_BINDING_MISMATCH")
    return {"status":"MATCHED","input_sha256":expected,"panel_sha256":digest(panel),
            "as_of":o["as_of"],"observed_at":o["observed_at"],"history_source":o["history_source"]}

def shadow_evidence(parent,detail,nav_date):
    """Read-only CRO evidence. Recompute exact input hash from hash-verified ECON detail."""
    from monte_carlo_history import select_history
    from monte_carlo_acceptance import panel_inputs
    o=parent.get("mc_optimizer_research") or {}
    if (o.get("version") not in (VERSION,"MC OPT 2.0.9e",opt.VERSION) or o.get("research_only") is not True or
        any(o.get(k) is not False for k in ("execution_permission","trade_signal_enabled","optimizer_permission")) or
        o.get("as_of")!=nav_date):
        raise ValueError("OPTIMIZER_SOURCE_UNAVAILABLE_OR_STALE")
    selected,audit=select_history(parent,detail,panel_inputs)
    if selected is None:raise ValueError("OPTIMIZER_HISTORY_UNAVAILABLE")
    panel,(dates,r,w,_,assets,ex)=selected
    b=source_binding(parent,panel,o,dates,r,w,[a["asset_id"] for a in assets])
    if b!=o.get("source_binding") or audit["selected"]!=b["history_source"] or ex["basis"]!="VALID_AUTOMATED_CAPTURE":
        raise ValueError("OPTIMIZER_SOURCE_MISMATCH")
    # No weights, no model score/ranking input, no promotion permission.
    return {"status":"RESEARCH_ONLY","reason":"OPTIMIZER_INPUT_MATCH_NOT_NUMERICAL_REPLAY",
            "input_sha256":b["input_sha256"],"result_sha256":digest(o),
            "sample_weeks":o["training_weeks"],"promotion":"BLOCKED",
            "research_only":True,"execution_permission":False}
