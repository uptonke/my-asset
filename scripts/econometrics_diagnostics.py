"""Econometrics 1.1: predeclared, retrospective time-series diagnostics.

No fitting or promotion of forecasting models. All inference is exploratory.
"""
import math
import warnings
from collections import defaultdict
import numpy as np
import pandas as pd
from scipy.stats import norm
from statsmodels.tsa.stattools import adfuller,kpss,acf,pacf
from statsmodels.stats.diagnostic import acorr_ljungbox,het_arch
from econometrics_panel import COLUMNS,validate_panel
from econometrics_runtime import diagnostic_cached,timed

VERSION="1.1"
DEFAULT_MIN=52
DEFAULT_LAGS=(1,2,4,8,12,16,20,24)
ALPHA=.05
WHITE_NOISE_Z=float(norm.ppf(.975))

def last_contiguous(rows,field):
    """Latest contiguous observed block, no dropna compression or gap bridging."""
    vals=[r[field] for r in rows]
    j=len(vals)-1
    while j>=0 and vals[j] is None:j-=1
    if j<0:return np.array([],dtype=float),{"observations":0,"missing":len(vals),"trailing_missing":len(vals),"start":None,"end":None}
    i=j
    while i>0 and vals[i-1] is not None:i-=1
    return np.asarray(vals[i:j+1],dtype=float),{"observations":sum(v is not None for v in vals),"missing":sum(v is None for v in vals),
        "trailing_missing":len(vals)-j-1,"start":rows[i]["timestamp"],"end":rows[j]["timestamp"],"contiguous_sample":j-i+1}

def stationarity(x,deterministic):
    return diagnostic_cached('ADF_KPSS',x,deterministic,lambda:_stationarity(x,deterministic))

