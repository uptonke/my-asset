"""1.4: fixed-spec retrospective panel association; no PIT or trading permission."""
from collections import Counter
import hashlib
import json
import math
import warnings
import numpy as np
import pandas as pd
from scipy.stats import chi2
from econometrics_panel import COLUMNS,validate_panel

FEATURES=("momentum_1m","momentum_3m","realized_vol_annual_26w")
MIN_ENTITIES=10
MIN_DATES=52
MIN_ENTITY_ROWS=26
MODELS=("POOLED_OLS","ENTITY_FE","RANDOM_EFFECTS","TWO_WAY_FE")

def finite(v):
    return float(v) if math.isfinite(float(v)) else None

def make_sample(panel,cross,features=FEATURES):
    ids={a["asset_id"] for a in panel["assets"] if a["kind"]=="asset"
        and a.get("bucket") in ("global_equity","taiwan_equity") and not a.get("fund")}
    ids &= {r["asset_id"] for r in cross["rows"] if not r["duplicate_identity"]}
    rows={ (r["asset_id"],r["timestamp"]):r for v in panel["rows"]
           for r in [dict(zip(COLUMNS,v))] if r["asset_id"] in ids }
    records=[]
    dates=panel["timestamps"]
    for aid in sorted(ids):
        for t,u in zip(dates,dates[1:]):
            if (pd.Timestamp(u)-pd.Timestamp(t)).days!=7:continue
            r=rows.get((aid,t));target=rows.get((aid,u))
            if r is None or target is None:continue
            values=[r[k] for k in features];y=target["twd_total_return_proxy"]
            if y is None or any(v is None for v in values):continue
            if not all(math.isfinite(float(v)) for v in [y,*values]) or y<=-1:continue
            records.append((aid,t,u,float(y),*[float(v) for v in values]))
    counts=Counter(r[0] for r in records)
    records=[r for r in records if counts[r[0]]>=MIN_ENTITY_ROWS]
    counts=Counter(r[0] for r in records)
    target_dates=sorted({r[2] for r in records})
    digest=hashlib.sha256(json.dumps(records,allow_nan=False,separators=(",",":")).encode()).hexdigest()
    sample={"candidate_entities":len(ids),"entities":len(counts),"dates":len(target_dates),
        "observations":len(records),"balanced":bool(counts and len(records)==len(counts)*len(target_dates)),
        "target_start":target_dates[0] if target_dates else None,"target_end":target_dates[-1] if target_dates else None,
        "entity_counts":dict(sorted(counts.items())),"sample_sha256":digest}
    frame=pd.DataFrame(records,columns=["asset_id","feature_date","target_date","y",*features])
    if len(frame):
        frame["target_date"]=pd.to_datetime(frame["target_date"])
        frame=frame.set_index(["asset_id","target_date"]).sort_index()
    return frame,sample

def hausman(fe,re):
    """Classical unadjusted covariance Hausman, slopes only. No pseudo-inverse."""
    d=np.asarray(fe.params.loc[list(FEATURES)]-re.params.loc[list(FEATURES)],float)
    cov=np.asarray(fe.cov.loc[list(FEATURES),list(FEATURES)]-re.cov.loc[list(FEATURES),list(FEATURES)],float)
    cov=(cov+cov.T)/2
    if not np.isfinite(cov).all() or not np.isfinite(d).all():return {"status":"INVALID_COVARIANCE"}
    eig=np.linalg.eigvalsh(cov)
    tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
    if np.min(eig)<=tol:return {"status":"SINGULAR_OR_INDEFINITE_COVARIANCE","minimum_eigenvalue":float(np.min(eig))}
    stat=float(d@np.linalg.solve(cov,d))
    if not math.isfinite(stat) or stat<0:return {"status":"INVALID_STATISTIC"}
    return {"status":"DESCRIPTIVE","statistic":stat,"df":len(FEATURES),"p_value":float(chi2.sf(stat,len(FEATURES))),
            "covariance":"CLASSICAL_UNADJUSTED","automatic_model_selection":False}

def fit_panel(frame,sample):
    from linearmodels.panel import PooledOLS,PanelOLS,RandomEffects
    x=frame[list(FEATURES)].copy();x.insert(0,"const",1.)
    y=frame["y"]
    constructors={"POOLED_OLS":lambda:PooledOLS(y,x),
        "ENTITY_FE":lambda:PanelOLS(y,x,entity_effects=True,drop_absorbed=False),
        "RANDOM_EFFECTS":lambda:RandomEffects(y,x),
        "TWO_WAY_FE":lambda:PanelOLS(y,x,entity_effects=True,time_effects=True,drop_absorbed=False)}
    rows=[];classic={}
    for name in MODELS:
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                model=constructors[name]()
                fit=model.fit(cov_type="clustered",cluster_entity=True,cluster_time=True,
                              debiased=True,group_debias=True)
                if fit.nobs!=sample["observations"] or set(fit.params.index)!=set(x.columns):
                    raise ValueError("COMMON_SAMPLE_OR_SPEC_MISMATCH")
                if not np.isfinite(fit.params.to_numpy()).all():raise ValueError("NONFINITE_COEFFICIENT")
                cov=np.asarray(fit.cov,float);cov=(cov+cov.T)/2
                inference="DESCRIPTIVE"
                if not np.isfinite(cov).all():inference="INVALID_CLUSTER_COVARIANCE"
                else:
                    eig=np.linalg.eigvalsh(cov)
                    tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
                    if np.min(eig)<-tol or np.any(np.diag(cov)<=0):inference="INVALID_CLUSTER_COVARIANCE"
                coeff=[]
                for k in x.columns:
                    coeff.append({"feature":k,"coefficient":float(fit.params[k]),
                        "cluster_se":finite(fit.std_errors[k]) if inference=="DESCRIPTIVE" else None,
                        "p_value":finite(fit.pvalues[k]) if inference=="DESCRIPTIVE" else None})
                rows.append({"name":name,"status":"RESEARCH_ONLY","inference_status":inference,
                    "nobs":int(fit.nobs),"r2_model":finite(fit.rsquared),"r2_within":finite(fit.rsquared_within),
                    "coefficients":coeff,"warnings":list(dict.fromkeys(str(w.message)[:160] for w in caught))[:6]})
                if name in ("ENTITY_FE","RANDOM_EFFECTS"):
                    try:
                        c=model.fit(cov_type="unadjusted")
                        if c.nobs==sample["observations"]:classic[name]=c
                    except Exception:
                        pass
        except Exception as exc:
            rows.append({"name":name,"status":"FIT_FAILED","reason":str(exc)[:160],"coefficients":[]})
    h={"status":"UNAVAILABLE"}
    if set(classic)=={"ENTITY_FE","RANDOM_EFFECTS"}:
        try:h=hausman(classic["ENTITY_FE"],classic["RANDOM_EFFECTS"])
        except (ValueError,np.linalg.LinAlgError,KeyError):h={"status":"INVALID_COVARIANCE"}
    return rows,h

