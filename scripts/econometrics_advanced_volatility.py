"""1.3.5–1.3.7: fixed-initial-fit retrospective risk research, never live forecasts."""
import math
from collections import Counter
import numpy as np
from scipy.special import xlogy
from scipy.stats import norm, t, chi2
from econometrics_volatility import baseline, fit_candidate, parameter_persistence, positive
from econometrics_walkforward import grid_series, valid_return
from econometrics_panel import validate_panel

TRAIN=104
MAX_TARGETS=520
HORIZONS=(1,4,12)
NAMES=("HISTORICAL_26","EWMA","GARCH_NORMAL","GARCH_T")
TAILS=(.05,.01)

def common_anchor(n):
    # A price-derived weekly return needs two grid marks. The canonical
    # panel starts with a price-only row, so reserve it before training.
    # Fixed calendar rule: never move the origin after inspecting returns.
    return min(max(TRAIN+1,n-MAX_TARGETS),n)

def envelope(version,status):
    return dict(version=version,status=status,research_only=True,execution_permission=False,forecast_permission=False)

def fit_initial(train,name):
    v,fit=fit_candidate(train,name)
    return {"initial_variance_pp2":v,"fit":fit,"reason":None}

def check_fit(record,train,name):
    if set(record)!={"initial_variance_pp2","fit","reason"}:raise ValueError("Invalid initial fit contract")
    if record["reason"] is not None:
        if not isinstance(record["reason"],str) or not record["reason"] or record["fit"] is not None or record["initial_variance_pp2"] is not None:
            raise ValueError("Invalid failed fit")
        return
    f=record["fit"]
    if not positive(record["initial_variance_pp2"]) or not isinstance(f,dict) or f.get("converged") is not True:
        raise ValueError("Invalid initial fit")
    if not math.isclose(f["training_rms_pp"],float(np.sqrt(np.mean(train**2))),rel_tol=1e-12):
        raise ValueError("Initial fit scale mismatch")
    if f["persistence"]!=parameter_persistence(f["parameters_normalized"],name):
        raise ValueError("Initial persistence mismatch")

def failed(reason):
    return {"initial_variance_pp2":None,"fit":None,"reason":reason}

def garch_parameters(record):
    f=record["fit"];p=f["parameters_normalized"];scale=f["training_rms_pp"]
    return p["omega"]*scale**2,p["alpha[1]"],p["beta[1]"],p.get("nu")

def future_variance(v,omega,persistence,h):
    # Sum of conditional second moments of zero-mean weekly increments,
    # not variance of compounded simple returns.
    total=0.
    for _ in range(h):
        total+=v
        v=omega+persistence*v
    return total

def risk_limits(v,name,nu,alpha):
    # Loss thresholds expressed as lower-tail returns in percentage points.
    sigma=math.sqrt(v)
    if name=="GARCH_T":
        z=float(t.ppf(alpha,nu));scale=math.sqrt((nu-2)/nu)
        q=z*scale*sigma
        e=-float(t.pdf(z,nu))*(nu+z*z)/(nu-1)/alpha*scale*sigma
    else:
        z=float(norm.ppf(alpha));q=z*sigma;e=-float(norm.pdf(z))/alpha*sigma
    if not (math.isfinite(e) and math.isfinite(q) and e<q<0):raise ValueError("Invalid tail limits")
    return q,e

def binary_ll(k,n,p):
    return float(xlogy(k,p)+xlogy(n-k,1-p))

