"""1.2: fixed, retrospective weekly one-step time-series evaluation.
No live forecasts, order generation, certified PIT admission or optimizer inputs.
"""
import math
import warnings
from collections import defaultdict, Counter
from datetime import date
import numpy as np
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
from econometrics_panel import COLUMNS, validate_panel
from econometrics_diagnostics import last_contiguous, stationarity

MIN_TRAIN=52
TEST_WEEKS=8
ORDERS={"AR_1":(1,0,0),"MA_1":(0,0,1),"ARMA_1_1":(1,0,1),"ARIMA_1_1_1":(1,1,1)}
NAMES=("ZERO","HISTORICAL_MEAN",*ORDERS)

def finite(v):
    v=float(v)
    return v if math.isfinite(v) else None

def fit_candidate(train, name):
    """Predict historical target simple return, without inspecting that target.
    d=0 models fit log returns in percent; d=1 fits their cumulative log index
    without drift. Integrated and stationary likelihoods are not compared.
    """
    x=100*np.log1p(np.asarray(train,dtype=float))
    order=ORDERS[name];p,d,q=order
    y=np.r_[0.,np.cumsum(x)] if d else x
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fit=ARIMA(y,order=order,trend="n" if d else "c",
                  enforce_stationarity=True,enforce_invertibility=True).fit(method_kwargs={"maxiter":100})
        if not fit.mle_retvals.get("converged",False):
            raise ValueError("NOT_CONVERGED")
        if not np.isfinite(fit.params).all() or not np.isfinite(fit.llf):
            raise ValueError("NONFINITE_PARAMETERS")
        pred=float(np.asarray(fit.forecast(steps=1))[0])
        pred=pred-y[-1] if d else pred
        prediction=float(np.expm1(pred/100))
        if not math.isfinite(prediction) or prediction<=-1:
            raise ValueError("NONFINITE_FORECAST")
        # Residual diagnostics on standardized innovations after burn-in.
        res=np.asarray(fit.filter_results.standardized_forecasts_error[0],dtype=float)[max(1,fit.loglikelihood_burn):]
        residual={"n":len(res),"ljung_box4_p":None,"arch_lm4_p":None,"status":"UNAVAILABLE"}
        if len(res)>16 and np.isfinite(res).all() and np.ptp(res)>1e-12:
            try:
                lb=acorr_ljungbox(res,lags=[4],model_df=p+q,return_df=True)
                residual.update(ljung_box4_p=finite(lb["lb_pvalue"].iloc[0]),
                                arch_lm4_p=finite(het_arch(res,nlags=4,ddof=p+q)[1]))
                if all(residual[k] is not None for k in ("ljung_box4_p","arch_lm4_p")):
                    residual["status"]="DESCRIPTIVE"
            except (ValueError, FloatingPointError, np.linalg.LinAlgError):
                pass
    return prediction,{"order":list(order),"trend":"n" if d else "c",
        "converged":True,"parameters":{k:float(v) for k,v in zip(fit.param_names,fit.params)},
        "aic":finite(fit.aic),"bic":finite(fit.bic),"residual":residual,
        "warnings":list(dict.fromkeys(str(w.message)[:160] for w in caught))[:6]}

def errors_metrics(errors):
    a=np.asarray(errors,dtype=float)
    if len(a)!=TEST_WEEKS or not np.isfinite(a).all():
        return None
    return {"mae_pp":float(np.mean(np.abs(a))),"rmse_pp":float(np.sqrt(np.mean(a*a)))}

