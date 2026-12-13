"""ECON 1.7.5.1–1.7.7: retrospective fixed-family bootstrap diagnostics.

White RC: unstudentized maximum mean loss improvement, least favorable null.
Hansen SPA: fixed long-run scale, consistent/lower/upper null recentering.
No model refitting or candidate selection from these results.
"""
from datetime import date,timedelta
import math
import numpy as np
from econometrics_research_governance_v174 import digest,FLAGS

VERSION="ECON_1.7.5.1-1.7.7"
NAMES=("ZERO","TRAIN_MEAN","POOLED_OLS","ENTITY_FE","FAMA_MACBETH")
HORIZONS=(1,4,12)
METHODS=("moving","circular","stationary")
MIN_WEEKS=104
REPS=1999
SEED=175177
ALPHA=.05
PRIMARY={1:4,4:8,12:12}
GRIDS={1:(4,8,12),4:(4,8,12),12:(12,16,24)}
# A fixed family of six omnibus tests. Sensitivities are not extra chances to reject.
FAMILY=tuple((h,test) for h in HORIZONS for test in ("RC","SPA"))

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def weekly_dates(ds):
    try:
        d=[date.fromisoformat(x) for x in ds]
        return all(a.isoformat()==b and a.weekday()==5 for a,b in zip(d,ds)) and all(
            b-a==timedelta(days=7) for a,b in zip(d,d[1:]))
    except (TypeError,ValueError):return False

def block_indices(n,b,reps,method,seed):
    if any(type(x) is not int for x in (n,b,reps)) or not 1<=b<=n or not 1<=reps<=10000 or n>4096:
        raise ValueError("BOOTSTRAP_DIMENSIONS")
    rng=np.random.default_rng(seed)
    if method=="stationary":
        out=np.empty((reps,n),dtype=np.int64)
        out[:,0]=rng.integers(n,size=reps)
        for t in range(1,n):
            restart=rng.random(reps)<1/b
            start=rng.integers(n,size=reps)
            out[:,t]=np.where(restart,start,(out[:,t-1]+1)%n)
        return out
    if method not in ("moving","circular"):raise ValueError("BOOTSTRAP_METHOD")
    k=(n+b-1)//b
    starts=rng.integers(n-b+1 if method=="moving" else n,size=(reps,k))
    indices=(starts[:,:,None]+np.arange(b)).reshape(reps,-1)[:,:n]
    return indices if method=="moving" else indices%n

def conditional_mean(d,b,method):
    """Exact expected resampled mean. MBB edge weights are nonuniform."""
    n=len(d)
    if method!="moving":return d.mean(axis=0)
    q,r=divmod(n,b)
    starts=n-b+1
    weights=np.zeros(n)
    for s in range(starts):
        weights[s:s+b]+=q
        weights[s:s+r]+=1
    return (weights@d)/(starts*n)

