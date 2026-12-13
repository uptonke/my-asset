"""ECON 1.7.8: fixed-family retrospective negative-control factor search.

Circular/block transforms are OFFLINE artificial controls, not tradable
historical features. Their tail fractions are descriptive, not randomization
p-values: exchangeability/stationarity and historical search are not certified.
"""
from collections import Counter
from hashlib import sha256
import math
import numpy as np
from econometrics_research_governance_v174 import FLAGS,digest
from econometrics_research_robustness_v177 import weekly_dates,block_indices,pvalue

VERSION="ECON_1.7.8.1-1.7.8.5"
PROTOCOL="PLACEBO_POOLED_104_FIXED_V1"
HORIZONS=(1,4,12)
FEATURES=("momentum_1m","momentum_3m","realized_vol_annual_26w")
METHODS=("CIRCULAR_SHIFT","BLOCK_PERMUTATION","SYNTHETIC_NOISE")
SEED=178005
VARIANTS=12
BLOCK=8
MIN_RUN=32
ORIGINS=104
FIT_BLOCK=4
REPS=1999
LENGTHS=(4,8,12)
CANDIDATES=("REAL",)+tuple(f"{m}_{i:02d}" for m in METHODS for i in range(1,VARIANTS+1))

def stable_seed(*parts):
    return int(digest([SEED,*parts])[:16],16)

def array_hash(a):
    # Stable numeric representation and explicit validity mask.
    a=np.asarray(a,dtype="<f8")
    mask=np.isfinite(a)
    h=sha256()
    h.update(str(a.shape).encode())
    h.update(mask.tobytes())
    h.update(np.where(mask,a,0.).astype("<f8").tobytes())
    return h.hexdigest()

def runs(mask):
    ix=np.flatnonzero(mask)
    if not len(ix):return []
    return [r for r in np.split(ix,np.flatnonzero(np.diff(ix)!=1)+1) if len(r)>=MIN_RUN]

def prepare(dates,features,ids):
    if not weekly_dates(dates) or len(dates)>600 or not ids or len(ids)>200:
        raise ValueError("CALENDAR_OR_DIMENSION")
    a=np.full((len(dates),len(ids),len(FEATURES)),np.nan)
    for t,day in enumerate(features):
        for j,aid in enumerate(ids):
            if aid not in day:continue
            x=np.asarray(day[aid],float)
            if x.shape!=(len(FEATURES),) or not np.isfinite(x).all():
                raise ValueError("FEATURE_DOMAIN")
            a[t,j]=x
    raw_count=int(np.isfinite(a).all(axis=2).sum())
    rr=[]
    for j in range(len(ids)):
        r=runs(np.isfinite(a[:,j]).all(axis=1));rr.append(r)
        keep=np.zeros(len(dates),bool)
        for z in r:keep[z]=True
        a[~keep,j]=np.nan
    retained=[{aid:tuple(float(x) for x in a[t,j]) for j,aid in enumerate(ids)
               if np.isfinite(a[t,j]).all()} for t in range(len(dates))]
    return a,rr,retained,raw_count

def transform(real,rr,dates,ids,method,variant):
    a=np.full_like(real,np.nan)
    for j,rs in enumerate(rr):
        for r in rs:
            # Identical calendar runs get identical temporal transformations,
            # preserving cross-asset alignment within those runs.
            rng=np.random.default_rng(stable_seed(method,variant,dates[r[0]],dates[r[-1]]))
            if method=="CIRCULAR_SHIFT":
                shift=int(rng.integers(12,len(r)-11))
                a[r,j]=real[np.roll(r,shift),j]
            elif method=="BLOCK_PERMUTATION":
                blocks=[r[k:k+BLOCK] for k in range(0,len(r),BLOCK)]
                perm=rng.permutation(len(blocks))
                if np.array_equal(perm,np.arange(len(blocks))):perm=np.roll(perm,1)
                a[r,j]=real[np.concatenate([blocks[k] for k in perm]),j]
            elif method=="SYNTHETIC_NOISE":
                noise=np.random.default_rng(stable_seed(method,variant,ids[j],dates[r[0]],dates[r[-1]]))
                a[r,j]=noise.standard_normal((len(r),len(FEATURES)))
            else:raise ValueError("PLACEBO_METHOD")
    if not np.array_equal(np.isfinite(a),np.isfinite(real)):raise ValueError("MASK_CHANGED")
    return a