def evaluate(x, dates):
    x=np.asarray(x,dtype=float)
    dates=list(dates)
    out={"sample_size":len(x),"sample_start":dates[0] if dates else None,
         "sample_end":dates[-1] if dates else None,"status":"INSUFFICIENT_DATA",
         "folds":[],"candidates":[],"training_stationarity":None}
    if len(x)!=len(dates):raise ValueError("Date length mismatch")
    if any((date.fromisoformat(b)-date.fromisoformat(a)).days!=7 for a,b in zip(dates,dates[1:])):
        raise ValueError("Noncontiguous sample")
    if len(x)<MIN_TRAIN+TEST_WEEKS:return out
    if not np.isfinite(x).all() or np.any(x<=-1):
        return {**out,"status":"INVALID_RETURN_DOMAIN"}
    first=len(x)-TEST_WEEKS
    rows={k:{"name":k,"status":"INCOMPLETE","errors_pp":[],"failures":[],"last_fit":None} for k in NAMES}
    for i in range(first,len(x)):
        train=x[:i]
        target=float(x[i])
        out["folds"].append({"train_start":dates[0],"train_end":dates[i-1],"target_date":dates[i],"train_n":i})
        for k,r in rows.items():
            try:
                if k=="ZERO":pred,diag=0.,None
                elif k=="HISTORICAL_MEAN":pred,diag=float(np.mean(train)),None
                else:
                    if np.ptp(train)<=1e-12:raise ValueError("CONSTANT_TRAINING_SAMPLE")
                    pred,diag=fit_candidate(train,k)
                err=100*(pred-target)
                if not math.isfinite(err):raise ValueError("NONFINITE_ERROR")
                r["errors_pp"].append(float(err))
                if i==len(x)-1:r["last_fit"]=diag
            except Exception as exc:
                r["errors_pp"].append(None)
                r["failures"].append({"target_date":dates[i],"reason":str(exc)[:160]})
    zero=errors_metrics(rows["ZERO"]["errors_pp"])
    for r in rows.values():
        metrics=errors_metrics(r["errors_pp"]) if not r["failures"] else None
        r["metrics"]=metrics
        r["status"]="RESEARCH_ONLY" if metrics is not None else "INCOMPLETE"
        r["rmse_improvement_vs_zero_pct"]=(100*(1-metrics["rmse_pp"]/zero["rmse_pp"])
            if metrics is not None and zero is not None and zero["rmse_pp"]>0 else None)
        out["candidates"].append(r)
    # Descriptive only; calculated on last origin's training returns, not holdout.
    train=x[:-1]
    if np.ptp(train)>1e-12:
        out["training_stationarity"]=stationarity(np.log1p(train),"c")
    out["status"]="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in out["candidates"] if r["name"] in ORDERS) else "NO_COMPLETE_MODEL"
    return out

def build_models(panel, cross):
    validate_panel(panel)
    by=defaultdict(list)
    for v in panel["rows"]:
        row=dict(zip(COLUMNS,v));by[row["asset_id"]].append(row)
    rows=[]
    fields={"recorded_dietz_simple_return":"twd_price_return","fx_simple_return":"fx_return",
            "local_price_simple_return":"local_price_return","twd_total_simple_return_proxy":"twd_total_return_proxy"}
    for s in cross["rows"]:
        if s["duplicate_identity"]:continue
        rr=sorted(by[s["asset_id"]],key=lambda r:r["timestamp"])
        field=fields[s["series"]]
        x,sample=last_contiguous(rr,field)
        dates=[r["timestamp"] for r in rr if sample["start"] and sample["start"]<=r["timestamp"]<=sample["end"]]
        rows.append({"asset_id":s["asset_id"],"ticker":s["ticker"],"series":s["series"],
                     "trailing_missing":sample["trailing_missing"],**evaluate(x,dates)})
    return {"version":"1.2","status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows) else "INSUFFICIENT_DATA",
            "research_only":True,"execution_permission":False,"forecast_permission":False,
            "minimum_training_weeks":MIN_TRAIN,"test_weeks":TEST_WEEKS,"orders":{k:list(v) for k,v in ORDERS.items()},
            "sample_basis":"RETROSPECTIVE_CURRENT_VINTAGE","rows":rows,"status_counts":dict(Counter(r["status"] for r in rows))}

