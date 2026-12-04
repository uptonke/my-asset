"""Retrospective chronological panel validation, phases 1.5.4–1.5.6.

No historical vintage or universe certification. Origin-time forecasts are
formed before label availability is consulted; all fit labels mature before
the fit origin with a one-week maturity lag. No future time FE extrapolation.
"""
from collections import Counter,defaultdict
from hashlib import sha256
import json
import math
import numpy as np
from scipy.stats import norm,rankdata
from econometrics_panel import COLUMNS,validate_panel
from econometrics_panel_regression import FEATURES,MIN_ENTITIES,MIN_DATES,MIN_ENTITY_ROWS
from econometrics_panel_factor import HORIZONS,compound,finite,ols,correlation,bandwidth,contiguous,apply_family_holm
from econometrics_research_extensions import envelope

MODELS=("ZERO","TRAIN_MEAN","POOLED_OLS","ENTITY_FE","FAMA_MACBETH")
PROTOCOLS=("FIXED_HOLDOUT","PURGED_EXPANDING")
HOLDOUT=26
WALK=52
BLOCK=4
MATURITY_LAG=1
MIN_TEST_DATES=26
MIN_REGIME_DATES=12
REGIME_WEEKS=26
VOL_THRESHOLD=.20
REGIMES=("UP_LOW_VOL","UP_HIGH_VOL","DOWN_LOW_VOL","DOWN_HIGH_VOL","UNKNOWN")
MAX_H=max(HORIZONS)

def panel_inputs(panel,cross):
    ids=sorted({a["asset_id"] for a in panel["assets"] if a["kind"]=="asset"
        and a.get("bucket") in ("global_equity","taiwan_equity") and not a.get("fund")}
        & {r["asset_id"] for r in cross["rows"] if not r["duplicate_identity"]})
    by=defaultdict(dict)
    for values in panel["rows"]:
        r=dict(zip(COLUMNS,values));by[r["asset_id"]][r["timestamp"]]=r
    dates=panel["timestamps"]
    features=[];labels=[];regimes=[]
    for i,t in enumerate(dates):
        # These features and eligibility do not consult future returns.
        x={}
        for aid in ids:
            v=[by[aid].get(t,{}).get(k) for k in FEATURES]
            if all(finite(z) for z in v):x[aid]=tuple(float(z) for z in v)
        features.append(x)
        target={}
        if i+MAX_H<len(dates) and contiguous(dates[i:i+MAX_H+1]):
            for aid in ids:
                path=[by[aid].get(d,{}).get("twd_total_return_proxy") for d in dates[i+1:i+MAX_H+1]]
                y=tuple(compound(path[:h]) for h in HORIZONS)
                if all(z is not None for z in y):target[aid]=y
        labels.append(target)
        # Only benchmark returns through origin t, with no full-sample quantile.
        window=dates[max(0,i-REGIME_WEEKS+1):i+1]
        path=[by["benchmark:global_equity"].get(d,{}).get("twd_total_return_proxy") for d in window]
        trend=compound(path) if len(window)==REGIME_WEEKS and contiguous(window) else None
        vol=float(np.std(path,ddof=1)*math.sqrt(52)) if trend is not None else None
        label="UNKNOWN" if trend is None or not finite(vol) else ("UP" if trend>=0 else "DOWN")+("_HIGH_VOL" if vol>=VOL_THRESHOLD else "_LOW_VOL")
        regimes.append({"name":label,"trailing_return":trend,"annualized_volatility":vol if finite(vol) else None})
    return ids,dates,features,labels,regimes

def training_rows(features,labels,fit_i):
    # All horizons share a maturity cutoff: i+12 <= fit_i-1.
    end=fit_i-MAX_H-MATURITY_LAG
    records=[(i,aid,*x,*labels[i][aid]) for i in range(max(0,end+1))
             for aid,x in sorted(features[i].items()) if aid in labels[i]]
    counts=Counter(r[1] for r in records)
    eligible={aid for aid,n in counts.items() if n>=MIN_ENTITY_ROWS}
    # Iterate the two coverage rules to a stable training-only intersection.
    while True:
        selected=[r for r in records if r[1] in eligible]
        breadth=Counter(r[0] for r in selected)
        selected=[r for r in selected if breadth[r[0]]>=MIN_ENTITIES]
        counts=Counter(r[1] for r in selected)
        new={aid for aid,n in counts.items() if n>=MIN_ENTITY_ROWS}
        if new==eligible:return selected,sorted(new),end
        eligible=new

