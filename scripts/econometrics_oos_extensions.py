"""Post-hoc OOS diagnostics (1.5.6.1–1.5.9), never model promotion."""
from collections import Counter
from hashlib import sha256
import json
import math
import numpy as np
import pandas as pd
from scipy.stats import rankdata,chi2
from econometrics_panel import COLUMNS
from econometrics_panel_factor import HORIZONS,finite,compound,ols,correlation,bandwidth,contiguous,apply_family_holm
from econometrics_panel_oos import (FEATURES,MODELS,REGIMES,REGIME_WEEKS,MIN_REGIME_DATES,
    MIN_TEST_DATES,MIN_ENTITIES,MAX_H,MATURITY_LAG,panel_inputs,training_rows,
    fit_models,model_params,predictions,mean_loss_test)
from econometrics_research_extensions import envelope

CANDIDATES=MODELS[2:]
SPECS=("FULL",*("WITHOUT_"+k for k in FEATURES))
BENCHMARK="benchmark:global_equity"
MIN_BREAK_DATES=26

def origins(oos):
    return [o for f in oos["walkforward"]["folds"] for o in f["origins"]]

def regime_audit(panel,oos,alignment):
    dates=panel["timestamps"];index={d:i for i,d in enumerate(dates)}
    meta=next((a for a in panel["assets"] if a["asset_id"]==BENCHMARK),None)
    rows={r["timestamp"]:r for v in panel["rows"] for r in [dict(zip(COLUMNS,v))] if r["asset_id"]==BENCHMARK}
    good=lambda v:finite(v) and v>-1
    streak=longest=0
    for d in dates:
        streak=streak+1 if good(rows.get(d,{}).get("twd_total_return_proxy")) else 0
        longest=max(longest,streak)
    audits=[]
    for o in origins(oos):
        t=o["feature_date"];i=index[t];window=dates[max(0,i-REGIME_WEEKS+1):i+1]
        missing=[]
        for d in window:
            r=rows.get(d,{})
            if not good(r.get("twd_total_return_proxy")):
                missing.append({"date":d,"reason":"ROW_ABSENT" if not r else "RETURN_MISSING_OR_INVALID",
                                "quality":r.get("quality"),"panel_reason":r.get("reason")})
        name=o["regime"]["name"]
        reason=("BENCHMARK_ABSENT" if meta is None else "WINDOW_TOO_SHORT" if len(window)<REGIME_WEEKS
                else "BENCHMARK_RETURN_GAP" if missing else "IRREGULAR_WINDOW" if not contiguous(window)
                else "NUMERIC_CLASSIFICATION_FAILURE") if name=="UNKNOWN" else "CLASSIFIED"
        audits.append({"date":t,"regime":name,"reason":reason,"window_start":window[0] if window else None,
                       "window_weeks":len(window),"valid_weeks":len(window)-len(missing),
                       "matched_entities":o["matched_entities"],"missing":missing})
    counts=dict(Counter(r["reason"] for r in audits))
    groups=[{"name":g,"origins":sum(r["regime"]==g for r in audits),
             "scorable_origins":sum(r["regime"]==g and r["matched_entities"]>=MIN_ENTITIES for r in audits)} for g in REGIMES]
    return {**envelope("1.5.6.1"),"benchmark":BENCHMARK,"benchmark_present":meta is not None,
            "benchmark_ticker":meta.get("ticker") if meta else None,
            "alignment":next((r for r in alignment["rows"] if r["bucket"]=="global_equity"),None),
            "panel_weeks":len(dates),"valid_return_weeks":sum(good(rows.get(d,{}).get("twd_total_return_proxy")) for d in dates),
            "longest_contiguous_return_weeks":longest,"scheduled_origins":len(audits),
            "classified_origins":counts.get("CLASSIFIED",0),"reason_counts":counts,"groups":groups,
            "minimum_regime_dates":MIN_REGIME_DATES,"origins":audits,
            "notes":["Audit only. No substitute benchmark, interpolation, relaxed window or reduced threshold. Missing panel reasons retained privately."]}

def test_mean(dates,values,h,label):
    return {**mean_loss_test(dates,values,h),"feature":label}

def metrics(weeks,key,minimum=MIN_TEST_DATES):
    valid=[w[key] for w in weeks if w[key] is not None]
    return {"n":len(valid),"mean":float(np.mean(valid)) if len(valid)>=minimum else None}