def validate_models(models, panel, cross):
    if any(models.get(k) is not v for k,v in (("research_only",True),("execution_permission",False),("forecast_permission",False))):
        raise ValueError("Unsafe model permissions")
    if models.get("minimum_training_weeks")!=MIN_TRAIN or models.get("test_weeks")!=TEST_WEEKS:
        raise ValueError("Invalid evaluation specification")
    if models.get("orders")!={k:list(v) for k,v in ORDERS.items()} or models.get("sample_basis")!="RETROSPECTIVE_CURRENT_VINTAGE":
        raise ValueError("Invalid model specification")
    expected={r["asset_id"]:r for r in cross["rows"] if not r["duplicate_identity"]}
    fields={"recorded_dietz_simple_return":"twd_price_return","fx_simple_return":"fx_return",
            "local_price_simple_return":"local_price_return","twd_total_simple_return_proxy":"twd_total_return_proxy"}
    by=defaultdict(list)
    for v in panel["rows"]:
        z=dict(zip(COLUMNS,v));by[z["asset_id"]].append(z)
    seen=set()
    for row in models["rows"]:
        key=row["asset_id"]
        if key in seen or key not in expected or row["series"]!=expected[key]["series"]:raise ValueError("Invalid model identity")
        seen.add(key)
        rr=sorted(by[key],key=lambda z:z["timestamp"])
        x,sample=last_contiguous(rr,fields[row["series"]])
        if row["sample_size"]!=len(x) or row["sample_start"]!=sample["start"] or row["sample_end"]!=sample["end"] or row["trailing_missing"]!=sample["trailing_missing"]:
            raise ValueError("Model sample does not match panel")
        folds=row["folds"]
        if not folds:
            status="INSUFFICIENT_DATA" if len(x)<MIN_TRAIN+TEST_WEEKS else "INVALID_RETURN_DOMAIN" if not np.isfinite(x).all() or np.any(x<=-1) else None
            if row["candidates"] or row["status"]!=status:raise ValueError("Invalid blocked row")
            continue
        n=row["sample_size"]
        if len(folds)!=TEST_WEEKS or n<MIN_TRAIN+TEST_WEEKS:raise ValueError("Invalid folds")
        for i,f in enumerate(folds):
            if f["train_start"]!=row["sample_start"] or f["train_n"]!=n-TEST_WEEKS+i or f["target_date"] not in panel["timestamps"]:
                raise ValueError("Invalid fold sample")
            if (date.fromisoformat(f["target_date"])-date.fromisoformat(f["train_end"])).days!=7:
                raise ValueError("Lookahead or gap")
            if (date.fromisoformat(f["train_end"])-date.fromisoformat(f["train_start"])).days!=7*(f["train_n"]-1):
                raise ValueError("Noncontiguous training")
            if i and f["train_end"]!=folds[i-1]["target_date"]:raise ValueError("Noncontiguous evaluation")
        if folds[-1]["target_date"]!=row["sample_end"]:raise ValueError("Wrong evaluation end")
        if [r["name"] for r in row["candidates"]]!=list(NAMES):raise ValueError("Invalid candidates")
        for j,target in enumerate(x[-TEST_WEEKS:]):
            i=len(x)-TEST_WEEKS+j
            for candidate,pred in zip(row["candidates"][:2],(0.,float(np.mean(x[:i])))):
                if candidate["errors_pp"][j]!=100*(pred-float(target)):
                    raise ValueError("Baseline not tied to panel")
        zero=errors_metrics(row["candidates"][0]["errors_pp"])
        for r in row["candidates"]:
            if len(r["errors_pp"])!=TEST_WEEKS:raise ValueError("Incomparable errors")
            missing=[f["target_date"] for f,e in zip(folds,r["errors_pp"]) if e is None]
            if missing!=[f["target_date"] for f in r["failures"]]:raise ValueError("Invalid failure ledger")
            metrics=errors_metrics(r["errors_pp"]) if not missing else None
            if r["metrics"]!=metrics or r["status"]!=("RESEARCH_ONLY" if metrics is not None else "INCOMPLETE"):
                raise ValueError("Invalid metric contract")
            improvement=100*(1-metrics["rmse_pp"]/zero["rmse_pp"]) if metrics is not None and zero is not None and zero["rmse_pp"]>0 else None
            if r["rmse_improvement_vs_zero_pct"]!=improvement:raise ValueError("Invalid baseline comparison")
        if row["status"]!=("RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in row["candidates"] if r["name"] in ORDERS) else "NO_COMPLETE_MODEL"):
            raise ValueError("Invalid model row status")
    if seen!=set(expected):raise ValueError("Missing model identities")
    if models["status"]!=("RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in models["rows"]) else "INSUFFICIENT_DATA"):
        raise ValueError("Invalid model summary status")
    if models["status_counts"]!=dict(Counter(r["status"] for r in models["rows"])):raise ValueError("Invalid model counts")
    return True
