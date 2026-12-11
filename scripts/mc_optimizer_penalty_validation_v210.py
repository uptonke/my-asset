"""MC OPT 2.0.10b.2–b.3. Fixed-rule, current-cohort retrospective research.
No promotion, parameter recommendation or historical PIT claim.
"""
import numpy as np
import mc_optimizer_walkforward as wf
from mc_optimizer_comparison_v209 import paired_interval,BLOCKS
from mc_optimizer_turnover_v210 import PENALTIES,NAMES,replay,solve_penalized

INNER=16
RISK_AVERSION=5.
MIN_OUTER=26

def paired(runs,n):
    """All candidates and baseline use the exact same contiguous prefix."""
    out={"version":"MC OPT 2.0.10b.2","status":"DESCRIPTIVE_ONLY" if n>=26 else "INSUFFICIENT_SAMPLE",
         "research_only":True,"execution_permission":False,"common_weeks":n,
         "basis":"CONDITIONAL_PAIRED_CIRCULAR_BLOCKS_NO_REFIT_NO_MULTIPLE_TEST_ADJUSTMENT",
         "comparisons":[]}
    by={(name,p):rows[:n] for name,p,rows,_ in runs}
    for name in NAMES:
        base=by[name,0.]
        for p in PENALTIES[1:]:
            rows=by[name,p]
            if [x["date"] for x in rows]!=[x["date"] for x in base]:raise ValueError("PAIRED_DATE_MISMATCH")
            out["comparisons"].append({"strategy":name,"penalty":p,
                "baseline_penalty":0.,"intervals":[paired_interval([x["net_return"] for x in rows],[x["net_return"] for x in base],k) for k in BLOCKS]})
    return out

class InnerCandidateFailure(ValueError):
    def __init__(self,penalty,completed,failure):
        super().__init__("INNER_CANDIDATE_INCOMPLETE")
        self.receipt={"penalty":penalty,"completed_weeks":completed,"failure":failure}

def select_penalty(dates,r,w,train,origin,name):
    """Only returns strictly before origin enter inner selection.
    The fixed initial allocation is today's cohort, not historical holdings.
    Each candidate restarts from the same allocation, pays the same fees,
    and uses the same inner rebalance dates. No incomplete candidate selection.
    """
    start=origin-INNER
    if start<train:raise ValueError("INSUFFICIENT_INNER_HISTORY")
    scores=[];inner_returns={}
    for p in PENALTIES:
        # Slice before passing to replay: outer realized returns never enter.
        rows,failure=replay(dates[:origin],r[:origin],w,train,start,name,p)
        if failure or len(rows)!=INNER:raise InnerCandidateFailure(p,len(rows),failure)
        z=np.log1p([x["net_return"] for x in rows])
        inner_returns[p]=z
        score=float(52*(z.mean()-RISK_AVERSION/2*z.var(ddof=1)))
        if not np.isfinite(score):raise ValueError("INVALID_INNER_SCORE")
        scores.append({"penalty":p,"utility":score})
    selected=max(scores,key=lambda x:(x["utility"],-x["penalty"]))["penalty"]
    # Conditional sensitivity of the inner scores, not refitted paths.
    loo=[]
    for j in range(0,INNER,wf.REBALANCE):
        utility={}
        for p,z in inner_returns.items():
            a=np.r_[z[:j],z[j+wf.REBALANCE:]]
            utility[p]=float(52*(a.mean()-RISK_AVERSION/2*a.var(ddof=1)))
        loo.append(max(PENALTIES,key=lambda p:(utility[p],-p)))
    return selected,{"inner_start":dates[start],"inner_end":dates[origin-1],"scores":scores,"selected":selected,"leave_block_out":loo}