def hac_diagnostics(d,h):
    n=len(d);x=d-d.mean(axis=0)
    var=np.mean(x*x,axis=0)
    out=[]
    for lag in sorted({4,8,12,max(1,h-1),min(24,n//4)}):
        if lag>=n:continue
        lrv=var.copy()
        for k in range(1,lag+1):
            lrv+=2*(1-k/(lag+1))*np.sum(x[k:]*x[:-k],axis=0)/n
        effective=[min(float(n),float(n*v/w)) if v>0 and w>0 and np.isfinite(w) else None for v,w in zip(var,lrv)]
        out.append({"lag":lag,"long_run_variance":lrv.tolist(),"effective_n":effective})
    return {"nominal_n":n,"hac_bandwidth_sensitivity":out,
            "first_half_mean":d[:n//2].mean(axis=0).tolist(),"second_half_mean":d[n//2:].mean(axis=0).tolist(),
            "stationarity_certified":False}

def pvalue(samples,observed):
    # Inclusive tie convention and finite simulation correction; never print zero.
    return float((1+np.count_nonzero(samples>=observed))/(len(samples)+1))

def calculate(d,b,method,reps=REPS,seed=SEED):
    """Joint row bootstrap with fixed scale estimated from resampled means.

    Center at the exact conditional bootstrap expectation, particularly for MBB.
    The original Hansen statistic uses a fixed consistent scale rather than a
    per-draw refit. Bootstrap scale estimates sqrt(n)*SD(mean*).
    """
    d=np.asarray(d,float)
    if d.ndim!=2 or d.shape[1]<1 or len(d)<3 or not np.isfinite(d).all():
        raise ValueError("LOSS_DIFFERENTIAL_DOMAIN")
    n=len(d);mu=d.mean(axis=0);root=math.sqrt(n)
    idx=block_indices(n,b,reps,method,seed)
    means=d[idx].mean(axis=1)
    centered=means-conditional_mean(d,b,method)
    rc_stat=float(root*np.max(mu))
    rc_null=root*np.max(centered,axis=1)
    rc_p=pvalue(rc_null,rc_stat)
    omega=root*np.std(means,axis=0,ddof=1) if reps>1 else np.zeros(d.shape[1])
    # Do not drop a candidate or divide by a zero/degenerate variance.
    scale_floor=np.finfo(float).eps*np.maximum(np.max(np.abs(d),axis=0),np.finfo(float).tiny)*128
    if not np.isfinite(omega).all() or np.any(omega<=scale_floor) or np.any(np.ptp(d,axis=0)<=scale_floor):
        return {"method":method,"block_length":b,"reps":reps,"rc":{"statistic":rc_stat,"p_value":rc_p},
                "spa":{"status":"DEGENERATE_CANDIDATE_VARIANCE","p_lower":None,"p_consistent":None,"p_upper":None},
                "mean_bootstrap_se":(omega/root).tolist()}
    z=root*mu/omega
    cutoff=math.sqrt(2*math.log(math.log(n)))
    # Null means: lower keeps all negative means; consistent keeps only
    # sufficiently negative means; upper treats all as equally good.
    lower=np.minimum(mu,0)
    consistent=np.where(z < -cutoff,mu,0.)
    upper=np.zeros_like(mu)
    observed=float(max(0.,np.max(z)))
    ps=[]
    for null_mean in (lower,consistent,upper):
        t=np.maximum(0.,np.max(root*(centered+null_mean)/omega,axis=1))
        ps.append(pvalue(t,observed))
    if not ps[0]<=ps[1]<=ps[2]:raise ValueError("SPA_RECENTER_ORDER")
    return {"method":method,"block_length":b,"reps":reps,
            "rc":{"statistic":rc_stat,"p_value":rc_p},
            "spa":{"status":"RESEARCH_ONLY","statistic":observed,"p_lower":ps[0],
                   "p_consistent":ps[1],"p_upper":ps[2],"omega":omega.tolist(),
                   "consistent_excluded_from_recentering":[bool(x) for x in z < -cutoff]},
            "mean_bootstrap_se":(omega/root).tolist()}

def holm_fixed(values):
    """Missing tests consume their slots (imputed 1 solely for adjustment)."""
    if set(values)!=set(FAMILY):raise ValueError("FAMILY_IDENTITY")
    valid={k:(1. if v is None else float(v)) for k,v in values.items()}
    if any(not math.isfinite(v) or not 0<=v<=1 for v in valid.values()):raise ValueError("P_VALUE_DOMAIN")
    rank=sorted(FAMILY,key=lambda k:(valid[k],k));result={};last=0.
    for i,k in enumerate(rank):
        last=max(last,min(1.,(len(FAMILY)-i)*valid[k]))
        result[k]=last if values[k] is not None else None
    return result

def verify_trials(panel,origins):
    trials=panel["trials"]
    seen=set();groups={}
    for t in trials:
        spec=t["specification"]
        if spec["engine"]!="ECON_PANEL" or spec["protocol"]!=panel["protocol"] or spec["model"] not in NAMES:
            raise ValueError("TRIAL_SPEC")
        if t["trial_id"]!=digest(spec) or t["trial_id"] in seen:
            raise ValueError("TRIAL_IDENTITY")
        seen.add(t["trial_id"])
        key=(spec["fit_origin"],spec["test_start"],spec["test_end"])
        if key[0]!=key[1] or key[1]>key[2]:raise ValueError("TRIAL_WINDOW")
        if spec["train_end"] is not None and spec["train_end"]>=key[0]:raise ValueError("TRIAL_LOOKAHEAD")
        g=groups.setdefault(key,{})
        if spec["model"] in g:raise ValueError("DUPLICATE_CANDIDATE")
        g[spec["model"]]=t["status"]
    covered=[]
    for key,g in sorted(groups.items()):
        if set(g)!=set(NAMES):raise ValueError("INCOMPLETE_DECLARED_FAMILY")
        ds=[d for d in origins if key[1]<=d<=key[2]]
        if not ds or ds[0]!=key[1] or ds[-1]!=key[2]:raise ValueError("TRIAL_ORIGIN_ALIGNMENT")
        covered.extend(ds)
    if covered!=origins:raise ValueError("TRIAL_COVERAGE")
    return {"declared_trial_count":len(trials),"fit_windows":len(groups),
            "all_declared_fits_complete":all(s=="RESEARCH_ONLY" for g in groups.values() for s in g.values()),
            "historical_search_complete":False}

def family_result(rows,h,names,trial_audit):
    ds=[r["origin"] for r in rows]
    out={"horizon":h,"scheduled_origins":len(rows),"common_origins":sum(r["losses"] is not None for r in rows),
         "status":"BLOCKED","reason":None,"sensitivities":[],"primary":None}
    if not weekly_dates(ds):out["reason"]="NONCONTIGUOUS_ORIGINS";return out
    if len(ds)<MIN_WEEKS:out["reason"]="INSUFFICIENT_NOMINAL_SAMPLE";return out
    if not trial_audit["all_declared_fits_complete"]:out["reason"]="INCOMPLETE_DECLARED_FITS";return out
    for r in rows:
        if r["target"]!=(date.fromisoformat(r["origin"])+timedelta(weeks=h)).isoformat():
            out["reason"]="TARGET_ALIGNMENT";return out
        ids=r.get("asset_ids",[])
        if r["losses"] is None or len(ids)<10 or len(ids)!=len(set(ids)) or r.get("asset_count")!=len(ids):
            out["reason"]="INCOMPLETE_COMMON_SAMPLE";return out
        if len(r["losses"])!=len(names) or any(not finite(v) or v<0 for v in r["losses"]):
            out["reason"]="INVALID_LOSS_DOMAIN";return out
    a=np.asarray([r["losses"] for r in rows],float)
    baseline=names.index("TRAIN_MEAN");candidates=[m for m in names if m!="TRAIN_MEAN"]
    d=a[:,baseline,None]-a[:,[i for i,m in enumerate(names) if m!="TRAIN_MEAN"]]
    out.update(status="RETROSPECTIVE_DIAGNOSTIC",candidate_names=candidates,baseline="TRAIN_MEAN",
               mean_loss_improvement=d.mean(axis=0).tolist(),dependence=hac_diagnostics(d,h),
               input_sha256=digest({"horizon":h,"names":list(names),"rows":rows}))
    for method in METHODS:
        for b in GRIDS[h]:
            if len(ds)//b<4:continue
            result=calculate(d,b,method,seed=SEED+h*100+b+METHODS.index(method)*10000)
            out["sensitivities"].append(result)
            if method=="stationary" and b==PRIMARY[h]:out["primary"]=result
    if out["primary"] is None:out.update(status="BLOCKED",reason="PRIMARY_BLOCK_UNAVAILABLE")
    return out

def build(panel,optimizer=None,prospective=None):
    base={"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
          "status":"BLOCKED","reason":None,"family_size":len(FAMILY),"family_id":"PANEL_104_TRAIN_MEAN_RC_SPA_V1",
          "alpha":ALPHA,"reps":REPS,"seed":SEED,"horizons":[],
          "optimizer":{"status":"BLOCKED_IRREGULAR_COMMON_MARKS","source_status":(optimizer or {}).get("status")},
          "prospective":{"status":"BLOCKED_INSUFFICIENT_PROSPECTIVE_EVIDENCE","source_status":(prospective or {}).get("status")},
          "holdout_status":"CONTAMINATED_HOLDOUT","historical_search_complete":False,
          "notes":["Positive differential = benchmark loss minus candidate loss. Same row indices for all candidates.",
                   "Stationary primary; moving/circular and other lengths sensitivity only; no smallest-p selection.",
                   "Hansen fixed-scale SPA, bootstrap long-run scale; not arch 8 SPA (studentization bug).",
                   "No independent confirmation, complete historical search correction, trading or model ranking; nominal diagnostic p-values only.",
                   "Dependence diagnostics and bootstrap do not certify stationarity; nested/reestimated forecast uncertainty is not modeled."]}
    if panel.get("protocol")!="PURGED_EXPANDING_104" or panel.get("basis")!="RETROSPECTIVE_CURRENT_VINTAGE_CONTAMINATED":
        return {**base,"reason":"REQUIRES_EXTENDED_RETROSPECTIVE_PANEL"}
    if tuple(panel["candidate_names"])!=NAMES or tuple(h["horizon"] for h in panel["horizons"])!=HORIZONS:
        return {**base,"reason":"FIXED_FAMILY_MISMATCH"}
    first=[r["origin"] for r in panel["horizons"][0]["origins"]]
    if panel["scheduled_origins"]!=len(first) or any([r["origin"] for r in h["origins"]]!=first for h in panel["horizons"]):
        return {**base,"reason":"HORIZON_ORIGIN_MISMATCH"}
    try:
        audit=verify_trials(panel,first)
        results=[family_result(h["origins"],h["horizon"],list(NAMES),audit) for h in panel["horizons"]]
        vals={}
        for r in results:
            p=r["primary"]
            vals[(r["horizon"],"RC")]=p["rc"]["p_value"] if p else None
            vals[(r["horizon"],"SPA")]=p["spa"]["p_consistent"] if p else None
        adj=holm_fixed(vals)
        family=[{"horizon":h,"test":k,"raw_p":vals[h,k],"holm_p":adj[h,k],
                 "nominal_below_alpha":adj[h,k]<ALPHA if adj[h,k] is not None else None} for h,k in FAMILY]
        return {**base,"status":"RETROSPECTIVE_DIAGNOSTIC" if any(v is not None for v in vals.values()) else "BLOCKED",
                "trial_audit":audit,"horizons":results,"family":family,
                "available_primary_tests":sum(v is not None for v in vals.values())}
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError):
        return {**base,"reason":"INVALID_EVIDENCE_OR_NUMERICAL_FAILURE"}
