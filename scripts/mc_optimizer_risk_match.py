"""MC OPT 2.0.9: exact scalar risk feasibility and paired historical outcomes.
No change to the v208 frozen prospective protocol.
"""
import numpy as np
from scipy.optimize import linprog
import mc_optimizer_research as opt
import mc_optimizer_walkforward as wf
import mc_optimizer_governance as gov

VERSION="MC OPT 2.0.9e"
FAMILIES=("INITIAL_MIX","PRETRADE_MIX")
HORIZONS=(1,4)

def feasibility(pre,mix,c,cap=opt.CAP,rate=opt.COST):
    """LP in pre-fee risky notional z and absolute trade bounds u.
    Post-fee risky share = z/(1-rate*sum(abs(z*m-p))).
    This is monotone in z for nonnegative normalized m, rate <= .1.
    The LP projection is exact: replacing u by actual abs trades only relaxes constraints.
    """
    pre=np.asarray(pre,dtype=float);mix=np.asarray(mix,dtype=float);c=np.asarray(c,dtype=float)
    n=len(pre)-1;p=pre[:-1]
    if (mix.shape!=(n,) or c.shape!=(n,n) or not np.isfinite(pre).all()
        or not np.isfinite(mix).all() or not np.isfinite(c).all() or np.any(pre<0)
        or abs(pre.sum()-1)>1e-10 or np.any(mix<0) or mix.sum()<=0
        or not 0<=cap<=1 or not 0<=rate<=.1):
        raise ValueError("INVALID_FEASIBILITY_INPUT")
    m=mix/mix.sum();upper=np.maximum(.2,p);base=float(np.sqrt(m@c@m))
    if not np.isfinite(base) or base<=0:raise ValueError("INVALID_RISK")
    a=np.vstack((np.c_[m,-np.eye(n)],np.c_[-m,-np.eye(n)],
                 np.r_[0.,np.ones(n)],np.r_[1.,np.full(n,rate)],
                 np.c_[m,rate*upper[:,None]*np.ones((n,n))]))
    b=np.r_[p,-p,2*cap,1.,upper]
    obj=np.r_[1.,np.zeros(n)]
    lo=linprog(obj,A_ub=a,b_ub=b,bounds=[(0,1)]+[(0,2*cap)]*n,method="highs")
    hi=linprog(-obj,A_ub=a,b_ub=b,bounds=[(0,1)]+[(0,2*cap)]*n,method="highs")
    if not lo.success or not hi.success:
        if lo.status==hi.status==2:return {"status":"INFEASIBLE_MIX"}
        raise ValueError("FEASIBILITY_SOLVER_FAILED")
    def alpha(z):
        return float(z/(1-rate*np.abs(z*m-p).sum()))
    amin,amax=alpha(lo.x[0]),alpha(hi.x[0])
    # Independently verify exact endpoint trade constraints, not just LP success.
    for x in (amin,amax):
        t=wf.full_weights(x*m)
        _,fee,turn,clipped,_=wf.execute(pre,t,cap=1.,rate=rate)
        if clipped or turn>cap+1e-8 or np.any(t[:-1]>upper+1e-8):
            raise ValueError("FEASIBILITY_ENDPOINT_FAILED")
    return {"status":"FEASIBLE","mix":m.tolist(),"min_risky_share":amin,"max_risky_share":amax,
            "min_risk":amin*base,"max_risk":amax*base,"unit_mix_risk":base}

def match(pre,target,mix,c):
    pre=np.asarray(pre);target=np.asarray(target);desired=gov.risk(target,c)
    if desired<=0:return {"status":"UNMATCHED","reason":"ZERO_RISK","candidate_risk":desired}
    if np.sum(mix)<=0:return {"status":"UNMATCHED","reason":"ZERO_RISK_MIX","candidate_risk":desired}
    f=feasibility(pre,mix,c);out={"feasibility":f,"candidate_risk":desired}
    if f["status"]!="FEASIBLE":return {**out,"status":"UNMATCHED","reason":"INFEASIBLE_MIX"}
    a=desired/f["unit_mix_risk"]
    a=float(np.clip(a,f["min_risky_share"],f["max_risky_share"]))
    b=wf.full_weights(a*np.asarray(f["mix"]))
    b,fee,turn,clipped,_=wf.execute(pre,b)
    achieved=gov.risk(b,c);gap=(achieved-desired)/desired
    if clipped and not np.allclose(b[:-1],a*np.asarray(f["mix"]),atol=1e-8,rtol=0):
        raise ValueError("MIX_DRIFT_AT_EXECUTION")
    if np.any(b[:-1]>np.maximum(.2,pre[:-1])+1e-8):raise ValueError("MATCH_ASSET_CAP")
    return {**out,"status":"MATCHED" if abs(gap)<=gov.MATCH_TOL+1e-12 else "UNMATCHED",
            "reason":None if abs(gap)<=gov.MATCH_TOL+1e-12 else ("BELOW_FEASIBLE_RISK" if desired<f["min_risk"] else "ABOVE_FEASIBLE_RISK"),
            "benchmark_risk":achieved,"relative_risk_gap":gap,"target_weights":b.tolist(),"fee":fee,"turnover":turn}

