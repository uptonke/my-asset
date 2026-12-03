"""1.4.5–1.4.7: common-sample retrospective panel/factor research.

All inputs are current-vintage proxies. No fit is a deployable forecast,
and the static retrospective cohort is not a historical investable universe.
"""
from collections import Counter,defaultdict
from hashlib import sha256
import json
import math
import numpy as np
import pandas as pd
from scipy.stats import norm,rankdata
from econometrics_panel import COLUMNS,validate_panel
from econometrics_panel_regression import FEATURES,MIN_ENTITIES,MIN_DATES,MIN_ENTITY_ROWS
from econometrics_diagnostics import holm_adjust
from econometrics_research_extensions import envelope

HORIZONS=(1,4,12)
BENCHMARKS=("benchmark:global_equity","benchmark:taiwan_equity")
PANEL_MODELS=("POOLED_OLS","ENTITY_FE","TWO_WAY_FE")
KEYS=("const",*FEATURES)
ALPHA=.05

def finite(v):
    return v is not None and math.isfinite(float(v))

def compound(rows):
    if any(not finite(v) or v<=-1 for v in rows):return None
    r=float(np.prod(1+np.asarray(rows,float))-1)
    return r if finite(r) and r>-1 else None

def bandwidth(h):
    return max(4,h-1)

def contiguous(dates):
    return all((pd.Timestamp(b)-pd.Timestamp(a)).days==7 for a,b in zip(dates,dates[1:]))

def sample_grid(panel,cross):
    """One complete-case intersection across ALL three target horizons.

    No imputation, no dropped-week compression, no outcome-driven model choice.
    Retrospective complete-case selection is explicit and not an OOS universe.
    """
    ids={a["asset_id"] for a in panel["assets"] if a["kind"]=="asset"
         and a.get("bucket") in ("global_equity","taiwan_equity") and not a.get("fund")}
    ids&={r["asset_id"] for r in cross["rows"] if not r["duplicate_identity"]}
    by=defaultdict(dict)
    for values in panel["rows"]:
        r=dict(zip(COLUMNS,values))
        if r["asset_id"] in ids or r["asset_id"] in BENCHMARKS:by[r["asset_id"]][r["timestamp"]]=r
    dates=panel["timestamps"]
    groups=defaultdict(list)
    benchmark={}
    counts=Counter()
    for i in range(max(0,len(dates)-max(HORIZONS))):
        t=dates[i];future=dates[i+1:i+1+max(HORIZONS)]
        if not contiguous([t,*future]):continue
        benchmark[t]={h:[compound([by[b].get(d,{}).get("twd_total_return_proxy") for d in future[:h]]) for b in BENCHMARKS] for h in HORIZONS}
        for aid in sorted(ids):
            current=by[aid].get(t,{})
            x=[current.get(k) for k in FEATURES]
            if not all(finite(v) for v in x):continue
            path=[by[aid].get(d,{}).get("twd_total_return_proxy") for d in future]
            y=[compound(path[:h]) for h in HORIZONS]
            if any(v is None for v in y):continue
            groups[t].append((aid,*map(float,x),*y))
            counts[aid]+=1
    # Fixed minimum retrospective history; then require cross-sectional breadth.
    eligible={a for a,n in counts.items() if n>=MIN_ENTITY_ROWS}
    groups={t:[r for r in rows if r[0] in eligible] for t,rows in groups.items()}
    groups={t:rows for t,rows in groups.items() if len(rows)>=MIN_ENTITIES}
    counts=Counter(r[0] for rows in groups.values() for r in rows)
    ordered=sorted(groups)
    records=[(t,*r) for t in ordered for r in groups[t]]
    digest=sha256(json.dumps(records,allow_nan=False,separators=(",",":")).encode()).hexdigest()
    sample={"candidate_entities":len(ids),"entities":len(counts),"dates":len(ordered),"observations":len(records),
            "feature_start":ordered[0] if ordered else None,"feature_end":ordered[-1] if ordered else None,
            "eligible_feature_dates":ordered,"entity_counts":dict(sorted(counts.items())),
            "min_cross_section":min(map(len,groups.values())) if groups else 0,
            "max_cross_section":max(map(len,groups.values())) if groups else 0,
            "sample_sha256":digest}
    return groups,benchmark,sample

def ols(x,y):
    """Full-column-rank least squares, never repair a rank-deficient design."""
    x=np.asarray(x,float);y=np.asarray(y,float)
    if x.shape[0]<=x.shape[1] or not np.isfinite(x).all() or not np.isfinite(y).all():return None
    try:
        b,_,rank,_=np.linalg.lstsq(x,y,rcond=None)
    except np.linalg.LinAlgError:return None
    return b if rank==x.shape[1] and np.isfinite(b).all() else None