def fit_models(records,eligible,feature_indices=None):
    n=len(records);origins=sorted({r[0] for r in records})
    if len(eligible)<MIN_ENTITIES or len(origins)<MIN_DATES:return None
    a=np.asarray([r[2:] for r in records],float)
    x=a[:,:len(FEATURES)];y=a[:,len(FEATURES):]
    if feature_indices is not None:x=x[:,list(feature_indices)]
    # All preprocessing is trained on the same matured sample.
    design=np.column_stack((np.ones(n),x))
    pooled=ols(design,y)
    codes=np.array([eligible.index(r[1]) for r in records])
    xmean=np.array([x[codes==j].mean(axis=0) for j in range(len(eligible))])
    ymean=np.array([y[codes==j].mean(axis=0) for j in range(len(eligible))])
    within=ols(x-xmean[codes],y-ymean[codes])
    effects=ymean-xmean@within if within is not None else None
    beta=[]
    origin_codes=np.array([r[0] for r in records])
    for t in origins:
        mask=origin_codes==t
        b=ols(design[mask],y[mask])
        if b is not None:beta.append(b)
    fmb=np.mean(beta,axis=0) if len(beta)>=MIN_DATES else None
    return {"mean":y.mean(axis=0),"pooled":pooled,"within":within,"effects":effects,"fmb":fmb,"fmb_dates":len(beta)}

def model_params(fit,eligible):
    if fit is None:return []
    def arr(v):return v.tolist() if v is not None else None
    return [{"name":"ZERO","status":"RESEARCH_ONLY","coefficients":[0.]*len(HORIZONS)},
        {"name":"TRAIN_MEAN","status":"RESEARCH_ONLY","coefficients":arr(fit["mean"])},
        {"name":"POOLED_OLS","status":"RESEARCH_ONLY" if fit["pooled"] is not None else "FIT_FAILED","coefficients":arr(fit["pooled"])},
        {"name":"ENTITY_FE","status":"RESEARCH_ONLY" if fit["within"] is not None else "FIT_FAILED","coefficients":arr(fit["within"]),
         "entity_intercepts":{a:arr(v) for a,v in zip(eligible,fit["effects"])} if fit["effects"] is not None else {}},
        {"name":"FAMA_MACBETH","status":"RESEARCH_ONLY" if fit["fmb"] is not None else "FIT_FAILED","coefficients":arr(fit["fmb"]),"valid_train_dates":fit["fmb_dates"]}]

def predictions(fit,eligible,aid,values,feature_indices=None):
    x=np.asarray(values,float)
    if feature_indices is not None:x=x[list(feature_indices)]
    z=np.r_[1.,x]
    def arr(v):return [float(q) if finite(q) else None for q in v] if v is not None else [None]*len(HORIZONS)
    return [arr(np.zeros(len(HORIZONS))),arr(fit["mean"]),arr(z@fit["pooled"] if fit["pooled"] is not None else None),
            arr(x@fit["within"]+fit["effects"][eligible.index(aid)] if fit["within"] is not None else None),
            arr(z@fit["fmb"] if fit["fmb"] is not None else None)]

def run_protocol(name,dates,features,labels,regimes,*,count_override=None):
    count=count_override if count_override is not None else HOLDOUT if name=="FIXED_HOLDOUT" else WALK
    end=max(0,len(dates)-MAX_H);start=max(0,end-count)
    size=count if name=="FIXED_HOLDOUT" else BLOCK
    folds=[]
    for i in range(start,end,size):
        records,eligible,cutoff=training_rows(features,labels,i)
        train_dates=sorted({r[0] for r in records})
        fit=fit_models(records,eligible)
        fold={"fit_origin":dates[i],"test_start":dates[i],"test_end":dates[min(end,i+size)-1],
              "train_start":dates[train_dates[0]] if train_dates else None,"train_end":dates[train_dates[-1]] if train_dates else None,
              "last_train_label_end":dates[train_dates[-1]+MAX_H] if train_dates else None,
              "label_cutoff":dates[i-MATURITY_LAG] if i>=MATURITY_LAG else None,
              "max_train_origin":dates[cutoff] if cutoff>=0 else None,
              "purged_origin_count":max(0,min(i,MAX_H+MATURITY_LAG-1)),
              "train_dates":len(train_dates),"train_rows":len(records),"train_entities":eligible,
              "sample_sha256":sha256(json.dumps(records,allow_nan=False,separators=(",",":")).encode()).hexdigest(),
              "status":"RESEARCH_ONLY" if fit is not None else "INSUFFICIENT_DATA","models":model_params(fit,eligible),"origins":[]}
        for t in range(i,min(end,i+size)):
            candidates=[a for a in eligible if a in features[t]] if fit is not None else []
            # Freeze predictions for all feature-eligible entities before matching labels.
            predicted=[(a,predictions(fit,eligible,a,features[t][a])) for a in candidates]
            rows=[{"asset_id":a,"predictions":p,"actual":list(labels[t][a]) if a in labels[t] else None} for a,p in predicted]
            fold["origins"].append({"feature_date":dates[t],"target_dates":[dates[t+h] for h in HORIZONS],
                "regime":regimes[t],"feature_entities":len(features[t]),"predicted_entities":len(rows),
                "matched_entities":sum(r["actual"] is not None and all(v is not None for p in r["predictions"] for v in p) for r in rows),
                "rows":rows})
        folds.append(fold)
    return folds,dates[start:end]

