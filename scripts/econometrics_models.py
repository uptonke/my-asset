"""1.2: fixed, retrospective weekly one-step time-series evaluation.
No live forecasts, order generation, certified PIT admission or optimizer inputs.
"""
import math
import warnings
from collections import defaultdict, Counter
from datetime import date
import numpy as np
from scipy.stats import norm
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
from econometrics_panel import COLUMNS, validate_panel
from econometrics_runtime import fit_profile,reuse
from econometrics_diagnostics import last_contiguous, stationarity

MIN_TRAIN=52
TEST_WEEKS=8
ORDERS={"AR_1":(1,0,0),"AR_2":(2,0,0),"AR_5":(5,0,0),
        "MA_1":(0,0,1),"MA_2":(0,0,2),"MA_5":(0,0,5),
        "ARMA_1_1":(1,0,1),"ARMA_2_1":(2,0,1),"ARMA_1_2":(1,0,2),
        "ARIMA_0_1_0":(0,1,0),"ARIMA_1_1_0":(1,1,0),"ARIMA_1_1_1":(1,1,1)}
BASELINES=("ZERO","HISTORICAL_MEAN","RANDOM_WALK_DRIFT")
NAMES=(*BASELINES,*ORDERS)
INTERVAL_LEVEL=.95

def finite(v):
    v=float(v)
    return v if math.isfinite(v) else None

@fit_profile("RETURN")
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
        forecast=fit.get_forecast(steps=1)
        offset=float(y[-1]) if d else 0.
        pred=float(np.asarray(forecast.predicted_mean)[0])-offset
        prediction=float(np.expm1(pred/100))
        ar=np.abs(fit.arroots);ma=np.abs(fit.maroots)
        if not np.all(ar>1.):raise ValueError("NONSTATIONARY_AR_ROOT")
        if not np.all(ma>1.):raise ValueError("NONINVERTIBLE_MA_ROOT")
        interval=None
        try:
            bounds=(np.asarray(forecast.conf_int(alpha=1-INTERVAL_LEVEL),float)[0]-offset)/100
            interval=valid_interval(np.expm1(bounds),prediction)
        except (ValueError,ArithmeticError,IndexError):pass
        if not math.isfinite(prediction) or prediction<=-1:
            raise ValueError("NONFINITE_FORECAST")
        # Residual diagnostics on standardized innovations after burn-in.
        res=np.asarray(fit.filter_results.standardized_forecasts_error[0],dtype=float)[max(1,fit.loglikelihood_burn):]
        residual_lag=max(4,p+q+1)
        residual={"n":len(res),"ljung_box4_p":None,"arch_lm4_p":None,"status":"UNAVAILABLE",
                  "test_lag":residual_lag,"ljung_box_p":None,"arch_lm_p":None,"model_df":p+q}
        if len(res)>16 and np.isfinite(res).all() and np.ptp(res)>1e-12:
            try:
                lb=acorr_ljungbox(res,lags=[4],model_df=p+q,return_df=True)
                residual.update(ljung_box4_p=finite(lb["lb_pvalue"].iloc[0]),
                                arch_lm4_p=finite(het_arch(res,nlags=4,ddof=p+q)[1]))
                lb2=acorr_ljungbox(res,lags=[residual_lag],model_df=p+q,return_df=True)
                residual.update(ljung_box_p=finite(lb2["lb_pvalue"].iloc[0]),
                                arch_lm_p=finite(het_arch(res,nlags=residual_lag,ddof=p+q)[1]))
                if all(residual[k] is not None for k in ("ljung_box_p","arch_lm_p")):
                    residual["status"]="DESCRIPTIVE"
            except (ValueError, FloatingPointError, np.linalg.LinAlgError):
                pass
    return prediction,{"order":list(order),"trend":"n" if d else "c",
        "converged":True,"parameters":{k:float(v) for k,v in zip(fit.param_names,fit.params)},
        "aic":finite(fit.aic),"bic":finite(fit.bic),"residual":residual,
        "interval_95":interval,"ar_stationary_component":True,"ma_invertible":True,
        "min_ar_root_modulus":finite(np.min(ar)) if len(ar) else None,
        "min_ma_root_modulus":finite(np.min(ma)) if len(ma) else None,
        "likelihood_group":{"d":d,"trend":"n" if d else "c","nobs_effective":int(fit.nobs_effective),
                            "burn":int(fit.loglikelihood_burn),"target":"LOG_RETURN_PP" if not d else "CUMULATIVE_LOG_INDEX_PP"},
        "warnings":list(dict.fromkeys(str(w.message)[:160] for w in caught))[:6]}