def _stationarity(x,deterministic):
    z={"deterministic":deterministic,"sample_size":len(x)}
    try:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            a=timed("diagnostic.adf",adfuller,x,maxlag=min(12,len(x)//4),regression=deterministic,autolag="AIC")
            z["adf"]={"statistic":float(a[0]),"p_value":float(a[1]),"lag_order":int(a[2]),"effective_sample":int(a[3]),
                      "critical_values":{k:float(v) for k,v in a[4].items()},"aic":float(a[5]),"warnings":[str(t.message)[:180] for t in w]}
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            k=timed("diagnostic.kpss",kpss,x,regression=deterministic,nlags="auto")
            z["kpss"]={"statistic":float(k[0]),"p_value":float(k[1]),"lag_order":int(k[2]),"effective_sample":len(x),
                       "critical_values":{n:float(v) for n,v in k[3].items()},"warnings":[str(t.message)[:180] for t in w],
                       "p_value_table_bound":bool(float(k[1]) in (.01,.1))}
        if not all(math.isfinite(v) for v in (z["adf"]["statistic"],z["adf"]["p_value"],z["kpss"]["statistic"],z["kpss"]["p_value"])):
            raise ValueError("Nonfinite test")
        adf_reject=z["adf"]["p_value"]<ALPHA;kpss_reject=z["kpss"]["p_value"]<ALPHA
        if adf_reject and not kpss_reject:
            z.update(status="RESEARCH_ONLY",assessment="CONSISTENT_WITH_SPECIFIED_STATIONARITY")
        elif not adf_reject and kpss_reject:
            z.update(status="NON_STATIONARY",assessment="KPSS_REJECTS_STATIONARITY_UNIT_ROOT_NOT_REJECTED")
        elif adf_reject and kpss_reject:z.update(status="RESEARCH_ONLY",assessment="CONFLICTING_TEST_EVIDENCE")
        else:z.update(status="RESEARCH_ONLY",assessment="INCONCLUSIVE_BOTH_NULLS_NOT_REJECTED")
    except Exception as e:z.update(status="DIAGNOSTIC_FAILED",assessment="UNAVAILABLE",reason=str(e)[:180])
    return z

def holm_adjust(p_values):
    """Equivalent to statsmodels multipletests(method='holm') adjusted p-values.

    Stable hypothesis identities are restored after sorting; no hypothesis
    family is combined, removed, or modified.
    """
    p=np.asarray(p_values,dtype=float)
    if not p.size:return p.copy()
    order=np.argsort(p)
    adjusted=np.minimum(1.,np.maximum.accumulate((len(p)-np.arange(len(p)))*p[order]))
    result=np.empty_like(adjusted)
    result[order]=adjusted
    return result

def holm(rows):
    valid=[r for r in rows if r.get("p_value") is not None and math.isfinite(r["p_value"])]
    if valid:
        adj=holm_adjust([r["p_value"] for r in valid])
        for r,p in zip(valid,adj):
            r["p_value_holm"]=float(p);r["significant_holm"]=bool(p<ALPHA)
    return rows

def dependence(x,lags):
    return diagnostic_cached('DEPENDENCE',x,tuple(lags),lambda:_dependence(x,lags))

def _dependence(x,lags):
    """White-noise approximate ACF/PACF p-values, Holm within each family.
    Ljung-Box and ARCH-LM are on mean-centered returns, not fitted model residuals.
    """
    n=len(x);limit=min(max(lags),n//5,n//2-1)
    chosen=[l for l in lags if l<=limit]
    out={"status":"RESEARCH_ONLY","sample_size":n,"requested_lags":list(lags),"effective_lags":chosen,
         "acf":[],"pacf":[],"ljung_box":[],"arch_lm":[],"warnings":[]}
    if not chosen:return {**out,"status":"INSUFFICIENT_DATA"}
    v=x-x.mean()
    try:
        with warnings.catch_warnings(record=True) as ww:
            warnings.simplefilter("always")
            ac=timed("diagnostic.acf",acf,v,nlags=max(chosen),fft=False,missing="raise")
            pc=timed("diagnostic.pacf",pacf,v,nlags=max(chosen),method="ywm")
            band=WHITE_NOISE_Z/math.sqrt(n)
            for key,arr in (("acf",ac),("pacf",pc)):
                # Same scalar test statistic and normal survival function, batched.
                coeff=np.asarray(arr[1:max(chosen)+1],dtype=float)
                p_values=2*norm.sf(np.abs(coeff)*math.sqrt(n))
                out[key]=holm([{"lag":i,"coefficient":float(c),"p_value":float(p),
                                "white_noise_band":band} for i,(c,p) in enumerate(zip(coeff,p_values),1)])
            lb=timed("diagnostic.ljung_box",acorr_ljungbox,v,lags=chosen,model_df=0,return_df=True)
            out["ljung_box"]=holm([{"lag":int(i),"statistic":float(r["lb_stat"]),"p_value":float(r["lb_pvalue"])} for i,r in lb.iterrows()])
            lm=[]
            for l in chosen:
                s,p,_,_=timed("diagnostic.arch_lm",het_arch,v,nlags=l,ddof=0)
                lm.append({"lag":l,"statistic":float(s),"p_value":float(p)})
            out["arch_lm"]=holm(lm)
            out["warnings"]=[str(t.message)[:180] for t in ww]
        if any(not math.isfinite(float(r[k])) for group in ("acf","pacf","ljung_box","arch_lm") for r in out[group] for k in ("p_value","coefficient" if group in ("acf","pacf") else "statistic")):
            raise ValueError("Nonfinite dependence test")
        sig=[r for r in out["acf"] if r["significant_holm"]]
        out.update(positive_autocorrelation_lags=[r["lag"] for r in sig if r["coefficient"]>0],
                   negative_autocorrelation_lags=[r["lag"] for r in sig if r["coefficient"]<0],
                   serial_dependence_detected=any(r["significant_holm"] for r in out["ljung_box"]),
                   conditional_heteroskedasticity_detected=any(r["significant_holm"] for r in out["arch_lm"]))
    except Exception as e:out.update(status="DIAGNOSTIC_FAILED",reason=str(e)[:180])
    return out

def validate_lag_config(lags):
    if not isinstance(lags,(list,tuple)) or not lags or any(type(l) is not int or not 1<=l<=24 for l in lags):
        raise ValueError("Invalid diagnostic lag configuration")
    return tuple(sorted(set(lags)))

def diagnose_series(x,*,is_return,min_sample=DEFAULT_MIN,lags=DEFAULT_LAGS):
    x=np.asarray(x,dtype=float)
    lags=validate_lag_config(lags)
    if type(min_sample) is not int or min_sample<30:raise ValueError("Invalid diagnostic configuration")
    out={"status":"INSUFFICIENT_DATA","sample_size":len(x),"minimum_required":min_sample,"stationarity":[],"dependence":None}
    if len(x)<min_sample:return out
    if not np.isfinite(x).all() or np.ptp(x)<=1e-12:
        return {**out,"status":"DIAGNOSTIC_FAILED","reason":"Nonfinite or constant series; tests not identified"}
    out["stationarity"]=[stationarity(x,d) for d in (("c",) if is_return else ("c","ct"))]
    if is_return:out["dependence"]=dependence(x,lags)
    states=[r["status"] for r in out["stationarity"]]
    if out["dependence"] is not None:states.append(out["dependence"]["status"])
    out["status"]="DIAGNOSTIC_FAILED" if all(s=="DIAGNOSTIC_FAILED" for s in states) else "PARTIAL" if "DIAGNOSTIC_FAILED" in states else "RESEARCH_ONLY"
    return out

def build_diagnostics(panel,*,min_sample=DEFAULT_MIN,lags=DEFAULT_LAGS):
    validate_panel(panel)
    lags=validate_lag_config(lags)
    if not {1,4}.issubset(lags):raise ValueError("Cross-asset diagnostic requires fixed lags 1 and 4")
    by=defaultdict(list)
    for v in panel["rows"]:
        r=dict(zip(COLUMNS,v));by[r["asset_id"]].append(r)
    inputs=[]
    for a in panel["assets"]:
        rr=sorted(by[a["asset_id"]],key=lambda r:r["timestamp"]);kind=a["kind"]
        # Raw price and adjusted price are separate. For benchmarks only the
        # canonical adjusted price is loaded. Portfolio NAV levels are not prices.
        fields=[]
        if kind=="portfolio":
            fields=[("twd_price_return","recorded_dietz_simple_return",True,False),("twd_log_return","recorded_dietz_log_return",True,False)]
        elif kind=="fx":
            fields=[("raw_price","fx_level",False,False),("raw_price","fx_log_level",False,True),("fx_return","fx_simple_return",True,False),("local_log_return","fx_log_return",True,False)]
        else:
            if kind=="asset":
                fields.extend([("raw_price","local_raw_price",False,False),("raw_price","local_log_raw_price",False,True),
                               ("local_price_return","local_price_simple_return",True,False),("local_log_return","local_price_log_return",True,False)])
                if a.get("currency")=="USD":
                    fields.extend([("twd_price_return","twd_price_simple_return",True,False),("twd_log_return","twd_price_log_return",True,False)])
            fields.extend([("adjusted_price","local_adjusted_price_proxy",False,False),("adjusted_price","local_log_adjusted_price_proxy",False,True),
                           ("twd_total_return_proxy","twd_total_simple_return_proxy",True,False),("twd_total_log_return_proxy","twd_total_log_return_proxy",True,False)])
        for field,label,is_return,log in fields:
            x,sample=last_contiguous(rr,field)
            if log and len(x):
                if np.any(x<=0):x=np.full_like(x,np.nan)
                else:x=np.log(x)
            inputs.append(({"asset_id":a["asset_id"],"ticker":a["ticker"],"kind":kind,"series":label,"source_field":field,
                            "sample":sample,"quality":"RETROSPECTIVE_CURRENT_VINTAGE" if kind!="portfolio" else "RECORDED_DIETZ_RETROSPECTIVE"},x,is_return))
    from econometrics_diagnostics_parallel import prewarm_diagnostics
    timed("diagnostic.parallel_prewarm",prewarm_diagnostics,inputs,min_sample,lags)
    results=[{**meta,**diagnose_series(x,is_return=is_return,min_sample=min_sample,lags=lags)} for meta,x,is_return in inputs]
    return {"version":VERSION,"revision":"1.1.2","status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in results) else "PARTIAL" if any(r["status"]=="PARTIAL" for r in results) else "INSUFFICIENT_DATA",
            "research_only":True,"execution_permission":False,"minimum_sample":min_sample,"alpha":ALPHA,"requested_lags":list(lags),
            "series":results,"notes":["Weekly, most recent contiguous block per transform, with trailing missing observations disclosed. No interpolation; actual portfolio uses recorded Dietz returns, not NAV levels distorted by external flows.",
            "ADF null unit root; KPSS null stationarity. Predeclared c (intercept) for returns; c and ct (intercept+trend) for levels. ADF lag AIC with capped search; KPSS auto bandwidth; KPSS p-value may be a table bound.",
            "Joint raw 5% decisions are descriptive, not a cross-asset discovery procedure. Holm correction within each ACF, PACF, Ljung-Box and ARCH-LM family for each series. ACF/PACF normal white-noise p-values are approximate; not robust to all heteroskedasticity.",
            "Positive/negative autocorrelation is a potential persistence/reversal diagnostic, not a trading signal or return forecast. Ljung-Box and ARCH-LM use demeaned observed returns; fitted-residual tests belong to later modeling.",
            "No certified historical vintage or investable universe. No model approval, no forecast, no optimizer use."]}


def validate_diagnostics(value,panel):
    """Bind diagnostic configuration, coverage and test-lag families to the panel."""
    if value.get("revision")!="1.1.2" or value["research_only"] is not True or value["execution_permission"] is not False or value["alpha"]!=ALPHA:
        raise ValueError("Invalid diagnostic contract")
    lags=validate_lag_config(value["requested_lags"])
    minimum=value["minimum_sample"]
    if list(lags)!=value["requested_lags"] or not {1,4}.issubset(lags) or type(minimum) is not int or minimum<30:
        raise ValueError("Invalid diagnostic configuration")
    rows=defaultdict(list)
    for row in panel["rows"]:
        r=dict(zip(COLUMNS,row));rows[r["asset_id"]].append(r)
    for rr in rows.values():rr.sort(key=lambda v:v["timestamp"])
    bands={}
    for r in value["series"]:
        x,sample=last_contiguous(rows[r["asset_id"]],r["source_field"])
        if r["sample"]!=sample or r["sample_size"]!=len(x) or r["minimum_required"]!=minimum:
            raise ValueError("Diagnostic sample mismatch")
        dep=r["dependence"]
        if dep is None:continue
        n=len(x)
        if n<=0:raise ValueError("Invalid dependence sample")
        band=bands.setdefault(n,WHITE_NOISE_Z/math.sqrt(n))
        chosen=[l for l in lags if l<=min(max(lags),n//5,n//2-1)]
        if dep["sample_size"]!=n or dep["requested_lags"]!=list(lags) or dep["effective_lags"]!=chosen:
            raise ValueError("Diagnostic lag mismatch")
        if dep["status"]!="RESEARCH_ONLY":continue
        for family in ("acf","pacf","ljung_box","arch_lm"):
            values=dep[family]
            expected=list(range(1,max(chosen)+1)) if family in ("acf","pacf") and chosen else chosen
            if [v["lag"] for v in values]!=expected:raise ValueError("Diagnostic test family mismatch")
            if any(not 0<=v["p_value"]<=1 for v in values):raise ValueError("Invalid diagnostic p-value")
            adjusted=holm([{"p_value":v["p_value"]} for v in values])
            for a,b in zip(values,adjusted):
                if a["p_value_holm"]!=b["p_value_holm"] or a["significant_holm"]!=b["significant_holm"]:
                    raise ValueError("Diagnostic Holm mismatch")
                if family in ("acf","pacf"):
                    if not math.isfinite(a["coefficient"]) or a["white_noise_band"]!=band:
                        raise ValueError("Invalid correlation chart")
                elif not math.isfinite(a["statistic"]):raise ValueError("Invalid test statistic")
    return True