def mean_loss_test(dates,values,h):
    """Equal-origin paired loss differential, calendar-safe Bartlett HAC."""
    n=len(values);lag=bandwidth(h)
    out={"feature":"LOSS_IMPROVEMENT","n":n,"hac_lag":lag,"coefficient":float(np.mean(values)) if n else None,
         "se":None,"statistic":None,"p_value":None,"inference_status":"INSUFFICIENT_DATA"}
    if n<MIN_TEST_DATES:return out
    if not contiguous(dates):
        out["inference_status"]="NONCONTIGUOUS_ORIGINS";return out
    e=np.asarray(values,float)-out["coefficient"]
    v=float(e@e)
    for l in range(1,lag+1):v+=2*(1-l/(lag+1))*float(e[l:]@e[:-l])
    v/=n*n
    if not finite(v) or v<=0:
        out["inference_status"]="INVALID_HAC_VARIANCE";return out
    se=math.sqrt(v);z=out["coefficient"]/se
    if not finite(z):
        out["inference_status"]="INVALID_HAC_VARIANCE";return out
    out.update(se=se,statistic=z,p_value=float(2*norm.sf(abs(z))),inference_status="DESCRIPTIVE")
    return out

def aggregate(origins,minimum=MIN_TEST_DATES,with_tests=True):
    """Common realized labels AND successful forecasts for all horizons/models.
    Coverage/failures remain visible; no score on under-breadth origins.
    """
    by_h=[]
    for j,h in enumerate(HORIZONS):
        weeks=[]
        for o in origins:
            rows=[r for r in o["rows"] if r["actual"] is not None and all(v is not None for p in r["predictions"] for v in p)]
            if len(rows)<MIN_ENTITIES:continue
            y=np.asarray([r["actual"][j] for r in rows],float)
            p=np.asarray([[m[j] for m in r["predictions"]] for r in rows],float)
            err=p-y[:,None]
            mse=np.mean(err**2,axis=0);mae=np.mean(np.abs(err),axis=0)
            if not np.isfinite(mse).all() or not np.isfinite(mae).all():continue
            weeks.append({"date":o["feature_date"],"n":len(rows),"mse":mse.tolist(),"mae":mae.tolist(),
                          "ic":[correlation(p[:,k],y) for k in range(len(MODELS))],
                          "rank_ic":[correlation(rankdata(p[:,k]),rankdata(y)) for k in range(len(MODELS))]})
        n=len(weeks);scores=[];tests=[]
        for k,name in enumerate(MODELS):
            score={"name":name,"mse":None,"rmse":None,"mae":None,"oos_r2_vs_train_mean":None,"ic":None,"rank_ic":None,"ic_dates":0,"rank_ic_dates":0}
            if n>=minimum:
                m=float(np.mean([w["mse"][k] for w in weeks]));base=float(np.mean([w["mse"][1] for w in weeks]))
                score.update(mse=m,rmse=math.sqrt(m),mae=float(np.mean([w["mae"][k] for w in weeks])),
                             oos_r2_vs_train_mean=1-m/base if base>0 else None)
                for field in ("ic","rank_ic"):
                    vals=[w[field][k] for w in weeks if w[field][k] is not None]
                    score[field+"_dates"]=len(vals)
                    if len(vals)>=minimum:score[field]=float(np.mean(vals))
            scores.append(score)
            if with_tests and k>=2:
                test=mean_loss_test([w["date"] for w in weeks],[w["mse"][1]-w["mse"][k] for w in weeks],h)
                tests.append({"model":name,**test})
        by_h.append({"weeks":h,"status":"RESEARCH_ONLY" if n>=minimum else "INSUFFICIENT_DATA","scheduled_origins":len(origins),
                     "matched_origins":n,"matched_observations":sum(w["n"] for w in weeks),"scores":scores,"loss_tests":tests})
    return by_h