def net(weights,fee,returns):
    w=np.asarray(weights);return float((1-fee)*(w[-1]+w[:-1]@np.prod(1+returns,axis=0))-1)

def avg(rows,key):
    return float(np.mean([x[key] for x in rows])) if rows else None

def historical(dates,r,w,walk):
    index={d:i for i,d in enumerate(dates)};r=np.asarray(r);lanes=[]
    for lane in walk.get("lanes",[]):
        groups=[];end=index.get(lane.get("test_end"),-1)
        for family in FAMILIES:
            for h in HORIZONS:
                models={}
                for name in gov.MODELS:
                    rows=[]
                    for row in lane.get("strategies",{}).get(name,{}).get("weeks",[]):
                        if not row["rebalance"]:continue
                        i=index[row["date"]]
                        if dates[i-1]!=row["training_end"]:raise ValueError("CHRONOLOGY_MISMATCH")
                        e={"date":row["date"],"training_end":row["training_end"]}
                        if i+h-1>end:
                            rows.append({**e,"status":"INCOMPLETE_HORIZON","reason":"INCOMPLETE_HORIZON"});continue
                        train=r[i-lane["training_weeks"]:i];s=np.cov(train,rowvar=False,ddof=1)
                        c=.8*s+.2*np.diag(np.diag(s));pre=np.asarray(row["pre_weights"])
                        target=np.asarray(row["target_weights"])
                        m=match(pre,target,w if family=="INITIAL_MIX" else pre[:-1],c)
                        outcome=r[i:i+h];candidate=net(target,row["fee_fraction"],outcome)
                        if h==1 and abs(candidate-row["net_return"])>1e-10:raise ValueError("ONE_WEEK_REPLAY_MISMATCH")
                        e.update(m,end=dates[i+h-1],candidate_net=candidate)
                        if m["status"]=="MATCHED":
                            e["benchmark_net"]=net(m["target_weights"],m["fee"],outcome)
                            e["excess"]=candidate-e["benchmark_net"]
                        rows.append(e)
                    eligible=[e for e in rows if e["status"]!="INCOMPLETE_HORIZON"]
                    matched=[e for e in eligible if e["status"]=="MATCHED"]
                    unmatched=[e for e in eligible if e["status"]!="MATCHED"]
                    models[name]={"planned":len(rows),"eligible":len(eligible),"matched":len(matched),
                        "incomplete":len(rows)-len(eligible),"mean_excess":avg(matched,"excess"),
                        "matched_candidate_mean":avg(matched,"candidate_net"),"unmatched_candidate_mean":avg(unmatched,"candidate_net"),
                        "matched_mean_risk":avg(matched,"candidate_risk"),"unmatched_mean_risk":avg(unmatched,"candidate_risk"),
                        "events":rows}
                sets=[{e["date"] for e in g["events"] if e["status"]=="MATCHED"} for g in models.values()]
                common=sorted(set.intersection(*sets)) if sets else []
                for g in models.values():
                    g["common_mean_excess"]=avg([e for e in g["events"] if e["status"]=="MATCHED" and e["date"] in common],"excess")
                groups.append({"family":family,"horizon":h,"common_dates":common,"common_matched":len(common),"models":models})
        lanes.append({"training_weeks":lane["training_weeks"],"groups":groups})
    return {"version":VERSION,"status":"DESCRIPTIVE_ONLY","basis":"FIXED_TARGET_PAIRED_EVENTS_NOT_CONTINUOUS_NAV_NOT_PIT",
            "relative_risk_tolerance":gov.MATCH_TOL,"lanes":lanes}
