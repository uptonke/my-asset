"""Same-cohort hybrid and shrinkage covariance comparisons; research only."""
from collections import Counter
import math
import numpy as np
from econometrics_historical_research import FLAGS
from econometrics_extended_cov_cash import _eligible_assets,_series
from econometrics_advanced_volatility import TRAIN,covariance_matrix,variance_metrics
from econometrics_volatility import baseline,positive
from econometrics_walkforward import valid_return

MIN_MATCHED=26
SHRINKAGES=(0.,.25,.5,1.)
NAMES=("EWMA","GARCH_NORMAL","GARCH_T","HYBRID_NORMAL_EWMA","HYBRID_T_EWMA")

def _cov_value(corr,vs,w):
    if not all(positive(v) for v in vs):return None
    try:
        m,eig,_=covariance_matrix(corr,vs);v=float(w@m@w)
        return {"variance_pp2":v,"min_eigenvalue":eig} if positive(v) else None
    except (ValueError,np.linalg.LinAlgError):return None

def _score(folds,names):
    def valid(f,n):return f["realized_pp2"] is not None and f["predictions"].get(n) is not None
    common=[f for f in folds if all(valid(f,n) for n in names)]
    rows=[]
    for n in names:
        own=[f for f in folds if valid(f,n)]
        def calc(fs):
            return variance_metrics([f["predictions"][n]["variance_pp2"] for f in fs],[f["realized_pp2"] for f in fs]) if len(fs)>=MIN_MATCHED else None
        rows.append({"name":n,"valid_targets":len(own),"full_target_metrics":calc(own) if len(own)==len(folds) else None,
                     "matched_metrics":calc(common),"matched_targets":len(common)})
    return {"names":list(names),"common_dates":[f["date"] for f in common],"rows":rows,
            "status":"RESEARCH_ONLY" if len(common)>=MIN_MATCHED else "INSUFFICIENT_MATCHED_TARGETS"}

def covariance_extensions(history,rolling):
    h={"version":"1.3.7.6",**FLAGS,"status":"UNAVAILABLE","minimum_matched_targets":MIN_MATCHED,"experiments":[],
       "notes":["Fixed ORIGINAL_MATCH cohort and 104 prior contiguous weekly returns. Reuse 1.3.7.4 fit records without re-estimation. Rejected GARCH component uses EWMA computed from same training window; no fallback for missing training returns or invalid matrices.",
                "Primary comparison EWMA vs both hybrids on identical valid dates; separate all-five comparison including pure GARCH. Minimum 26 matched targets; incomplete scheduled paths remain explicitly incomplete. Matched subset selected by valid realizations and forecasts, descriptive not full-period score."]}
    s={"version":"1.3.7.7",**FLAGS,"status":"UNAVAILABLE","minimum_matched_targets":MIN_MATCHED,"shrinkage_intensities":list(SHRINKAGES),"experiments":[],
       "notes":["Use same rolling cohort, EWMA marginal variances, fixed Pearson correlation shrunk toward identity at predeclared intensities 0/.25/.5/1. Also compare plain 104-week sample covariance; distinct marginal variance convention.",
                "No tuned intensity, eigenvalue clipping, PSD repair, missing-data fill or portfolio optimization. Same matched dates for loss; full-window metrics only when complete."]}
    p=history["panel"]
    if p is None:return h,s
    dates=p["timestamps"];values=_series(p,_eligible_assets(p))
    for x in rolling["experiments"]:
        ids=x["asset_ids"]
        if len(ids)<2 or not x["folds"]:continue
        w=np.ones(len(ids))/len(ids);hf=[];sf=[]
        for f in x["folds"]:
            d=f["date"];i=dates.index(d)
            hp={n:None for n in NAMES};sp={n:None for n in ("SAMPLE_COV",*(f"EWMA_SHRINK_{v:g}" for v in SHRINKAGES))}
            substitutions={};reason=None
            train=[values[a][i-TRAIN:i] for a in ids]
            if any(len(t)!=TRAIN or not all(valid_return(v) for v in t) for t in train):reason="INCOMPLETE_ROLLING_TRAIN"
            else:
                z=np.asarray(train,float)*100
                if np.any(np.std(z,axis=1)<=1e-12):reason="CONSTANT_TRAINING_SERIES"
                else:
                    corr=np.corrcoef(z)
                    try:covariance_matrix(corr,np.ones(len(ids)))
                    except (ValueError,np.linalg.LinAlgError):reason="INVALID_CORRELATION"
                    if reason is None:
                        ew=[baseline(t,"EWMA") for t in z]
                        hp["EWMA"]=_cov_value(corr,ew,w)
                        for n in ("GARCH_NORMAL","GARCH_T"):
                            rs=f["fit_records"].get(n)
                            if rs is None:continue
                            raw=[rs[a]["variance_pp2"] for a in ids]
                            bad=[a for a,v in zip(ids,raw) if not positive(v)]
                            hybrid="HYBRID_NORMAL_EWMA" if n=="GARCH_NORMAL" else "HYBRID_T_EWMA"
                            hp[n]=_cov_value(corr,raw,w)
                            hp[hybrid]=_cov_value(corr,[v if positive(v) else e for v,e in zip(raw,ew)],w)
                            substitutions[hybrid]=bad
                        for intensity in SHRINKAGES:
                            shrunk=(1-intensity)*corr+intensity*np.eye(len(ids))
                            sp[f"EWMA_SHRINK_{intensity:g}"]=_cov_value(shrunk,ew,w)
                        sample=np.cov(z,ddof=1)
                        sd=np.diag(sample)
                        sp["SAMPLE_COV"]=_cov_value(corr,sd,w)
            if x["name"]=="ORIGINAL_MATCH":
                hf.append({"date":d,"realized_pp2":f["realized_pp2"],"predictions":hp,"fallback_assets":substitutions,"reason":reason})
            sf.append({"date":d,"realized_pp2":f["realized_pp2"],"predictions":sp,"reason":reason})
        if hf:
            primary=_score(hf,("EWMA","HYBRID_NORMAL_EWMA","HYBRID_T_EWMA"))
            all_models=_score(hf,NAMES)
            h["experiments"].append({"name":x["name"],"asset_ids":ids,"scheduled_targets":x["scheduled_targets"],"folds":hf,
                "fallback_asset_weeks":dict(Counter({n:sum(len(f["fallback_assets"].get(n,[])) for f in hf) for n in NAMES[3:]})),
                "primary":primary,"all_models":all_models})
        s["experiments"].append({"name":x["name"],"asset_ids":ids,"scheduled_targets":x["scheduled_targets"],"folds":sf,
            "comparison":_score(sf,tuple(sf[0]["predictions"]))})
    h["status"]="RESEARCH_ONLY" if any(e["primary"]["status"]=="RESEARCH_ONLY" for e in h["experiments"]) else "PARTIAL"
    s["status"]="RESEARCH_ONLY" if any(e["comparison"]["status"]=="RESEARCH_ONLY" for e in s["experiments"]) else "PARTIAL"
    return h,s
