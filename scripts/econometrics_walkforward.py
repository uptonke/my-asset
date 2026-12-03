"""1.5.1–1.5.2: longer retrospective walk-forward and matched loss tests.
Never a certified point-in-time validation, signal, or production expected return.
"""
from collections import defaultdict,Counter
import math
import numpy as np
from statsmodels.api import OLS
from statsmodels.stats.multitest import multipletests
from econometrics_panel import COLUMNS,validate_panel
from econometrics_volatility import FIELDS,baseline as variance_baseline,fit_candidate as variance_fit
from econometrics_models import fit_candidate as return_fit
from econometrics_research_extensions import envelope
from econometrics_runtime import reuse,prior_prediction

TARGET_WEEKS=26
ROLLING_WEEKS=104
HAC_LAGS=4
WINDOWS=("EXPANDING","ROLLING_104")
SPECS={"RETURN":{"names":("ZERO","HISTORICAL_MEAN","AR_1","ARIMA_1_1_1"),"min_train":52},
       "VOLATILITY":{"names":("HISTORICAL_26","EWMA","GARCH_NORMAL","GARCH_T"),"min_train":104}}

def valid_return(v):
    return v is not None and math.isfinite(float(v)) and v>-1

def grid_series(panel,cross):
    by=defaultdict(dict)
    for values in panel["rows"]:
        r=dict(zip(COLUMNS,values));by[r["asset_id"]][r["timestamp"]]=r
    for row in cross["rows"]:
        if row["duplicate_identity"]:continue
        field=FIELDS[row["series"]]
        yield row,[by[row["asset_id"]][d][field] for d in panel["timestamps"]]

def training_at(values,i,window,minimum):
    # Only data strictly earlier than the target, stop at the first gap.
    j=i
    while j>0 and valid_return(values[j-1]):j-=1
    if window=="ROLLING_104":
        j=max(j,i-ROLLING_WEEKS)
        required=ROLLING_WEEKS
    else:required=minimum
    if i-j<required:return None
    return j,np.asarray(values[j:i],float)

def actual_value(v):
    return float(v) if valid_return(v) else None

def predict(train,family,name):
    if family=="RETURN":
        if name=="ZERO":return 0.
        if name=="HISTORICAL_MEAN":return float(np.mean(train))
        if np.ptp(train)<=1e-12:raise ValueError("CONSTANT_TRAINING_SAMPLE")
        return float(return_fit(train,name)[0])
    if name in SPECS[family]["names"][:2]:return float(variance_baseline(train*100,name))
    return float(variance_fit(train*100,name)[0])

def valid_prediction(v,family):
    return v is not None and math.isfinite(float(v)) and (v>-1 if family=="RETURN" else v>0)

def loss(actual,pred,family):
    if actual is None or not valid_prediction(pred,family):return None
    try:
        v=(100*(pred-actual))**2 if family=="RETURN" else math.log(pred)+(100*actual)**2/pred
        return float(v) if math.isfinite(v) else None
    except (ArithmeticError,ValueError):return None

def build_walkforward(panel,cross):
    validate_panel(panel)
    dates=panel["timestamps"];targets=dates[-TARGET_WEEKS:]
    rows=[]
    for meta,values in grid_series(panel,cross):
        old=reuse("walkforward",meta["asset_id"])
        if old is not None:
            rows.extend(old);continue
        cache={}
        for family,spec in SPECS.items():
            for window in WINDOWS:
                folds=[]
                for i in range(len(dates)-len(targets),len(dates)):
                    plan=training_at(values,i,window,spec["min_train"])
                    f={"target_date":dates[i],"actual":actual_value(values[i]),"train_start":None,"train_end":None,"train_n":0,"forecasts":[]}
                    if plan is not None:
                        j,train=plan
                        f.update(train_start=dates[j],train_end=dates[i-1],train_n=len(train))
                    for name in spec["names"]:
                        if plan is None:
                            result={"value":None,"reason":"INSUFFICIENT_CONTIGUOUS_TRAIN"}
                        else:
                            key=(family,name,j,i)
                            if key not in cache:
                                try:
                                    prior=prior_prediction(family,name,train)
                                    v=predict(train,family,name) if prior is None else prior
                                    if not valid_prediction(v,family):raise ValueError("INVALID_PREDICTION")
                                    cache[key]={"value":v,"reason":None}
                                except Exception as e:cache[key]={"value":None,"reason":str(e)[:160] or type(e).__name__}
                            result=cache[key]
                        f["forecasts"].append({"name":name,**result,"loss":loss(f["actual"],result["value"],family)})
                    folds.append(f)
                rows.append({"asset_id":meta["asset_id"],"ticker":meta["ticker"],"series":meta["series"],
                             "family":family,"window":window,"folds":folds})
    status="RESEARCH_ONLY" if len(targets)==TARGET_WEEKS and any(
        f["loss"] is not None for r in rows for fold in r["folds"] for f in fold["forecasts"][2:]) else "INSUFFICIENT_DATA"
    return {**envelope("1.5.1",status),"target_dates":targets,"target_weeks":TARGET_WEEKS,"rolling_weeks":ROLLING_WEEKS,
            "specs":{k:{"names":list(v["names"]),"min_train":v["min_train"]} for k,v in SPECS.items()},"rows":rows,
            "notes":["Retrospective fixed 26 latest target weeks, including prior eight studied weeks. Models shortlisted after earlier research, not independent untouched holdout.",
                     "Every forecast uses only contiguous prior observed returns; a missing target never changes forecast eligibility.",
                     "Fixed 104-week rolling window; expanding starts at latest contiguous block start, minimum 52/104.",
                     "No live forecasts, historical universe certification or PIT admission."]}

