"""1.3: retrospective conditional second-moment research; no live signals."""
from collections import Counter, defaultdict
from datetime import date
import math
import warnings
import numpy as np
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
from econometrics_panel import COLUMNS, validate_panel
from econometrics_runtime import fit_profile,reuse
from econometrics_diagnostics import last_contiguous

MIN_TRAIN=104
TEST_WEEKS=8
BASE_WINDOW=26
EWMA_LAMBDA=.94  # predeclared weekly decay
SPECS={"GARCH_NORMAL":("GARCH",0,"normal"),"GARCH_T":("GARCH",0,"t"),
       "GJR_GARCH_T":("GARCH",1,"t"),"EGARCH_T":("EGARCH",1,"t")}
NAMES=("HISTORICAL_26","EWMA",*SPECS)
FIELDS={"recorded_dietz_simple_return":"twd_price_return","fx_simple_return":"fx_return",
        "local_price_simple_return":"local_price_return","twd_total_simple_return_proxy":"twd_total_return_proxy"}

def positive(v):
    return v is not None and math.isfinite(v) and v>0

def baseline(train,name):
    squared=np.asarray(train,dtype=float)**2
    if name=="HISTORICAL_26":
        return float(np.mean(squared[-BASE_WINDOW:]))
    v=float(np.mean(squared[:BASE_WINDOW]))
    for s in squared[BASE_WINDOW:]:
        v=EWMA_LAMBDA*v+(1-EWMA_LAMBDA)*float(s)
    return v

def parameter_persistence(params,name):
    if not all(math.isfinite(v) for v in params.values()):
        raise ValueError("NONFINITE_PARAMETERS")
    beta=params["beta[1]"]
    if name=="EGARCH_T":
        persistence=abs(beta)
        if persistence>=1:raise ValueError("UNSTABLE_LOG_VARIANCE")
    else:
        alpha=params["alpha[1]"]; gamma=params.get("gamma[1]",0.)
        if params["omega"]<=0 or beta<0 or alpha<0 or alpha+gamma<0:
            raise ValueError("INVALID_VARIANCE_PARAMETERS")
        persistence=alpha+beta+.5*gamma
        if not 0<=persistence<1:raise ValueError("NONSTATIONARY_VARIANCE")
    if name.endswith("_T") and params["nu"]<=2:
        raise ValueError("UNDEFINED_STUDENT_VARIANCE")
    return float(persistence)

class VarianceEligibilityError(ValueError):
    """Preserve finite optimizer output for private diagnostics, not acceptance."""
    def __init__(self, reason, params):
        super().__init__(reason)
        self.parameters_normalized={k:v for k,v in params.items() if math.isfinite(v)}


@fit_profile("VOLATILITY")
def fit_candidate(train,name):
    from arch import arch_model
    vol,o,dist=SPECS[name]
    scale=float(np.sqrt(np.mean(train**2)))
    if not positive(scale):raise ValueError("ZERO_TRAINING_MOMENT")
    y=train/scale
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fit=arch_model(y,mean="Zero",vol=vol,p=1,o=o,q=1,dist=dist,
                       rescale=False).fit(disp="off",show_warning=False,options={"maxiter":250})
        if fit.convergence_flag!=0:raise ValueError("NOT_CONVERGED")
        params={str(k):float(v) for k,v in fit.params.items()}
        try:
            persistence=parameter_persistence(params,name)
        except ValueError as exc:
            raise VarianceEligibilityError(str(exc),params) from exc
        if not math.isfinite(fit.loglikelihood):raise ValueError("INVALID_LIKELIHOOD")
        forecast=fit.forecast(horizon=1,method="analytic",reindex=False)
        v=float(forecast.variance.iloc[-1,0])*scale**2
        if not positive(v):raise ValueError("INVALID_VARIANCE")
        residual=np.asarray(fit.std_resid,dtype=float)
        diag={"n":len(residual),"lb_squared4_p":None,"arch_lm4_p":None}
        if len(residual)>20 and np.isfinite(residual).all() and np.ptp(residual)>1e-12:
            try:
                p=float(acorr_ljungbox(residual**2,lags=[4],return_df=True)["lb_pvalue"].iloc[0])
                a=float(het_arch(residual,nlags=4)[1])
                diag.update(lb_squared4_p=p if math.isfinite(p) else None,arch_lm4_p=a if math.isfinite(a) else None)
            except (ValueError,FloatingPointError,np.linalg.LinAlgError):
                pass
    return v,{"converged":True,"parameters_normalized":params,"training_rms_pp":scale,
              "persistence":persistence,"persistence_basis":"ABS_LOG_VARIANCE_BETA" if vol=="EGARCH" else "ALPHA_PLUS_BETA_PLUS_HALF_GAMMA",
              "residual":diag,"warnings":list(dict.fromkeys(str(w.message)[:160] for w in caught))[:6]}