def valid_interval(bounds,pred):
    try:lo,hi=map(float,bounds)
    except (TypeError,ValueError):return None
    return [lo,hi] if all(math.isfinite(v) for v in (lo,hi,pred)) and -1<lo<=pred<=hi and lo<hi else None

def baseline_prediction(train,name):
    if name=="ZERO":return 0.
    if name=="HISTORICAL_MEAN":return float(np.mean(train))
    if name=="RANDOM_WALK_DRIFT":return float(np.expm1(np.mean(np.log1p(train))))
    raise ValueError("Unknown baseline")

def baseline_interval(train,pred):
    # Approximate Gaussian innovation band around the predeclared log center.
    # No parameter-estimation uncertainty, not a confidence interval for the mean.
    z=np.log1p(train)-np.log1p(pred)
    sigma=float(np.sqrt(np.mean(z*z)))
    if not math.isfinite(sigma) or sigma<=0:return None
    half=float(norm.ppf((1+INTERVAL_LEVEL)/2))*sigma
    with np.errstate(over="ignore",under="ignore"):
        return valid_interval(np.expm1(np.log1p(pred)+np.array([-half,half])),pred)

def extended_metrics(errors,forecasts,actual,zero_errors,mean_errors,drift_errors):
    out=errors_metrics(errors)
    if out is None:return None
    a=np.asarray(actual,float);p=np.asarray([v["prediction"] for v in forecasts],float)
    e=np.asarray(errors,float);mse=float(np.mean(e*e))
    def oos(b):
        base=errors_metrics(b)
        denom=float(np.mean(np.square(np.asarray(b,float)))) if base is not None else 0.
        return finite(1-mse/denom) if denom>0 else None
    bands=[v["interval_95"] for v in forecasts]
    n=sum(b is not None for b in bands)
    out.update(oos_r2_vs_zero=oos(zero_errors),oos_r2_vs_mean=oos(mean_errors),oos_r2_vs_drift=oos(drift_errors),
               directional_accuracy=float(np.mean(np.sign(p)==np.sign(a))),
               zero_prediction_count=int(np.sum(p==0)),zero_actual_count=int(np.sum(a==0)),
               bias_pp=float(np.mean(e)),interval_valid_folds=n,
               interval_coverage_95=float(np.mean([b[0]<=v<=b[1] for b,v in zip(bands,a)])) if n==TEST_WEEKS else None,
               interval_mean_width_pp=float(np.mean([100*(b[1]-b[0]) for b in bands])) if n==TEST_WEEKS else None)
    return out

def parameter_stability(forecasts):
    values=[v["parameters"] for v in forecasts]
    if len(values)!=TEST_WEEKS or any(not isinstance(v,dict) or not v for v in values):return None
    keys=sorted(values[0])
    if any(sorted(v)!=keys for v in values):return None
    return {k:{"min":float(min(v[k] for v in values)),"max":float(max(v[k] for v in values)),
               "std":float(np.std([v[k] for v in values],ddof=1)),"first":values[0][k],"last":values[-1][k]} for k in keys}