def fit(x,y):
    z=np.column_stack((np.ones(len(x)),x))
    if len(x)<=z.shape[1] or not np.isfinite(z).all() or not np.isfinite(y).all():return None
    try:b,_,rank,_=np.linalg.lstsq(z,y,rcond=None)
    except np.linalg.LinAlgError:return None
    return b if rank==z.shape[1] and np.isfinite(b).all() else None

def holm(values):
    n=len(values)
    arr=[1. if p is None else p for p in values]
    if any(not math.isfinite(x) or not 0<=x<=1 for x in arr):raise ValueError("P_DOMAIN")
    result=[None]*n;last=0.
    for i,k in enumerate(sorted(range(n),key=lambda k:(arr[k],k))):
        last=max(last,min(1.,(n-i)*arr[k]))
        if values[k] is not None:result[k]=last
    return result

def evaluate(rows,h):
    """Joint stationary null bootstrap of matched loss differences.
    Nominal diagnostic only; no claim of exchangeable placebo draws.
    """
    a=np.asarray([r["losses"] for r in rows],float)
    n=len(a)
    if n!=ORIGINS or a.shape!=(ORIGINS,len(CANDIDATES)+1) or not np.isfinite(a).all() or np.any(a<0):
        raise ValueError("LOSS_MATRIX")
    base=a[:,0];d=base[:,None]-a[:,1:]
    mu=d.mean(axis=0)
    idx=block_indices(n,LENGTHS[HORIZONS.index(h)],REPS,"stationary",stable_seed("BOOTSTRAP",h))
    centered=d[idx].mean(axis=1)-mu
    maxnull=np.max(centered,axis=1)
    # Same least-favorable null as RC; individual raw tests and maxT are
    # descriptive diagnostics, not independent confirmatory p-values.
    stats=[]
    for k,name in enumerate(CANDIDATES):
        stats.append({"candidate":name,"mean_mse_improvement":float(mu[k]),
                      "oos_r2_vs_train_mean":float(mu[k]/base.mean()) if base.mean()>0 else None,
                      "nominal_p":pvalue(centered[:,k],mu[k]),
                      "within_horizon_maxT_p":pvalue(maxnull,mu[k])})
    groups=[]
    for i,m in enumerate(METHODS):
        v=mu[1+i*VARIANTS:1+(i+1)*VARIANTS]
        groups.append({"method":m,"variants":len(v),"beat_train_mean":int(np.sum(v>0)),
                       "at_least_real":int(np.sum(v>=mu[0])),
                       "descriptive_exceedance_fraction":float(np.mean(v>=mu[0])),
                       "median_improvement":float(np.median(v)),"max_improvement":float(np.max(v))})
    return {"horizon":h,"status":"RETROSPECTIVE_DIAGNOSTIC","common_origins":n,
            "baseline":"TRAIN_MEAN","mse_baseline":float(base.mean()),
            "joint_rc_nominal_p":pvalue(maxnull,float(np.max(mu))),
            "candidate_results":stats,"placebo_groups":groups,"origins":rows}