def coefficient(name,value,se=None):
    t=float(value/se) if se is not None and se>0 and finite(value/se) else None
    return {"feature":name,"coefficient":float(value),"se":float(se) if t is not None else None,
            "statistic":t,"p_value":float(2*norm.sf(abs(t))) if t is not None else None}

def hac_ols(dates,x,y,keys,h):
    """Bartlett Newey–West sandwich on weekly origins, normal asymptotic tests.
    No compressed calendar gaps; point estimates allowed when inference blocked.
    """
    n=len(dates);lag=bandwidth(h)
    out={"status":"INSUFFICIENT_DATA","n":n,"hac_lag":lag,"inference_status":"INSUFFICIENT_DATA","coefficients":[]}
    if n<MIN_DATES:return out
    x=np.asarray(x,float);y=np.asarray(y,float)
    b=ols(x,y)
    if b is None:return {**out,"status":"FIT_FAILED","inference_status":"RANK_OR_NUMERIC_FAILURE"}
    out.update(status="RESEARCH_ONLY",coefficients=[coefficient(k,v) for k,v in zip(keys,b)])
    if not contiguous(dates):
        out["inference_status"]="NONCONTIGUOUS_ORIGINS";return out
    try:
        e=y-x@b;s=x*e[:,None]
        meat=s.T@s
        for l in range(1,lag+1):
            g=s[l:].T@s[:-l]
            meat+=(1-l/(lag+1))*(g+g.T)
        bread=np.linalg.solve(x.T@x,np.eye(x.shape[1]))
        cov=bread@meat@bread
        cov=(cov+cov.T)/2
        eig=np.linalg.eigvalsh(cov)
        tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
        if not np.isfinite(cov).all() or np.min(eig)<-tol or np.any(np.diag(cov)<=0):
            raise ValueError("INVALID_HAC_COVARIANCE")
        out.update(inference_status="DESCRIPTIVE",coefficients=[coefficient(k,v,s) for k,v,s in zip(keys,b,np.sqrt(np.diag(cov)))])
    except (ValueError,np.linalg.LinAlgError,FloatingPointError):
        out["inference_status"]="INVALID_HAC_COVARIANCE"
    return out

def mean_hac(dates,values,h,name):
    return hac_ols(dates,np.ones((len(dates),1)),values,(name,),h)

def apply_family_holm(rows):
    """All predeclared hypotheses remain in family; missing tests count as p=1."""
    p=[r["p_value"] if r is not None and r["p_value"] is not None else 1. for r in rows]
    for r,adjusted in zip(rows,holm_adjust(p)):
        if r is not None:
            r["p_value_holm"]=float(adjusted) if r["p_value"] is not None else None
            r["significant_holm"]=bool(adjusted<ALPHA) if r["p_value"] is not None else None

def term(result,name):
    return next((r for r in result["coefficients"] if r["feature"]==name),None)

def phase_status(results):
    return "RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in results) else "FIT_FAILED" if any(r["status"]=="FIT_FAILED" for r in results) else "INSUFFICIENT_DATA"

def fama_macbeth(groups):
    out={**envelope("1.4.5","INSUFFICIENT_DATA"),"features":list(FEATURES),"minimum_dates":MIN_DATES,
         "horizons":[],"holm_family_size":len(FEATURES)*len(HORIZONS)}
    betas={h:[] for h in HORIZONS}
    failed=[]
    for t,rows in sorted(groups.items()):
        a=np.asarray([r[1:] for r in rows],float)
        x=np.column_stack((np.ones(len(a)),a[:,:len(FEATURES)]))
        b=ols(x,a[:,len(FEATURES):])
        if b is None:failed.append(t);continue
        for j,h in enumerate(HORIZONS):betas[h].append({"feature_date":t,"entities":len(a),"coefficients":[float(v) for v in b[:,j]]})
    family=[]
    for h in HORIZONS:
        records=betas[h];dates=[r["feature_date"] for r in records]
        means=[mean_hac(dates,[r["coefficients"][i] for r in records],h,k) for i,k in enumerate(KEYS)]
        coeffs=[term(m,k) for m,k in zip(means,KEYS)]
        row={"weeks":h,"status":phase_status(means),"hac_lag":bandwidth(h),"valid_dates":len(records),
             "failed_dates":failed.copy(),"weekly_coefficients":records,"means":means}
        out["horizons"].append(row)
        family.extend(coeffs[1:])
    apply_family_holm(family)
    out["status"]=phase_status(out["horizons"])
    out["notes"]=["Equal-weight mean of weekly cross-sectional OLS coefficients with intercept; same origin and assets across horizons.",
                  "Targets compound consecutive future TWD proxy returns; no extrapolation. Bartlett HAC lag max(4,h-1), no calendar compression; normal asymptotic inference.",
                  "Holm across the nine predefined slope hypotheses, missing tests included as p=1. Not a factor risk-premium estimate from certified exposures."]
    return out

