"""MC OPT 2.0.9: exact scalar risk feasibility and paired historical outcomes.
No change to the v208 frozen prospective protocol.
"""
import numpy as np
from collections import Counter
import mc_optimizer_research as opt
import mc_optimizer_walkforward as wf
import mc_optimizer_governance as gov

VERSION="MC OPT 2.0.9i"
NUM_TOL=1e-12
FAIL_CODES={"INVALID_FEASIBILITY_INPUT","INVALID_RISK","FEASIBILITY_ENDPOINT_FAILED","FEASIBILITY_INTERVAL_FAILED","MATCH_CONSTRAINT_FAILED","INVALID_EXECUTION_INPUT","FEE_CLOSURE_FAILED","TRADE_CLOSURE_FAILED","CHRONOLOGY_MISMATCH","ONE_WEEK_REPLAY_MISMATCH","INVALID_EVENT_OUTCOME","INVALID_EVENT_WEIGHTS"}
FAMILIES=("INITIAL_MIX","PRETRADE_MIX")
HORIZONS=(1,4)

def _trade(pre,m,z,cap,rate):
    """Compute exact pre-fee notional accounting, without changing the risky mix."""
    trades=z*m-pre[:-1]
    fee=rate*float(np.abs(trades).sum())
    turn=float(np.abs(trades).sum()/2)
    if not 0<=fee<1:raise ValueError("MATCH_CONSTRAINT_FAILED")
    risky=z*m/(1-fee);cash=1-float(risky.sum())
    if cash < -NUM_TOL or turn>cap+NUM_TOL or np.any(risky>np.maximum(.2,pre[:-1])+NUM_TOL):
        raise ValueError("MATCH_CONSTRAINT_FAILED")
    target=wf.full_weights(risky)
    # Independent fee closure using existing execution accounting; cap=1 avoids
    # numerical clipping at the boundary, actual 10% cap checked explicitly.
    t,f,u,clipped,res=wf.execute(pre,target,cap=1.,rate=rate)
    if clipped or abs(f-fee)>NUM_TOL or abs(u-turn)>NUM_TOL or abs(res)>NUM_TOL or not np.allclose(t,target,rtol=0,atol=NUM_TOL):
        raise ValueError("MATCH_CONSTRAINT_FAILED")
    return target,fee,turn