def tail_metrics(actual,variances,name,nu,alpha):
    target_n=len(actual)
    n=sum(y is not None and positive(v) for y,v in zip(actual,variances))
    out={"alpha":alpha,"n":n,"target_n":target_n,"minimum_test_n":int(math.ceil(5/alpha)),
         "status":"INSUFFICIENT_DATA","exceptions":None,"exception_rate":None,
         "mean_var_pp":None,"mean_es_pp":None,"mean_fz0":None,
         "kupiec":{"status":"INSUFFICIENT_DATA","statistic":None,"p_value":None},
         "christoffersen":{"status":"INSUFFICIENT_DATA","independence_lr":None,"independence_p":None,"conditional_coverage_lr":None,"conditional_coverage_p":None,"transitions":None}}
    if not n:return out
    if len(variances)!=target_n or n!=target_n:
        out["status"]="INCOMPLETE";return out
    limits=[risk_limits(v,name,nu,alpha) for v in variances]
    q=np.array([a for a,b in limits]);e=np.array([b for a,b in limits]);y=np.asarray(actual)
    hits=y<q;k=int(hits.sum())
    # Fissler-Ziegel FZ0 loss, zero-mean lower-tail return convention.
    score=-hits.astype(float)*(q-y)/(alpha*e)+q/e+np.log(-e)-1
    out.update(exceptions=k,exception_rate=k/n,mean_var_pp=float(q.mean()),mean_es_pp=float(e.mean()),mean_fz0=float(score.mean()))
    if n<out["minimum_test_n"]:return out
    lr=max(0.,2*(binary_ll(k,n,k/n)-binary_ll(k,n,alpha)))
    out["status"]="RESEARCH_ONLY"
    out["kupiec"]={"status":"RESEARCH_ONLY","statistic":lr,"p_value":float(chi2.sf(lr,1))}
    trans=np.zeros((2,2),dtype=int)
    for a,b in zip(hits[:-1],hits[1:]):trans[int(a),int(b)]+=1
    c=out["christoffersen"];c["transitions"]=trans.tolist()
    # Sparse transition cells make the usual asymptotic LR inference unreliable.
    marg=trans.sum(axis=0);rows=trans.sum(axis=1)
    expected=np.outer(rows,marg)/(n-1)
    if np.min(expected)<5:
        c["status"]="SPARSE_TRANSITIONS";return out
    p=float(marg[1]/(n-1));ll0=binary_ll(int(marg[1]),n-1,p)
    ll1=sum(binary_ll(int(trans[i,1]),int(rows[i]),float(trans[i,1]/rows[i])) for i in (0,1))
    ind=max(0.,2*(ll1-ll0))
    c.update(status="RESEARCH_ONLY",independence_lr=ind,independence_p=float(chi2.sf(ind,1)),
             conditional_coverage_lr=lr+ind,conditional_coverage_p=float(chi2.sf(lr+ind,2)))
    return out

def variance_metrics(pred,actual):
    if not pred or len(pred)!=len(actual) or not all(positive(v) for v in pred) or any(y is None for y in actual):
        return None
    v=np.asarray(pred);y=np.asarray(actual)
    q=float(np.mean(np.log(v)+y/v));mse=float(np.mean((v-y)**2))
    return {"qlike":q,"variance_mse_pp4":mse,"variance_rmse_pp2":math.sqrt(mse)} if math.isfinite(q) and math.isfinite(mse) else None

def evaluate_series(values,dates,anchor,initial=None):
    target=values[anchor:];train=values[anchor-TRAIN:anchor] if anchor>=TRAIN else []
    eligible=len(train)==TRAIN and all(valid_return(v) for v in train) and bool(target)
    x=np.asarray(train,float)*100 if eligible else None
    actual=[float(v)*100 if valid_return(v) else None for v in target]
    out={"training_n":len(train) if eligible else 0,"train_start":dates[anchor-TRAIN] if eligible else None,
         "train_end":dates[anchor-1] if eligible else None,"status":"INSUFFICIENT_DATA","candidates":[]}
    for name in NAMES:
        record=None;omega=persistence=nu=long_run=None
        if name.startswith("GARCH"):
            if initial is not None:
                record=initial[name]
            elif not eligible:
                record=failed("INSUFFICIENT_CONTIGUOUS_INITIAL_TRAIN")
            else:
                try:record=fit_initial(x,name)
                except Exception as exc:record=failed(str(exc)[:160] or type(exc).__name__)
            if not eligible:
                if record!=failed("INSUFFICIENT_CONTIGUOUS_INITIAL_TRAIN"):raise ValueError("Blocked initial fit")
            else:check_fit(record,x,name)
            if record["reason"] is None:
                omega,a,b,nu=garch_parameters(record);persistence=a+b;long_run=omega/(1-persistence)
        elif name=="EWMA":persistence=1.
        v=None;history=[];alive=eligible
        if eligible:
            history=list(x)
            v=record["initial_variance_pp2"] if record is not None else baseline(x,name)
        sums={str(h):[] for h in HORIZONS}
        for y in actual:
            ok=alive and positive(v)
            for h in HORIZONS:
                f=future_variance(v,omega,persistence,h) if ok and omega is not None else h*v if ok else None
                sums[str(h)].append(float(f) if positive(f) else None)
            if y is None:
                alive=False;v=None;continue  # no gap bridging / no post-origin reselection
            if not ok:
                alive=False;v=None;continue
            if name=="HISTORICAL_26":
                history.append(y);v=float(np.mean(np.asarray(history[-26:])**2))
            elif name=="EWMA":v=.94*v+.06*y*y
            else:v=omega+a*y*y+b*v
        horizons=[]
        for h in HORIZONS:
            count=max(0,len(actual)-h+1)
            pred=sums[str(h)][:count]
            realized=[sum(z*z for z in actual[i:i+h]) if all(z is not None for z in actual[i:i+h]) else None for i in range(count)]
            valid=sum(p is not None and y is not None for p,y in zip(pred,realized))
            m=variance_metrics(pred,realized)
            horizons.append({"weeks":h,"target_windows":count,"valid_windows":valid,"status":"RESEARCH_ONLY" if m is not None else "INSUFFICIENT_DATA" if not eligible or not count else "INCOMPLETE",
                             "metrics":m,"last_historical_annualized_vol_pp":math.sqrt(52*pred[-1]/h) if m is not None else None})
        tail=[tail_metrics(actual,sums["1"],name,nu,a0) for a0 in TAILS]
        out["candidates"].append({"name":name,"initial_fit":record,"persistence":persistence if eligible else None,"long_run_variance_pp2":long_run,
                                  "variance_pp2":sums["1"],"horizons":horizons,"tails":tail})
    if eligible:out["status"]="RESEARCH_ONLY" if any(c["horizons"][0]["metrics"] is not None for c in out["candidates"][2:]) else "INCOMPLETE"
    return out

