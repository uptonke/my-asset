"""ECON 1.7.10.1–1.7.10.6: fixed-family CSCV readiness and diagnostics.

CSCV selects among already simulated paths, not refitted forecasts. Its
symmetric OOS halves are not chronological or independent future validation.
"""
from datetime import date,timedelta
from itertools import combinations
import math
import numpy as np
from econometrics_research_governance_v174 import FLAGS,digest
from econometrics_dsr_v179 import trial_audit,weekly_proxy,NAMES,MIN_WEEKS

VERSION="ECON_1.7.10.1-1.7.10.6"
PRIMARY=8
PARTITIONS=(6,8,10,12)
MIN_BLOCK_WEEKS=8
MAX_WEEKS=600
TIE_RTOL=1e-12
TIE_ATOL=1e-14

def scores(a):
    """Per-period mean / sample SD of net return (zero-rate proxy)."""
    a=np.asarray(a,float)
    if a.ndim!=2 or len(a)<2 or not np.isfinite(a).all():
        raise ValueError("SCORE_DOMAIN")
    sd=a.std(axis=0,ddof=1)
    floor=np.finfo(float).eps*np.maximum(np.max(np.abs(a),axis=0),np.finfo(float).tiny)*128
    if np.any(sd<=floor):raise ValueError("DEGENERATE_SPLIT_VARIANCE")
    sr=a.mean(axis=0)/sd
    if not np.isfinite(sr).all():raise ValueError("NONFINITE_SCORE")
    return sr

def relative_rank(values,k):
    """Ascending OOS midrank; best rank=N. Explicit numerical tie tolerance."""
    v=np.asarray(values,float)
    if v.ndim!=1 or not np.isfinite(v).all() or not 0<=k<len(v):
        raise ValueError("RANK_DOMAIN")
    tie=np.isclose(v,v[k],rtol=TIE_RTOL,atol=TIE_ATOL)
    less=int(np.sum((v<v[k])&~tie))
    rank=less+(int(np.sum(tie))+1)/2
    omega=rank/(len(v)+1)
    return rank,omega,math.log(omega/(1-omega)),int(np.sum(tie))

def mean(x):
    return math.fsum(x)/len(x)

def split_summary(rows,names):
    x=[r["is_sharpe"] for r in rows];y=[r["oos_sharpe"] for r in rows]
    z=[r["logit"] for r in rows];delta=[r["degradation"] for r in rows]
    xm=mean(x);ym=mean(y);den=math.fsum((v-xm)**2 for v in x)
    slope=math.fsum((a-xm)*(b-ym) for a,b in zip(x,y))/den if den>1e-24 else None
    return {"conditional_pbo":sum(v<=0 for v in z)/len(z),
            "strictly_below_median_fraction":sum(v<0 for v in z)/len(z),
            "exact_median_fraction":sum(v==0 for v in z)/len(z),
            "negative_oos_sharpe_fraction":sum(v<0 for v in y)/len(y),
            "negative_oos_mean_return_fraction":sum(r["oos_mean_net_return"]<0 for r in rows)/len(rows),
            "mean_is_sharpe":xm,"mean_oos_sharpe":ym,
            "mean_is_minus_oos_sharpe":mean(delta),"median_is_minus_oos_sharpe":float(np.median(delta)),
            "oos_below_is_fraction":sum(v>0 for v in delta)/len(delta),
            "degradation_regression":{"slope":slope,"intercept":ym-slope*xm if slope is not None else None,
                                     "status":"DESCRIPTIVE_ONLY_NO_IID_SE"},
            "logit_quantiles":dict(zip(("p05","p25","p50","p75","p95"),np.quantile(z,[.05,.25,.5,.75,.95]).tolist())),
            "is_winner_counts":{name:sum(r["is_winner"]==name for r in rows) for name in names},
            "is_tie_splits":sum(r["is_tie_count"]>1 for r in rows),
            "oos_tie_splits":sum(r["oos_tie_count"]>1 for r in rows)}