def validate_walkforward(report,panel,cross):
    dates=panel["timestamps"];targets=dates[-TARGET_WEEKS:]
    if report["version"]!="1.5.1" or report["research_only"] is not True or report["execution_permission"] is not False or report["forecast_permission"] is not False or report["target_dates"]!=targets or report["target_weeks"]!=TARGET_WEEKS or report["rolling_weeks"]!=ROLLING_WEEKS or report["specs"]!={k:{"names":list(v["names"]),"min_train":v["min_train"]} for k,v in SPECS.items()}:
        raise ValueError("Invalid walk-forward specification")
    expected={(s["asset_id"],family,window):(s,values) for s,values in grid_series(panel,cross) for family in SPECS for window in WINDOWS}
    seen=set();any_valid=False
    for r in report["rows"]:
        key=(r["asset_id"],r["family"],r["window"])
        if key in seen or key not in expected:raise ValueError("Invalid walk-forward identity")
        seen.add(key)
        meta,values=expected[key];family=r["family"];spec=SPECS[family]
        if r["series"]!=meta["series"] or r["ticker"]!=meta["ticker"] or [f["target_date"] for f in r["folds"]]!=targets:
            raise ValueError("Invalid walk-forward targets")
        for i,f in zip(range(len(dates)-len(targets),len(dates)),r["folds"]):
            plan=training_at(values,i,r["window"],spec["min_train"])
            train_meta=(None,None,0) if plan is None else (dates[plan[0]],dates[i-1],len(plan[1]))
            if (f["train_start"],f["train_end"],f["train_n"])!=train_meta or f["actual"]!=actual_value(values[i]):
                raise ValueError("Invalid train or actual")
            if [v["name"] for v in f["forecasts"]]!=list(spec["names"]):raise ValueError("Invalid forecast candidates")
            for v in f["forecasts"]:
                x=v["value"]
                if plan is None:
                    if x is not None or v["reason"]!="INSUFFICIENT_CONTIGUOUS_TRAIN":raise ValueError("Blocked forecast emitted")
                elif x is None:
                    if not isinstance(v["reason"],str) or not v["reason"]:raise ValueError("Missing failure reason")
                    if v["name"] in spec["names"][:2]:
                        try:baseline=predict(plan[1],family,v["name"])
                        except Exception:baseline=None
                        if valid_prediction(baseline,family):raise ValueError("Valid baseline missing")
                else:
                    if not valid_prediction(x,family) or v["reason"] is not None:raise ValueError("Invalid forecast")
                    if v["name"] in spec["names"][:2] and x!=predict(plan[1],family,v["name"]):raise ValueError("Baseline mismatch")
                if v["loss"]!=loss(f["actual"],x,family):raise ValueError("Invalid fold loss")
                if v["name"] in spec["names"][2:] and v["loss"] is not None:any_valid=True
    if seen!=set(expected):raise ValueError("Missing walk-forward series")
    if report["status"]!=("RESEARCH_ONLY" if len(targets)==TARGET_WEEKS and any_valid else "INSUFFICIENT_DATA"):raise ValueError("Walk-forward status")
    return True