def covariance_matrix(correlation,variance):
    v=np.asarray(variance,float)
    if not np.all(np.isfinite(v)) or np.any(v<=0):raise ValueError("INVALID_VARIANCE")
    d=np.sqrt(v);cov=correlation*np.outer(d,d)
    if not np.isfinite(cov).all() or not np.allclose(cov,cov.T,rtol=1e-12,atol=1e-12):raise ValueError("INVALID_COVARIANCE")
    eig=np.linalg.eigvalsh(cov);tol=max(1e-12,float(np.max(np.abs(eig)))*1e-10)
    if eig.min() < -tol:raise ValueError("NON_PSD_COVARIANCE")
    return cov,float(eig.min()),tol

def build_covariance(panel,series,rows,anchor):
    assets={a["asset_id"] for a in panel["assets"] if a["kind"]=="asset" and a.get("bucket") in ("global_equity","taiwan_equity") and not a.get("fund")}
    ids=sorted(k for k,(meta,v) in series.items() if k in assets and meta["series"]=="twd_total_simple_return_proxy" and rows[k]["training_n"]==TRAIN)
    out={**envelope("1.3.7","INSUFFICIENT_DATA"),"asset_ids":ids,"correlation":None,"weights":None,
         "method":"FIXED_INITIAL_104_WEEK_PEARSON_CORRELATION","candidates":[],"reason":None}
    if len(ids)<2:out["reason"]="INSUFFICIENT_INITIAL_COHORT";return out
    training=np.asarray([series[k][1][anchor-TRAIN:anchor] for k in ids],float)*100
    if np.any(np.std(training,axis=1)<=1e-12):out["reason"]="CONSTANT_INITIAL_SERIES";return out
    corr=np.corrcoef(training);w=np.ones(len(ids))/len(ids)
    try:covariance_matrix(corr,np.ones(len(ids)))
    except ValueError as exc:out["reason"]=str(exc);return out
    out.update(correlation=corr.tolist(),weights=w.tolist())
    actual=[]
    for i in range(anchor,len(panel["timestamps"])):
        v=[series[k][1][i] for k in ids]
        actual.append(float((w@np.asarray(v,float)*100)**2) if all(valid_return(y) for y in v) else None)
    for j,name in enumerate(NAMES):
        pred=[];last=None;mins=[];reason=None
        for i in range(len(actual)):
            vs=[rows[k]["candidates"][j]["variance_pp2"][i] for k in ids]
            if not all(positive(v) for v in vs):
                pred.append(None);reason="MISSING_COMPONENT_VARIANCE";continue
            try:
                cov,eig,tol=covariance_matrix(corr,vs);p=float(w@cov@w)
                if not positive(p):raise ValueError("INVALID_PORTFOLIO_VARIANCE")
                pred.append(p);mins.append(eig)
                if i==len(actual)-1:last={"matrix_pp2":cov.tolist(),"minimum_eigenvalue":eig,"psd_tolerance":tol}
            except (ValueError,np.linalg.LinAlgError) as exc:
                pred.append(None);reason=str(exc)
        m=variance_metrics(pred,actual)
        out["candidates"].append({"name":name,"status":"RESEARCH_ONLY" if m is not None else "INCOMPLETE","metrics":m,
                                  "valid_targets":sum(p is not None and y is not None for p,y in zip(pred,actual)),"minimum_eigenvalue":min(mins) if mins else None,
                                  "last_historical_covariance":last,"portfolio_variance_pp2":pred,"reason":reason or ("MISSING_REALIZED_TARGET" if any(y is None for y in actual) else None)})
    out["status"]="RESEARCH_ONLY" if any(c["metrics"] is not None for c in out["candidates"][2:]) else "INCOMPLETE"
    return out