def panel_horizons(groups,sample):
    out={**envelope("1.4.6","INSUFFICIENT_DATA"),"features":list(FEATURES),"covariance":"DRISCOLL_KRAAY_BARTLETT",
         "horizons":[],"notes":["Same complete-case intersection for all horizons, fixed pooled/entity FE/two-way FE specifications.",
          "Driscoll–Kraay Bartlett bandwidth max(4,h-1) for overlapping targets and cross-sectional dependence; no inference across missing origin weeks.",
          "Unadjusted descriptive model coefficient tests; no p-value model selection or causal interpretation."]}
    for h in HORIZONS:
        row={"weeks":h,"status":"INSUFFICIENT_DATA","hac_lag":bandwidth(h),"models":[]}
        out["horizons"].append(row)
        if sample["entities"]<MIN_ENTITIES or sample["dates"]<MIN_DATES:continue
        from linearmodels.panel import PooledOLS,PanelOLS
        import warnings
        j=HORIZONS.index(h)
        records=[(r[0],pd.Timestamp(t),*r[1:1+len(FEATURES)],r[1+len(FEATURES)+j]) for t,rows in sorted(groups.items()) for r in rows]
        frame=pd.DataFrame(records,columns=["asset_id","origin",*FEATURES,"y"]).set_index(["asset_id","origin"]).sort_index()
        x=frame[list(FEATURES)].copy();x.insert(0,"const",1.)
        y=frame["y"]
        full=contiguous(sample["eligible_feature_dates"])
        for name in PANEL_MODELS:
            result={"name":name,"status":"FIT_FAILED","inference_status":"UNAVAILABLE","coefficients":[],"nobs":None,"r2":None}
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    model=PooledOLS(y,x) if name=="POOLED_OLS" else PanelOLS(y,x,entity_effects=True,time_effects=name=="TWO_WAY_FE",drop_absorbed=False)
                    fit=model.fit(cov_type="kernel",kernel="bartlett",bandwidth=bandwidth(h),debiased=True) if full else model.fit(cov_type="unadjusted")
                    if int(fit.nobs)!=len(frame) or list(fit.params.index)!=list(KEYS) or not np.isfinite(fit.params.to_numpy()).all():raise ValueError("SPEC_OR_SAMPLE_MISMATCH")
                    result.update(status="RESEARCH_ONLY",nobs=int(fit.nobs),r2=float(fit.rsquared) if finite(fit.rsquared) else None,
                                  coefficients=[coefficient(k,fit.params[k]) for k in KEYS],inference_status="NONCONTIGUOUS_ORIGINS" if not full else "INVALID_COVARIANCE")
                    if full:
                        cov=np.asarray(fit.cov.loc[list(KEYS),list(KEYS)],float);cov=(cov+cov.T)/2
                        if np.isfinite(cov).all():
                            eig=np.linalg.eigvalsh(cov);tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
                            if np.min(eig)>=-tol and np.all(np.diag(cov)>0):
                                result.update(inference_status="DESCRIPTIVE",coefficients=[coefficient(k,fit.params[k],s) for k,s in zip(KEYS,np.sqrt(np.diag(cov)))])
            except Exception:
                if result["status"]!="RESEARCH_ONLY":result["inference_status"]="FIT_OR_SAMPLE_FAILURE"
            row["models"].append(result)
        row["status"]=phase_status(row["models"])
    out["status"]=phase_status(out["horizons"])
    return out

def correlation(x,y):
    if np.ptp(x)<=1e-12 or np.ptp(y)<=1e-12:return None
    v=float(np.corrcoef(x,y)[0,1])
    return min(1.,max(-1.,v)) if finite(v) else None

def spread(x,y):
    """Equal-weight upper/lower quartile groups, include boundary ties.
    No arbitrary ticker tie-break or sign selection; overlapping groups blocked.
    """
    k=len(x)//4
    if k<2:return None,None,None
    ordered=np.sort(x);lo=ordered[k-1];hi=ordered[-k]
    if lo>=hi:return None,None,None
    low=x<=lo;high=x>=hi
    return float(np.mean(y[high])-np.mean(y[low])),int(low.sum()),int(high.sum())