def metrics(pred,realized):
    if len(pred)!=TEST_WEEKS or len(realized)!=TEST_WEEKS or not all(positive(v) for v in pred):
        return None
    v=np.asarray(pred,dtype=float);y=np.asarray(realized,dtype=float)
    if not np.isfinite(y).all() or np.any(y<0):return None
    with np.errstate(over="ignore",invalid="ignore",divide="ignore"):
        q=float(np.mean(np.log(v)+y/v))
        rmse=float(np.sqrt(np.mean((v-y)**2)))
    return {"qlike":q,"variance_rmse_pp2":rmse} if math.isfinite(q) and math.isfinite(rmse) else None

def summarize(candidates,folds):
    realized=[f["realized_squared_return_pp2"] for f in folds]
    base=metrics(candidates[0]["variance_pp2"],realized)
    base_v=candidates[0]["variance_pp2"][-1]
    for row in candidates:
        m=metrics(row["variance_pp2"],realized) if not row["failures"] else None
        row["metrics"]=m
        row["status"]="RESEARCH_ONLY" if m is not None else "INCOMPLETE"
        row["qlike_improvement_vs_historical"]=base["qlike"]-m["qlike"] if base is not None and m is not None else None
        v=row["variance_pp2"][-1]
        ratio=math.sqrt(v/base_v) if m is not None and positive(v) and positive(base_v) else None
        row["last_historical_vol_ratio"]=ratio if ratio is not None and math.isfinite(ratio) else None
        ratio=row["last_historical_vol_ratio"]
        row["last_historical_risk_band"]=("ELEVATED" if ratio>=1.5 else "LOWER" if ratio<=.75 else "TYPICAL") if ratio is not None else None
    return candidates

def evaluate(x,dates):
    x=np.asarray(x,dtype=float);dates=list(dates)
    out={"sample_size":len(x),"sample_start":dates[0] if dates else None,
         "sample_end":dates[-1] if dates else None,"status":"INSUFFICIENT_DATA","folds":[],"candidates":[]}
    if len(x)!=len(dates) or any((date.fromisoformat(b)-date.fromisoformat(a)).days!=7 for a,b in zip(dates,dates[1:])):
        raise ValueError("Invalid contiguous weekly sample")
    if len(x)<MIN_TRAIN+TEST_WEEKS:return out
    if not np.isfinite(x).all() or np.any(x<=-1):
        return {**out,"status":"INVALID_RETURN_DOMAIN"}
    x=x*100
    candidates=[{"name":k,"variance_pp2":[],"failures":[],"last_fit":None} for k in NAMES]
    for i in range(len(x)-TEST_WEEKS,len(x)):
        train=x[:i]
        out["folds"].append({"train_start":dates[0],"train_end":dates[i-1],"target_date":dates[i],
                             "train_n":i,"realized_squared_return_pp2":float(x[i]**2)})
        for row in candidates:
            try:
                k=row["name"]
                v,diag=(baseline(train,k),None) if k not in SPECS else fit_candidate(train,k)
                if not positive(v):raise ValueError("INVALID_VARIANCE")
                row["variance_pp2"].append(float(v))
                if i==len(x)-1:row["last_fit"]=diag
            except Exception as exc:
                row["variance_pp2"].append(None)
                row["failures"].append({"target_date":dates[i],"reason":str(exc)[:160]})
    out["candidates"]=summarize(candidates,out["folds"])
    out["status"]="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in candidates if r["name"] in SPECS) else "NO_COMPLETE_MODEL"
    return out

def panel_samples(panel,cross):
    by=defaultdict(list)
    for v in panel["rows"]:
        row=dict(zip(COLUMNS,v));by[row["asset_id"]].append(row)
    for s in cross["rows"]:
        if s["duplicate_identity"]:continue
        rr=sorted(by[s["asset_id"]],key=lambda r:r["timestamp"])
        x,sample=last_contiguous(rr,FIELDS[s["series"]])
        dates=[r["timestamp"] for r in rr if sample["start"] and sample["start"]<=r["timestamp"]<=sample["end"]]
        yield s,x,dates,sample