def paired_hac(differences):
    x=np.asarray(differences,float)
    out={"status":"INSUFFICIENT_DATA","weeks":len(x),"mean":float(np.mean(x)) if len(x) else None,
         "se":None,"statistic":None,"p_value":None,"p_holm":None}
    if len(x)!=TARGET_WEEKS or not np.isfinite(x).all():return out
    if np.ptp(x)<=1e-12:
        out["status"]="CONSTANT_DIFFERENTIAL";return out
    try:
        fit=OLS(x,np.ones((len(x),1))).fit(cov_type="HAC",cov_kwds={"maxlags":HAC_LAGS,"use_correction":True},use_t=True)
        se,t,p=map(float,(fit.bse[0],fit.tvalues[0],fit.pvalues[0]))
        if se<=0 or not all(math.isfinite(v) for v in (se,t,p)):raise ValueError("Invalid HAC inference")
        out.update(status="DESCRIPTIVE",se=se,statistic=t,p_value=p)
    except (ValueError,np.linalg.LinAlgError,ArithmeticError):
        out["status"]="INVALID_HAC"
    return out

def build_loss_tests(walk):
    grouped=defaultdict(list)
    for r in walk["rows"]:grouped[(r["family"],r["window"],r["series"])].append(r)
    groups=[];families=defaultdict(list)
    full=len(walk["target_dates"])==TARGET_WEEKS
    for (family,window,series),rows in sorted(grouped.items()):
        names=SPECS[family]["names"];complete={}
        coverage=[]
        for name in names:
            c={};reasons=Counter();valid_folds=attempted=0
            for r in rows:
                fs=[next(v for v in f["forecasts"] if v["name"]==name) for f in r["folds"]]
                attempted+=sum(f["train_n"]>0 for f in r["folds"])
                valid_folds+=sum(v["loss"] is not None for v in fs)
                for v in fs:
                    if v["loss"] is None:reasons[v["reason"] or "MISSING_TARGET_OR_INVALID_LOSS"]+=1
                if full and all(v["loss"] is not None for v in fs):
                    c[r["asset_id"]]=np.asarray([v["loss"] for v in fs],float)
            complete[name]=c
            coverage.append({"name":name,"series_count":len(rows),"complete_assets":len(c),
                             "training_eligible_folds":attempted,"valid_loss_folds":valid_folds,"failure_counts":dict(reasons)})
        common=sorted(set.intersection(*(set(complete[k]) for k in names)))
        def score(name,ids):
            if not ids:return None
            vals=[float(np.sqrt(np.mean(complete[name][i]))) if family=="RETURN" else float(np.mean(complete[name][i])) for i in ids]
            return float(np.mean(vals))
        pair=[]
        for name in names[2:]:
            for base in names[:2]:
                ids=sorted(set(complete[name])&set(complete[base]))
                ds=np.stack([complete[base][i]-complete[name][i] for i in ids]).mean(axis=0).tolist() if ids else []
                test=paired_hac(ds)
                families[family].append(test)
                a,b=score(name,ids),score(base,ids)
                pair.append({"name":name,"baseline":base,"assets":len(ids),"asset_ids":ids,"model_score":a,"baseline_score":b,
                    "score_improvement":b-a if ids else None,"weekly_mean_loss_difference":ds,"hac":test})
        groups.append({"family":family,"window":window,"series":series,"score":"ASSET_MEAN_RMSE_PP" if family=="RETURN" else "ASSET_MEAN_QLIKE",
            "coverage":coverage,"common_assets":len(common),"common_asset_ids":common,
            "common_scores":[{"name":name,"score":score(name,common)} for name in names],"pairs":pair})
    # Correct within each fixed family across all series, windows and candidates/baselines.
    for tests in families.values():
        valid=[t for t in tests if t["p_value"] is not None]
        if valid:
            for t,p in zip(valid,multipletests([t["p_value"] for t in valid],method="holm")[1]):t["p_holm"]=float(p)
    return {**envelope("1.5.2","RESEARCH_ONLY" if any(p["assets"] for g in groups for p in g["pairs"]) else "INSUFFICIENT_DATA"),
            "target_dates":walk["target_dates"],"hac_lags":HAC_LAGS,"groups":groups,
            "notes":["All score comparisons require complete same 26 target weeks; all-model common and paired samples separate.",
                     "HAC tests use one equal-weight asset-mean loss difference per week, not asset-week pseudo-replication; MSE for return and QLIKE for variance.",
                     "Four-lag HAC t approximation, Holm over reported valid tests within each family. Short, overlapping previously inspected retrospective window; descriptive only."]}