def build_regression(panel,cross):
    validate_panel(panel)
    frame,sample=make_sample(panel,cross)
    out={"version":"1.4","research_only":True,"execution_permission":False,"forecast_permission":False,
         "status":"INSUFFICIENT_DATA","cohort":"STATIC_RETROSPECTIVE_EQUITY_NON_FUND",
         "target":"NEXT_WEEK_TWD_TOTAL_RETURN_PROXY","features":list(FEATURES),
         "covariance":"TWO_WAY_ENTITY_WEEK_CLUSTERED","minimum_entities":MIN_ENTITIES,
         "minimum_dates":MIN_DATES,"minimum_entity_rows":MIN_ENTITY_ROWS,
         "sample":sample,"models":[],"hausman":{"status":"UNAVAILABLE"},
         "notes":["Unbalanced complete cases, same rows across estimators, exact t to t+1 weekly alignment; retrospective sample selection.",
                  "Coefficients in decimal-return units; no valuation exposures, imputation, future forecasts or causal claims.",
                  "Cluster inference is asymptotic; few entity clusters, common factors and multiple comparisons limit inference.",
                  "Classical Hausman uses unadjusted FE/RE slope covariance difference, not clustered covariance; assumptions unverified. No automatic estimator selection."]}
    if sample["entities"]<MIN_ENTITIES or sample["dates"]<MIN_DATES:return out
    rows,h=fit_panel(frame,sample)
    out.update(models=rows,hausman=h,status="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows) else "FIT_FAILED")
    return out

def validate_regression(value,panel,cross):
    if any(value.get(k) is not v for k,v in (("research_only",True),("execution_permission",False),("forecast_permission",False))):
        raise ValueError("Unsafe panel permission")
    _,sample=make_sample(panel,cross)
    if value["sample"]!=sample:raise ValueError("Panel sample mismatch")
    if value["features"]!=list(FEATURES) or value["cohort"]!="STATIC_RETROSPECTIVE_EQUITY_NON_FUND" or value["target"]!="NEXT_WEEK_TWD_TOTAL_RETURN_PROXY" or value["covariance"]!="TWO_WAY_ENTITY_WEEK_CLUSTERED":
        raise ValueError("Panel specification mismatch")
    insufficient=sample["entities"]<MIN_ENTITIES or sample["dates"]<MIN_DATES
    if insufficient:
        if value["models"] or value["status"]!="INSUFFICIENT_DATA" or value["hausman"]["status"]!="UNAVAILABLE":raise ValueError("Blocked panel result")
        return True
    if [r["name"] for r in value["models"]]!=list(MODELS):raise ValueError("Panel candidates mismatch")
    for r in value["models"]:
        if r["status"]=="FIT_FAILED":
            if r["coefficients"]:raise ValueError("Failed panel coefficients")
            continue
        if r["status"]!="RESEARCH_ONLY" or r["nobs"]!=sample["observations"] or [c["feature"] for c in r["coefficients"]]!=["const",*FEATURES]:
            raise ValueError("Panel fitted sample mismatch")
        for c in r["coefficients"]:
            if not math.isfinite(c["coefficient"]):raise ValueError("Invalid panel coefficient")
            if r["inference_status"]!="DESCRIPTIVE" and (c["cluster_se"] is not None or c["p_value"] is not None):
                raise ValueError("Invalid cluster inference")
            if c["cluster_se"] is not None and (not math.isfinite(c["cluster_se"]) or c["cluster_se"]<=0):raise ValueError("Invalid cluster SE")
            if c["p_value"] is not None and not 0<=c["p_value"]<=1:raise ValueError("Invalid p-value")
    status="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in value["models"]) else "FIT_FAILED"
    if value["status"]!=status:raise ValueError("Panel status mismatch")
    h=value["hausman"]
    if h["status"]=="DESCRIPTIVE":
        if h["automatic_model_selection"] is not False or h["df"]!=len(FEATURES) or h["covariance"]!="CLASSICAL_UNADJUSTED" or not math.isfinite(h["statistic"]) or h["statistic"]<0 or not math.isclose(h["p_value"],float(chi2.sf(h["statistic"],h["df"])),rel_tol=1e-12,abs_tol=1e-15):
            raise ValueError("Invalid Hausman contract")
    return True