def build_volatility(panel,cross):
    validate_panel(panel)
    import arch
    rows=[]
    for s,x,dates,sample in panel_samples(panel,cross):
        old=reuse("volatility",s["asset_id"])
        rows.append(old if old is not None else {"asset_id":s["asset_id"],"ticker":s["ticker"],"series":s["series"],
                    "trailing_missing":sample["trailing_missing"],**evaluate(x,dates)})
    return {"version":"1.3","research_only":True,"execution_permission":False,"forecast_permission":False,
            "minimum_training_weeks":MIN_TRAIN,"test_weeks":TEST_WEEKS,"baseline_window":BASE_WINDOW,
            "ewma_lambda":EWMA_LAMBDA,"sample_basis":"RETROSPECTIVE_CURRENT_VINTAGE","mean":"ZERO",
            "target":"SQUARED_SIMPLE_WEEKLY_RETURN_PP2","rows":rows,
            "status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows) else "INSUFFICIENT_DATA",
            "status_counts":dict(Counter(r["status"] for r in rows))}

def validate_volatility(report,panel,cross):
    import copy
    if any(report.get(k) is not v for k,v in (("research_only",True),("execution_permission",False),("forecast_permission",False))):
        raise ValueError("Unsafe volatility permissions")
    expected={s["asset_id"]:(s,x,dates,sample) for s,x,dates,sample in panel_samples(panel,cross)}
    seen=set()
    for row in report["rows"]:
        key=row["asset_id"]
        if key in seen or key not in expected:raise ValueError("Invalid volatility identity")
        seen.add(key)
        s,x,dates,sample=expected[key]
        if row["series"]!=s["series"] or row["ticker"]!=s["ticker"] or row["sample_size"]!=len(x) or row["sample_start"]!=sample["start"] or row["sample_end"]!=sample["end"] or row["trailing_missing"]!=sample["trailing_missing"]:
            raise ValueError("Volatility sample mismatch")
        blocked="INSUFFICIENT_DATA" if len(x)<MIN_TRAIN+TEST_WEEKS else "INVALID_RETURN_DOMAIN" if not np.isfinite(x).all() or np.any(x<=-1) else None
        if blocked:
            if row["status"]!=blocked or row["folds"] or row["candidates"]:raise ValueError("Blocked volatility row has results")
            continue
        x=x*100
        folds=[{"train_start":dates[0],"train_end":dates[i-1],"target_date":dates[i],"train_n":i,
                "realized_squared_return_pp2":float(x[i]**2)} for i in range(len(x)-TEST_WEEKS,len(x))]
        if row["folds"]!=folds:raise ValueError("Volatility target or chronology mismatch")
        candidates=row["candidates"]
        if [r["name"] for r in candidates]!=list(NAMES):raise ValueError("Wrong volatility candidates")
        for r in candidates:
            values=r["variance_pp2"]
            if len(values)!=TEST_WEEKS or any(v is not None and not positive(v) for v in values):raise ValueError("Invalid variance vector")
            if [f["target_date"] for f,v in zip(folds,values) if v is None]!=[f["target_date"] for f in r["failures"]]:
                raise ValueError("Invalid variance failures")
            if r["name"] not in SPECS:
                for j,v in enumerate(values):
                    b=baseline(x[:len(x)-TEST_WEEKS+j],r["name"])
                    if v!=(b if positive(b) else None):raise ValueError("Baseline mismatch")
            elif values[-1] is not None:
                fit=r["last_fit"]
                if fit.get("converged") is not True or fit["persistence"]!=parameter_persistence(fit["parameters_normalized"],r["name"]):
                    raise ValueError("Invalid last fit")
        if summarize(copy.deepcopy(candidates),folds)!=candidates:raise ValueError("Volatility metrics mismatch")
        status="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in candidates if r["name"] in SPECS) else "NO_COMPLETE_MODEL"
        if row["status"]!=status:raise ValueError("Wrong volatility status")
    if seen!=set(expected) or report["status_counts"]!=dict(Counter(r["status"] for r in report["rows"])):
        raise ValueError("Volatility coverage mismatch")
    if report["status"]!=("RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in report["rows"]) else "INSUFFICIENT_DATA"):
        raise ValueError("Volatility summary mismatch")
    return True