def forecast_record(pred,diag,train,name):
    band=baseline_interval(train,pred) if name in BASELINES else diag.get("interval_95")
    return {"prediction":pred,"interval_95":band,"interval_status":"DESCRIPTIVE" if band is not None else "UNAVAILABLE",
            "parameters":diag.get("parameters") if diag is not None else None}

def failed_forecast():
    return {"prediction":None,"interval_95":None,"interval_status":"UNAVAILABLE","parameters":None}

def errors_metrics(errors):
    a=np.asarray(errors,dtype=float)
    if len(a)!=TEST_WEEKS or not np.isfinite(a).all():
        return None
    return {"mae_pp":float(np.mean(np.abs(a))),"rmse_pp":float(np.sqrt(np.mean(a*a)))}

def likelihood_comparisons(candidates):
    """Same-origin in-sample criteria only within identical likelihood groups."""
    groups=defaultdict(list)
    for c in candidates:
        last=c.get("last_fit")
        if not last or last.get("likelihood_group") is None or last.get("aic") is None or last.get("bic") is None:continue
        group=last["likelihood_group"]
        key=(group["target"],group["d"],group["trend"],group["nobs_effective"],group["burn"])
        aic,bic=last["aic"],last["bic"]
        if not math.isfinite(aic) or not math.isfinite(bic):raise ValueError("Nonfinite information criterion")
        groups[key].append({"name":c["name"],"aic":aic,"bic":bic})
    out=[]
    for key,rows in sorted(groups.items()):
        a,b=min(r["aic"] for r in rows),min(r["bic"] for r in rows)
        out.append({"group":dict(zip(("target","d","trend","nobs_effective","burn"),key)),
                    "models":[{**r,"delta_aic":r["aic"]-a,"delta_bic":r["bic"]-b} for r in rows]})
    return out

def evaluate(x, dates):
    x=np.asarray(x,dtype=float)
    dates=list(dates)
    out={"sample_size":len(x),"sample_start":dates[0] if dates else None,
         "sample_end":dates[-1] if dates else None,"status":"INSUFFICIENT_DATA",
         "folds":[],"candidates":[],"training_stationarity":None,"likelihood_comparisons":[]}
    if len(x)!=len(dates):raise ValueError("Date length mismatch")
    if any((date.fromisoformat(b)-date.fromisoformat(a)).days!=7 for a,b in zip(dates,dates[1:])):
        raise ValueError("Noncontiguous sample")
    if len(x)<MIN_TRAIN+TEST_WEEKS:return out
    if not np.isfinite(x).all() or np.any(x<=-1):
        return {**out,"status":"INVALID_RETURN_DOMAIN"}
    first=len(x)-TEST_WEEKS
    rows={k:{"name":k,"status":"INCOMPLETE","errors_pp":[],"forecasts":[],"failures":[],"last_fit":None} for k in NAMES}
    for i in range(first,len(x)):
        train=x[:i]
        target=float(x[i])
        out["folds"].append({"train_start":dates[0],"train_end":dates[i-1],"target_date":dates[i],"train_n":i,"actual_return":target})
        for k,r in rows.items():
            try:
                if k in BASELINES:pred,diag=baseline_prediction(train,k),None
                else:
                    if np.ptp(train)<=1e-12:raise ValueError("CONSTANT_TRAINING_SAMPLE")
                    pred,diag=fit_candidate(train,k)
                err=100*(pred-target)
                if not math.isfinite(err):raise ValueError("NONFINITE_ERROR")
                record=forecast_record(pred,diag,train,k)
                r["errors_pp"].append(float(err))
                r["forecasts"].append(record)
                if i==len(x)-1:r["last_fit"]=diag
            except Exception as exc:
                r["errors_pp"].append(None)
                r["forecasts"].append(failed_forecast())
                r["failures"].append({"target_date":dates[i],"reason":str(exc)[:160]})
    zero=errors_metrics(rows["ZERO"]["errors_pp"])
    for r in rows.values():
        metrics=extended_metrics(r["errors_pp"],r["forecasts"],x[-TEST_WEEKS:],rows["ZERO"]["errors_pp"],rows["HISTORICAL_MEAN"]["errors_pp"],rows["RANDOM_WALK_DRIFT"]["errors_pp"]) if not r["failures"] else None
        r["parameter_stability"]=parameter_stability(r["forecasts"]) if metrics is not None else None
        r["metrics"]=metrics
        r["status"]="RESEARCH_ONLY" if metrics is not None else "INCOMPLETE"
        r["rmse_improvement_vs_zero_pct"]=(100*(1-metrics["rmse_pp"]/zero["rmse_pp"])
            if metrics is not None and zero is not None and zero["rmse_pp"]>0 else None)
        out["candidates"].append(r)
    out["likelihood_comparisons"]=likelihood_comparisons(out["candidates"])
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
        old=reuse("models",s["asset_id"])
        if old is not None:
            rows.append(old);continue
        rr=sorted(by[s["asset_id"]],key=lambda r:r["timestamp"])
        field=fields[s["series"]]
        x,sample=last_contiguous(rr,field)
        dates=[r["timestamp"] for r in rr if sample["start"] and sample["start"]<=r["timestamp"]<=sample["end"]]
        rows.append({"asset_id":s["asset_id"],"ticker":s["ticker"],"series":s["series"],
                     "trailing_missing":sample["trailing_missing"],**evaluate(x,dates)})
    return {"version":"1.2","status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows) else "INSUFFICIENT_DATA",
            "research_only":True,"execution_permission":False,"forecast_permission":False,
            "minimum_training_weeks":MIN_TRAIN,"test_weeks":TEST_WEEKS,"orders":{k:list(v) for k,v in ORDERS.items()},
            "baselines":list(BASELINES),"interval_level":INTERVAL_LEVEL,"revision":"1.2.2",
            "sample_basis":"RETROSPECTIVE_CURRENT_VINTAGE","rows":rows,"status_counts":dict(Counter(r["status"] for r in rows))}