def feasibility(pre,mix,c,cap=opt.CAP,rate=opt.COST):
    """Exact scalar projection via piecewise-affine inequalities, no LP tolerance.
    z is pre-fee risky notional. On each interval between p_i/m_i,
    A(z)=sum(abs(z*m-p)) is affine. Intersect all original linear
    inequalities, then convert z to monotone post-fee risky share.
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
    cuts=sorted({0.,1.,*(float(p[i]/m[i]) for i in range(n) if m[i]>0 and 0<p[i]<m[i])})
    intervals=[]
    for left,right in zip(cuts,cuts[1:]):
        signs=np.where((left+right)/2*m-p>=0,1.,-1.)
        slope=float(signs@m);intercept=float(-signs@p)
        # A <= 2cap; z+rate*A <=1; z*m_i+upper_i*rate*A <=upper_i.
        aa=np.r_[slope,1+rate*slope,m+upper*rate*slope]
        bb=np.r_[2*cap-intercept,1-rate*intercept,upper*(1-rate*intercept)]
        lo,hi=left,right
        for x,y in zip(aa,bb):
            if x>0:hi=min(hi,float(y/x))
            elif x<0:lo=max(lo,float(y/x))
            elif y < -NUM_TOL:lo,hi=1.,0.;break
        if lo<=hi+NUM_TOL:
            if lo>hi:lo=hi=(lo+hi)/2
            intervals.append((max(0.,lo),min(1.,hi)))
    if not intervals:return {"status":"INFEASIBLE_MIX"}
    lo,hi=intervals[0]
    for l,h in intervals[1:]:
        if l>hi+NUM_TOL:raise ValueError("FEASIBILITY_INTERVAL_FAILED")
        hi=max(hi,h)
    def endpoint(z):
        try:return float(_trade(pre,m,z,cap,rate)[0][:-1].sum())
        except ValueError:raise ValueError("FEASIBILITY_ENDPOINT_FAILED") from None
    amin,amax=endpoint(lo),endpoint(hi)
    if amin>amax+NUM_TOL:raise ValueError("FEASIBILITY_INTERVAL_FAILED")
    return {"status":"FEASIBLE","mix":m.tolist(),"min_risky_share":amin,"max_risky_share":amax,
            "min_risk":amin*base,"max_risk":amax*base,"unit_mix_risk":base,
            "min_notional":lo,"max_notional":hi,"method":"PIECEWISE_AFFINE_EXACT_PROJECTION"}

def match(pre,target,mix,c):
    pre=np.asarray(pre);target=np.asarray(target);desired=gov.risk(target,c)
    if not np.isfinite(desired):raise ValueError("INVALID_RISK")
    if desired<=0:return {"status":"UNMATCHED","reason":"ZERO_RISK","candidate_risk":desired}
    if np.sum(mix)<=0:return {"status":"UNMATCHED","reason":"ZERO_RISK_MIX","candidate_risk":desired}
    f=feasibility(pre,mix,c);out={"feasibility":f,"candidate_risk":desired}
    if f["status"]!="FEASIBLE":return {**out,"status":"UNMATCHED","reason":"INFEASIBLE_MIX"}
    a=float(np.clip(desired/f["unit_mix_risk"],f["min_risky_share"],f["max_risky_share"]))
    m=np.asarray(f["mix"]);lo,hi=f["min_notional"],f["max_notional"]
    # Monotone inversion of post-fee share, retaining the fixed risky mix.
    for _ in range(60):
        mid=(lo+hi)/2
        if mid/(1-opt.COST*np.abs(mid*m-pre[:-1]).sum())<a:lo=mid
        else:hi=mid
    b,fee,turn=_trade(pre,m,(lo+hi)/2,opt.CAP,opt.COST)
    achieved=gov.risk(b,c);gap=(achieved-desired)/desired
    return {**out,"status":"MATCHED" if abs(gap)<=gov.MATCH_TOL+NUM_TOL else "UNMATCHED",
            "reason":None if abs(gap)<=gov.MATCH_TOL+NUM_TOL else ("BELOW_FEASIBLE_RISK" if desired<f["min_risk"] else "ABOVE_FEASIBLE_RISK"),
            "benchmark_risk":achieved,"relative_risk_gap":gap,"target_weights":b.tolist(),"fee":fee,"turnover":turn}

def net(weights,fee,returns):
    w=np.asarray(weights);return float((1-fee)*(w[-1]+w[:-1]@np.prod(1+returns,axis=0))-1)

def avg(rows,key):
    return float(np.mean([x[key] for x in rows])) if rows else None

def failure_code(exc):
    return str(exc) if isinstance(exc,ValueError) and str(exc) in FAIL_CODES else "EVENT_COMPUTATION_FAILED"

def historical(dates,r,w,walk):
    index={d:i for i,d in enumerate(dates)};r=np.asarray(r);lanes=[];failures=Counter();total=0
    for lane in walk.get("lanes",[]):
        groups=[];end=index.get(lane.get("test_end"),-1)
        for family in FAMILIES:
            for h in HORIZONS:
                models={}
                for name in gov.MODELS:
                    rows=[]
                    for row in lane.get("strategies",{}).get(name,{}).get("weeks",[]):
                        if not row["rebalance"]:continue
                        e={"date":row.get("date"),"training_end":row.get("training_end")}
                        try:
                            i=index[row["date"]]
                            if i<lane["training_weeks"] or dates[i-1]!=row["training_end"]:raise ValueError("CHRONOLOGY_MISMATCH")
                            if i+h-1>end:
                                rows.append({**e,"status":"INCOMPLETE_HORIZON","reason":"INCOMPLETE_HORIZON"});continue
                            train=r[i-lane["training_weeks"]:i];s=np.cov(train,rowvar=False,ddof=1)
                            c=.8*s+.2*np.diag(np.diag(s));pre=np.asarray(row["pre_weights"])
                            target=np.asarray(row["target_weights"])
                            if any(x.shape!=(r.shape[1]+1,) or not np.isfinite(x).all() or np.any(x<0) or abs(x.sum()-1)>1e-10 for x in (pre,target)):
                                raise ValueError("INVALID_EVENT_WEIGHTS")
                            outcome=r[i:i+h];fee=row["fee_fraction"]
                            if not np.isfinite(outcome).all() or np.any(outcome<=-1) or not 0<=fee<1:raise ValueError("INVALID_EVENT_OUTCOME")
                            candidate=net(target,fee,outcome)
                            if h==1 and abs(candidate-row["net_return"])>1e-10:raise ValueError("ONE_WEEK_REPLAY_MISMATCH")
                            e.update(end=dates[i+h-1],candidate_net=candidate,candidate_risk=gov.risk(target,c))
                            e.update(match(pre,target,w if family=="INITIAL_MIX" else pre[:-1],c))
                            if e["status"]=="MATCHED":
                                e["benchmark_net"]=net(e["target_weights"],e["fee"],outcome)
                                e["excess"]=candidate-e["benchmark_net"]
                        except Exception as exc:
                            reason=failure_code(exc);failures[reason]+=1
                            e={k:v for k,v in e.items() if k in ("date","training_end","end","candidate_net","candidate_risk") and (not isinstance(v,float) or np.isfinite(v))}
                            e.update(status="FAILED",reason=reason)
                        rows.append(e)
                    eligible=[e for e in rows if e["status"]!="INCOMPLETE_HORIZON"]
                    matched=[e for e in eligible if e["status"]=="MATCHED"]
                    unmatched=[e for e in eligible if e["status"]=="UNMATCHED"]
                    failed=[e for e in eligible if e["status"]=="FAILED"];total+=len(eligible)
                    models[name]={"planned":len(rows),"eligible":len(eligible),"matched":len(matched),
                        "incomplete":len(rows)-len(eligible),"unmatched":len(unmatched),"failed":len(failed),
                        "failure_reasons":dict(Counter(e["reason"] for e in failed)),"mean_excess":avg(matched,"excess"),
                        "matched_candidate_mean":avg(matched,"candidate_net"),"unmatched_candidate_mean":avg(unmatched,"candidate_net"),
                        "matched_mean_risk":avg(matched,"candidate_risk"),"unmatched_mean_risk":avg(unmatched,"candidate_risk"),
                        "events":rows}
                sets=[{e["date"] for e in g["events"] if e["status"]=="MATCHED"} for g in models.values()]
                common=sorted(set.intersection(*sets)) if sets else []
                for g in models.values():
                    g["common_mean_excess"]=avg([e for e in g["events"] if e["status"]=="MATCHED" and e["date"] in common],"excess")
                groups.append({"family":family,"horizon":h,"common_dates":common,"common_matched":len(common),"models":models})
        lanes.append({"training_weeks":lane["training_weeks"],"groups":groups})
    return {"version":VERSION,"status":"BLOCKED" if not total or sum(failures.values())==total else "PARTIAL_RESEARCH" if failures else "DESCRIPTIVE_ONLY",
            "eligible_events":total,"failed_events":sum(failures.values()),"failure_reasons":dict(failures),"basis":"FIXED_TARGET_PAIRED_EVENTS_NOT_CONTINUOUS_NAV_NOT_PIT",
            "relative_risk_tolerance":gov.MATCH_TOL,"lanes":lanes}