def cscv(a,ds,names,blocks):
    """All oriented half-block combinations, fixed earliest-order IS tie break.

    Use same complete row matrix across strategies. Discard oldest remainder
    only to obtain equal-sized blocks, never choose dates based on outcomes.
    Missing/degenerate split blocks the entire setting, not favorable splits.
    """
    a=np.asarray(a,float);names=tuple(names)
    if blocks not in PARTITIONS or a.ndim!=2 or a.shape!=(len(ds),len(names)) or len(set(names))!=len(names) or len(names)<2:
        raise ValueError("MATRIX_IDENTITY")
    if not MIN_WEEKS<=len(ds)<=MAX_WEEKS or not np.isfinite(a).all() or np.any(a<=-1):
        raise ValueError("MATRIX_DOMAIN")
    d=[date.fromisoformat(t) for t in ds]
    if any(t.isoformat()!=s or t.weekday()!=0 for t,s in zip(d,ds)) or any(v-u!=timedelta(days=7) for u,v in zip(d,d[1:])):
        raise ValueError("NONCONTIGUOUS_WEEKS")
    size,trim=divmod(len(ds),blocks)
    if size<MIN_BLOCK_WEEKS:raise ValueError("INSUFFICIENT_BLOCK_LENGTH")
    a=a[trim:];used=ds[trim:]
    boundaries=[{"block":i,"first":used[i*size],"last":used[(i+1)*size-1],"n":size} for i in range(blocks)]
    planned=math.comb(blocks,blocks//2)
    base={"blocks":blocks,"weeks_per_block":size,"source_weeks":len(ds),"used_weeks":len(used),
          "trimmed_oldest_weeks":list(ds[:trim]),"first_week":used[0],"last_week":used[-1],
          "boundaries":boundaries,"planned_splits":planned,"candidate_names":list(names),
          "matrix_sha256":digest({"dates":used,"names":list(names),"returns":a.tolist()}),
          "status":"BLOCKED","conditional_pbo":None,"splits":[]}
    # Duplicated paths are not silently discarded; block the whole setting.
    if any(np.array_equal(a[:,i],a[:,j]) for i in range(len(names)) for j in range(i)):
        return {**base,"reason":"DUPLICATE_RETURN_PATH"}
    results=[];failures=[]
    for combo in combinations(range(blocks),blocks//2):
        complement=tuple(i for i in range(blocks) if i not in combo)
        left=np.concatenate([a[i*size:(i+1)*size] for i in combo])
        right=np.concatenate([a[i*size:(i+1)*size] for i in complement])
        try:
            si=scores(left);so=scores(right)
            winners=np.flatnonzero(np.isclose(si,si.max(),rtol=TIE_RTOL,atol=TIE_ATOL))
            k=int(winners[0]) # fixed supplied candidate order, never OOS tie-break
            rank,omega,logit,ties=relative_rank(so,k)
            results.append({"is_blocks":list(combo),"oos_blocks":list(complement),
                            "is_scores":si.tolist(),"oos_scores":so.tolist(),
                            "is_winner":names[k],"is_tie_count":len(winners),
                            "oos_tie_count":ties,"oos_rank":rank,"omega":omega,"logit":logit,
                            "is_sharpe":float(si[k]),"oos_sharpe":float(so[k]),
                            "oos_mean_net_return":float(right[:,k].mean()),
                            "degradation":float(si[k]-so[k])})
        except ValueError as exc:
            failures.append({"is_blocks":list(combo),"reason":str(exc)})
    if len(results)+len(failures)!=planned:raise ValueError("SPLIT_COUNT")
    if failures:
        return {**base,"reason":"INCOMPLETE_SPLIT_FAMILY","valid_splits":len(results),
                "failed_splits":failures,"splits":results}
    return {**base,**split_summary(results,names),"status":"RETROSPECTIVE_DIAGNOSTIC",
            "reason":None,"valid_splits":planned,"failed_splits":[],"splits":results}

def build(source):
    out={"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
         "status":"BLOCKED","formal_pbo":None,"formal_pbo_status":"BLOCKED_INCOMPLETE_HISTORICAL_SEARCH",
         "holdout_status":"CONTAMINATED_HOLDOUT","historical_search_complete":False,
         "minimum_contiguous_weeks_policy":MIN_WEEKS,"minimum_block_weeks_policy":MIN_BLOCK_WEEKS,
         "primary_cost_multiplier":1.,"primary_blocks":PRIMARY,"partition_grid":list(PARTITIONS),
         "candidate_names":list(NAMES),"scenarios":[],"reason":None,
         "notes":["Fixed exported strategy paths, not a full historical search registry. Cost scenarios evaluated separately.",
                  "Reuse DSR calendar rule; no gap fill, longest contiguous run chosen by calendar only. Weekly last-common-mark proxy, not fixed-time/PIT; no risk-free series.",
                  "CSCV symmetric halves select among fixed paths without model refits. Not chronological future OOS. Split outcomes overlap and are not independent.",
                  "Ascending OOS midrank / (N+1), logit <=0 is conventional conditional PBO; strict below-median and exact-median mass separately disclosed.",
                  "IS near ties use fixed candidate order; no OOS tie breaking. Duplicate paths or any invalid split block the setting.",
                  "Equal contiguous blocks trim oldest remainder; sensitivity settings may use different weeks. No favorable partition/cost selection.",
                  "No binomial confidence interval or formal selection, ranking, trading, promotion permission. Conditional PBO is descriptive, not calibrated future probability."]}
    try:
        audit=trial_audit(source)
        out.update(trial_audit=audit,source_artifact_sha256=source["artifact_sha256"],
                   source_input_sha256=source["source_input_sha256"])
        for scenario in source["scenarios"]:
            m=scenario["period_matrix"];a=np.asarray(m["net_returns"],float)
            proxy=weekly_proxy(m["dates"],a)
            best=proxy["selected_weekly_rows"]
            r={"cost_multiplier":scenario["cost_multiplier"],"common_mark_observations":len(a),
               "calendar_audit":{k:v for k,v in proxy.items() if k not in ("weekly_rows","selected_weekly_rows")},
               "conditional_status":"BLOCKED_INSUFFICIENT_CONTIGUOUS_WEEKS",
               "conditional_pbo":None,"primary_result":None,"partition_results":[]}
            if len(best)>=MIN_WEEKS:
                ds=[z["week"] for z in best];w=np.asarray([z["returns"] for z in best],float)
                results=[cscv(w,ds,NAMES,s) for s in PARTITIONS]
                primary=next(z for z in results if z["blocks"]==PRIMARY)
                # Store the full primary only once. Other settings are never used to replace it.
                r.update(partition_results=results,primary_result=PRIMARY,
                         conditional_pbo=primary["conditional_pbo"],
                         conditional_status=primary["status"],
                         valid_partition_settings=sum(z["status"]=="RETROSPECTIVE_DIAGNOSTIC" for z in results))
            out["scenarios"].append(r)
        out["status"]="READINESS_DIAGNOSTIC"
        out["formal_blockers"]=["INCOMPLETE_HISTORICAL_SEARCH","FIXED_TIME_RETURN_NOT_CERTIFIED",
                                 "RISK_FREE_NOT_AVAILABLE","CONTAMINATED_HOLDOUT",
                                 "NONCHRONOLOGICAL_CSCV_NOT_PROSPECTIVE"]
        if not any(s["conditional_pbo"] is not None for s in out["scenarios"]):
            out["formal_blockers"].append("NO_ADMITTED_CONDITIONAL_SAMPLE")
        return out
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError,np.linalg.LinAlgError):
        return {**out,"status":"BLOCKED","reason":"INVALID_OR_INCOMPLETE_DECLARED_SOURCE","scenarios":[]}