def factor_power(groups,benchmarks):
    out={**envelope("1.4.7","INSUFFICIENT_DATA"),"features":list(FEATURES),"benchmarks":list(BENCHMARKS),
         "holm_family_size":len(HORIZONS)*len(FEATURES)*3,"horizons":[]}
    family=[]
    for j,h in enumerate(HORIZONS):
        row={"weeks":h,"status":"INSUFFICIENT_DATA","hac_lag":bandwidth(h),"factors":[]}
        out["horizons"].append(row)
        for i,k in enumerate(FEATURES):
            records=[]
            for t,rows in sorted(groups.items()):
                a=np.asarray([r[1:] for r in rows],float);x=a[:,i];y=a[:,len(FEATURES)+j]
                gross,nlo,nhi=spread(x,y)
                records.append({"feature_date":t,"entities":len(a),"ic":correlation(x,y),
                                "rank_ic":correlation(rankdata(x),rankdata(y)),"spread":gross,"low_count":nlo,"high_count":nhi})
            def average(field):
                valid=[r for r in records if r[field] is not None]
                return mean_hac([r["feature_date"] for r in valid],[r[field] for r in valid],h,field)
            ic=average("ic");rank=average("rank_ic");gross=average("spread")
            valid=[r for r in records if r["spread"] is not None]
            dates=[r["feature_date"] for r in valid]
            matched=[benchmarks[t][h] for t in dates]
            if not all(all(finite(v) for v in b) for b in matched):
                alpha={"status":"INSUFFICIENT_DATA","n":0,"hac_lag":bandwidth(h),"inference_status":"INCOMPLETE_BENCHMARK_MATCH","coefficients":[]}
            else:
                x=np.column_stack((np.ones(len(dates)),np.asarray(matched,float).reshape(-1,len(BENCHMARKS))))
                alpha=hac_ols(dates,x,[r["spread"] for r in valid],("alpha",*BENCHMARKS),h)
            row["factors"].append({"feature":k,"status":phase_status([ic,rank,gross,alpha]),"weekly":records,
                                   "ic":ic,"rank_ic":rank,"gross_spread":gross,"benchmark_alpha":alpha})
            family.extend([term(ic,"ic"),term(rank,"rank_ic"),term(alpha,"alpha")])
        row["status"]=phase_status(row["factors"])
    apply_family_holm(family)
    out["status"]=phase_status(out["horizons"])
    out["notes"]=["Pearson IC and Spearman average-tie rank IC on raw feature vs future compounded return; equal weight across weekly origins.",
                  "Gross upper-minus-lower quartile spread includes boundary ties without overlapping groups; no sign selection, trading, costs or short feasibility.",
                  "Descriptive alpha is intercept of spread on both TWD equity benchmark proxies at the same horizon, not verified multifactor or deployable alpha. Missing benchmark match blocks alpha.",
                  "HAC normal approximation and Holm across 27 fixed IC, rank IC and alpha hypotheses; unavailable tests count as p=1. Overlapping horizons are not independent."]
    return out

def build_panel_factor_research(panel,cross):
    validate_panel(panel)
    groups,benchmarks,sample=sample_grid(panel,cross)
    return {"revision":"1.4.7","research_only":True,"execution_permission":False,"forecast_permission":False,
            "horizons":list(HORIZONS),"features":list(FEATURES),"minimum_entities":MIN_ENTITIES,
            "minimum_dates":MIN_DATES,"minimum_entity_rows":MIN_ENTITY_ROWS,
            "sample":sample,"fama_macbeth":fama_macbeth(groups),"multi_horizon":panel_horizons(groups,sample),
            "factor_power":factor_power(groups,benchmarks),
            "notes":["Current-vintage static retrospective non-fund equity cohort, duplicate identities excluded.",
                     "Complete intersection of t features and every return t+1 through t+12, no gap fill; retrospective outcome availability is not historical eligibility.",
                     "No certified PIT, causal inference, production forecast, trade signal or optimizer input."]}

def validate_panel_factor_research(value,panel,cross):
    # Recompute all samples, coefficients, inference and fixed hypotheses.
    # These small regressions do not invoke cached model fits or external data.
    expected=build_panel_factor_research(panel,cross)
    if value!=expected:raise ValueError("Panel factor research contract mismatch")
    return True