def build_advanced(panel,cross,initial_rows=None):
    validate_panel(panel)
    dates=panel["timestamps"];anchor=common_anchor(len(dates))
    series={m["asset_id"]:(m,v) for m,v in grid_series(panel,cross)}
    rows={}
    for key,(meta,values) in series.items():
        initial=None if initial_rows is None else {c["name"]:c["initial_fit"] for c in initial_rows[key]["candidates"] if c["name"].startswith("GARCH")}
        rows[key]={"asset_id":key,"ticker":meta["ticker"],"series":meta["series"],**evaluate_series(values,dates,anchor,initial)}
    status="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows.values()) else "INSUFFICIENT_DATA"
    tail_status="RESEARCH_ONLY" if any(t["status"]=="RESEARCH_ONLY" for r in rows.values() for c in r["candidates"][2:] for t in c["tails"]) else "INSUFFICIENT_DATA"
    covariance=build_covariance(panel,series,rows,anchor)
    return {"revision":"1.3.7","research_only":True,"execution_permission":False,"forecast_permission":False,
            "target_dates":dates[anchor:],"training_weeks":TRAIN,"maximum_target_weeks":MAX_TARGETS,
            "horizons":list(HORIZONS),"candidate_names":list(NAMES),"rows":list(rows.values()),
            "status_counts":dict(Counter(r["status"] for r in rows.values())),
            "diagnostics":envelope("1.3.5",status),"tail_backtesting":envelope("1.3.6",tail_status),"covariance":covariance,
            "notes":["Fixed initial 104-week fit after reserving the first price-only grid row; historical one-step variance recursion, last at most 520 target weeks, no re-estimation or gap bridging. Current-vintage retrospective, not independent holdout or certified PIT.",
                     "Multi-horizon sum of zero-mean weekly conditional second moments vs sum of squared returns; overlapping horizons descriptive only; annualization uses sqrt(52/h). EWMA unit persistence, no long-run variance; GJR/EGARCH retained in 1.3, not extrapolated here.",
                     "Gaussian tails for historical/EWMA/GARCH Normal, standardized Student-t for GARCH-t. FZ0 lower is better; mean VaR/ES are return thresholds in pp. Complete matched target window required for metrics; Kupiec requires at least five expected exceptions, Christoffersen additionally requires all expected transition cells >=5. No skill/promotion claim.",
                     "Fixed initial eligible TWD adjusted-proxy equity basket, equal weights reset weekly, not actual portfolio; no future completeness filter. Fixed Pearson correlation; PSD check without repair. No costs, covariance optimization or live output."]}

def validate_advanced(report,panel,cross):
    rows={r["asset_id"]:r for r in report["rows"]}
    if len(rows)!=len(report["rows"]):raise ValueError("Duplicate advanced volatility identity")
    if set(rows)!={m["asset_id"] for m,v in grid_series(panel,cross)}:raise ValueError("Advanced volatility coverage mismatch")
    # Reconstruct every path, metric, covariance and gate from the canonical
    # panel and stored initial fit; no second expensive numerical estimation.
    if build_advanced(panel,cross,rows)!=report:raise ValueError("Advanced volatility contract mismatch")
    return True