def ablation(panel,cross,oos):
    _,dates,features,labels,_=panel_inputs(panel,cross)
    index={d:i for i,d in enumerate(dates)}
    folds=[];weekly=[]
    for f in oos["walkforward"]["folds"]:
        i=index[f["fit_origin"]];records,eligible,_=training_rows(features,labels,i)
        if sha256(json.dumps(records,allow_nan=False,separators=(",",":")).encode()).hexdigest()!=f["sample_sha256"] or eligible!=f["train_entities"]:
            raise ValueError("Ablation training sample mismatch")
        indices=[tuple(k for k in range(len(FEATURES)) if k!=j) for j in range(len(FEATURES))]
        fits=[fit_models(records,eligible,ix) for ix in indices]
        folds.append({"fit_origin":f["fit_origin"],"train_rows":len(records),"train_dates":f["train_dates"],
                      "sample_sha256":f["sample_sha256"],"variants":[{"name":name,"features":[FEATURES[k] for k in ix],
                      "models":model_params(fit,eligible)} for name,ix,fit in zip(SPECS[1:],indices,fits)]})
        for o in f["origins"]:
            t=index[o["feature_date"]]
            # Form every reduced prediction before consulting any realized label.
            predicted=[]
            for row in o["rows"]:
                a=row["asset_id"]
                reduced=[predictions(fit,eligible,a,features[t][a],ix)[2:] if fit is not None else
                         [[None]*len(HORIZONS) for _ in CANDIDATES] for ix,fit in zip(indices,fits)]
                predicted.append((row,[row["predictions"][2:],*reduced]))
            matched=[(r,p) for r,p in predicted if r["actual"] is not None
                     and all(finite(v) for model in r["predictions"] for v in model)
                     and all(finite(v) for spec in p for model in spec for v in model)]
            w={"date":o["feature_date"],"predicted_entities":len(predicted),"matched_entities":len(matched),"horizons":[]}
            if len(matched)>=MIN_ENTITIES:
                y=np.asarray([r["actual"] for r,_ in matched],float)
                baseline=np.asarray([r["predictions"][1] for r,_ in matched],float)
                p=np.asarray([p for _,p in matched],float) # entity/spec/model/horizon
                for j,h in enumerate(HORIZONS):
                    err=p[:,:,:,j]-y[:,j,None,None]
                    mse=np.mean(err**2,axis=0)
                    base=float(np.mean((baseline[:,j]-y[:,j])**2))
                    rank=np.array([[correlation(rankdata(p[:,s,m,j]),rankdata(y[:,j]))
                                    for m in range(len(CANDIDATES))] for s in range(len(SPECS))],dtype=object)
                    if np.isfinite(mse).all() and finite(base):
                        w["horizons"].append({"weeks":h,"baseline_mse":base,"mse":mse.tolist(),"rank_ic":rank.tolist()})
            if len(w["horizons"])!=len(HORIZONS):w["horizons"]=[]
            weekly.append(w)
    results=[];family=[]
    for j,h in enumerate(HORIZONS):
        valid=[w for w in weekly if w["horizons"]];n=len(valid);models=[]
        for m,name in enumerate(CANDIDATES):
            variants=[]
            for s,spec in enumerate(SPECS):
                mse=float(np.mean([w["horizons"][j]["mse"][s][m] for w in valid])) if n>=MIN_TEST_DATES else None
                base=float(np.mean([w["horizons"][j]["baseline_mse"] for w in valid])) if mse is not None else None
                ranks=[w["horizons"][j]["rank_ic"][s][m] for w in valid if w["horizons"][j]["rank_ic"][s][m] is not None]
                test=None
                if s:
                    test=test_mean([w["date"] for w in valid],[w["horizons"][j]["mse"][s][m]-w["horizons"][j]["mse"][0][m] for w in valid],h,"REMOVAL_MSE_MINUS_FULL")
                    family.append(test)
                variants.append({"name":spec,"mse":mse,"rmse":math.sqrt(mse) if mse is not None else None,
                                 "oos_r2_vs_train_mean":1-mse/base if mse is not None and base>0 else None,
                                 "rank_ic":float(np.mean(ranks)) if len(ranks)>=MIN_TEST_DATES else None,"rank_ic_dates":len(ranks),"test":test})
            models.append({"name":name,"variants":variants})
        results.append({"weeks":h,"status":"RESEARCH_ONLY" if n>=MIN_TEST_DATES else "INSUFFICIENT_DATA","matched_origins":n,
                        "matched_observations":sum(w["matched_entities"] for w in valid),"models":models})
    apply_family_holm(family)
    return {**envelope("1.5.7","RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in results) else "INSUFFICIENT_DATA"),
            "specifications":list(SPECS),"holm_family_size":27,"folds":folds,"weekly":weekly,"horizons":results,
            "notes":["Same training rows, dates, labels and eligibility as 1.5.5; all three leave-one-feature-out fits and full fit share the scored intersection across models and horizons.",
                     "Positive removal MSE minus full MSE means the removed feature helped; negative means removal helped. Holm across 27 fixed comparisons. Post-hoc diagnostics, not independent evidence or feature selection."]}

def sort_members(x,ids):
    k=len(x)//4
    if k<2:return None,None
    values=sorted(x);lo=values[k-1];hi=values[-k]
    if lo>=hi:return None,None
    return [a for a,v in zip(ids,x) if v<=lo],[a for a,v in zip(ids,x) if v>=hi]

def ranking(oos):
    weekly=[]
    for o in origins(oos):
        # Common forecast-only universe; never choose groups on realized availability.
        candidates=[r for r in o["rows"] if all(finite(v) for model in r["predictions"] for v in model)]
        matched=[r for r in candidates if r["actual"] is not None]
        ids=[r["asset_id"] for r in candidates];actual={r["asset_id"]:r["actual"] for r in candidates}
        w={"date":o["feature_date"],"predicted_entities":len(candidates),"matched_entities":len(matched),"horizons":[]}
        for j,h in enumerate(HORIZONS):
            models=[]
            for m,name in enumerate(CANDIDATES,2):
                ic=rank=None
                if len(matched)>=MIN_ENTITIES:
                    y=np.array([r["actual"][j] for r in matched]);p=np.array([r["predictions"][m][j] for r in matched])
                    ic=correlation(p,y);rank=correlation(rankdata(p),rankdata(y))
                low,high=sort_members([r["predictions"][m][j] for r in candidates],ids) if len(candidates)>=MIN_ENTITIES else (None,None)
                gross=None
                reason="INSUFFICIENT_PREDICTIONS" if len(candidates)<MIN_ENTITIES else "TIED_GROUPS" if low is None else "MISSING_GROUP_LABEL" if any(actual[a] is None for a in low+high) else "OK"
                if reason=="OK":gross=float(np.mean([actual[a][j] for a in high])-np.mean([actual[a][j] for a in low]))
                models.append({"name":name,"ic":ic,"rank_ic":rank,"spread":gross,"reason":reason,
                               "low_ids":low or [],"high_ids":high or []})
            w["horizons"].append({"weeks":h,"models":models})
        weekly.append(w)
    family=[];results=[]
    for j,h in enumerate(HORIZONS):
        models=[]
        for m,name in enumerate(CANDIDATES):
            estimates={}
            for field in ("ic","rank_ic","spread"):
                # Pair all models at this horizon for each statistic.
                valid=[w for w in weekly if all(r[field] is not None for r in w["horizons"][j]["models"])]
                test=test_mean([w["date"] for w in valid],[w["horizons"][j]["models"][m][field] for w in valid],h,field.upper())
                family.append(test)
                # Fixed origin offset zero, not a favorable non-overlapping subsequence.
                stride=[w["horizons"][j]["models"][m][field] for i,w in enumerate(weekly) if i%h==0 and w in valid]
                estimates[field]={"n":test["n"],"mean":test["coefficient"] if test["n"]>=MIN_TEST_DATES else None,
                                  "test":test,"nonoverlap_n":len(stride),"nonoverlap_mean":float(np.mean(stride)) if stride else None}
            models.append({"name":name,**estimates})
        results.append({"weeks":h,"models":models,"status":"RESEARCH_ONLY" if any(m["rank_ic"]["mean"] is not None or m["spread"]["mean"] is not None for m in models) else "INSUFFICIENT_DATA"})
    apply_family_holm(family)
    return {**envelope("1.5.8","RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in results) else "INSUFFICIENT_DATA"),
            "holm_family_size":27,"weekly":weekly,"horizons":results,
            "notes":["Prediction Pearson IC and Spearman IC use common observed rows. Upper/lower quartile groups formed before labels; ties included, overlapping groups blocked, missing selected labels block spread without substitution.",
                     "Each statistic uses common origin dates across the three models at the horizon. HAC and Holm across 27 tests. Fixed non-overlapping offset-zero sensitivity is descriptive, even if very small.",
                     "Gross spread is not alpha, realized strategy P&L, or cost-aware backtest; no sign reversal, trade recommendation or model selection."]}

def break_test(dates,records,h):
    j=HORIZONS.index(h)
    unique=sorted({r[0] for r in records})
    out={"weeks":h,"status":"INSUFFICIENT_DATA","split_date":None,"early_dates":0,"late_dates":0,
         "purged_dates":0,"early_mean":None,"late_mean":None,"difference":None,"statistic":None,
         "df":len(FEATURES),"p_value":None,"hac_lag":bandwidth(h)}
    if not unique:return out
    split=(unique[0]+unique[-1]+1)//2
    out["split_date"]=dates[split]
    early=[i for i in unique if i+MAX_H<=split-MATURITY_LAG]
    late=[i for i in unique if i>=split]
    out["purged_dates"]=len(unique)-len(early)-len(late)
    def slopes(indices):
        result={}
        for i in indices:
            a=np.asarray([r[2:] for r in records if r[0]==i],float)
            b=ols(np.column_stack((np.ones(len(a)),a[:,:len(FEATURES)])),a[:,len(FEATURES)+j])
            if b is not None:result[i]=b[1:]
        return result
    a=slopes(early);b=slopes(late);n=len(a);m=len(b)
    out.update(early_dates=n,late_dates=m)
    if n<MIN_BREAK_DATES or m<MIN_BREAK_DATES:return out
    mu=np.mean(list(a.values()),axis=0);nu=np.mean(list(b.values()),axis=0);d=nu-mu
    out.update(status="DESCRIPTIVE",early_mean=mu.tolist(),late_mean=nu.tolist(),difference=d.tolist())
    # Exact calendar lag: the deliberate purge is not compressed.
    score={i:-(v-mu)/n for i,v in a.items()};score.update({i:(v-nu)/m for i,v in b.items()})
    cov=sum((np.outer(v,v) for v in score.values()),np.zeros((len(FEATURES),len(FEATURES))))
    for lag in range(1,bandwidth(h)+1):
        g=sum((np.outer(v,score[i-lag]) for i,v in score.items() if i-lag in score),np.zeros_like(cov))
        cov+=(1-lag/(bandwidth(h)+1))*(g+g.T)
    cov=(cov+cov.T)/2
    if not np.isfinite(cov).all():out["status"]="INVALID_COVARIANCE";return out
    try:
        eig=np.linalg.eigvalsh(cov);tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
        if np.min(eig)<=tol:raise ValueError("INVALID_COVARIANCE")
        stat=float(d@np.linalg.solve(cov,d))
        if not finite(stat) or stat<0:raise ValueError("INVALID_STATISTIC")
        out.update(status="DESCRIPTIVE",statistic=stat,p_value=float(chi2.sf(stat,len(FEATURES))))
    except (ValueError,np.linalg.LinAlgError):out["status"]="INVALID_COVARIANCE"
    return out

def stability(panel,cross,oos):
    folds=oos["walkforward"]["folds"];summaries=[]
    for name in CANDIDATES:
        for j,h in enumerate(HORIZONS):
            for k,feature in enumerate(FEATURES):
                series=[]
                for f in folds:
                    model=next((m for m in f["models"] if m["name"]==name),None)
                    if model is None or model["status"]!="RESEARCH_ONLY":continue
                    coef=model["coefficients"][k if name=="ENTITY_FE" else k+1][j]
                    series.append({"date":f["fit_origin"],"coefficient":coef})
                v=[r["coefficient"] for r in series]
                summaries.append({"model":name,"weeks":h,"feature":feature,"n":len(v),"series":series,
                                  "min":min(v) if v else None,"max":max(v) if v else None,"first":v[0] if v else None,
                                  "last":v[-1] if v else None,"std":float(np.std(v,ddof=1)) if len(v)>1 else None,
                                  "sign_changes":sum(1 for a,b in zip(v,v[1:]) if np.sign(a)!=np.sign(b))})
    _,dates,features,labels,_=panel_inputs(panel,cross)
    last=folds[-1]["fit_origin"] if folds else None
    records=training_rows(features,labels,dates.index(last))[0] if last else []
    tests=[break_test(dates,records,h) for h in HORIZONS]
    apply_family_holm(tests)
    return {**envelope("1.5.9","RESEARCH_ONLY" if any(r["n"]>=2 for r in summaries) else "INSUFFICIENT_DATA"),
            "fold_coefficients":summaries,"break_fit_origin":last,"break_tests":tests,"holm_family_size":3,
            "notes":["Expanding-fold slope drift is descriptive; adjacent fits share training rows.",
                     "One fixed calendar midpoint in the final fold matured training span, not a searched breakpoint. Earlier 12-week labels must mature before late segment starts.",
                     "Joint change in three Fama–MacBeth mean slopes, >=26 valid dates per segment, actual-calendar Bartlett HAC covariance and full positive-definite Wald restriction. Holm across three horizons; no automatic change-point or refit."]}

def build_oos_extensions(panel,cross,oos,alignment):
    return {"revision":"1.5.9","research_only":True,"execution_permission":False,"forecast_permission":False,
            "regime_audit":regime_audit(panel,oos,alignment),"ablation":ablation(panel,cross,oos),
            "ranking":ranking(oos),"stability":stability(panel,cross,oos)}

def validate_oos_extensions(value,panel,cross,oos,alignment):
    if value!=build_oos_extensions(panel,cross,oos,alignment):raise ValueError("OOS extensions contract mismatch")
    return True