def build_panel_oos(panel,cross):
    validate_panel(panel)
    ids,dates,features,labels,regimes=panel_inputs(panel,cross)
    result={"revision":"1.5.6","research_only":True,"execution_permission":False,"forecast_permission":False,
            "features":list(FEATURES),"horizons":list(HORIZONS),"models":list(MODELS),"candidate_entities":len(ids),
            "minimum_train_dates":MIN_DATES,"minimum_entity_rows":MIN_ENTITY_ROWS,"minimum_cross_section":MIN_ENTITIES,
            "maturity_lag_weeks":MATURITY_LAG,"common_label_horizon":MAX_H,"minimum_test_dates":MIN_TEST_DATES}
    sections=[];family=[]
    for phase,name in zip(("1.5.4","1.5.5"),PROTOCOLS):
        folds,targets=run_protocol(name,dates,features,labels,regimes)
        origins=[o for f in folds for o in f["origins"]]
        scores=aggregate(origins)
        for h in scores:family.extend(h["loss_tests"])
        status="RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in scores) else "INSUFFICIENT_DATA"
        section={**envelope(phase,status),"protocol":name,"target_origins":targets,"folds":folds,"horizons":scores,
                 "scheduled_folds":len(folds),"valid_folds":sum(f["status"]=="RESEARCH_ONLY" and all(m["status"]=="RESEARCH_ONLY" for m in f["models"]) for f in folds)}
        sections.append(section)
    apply_family_holm(family)
    hold,walk=sections
    result.update(holdout=hold,walkforward=walk,holm_family_size=len(PROTOCOLS)*len(HORIZONS)*3)
    origins=[o for f in walk["folds"] for o in f["origins"]]
    groups=[]
    for name in REGIMES:
        selected=[o for o in origins if o["regime"]["name"]==name]
        scores=aggregate(selected,MIN_REGIME_DATES,with_tests=False) if name!="UNKNOWN" else []
        groups.append({"name":name,"scheduled_origins":len(selected),"horizons":scores,
            "status":"UNCLASSIFIED" if name=="UNKNOWN" else "RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in scores) else "INSUFFICIENT_DATA"})
    result["regime"]={**envelope("1.5.6","RESEARCH_ONLY" if any(g["status"]=="RESEARCH_ONLY" for g in groups) else "INSUFFICIENT_DATA"),
                      "benchmark":"benchmark:global_equity","trailing_weeks":REGIME_WEEKS,"annualized_vol_threshold":VOL_THRESHOLD,
                      "minimum_dates":MIN_REGIME_DATES,"groups":groups}
    result["notes"]=["Retrospective current-vintage, static equity universe; not certified PIT or untouched OOS. No use of 1.4.7 future-outcome cohort filter.",
        "Latest 26 mature origins fixed holdout; latest 52 mature origins expanding 4-week blocks. Holdout overlaps walk-forward and earlier research; not independent.",
        "Common 12-week label maturity plus one-week lag before each fit; prior test labels may enter later expanding fits only once matured. No future-training split or post-test embargo needed.",
        "Features and entity eligibility from training and current origin only. Predictions retained even if future labels missing; metrics use common complete matched labels and predictions, coverage disclosed.",
        "Entity FE uses only estimated training entity intercepts; no future time FE. Linear forecasts not clipped or used for trading.",
        "Weekly equal-weight MSE/MAE and R2 vs training mean, Pearson/Spearman prediction IC. Paired loss tests Bartlett HAC 4/4/11, at least 26 contiguous matched origins; Holm across 18 fixed tests.",
        "Regime defined from trailing 26 global benchmark returns at origin, sign of compounded return and fixed 20% annual volatility. Descriptive subsets of existing forecasts, no regime fitting, no p-values, no tuning.",
        "No cost-aware strategy, certified alpha, execution, forecast permission or optimizer integration."]
    return result

def validate_panel_oos(value,panel,cross):
    if value!=build_panel_oos(panel,cross):raise ValueError("Panel OOS research contract mismatch")
    return True