def validate_models(models, panel, cross):
    if any(models.get(k) is not v for k,v in (("research_only",True),("execution_permission",False),("forecast_permission",False))):
        raise ValueError("Unsafe model permissions")
    if models.get("minimum_training_weeks")!=MIN_TRAIN or models.get("test_weeks")!=TEST_WEEKS:
        raise ValueError("Invalid evaluation specification")
    if models.get("orders")!={k:list(v) for k,v in ORDERS.items()} or models.get("sample_basis")!="RETROSPECTIVE_CURRENT_VINTAGE" or models.get("baselines")!=list(BASELINES) or models.get("interval_level")!=INTERVAL_LEVEL or models.get("revision")!="1.2.2":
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
            if row["candidates"] or row["likelihood_comparisons"] or row["status"]!=status:raise ValueError("Invalid blocked row")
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
            if folds[j]["actual_return"]!=float(target):raise ValueError("Target not tied to panel")
            for candidate,k in zip(row["candidates"],BASELINES):
                pred=baseline_prediction(x[:i],k)
                if candidate["errors_pp"][j]!=100*(pred-float(target)) or candidate["forecasts"][j]!=forecast_record(pred,None,x[:i],k):
                    raise ValueError("Baseline not tied to panel")
        zero=errors_metrics(row["candidates"][0]["errors_pp"])
        for r in row["candidates"]:
            if len(r["errors_pp"])!=TEST_WEEKS or len(r["forecasts"])!=TEST_WEEKS:raise ValueError("Incomparable errors")
            missing=[f["target_date"] for f,e in zip(folds,r["errors_pp"]) if e is None]
            if missing!=[f["target_date"] for f in r["failures"]]:raise ValueError("Invalid failure ledger")
            for target,error,v in zip(x[-TEST_WEEKS:],r["errors_pp"],r["forecasts"]):
                if error is None:
                    if v!=failed_forecast():raise ValueError("Invalid failed forecast")
                    continue
                pred=v["prediction"]
                if pred is None or not math.isfinite(pred) or pred<=-1 or error!=100*(pred-float(target)):raise ValueError("Forecast error mismatch")
                band=v["interval_95"]
                if band is not None and (valid_interval(band,pred)!=band or v["interval_status"]!="DESCRIPTIVE"):raise ValueError("Invalid prediction interval")
                if band is None and v["interval_status"]!="UNAVAILABLE":raise ValueError("Missing interval status")
                params=v["parameters"]
                if r["name"] in ORDERS:
                    if not isinstance(params,dict) or not params or not all(math.isfinite(p) for p in params.values()):raise ValueError("Invalid fitted parameters")
                elif params is not None:raise ValueError("Baseline has fitted parameters")
            last=r["last_fit"]
            if r["name"] in ORDERS and r["errors_pp"][-1] is not None:
                if not isinstance(last,dict) or last["parameters"]!=r["forecasts"][-1]["parameters"] or last["interval_95"]!=r["forecasts"][-1]["interval_95"] or last["converged"] is not True or last["ar_stationary_component"] is not True or last["ma_invertible"] is not True or last["order"]!=list(ORDERS[r["name"]]):
                    raise ValueError("Invalid final fit")
                d=ORDERS[r["name"]][1];group=last["likelihood_group"]
                if group["d"]!=d or group["target"]!=("CUMULATIVE_LOG_INDEX_PP" if d else "LOG_RETURN_PP") or group["trend"]!=("n" if d else "c") or type(group["burn"]) is not int or type(group["nobs_effective"]) is not int or group["burn"]<0 or group["nobs_effective"]<=0 or group["burn"]+group["nobs_effective"]!=folds[-1]["train_n"]+d:
                    raise ValueError("Invalid likelihood sample")
                if any(last[k] is not None and not math.isfinite(last[k]) for k in ("aic","bic")):raise ValueError("Invalid information criteria")
            elif last is not None:raise ValueError("Unexpected final fit")
            metrics=extended_metrics(r["errors_pp"],r["forecasts"],x[-TEST_WEEKS:],row["candidates"][0]["errors_pp"],row["candidates"][1]["errors_pp"],row["candidates"][2]["errors_pp"]) if not missing else None
            if r["parameter_stability"]!=(parameter_stability(r["forecasts"]) if metrics is not None else None):raise ValueError("Parameter stability mismatch")
            if r["metrics"]!=metrics or r["status"]!=("RESEARCH_ONLY" if metrics is not None else "INCOMPLETE"):
                raise ValueError("Invalid metric contract")
            improvement=100*(1-metrics["rmse_pp"]/zero["rmse_pp"]) if metrics is not None and zero is not None and zero["rmse_pp"]>0 else None
            if r["rmse_improvement_vs_zero_pct"]!=improvement:raise ValueError("Invalid baseline comparison")
        if row["likelihood_comparisons"]!=likelihood_comparisons(row["candidates"]):raise ValueError("Likelihood comparison mismatch")
        if row["status"]!=("RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in row["candidates"] if r["name"] in ORDERS) else "NO_COMPLETE_MODEL"):
            raise ValueError("Invalid model row status")
    if seen!=set(expected):raise ValueError("Missing model identities")
    if models["status"]!=("RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in models["rows"]) else "INSUFFICIENT_DATA"):
        raise ValueError("Invalid model summary status")
    if models["status_counts"]!=dict(Counter(r["status"] for r in models["rows"])):raise ValueError("Invalid model counts")
    return True


def interval_phase_status(models):
    if models["status"]!="RESEARCH_ONLY":return models["status"]
    return "RESEARCH_ONLY" if any(c["name"] in ORDERS and c["metrics"] is not None and c["metrics"]["interval_valid_folds"]==TEST_WEEKS
        for r in models["rows"] for c in r["candidates"]) else "PARTIAL"