def run(dates,features,labels,training_rows,min_assets,*,source_identity):
    base={"version":VERSION,**FLAGS,"protocol":PROTOCOL,"status":"BLOCKED",
          "inference_permission":False,"formal_confirmation":False,"holdout_status":"CONTAMINATED_HOLDOUT",
          "historical_search_complete":False,"family_candidate_count":len(CANDIDATES),
          "planned_candidate_tests":len(CANDIDATES)*len(HORIZONS),"planned_omnibus_tests":len(HORIZONS),
          "seed":SEED,"variants_per_method":VARIANTS,"bootstrap_reps":REPS,
          "baseline":"TRAIN_MEAN","features":list(FEATURES),"candidate_names":list(CANDIDATES),
          "horizons":[],"trials":[],"reason":None,
          "notes":["Offline circular shift and block permutation can move later features earlier; deliberately artificial controls, never a PIT forecast or strategy.",
                   "Same feature-availability mask after excluding runs shorter than 32 weeks, same training eligibility, same model dimension and same matched test assets for all candidates.",
                   "All transformations fixed before scoring; no search over seeds. Synthetic noise independent of labels; transformed real features not guaranteed independent of returns.",
                   "Train labels mature with 12-week horizon plus one-week lag. No target values used in constructing placebo features.",
                   "Exceedance fractions are descriptive, not permutation p-values. Joint bootstrap and Holm nominal only; no exchangeability or stationarity certification."]}
    try:
        if len(dates)!=len(features) or len(dates)!=len(labels) or len(dates)<ORIGINS+12:
            return {**base,"reason":"INSUFFICIENT_SOURCE"}
        ids=sorted({a for x in features for a in x})
        real,rr,retained,raw_count=prepare(dates,features,ids)
        arrays=[real];specs=[{"name":"REAL","method":"REAL","variant":0,"transform_sha256":array_hash(real)}]
        for method in METHODS:
            for k in range(1,VARIANTS+1):
                a=transform(real,rr,dates,ids,method,k)
                arrays.append(a);specs.append({"name":f"{method}_{k:02d}","method":method,"variant":k,"transform_sha256":array_hash(a)})
        if [s["name"] for s in specs]!=list(CANDIDATES):raise ValueError("CANDIDATE_FAMILY")
        base.update(source_identity=source_identity,candidate_specs=specs,source_feature_rows=raw_count,
                    retained_feature_rows=sum(len(r) for r in retained),source_assets=len(ids),
                    source_first=dates[0],source_last=dates[-1])
        end=len(dates)-max(HORIZONS);start=end-ORIGINS
        code={a:j for j,a in enumerate(ids)}
        rows=[[] for h in HORIZONS];trials=[]
        for i in range(start,end,FIT_BLOCK):
            records,eligible,cutoff=training_rows(retained,labels,i)
            if cutoff!=i-max(HORIZONS)-1 or any(r[0]>cutoff or r[0]<0 for r in records):
                raise ValueError("TRAIN_MATURITY")
            ts=[r[0] for r in records];js=[code[r[1]] for r in records]
            y=np.asarray([r[-len(HORIZONS):] for r in records],float)
            sample_hash=digest(records)
            coeff=[]
            for spec,a in zip(specs,arrays):
                b=fit(a[ts,js],y) if records and len(eligible)>=min_assets and len(set(ts))>=52 else None
                coeff.append(b)
                trial_spec={"protocol":PROTOCOL,"source_identity":source_identity,"candidate":spec["name"],
                            "transform_sha256":spec["transform_sha256"],"train_sample_sha256":sample_hash,
                            "fit_origin":dates[i],"test_end":dates[min(end,i+FIT_BLOCK)-1],
                            "last_allowed_train_origin":dates[cutoff] if cutoff>=0 else None}
                trials.append({"trial_id":digest(trial_spec),"specification":trial_spec,
                               "status":"FITTED" if b is not None else "FIT_FAILED_OR_INSUFFICIENT",
                               "coefficient_sha256":array_hash(b) if b is not None else None})
            for t in range(i,min(end,i+FIT_BLOCK)):
                candidates=[a for a in eligible if a in retained[t]]
                losses=None;matched=[]
                if records and all(b is not None for b in coeff):
                    idx=[code[a] for a in candidates]
                    # Construct predictions before inspecting evaluation labels.
                    pred=np.stack([np.column_stack((np.ones(len(idx)),a[t,idx]))@b for a,b in zip(arrays,coeff)],axis=1)
                    for k,aid in enumerate(candidates):
                        actual=labels[t].get(aid)
                        if actual is not None and len(actual)==len(HORIZONS) and np.isfinite(actual).all():
                            matched.append((k,aid,actual))
                    if len(matched)>=min_assets:
                        ix=[r[0] for r in matched];actual=np.asarray([r[2] for r in matched],float)
                        baseline=np.broadcast_to(y.mean(axis=0),(len(ix),len(HORIZONS)))
                        p=np.concatenate((baseline[:,None,:],pred[ix]),axis=1)
                        losses=np.mean((p-actual[:,None,:])**2,axis=0)
                        if not np.isfinite(losses).all():losses=None
                for j,h in enumerate(HORIZONS):
                    rows[j].append({"origin":dates[t],"target":dates[t+h],"matched_assets":len(matched),
                                    "losses":losses[:,j].tolist() if losses is not None else None})
        base.update(trials=trials,scheduled_origins=ORIGINS,
                    trial_counts=dict(Counter(t["status"] for t in trials)))
        if len(trials)!=ORIGINS//FIT_BLOCK*len(CANDIDATES) or len({t["trial_id"] for t in trials})!=len(trials):
            raise ValueError("TRIAL_LEDGER")
        results=[]
        for h,rrr in zip(HORIZONS,rows):
            if any(r["losses"] is None for r in rrr):
                results.append({"horizon":h,"status":"INCOMPLETE_COMMON_SAMPLE","origins":rrr,"candidate_results":[],
                                "common_origins":sum(r["losses"] is not None for r in rrr),"joint_rc_nominal_p":None})
            else:results.append(evaluate(rrr,h))
        # Fixed 111 individual tests plus separate 3 omnibus slots.
        # Missing slots remain in the family; no favorable subset selection.
        slots=[(h,k) for h in HORIZONS for k in CANDIDATES]
        found={(r["horizon"],c["candidate"]):c for r in results for c in r["candidate_results"]}
        adjusted=holm([found[k]["nominal_p"] if k in found else None for k in slots])
        for k,p in zip(slots,adjusted):
            if k in found:found[k]["holm_p"]=p
        for r,p in zip(results,holm([r["joint_rc_nominal_p"] for r in results])):
            r["joint_rc_holm_p"]=p
        return {**base,"status":"RETROSPECTIVE_DIAGNOSTIC" if found else "BLOCKED",
                "reason":None if found else "INCOMPLETE_COMMON_SAMPLE","horizons":results,
                "available_candidate_tests":len(found)}
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError,np.linalg.LinAlgError):
        return {**base,"reason":"INVALID_SOURCE_OR_NUMERICAL_FAILURE"}

def build(detail,panel_result):
    from econometrics_panel_oos import panel_inputs,training_rows,MIN_ENTITIES
    from econometrics_panel_regression import FEATURES as SOURCE_FEATURES
    if panel_result.get("protocol")!="PURGED_EXPANDING_104" or tuple(SOURCE_FEATURES)!=FEATURES:
        return {"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
                "status":"BLOCKED","reason":"REQUIRES_EXTENDED_PANEL_AND_FIXED_FEATURES"}
    try:
        _,dates,x,y,_=panel_inputs(detail["panel"],detail["cross_asset_summary"])
        expected=dates[len(dates)-max(HORIZONS)-ORIGINS:len(dates)-max(HORIZONS)]
        if [r["origin"] for r in panel_result["horizons"][0]["origins"]]!=expected:
            return {"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
                    "status":"BLOCKED","reason":"PANEL_ORIGIN_MISMATCH"}
        return run(dates,x,y,training_rows,MIN_ENTITIES,
                   source_identity=digest({"dates":dates,"features":x,"labels":y}))
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError,np.linalg.LinAlgError):
        return {"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
                "status":"BLOCKED","reason":"INVALID_SOURCE_OR_NUMERICAL_FAILURE"}