def outer_replay(dates,r,w,train,start,name):
    pre=wf.full_weights(w);nav=1.;rows=[];selections=[];failure=None
    for i in range(start,len(r)):
        rebal=(i-start)%wf.REBALANCE==0
        stage="INNER_SELECTION";diag={};p=None
        try:
            if rebal:
                p,receipt=select_penalty(dates,r,w,train,i,name)
                receipt["outer_date"]=dates[i]
                stage="OUTER_SOLVE"
                target=solve_penalized(r[i-train:i],pre[:-1],name,p,diagnostics=diag)
                stage="OUTER_EXECUTE"
                target,fee,turn,clip,_=wf.execute(pre,target)
            else:target,fee,turn,clip=pre.copy(),0.,0.,False
            stage="OUTER_WEALTH"
            gross=float(1+target[:-1]@r[i]);net=(1-fee)*gross
            end=target*np.r_[1+r[i],1.]/gross
            if not np.isfinite(end).all() or np.any(end<0) or abs(end.sum()-1)>1e-10 or not np.isfinite(net) or net<=0:
                raise ValueError("INVALID_WEALTH")
            rows.append({"date":dates[i],"training_end":dates[i-1],"net_return":net-1,"gross_return":gross-1,
                         "rebalance":rebal,"turnover":turn,"cost_initial_nav":fee*nav,"cap_adjusted":clip,
                         "target_weights":target.tolist(),"end_weights":end.tolist()})
            if rebal:selections.append(receipt)
            nav*=net;pre=end
        except Exception as exc:
            failure={"date":dates[i],"stage":stage,"reason":"NESTED_REPLAY_INCOMPLETE","penalty":p,"solver_diagnostic":diag}
            if isinstance(exc,InnerCandidateFailure):failure["inner_candidate"]=exc.receipt
            break
    return rows,selections,failure

def nested(dates,r,w,train):
    # Predeclared chronology only; training length is fixed at 26 for this
    # new experiment, not selected by realized outer scores.
    start=max(train+INNER,len(r)-wf.MAX_TEST)
    out={"version":"MC OPT 2.0.10b.3","status":"INSUFFICIENT_SAMPLE","research_only":True,
         "execution_permission":False,"training_weeks":train,"inner_weeks":INNER,
         "outer_minimum":MIN_OUTER,"risk_aversion":RISK_AVERSION,
         "selection_rule":"MAX_INNER_ANNUALIZED_NET_LOG_MEAN_MINUS_GAMMA_HALF_VARIANCE_TIE_SMALLER_LAMBDA",
         "basis":"FIXED_CURRENT_COHORT_RETROSPECTIVE_NOT_PIT","common_weeks":0,"rows":[]}
    if len(r)-start<MIN_OUTER:return out
    runs=[]
    for name in NAMES:
        a,receipts,f=outer_replay(dates,r,w,train,start,name)
        b,g=replay(dates,r,w,train,start,name,0.)
        runs.append((name,a,b,receipts,f,g))
    n=min(len(rows) for _,a,b,_,_,_ in runs for rows in (a,b))
    ds=list(dates[start:start+n])
    out.update(common_weeks=n,start=ds[0] if n else None,end=ds[-1] if n else None,
        status="PARTIAL_RESEARCH" if any(f or g for _,_,_,_,f,g in runs) else "DESCRIPTIVE_ONLY" if n>=MIN_OUTER else "INSUFFICIENT_SAMPLE")
    keys=("net_cumulative","annualized_vol","sharpe_zero_cash","max_drawdown_weekly","total_turnover","cost_initial_nav")
    def metrics(rows):
        m=wf.summarize(rows[:n])
        return {k:m[k] for k in keys} if m else None
    for name,a,b,receipts,f,g in runs:
        if any([x["date"] for x in z[:n]]!=ds for z in (a,b)):raise ValueError("OUTER_DATE_MISMATCH")
        out["rows"].append({"strategy":name,"adaptive":metrics(a),"zero_penalty":metrics(b),"failure":f,"baseline_failure":g,
            "selections":[x for x in receipts if x["outer_date"] in ds],
            "intervals":[paired_interval([x["net_return"] for x in a[:n]],[x["net_return"] for x in b[:n]],k) for k in BLOCKS]})
    from mc_optimizer_penalty_robustness_v210 import matched,stability
    try:
        out["matched_v210b4"]=matched(dates,r,w,train,start,runs)
    except Exception:
        out["matched_v210b4"]={"version":"MC OPT 2.0.10b.4","status":"BLOCKED","reason":"MATCHED_VALIDATION_FAILED"}
    try:
        out["stability_v210b5"]=stability(runs,list(dates),r,start,n)
    except Exception:
        out["stability_v210b5"]={"version":"MC OPT 2.0.10b.5","status":"BLOCKED","reason":"STABILITY_VALIDATION_FAILED"}
    return out
