"""Retrospective diagnostics, not model selection or production inference."""
from collections import Counter, defaultdict
import math
import warnings
import numpy as np
from scipy.stats import chi2
from econometrics_models import NAMES as RETURN_NAMES,BASELINES as RETURN_BASELINES
from econometrics_volatility import NAMES as VOL_NAMES
from econometrics_panel_regression import make_sample,FEATURES,MIN_ENTITIES,MIN_DATES,finite
from econometrics_panel import COLUMNS

EXTENDED=(*FEATURES,"momentum_6m","market_beta_52w")
COV_SPECS={
    "TWO_WAY":{"cov_type":"clustered","cluster_entity":True,"cluster_time":True,"group_debias":True},
    "ENTITY":{"cov_type":"clustered","cluster_entity":True,"group_debias":True},
    "TIME":{"cov_type":"clustered","cluster_time":True,"group_debias":True},
    "DRISCOLL_KRAAY_4":{"cov_type":"kernel","kernel":"bartlett","bandwidth":4}}
def envelope(version,status="RESEARCH_ONLY"):
    return {"version":version,"status":status,"research_only":True,"execution_permission":False,"forecast_permission":False}

def model_outliers(panel,returns,vol):
    groups=[]
    for family,names,metric,baselines in ((returns,RETURN_NAMES,"rmse_pp",RETURN_BASELINES),(vol,VOL_NAMES,"qlike",VOL_NAMES[:2])):
        latest=panel["timestamps"][-8:]
        for name in names[len(baselines):]:
            for base in baselines:
                by=defaultdict(list)
                for row in family["rows"]:
                    if [f["target_date"] for f in row["folds"]]!=latest:continue
                    c={m["name"]:m for m in row["candidates"]}
                    if any(k not in c or c[k]["status"]!="RESEARCH_ONLY" or c[k]["metrics"] is None for k in (name,base)):continue
                    diff=c[base]["metrics"][metric]-c[name]["metrics"][metric]
                    if not math.isfinite(diff):continue
                    by[row["series"]].append((row,c,diff))
                for series,items in sorted(by.items()):
                    diffs=[i[2] for i in items];total=sum(diffs)
                    ordered=sorted(items,key=lambda i:(i[2],i[0]["asset_id"]))
                    worst=[]
                    for row,c,d in ordered[:5]:
                        folds=[]
                        for j,f in enumerate(row["folds"]):
                            if metric=="qlike":
                                y=f["realized_squared_return_pp2"]
                                a=c[name]["variance_pp2"][j];b=c[base]["variance_pp2"][j]
                                delta=math.log(b)+y/b-math.log(a)-y/a
                            else:
                                a=c[name]["errors_pp"][j];b=c[base]["errors_pp"][j]
                                delta=b*b-a*a
                            folds.append({"date":f["target_date"],"loss_difference":finite(delta)})
                        worst.append({"asset_id":row["asset_id"],"ticker":row["ticker"],"loss_difference":d,
                            "worst_folds":sorted(folds,key=lambda f:f["loss_difference"] if f["loss_difference"] is not None else math.inf)[:3]})
                    loo=[(total-d)/(len(diffs)-1) for d in diffs] if len(diffs)>1 else []
                    groups.append({"metric":metric,"series":series,"model":name,"baseline":base,"assets":len(diffs),
                        "mean":float(np.mean(diffs)),"median":float(np.median(diffs)),
                        "q10":float(np.quantile(diffs,.1)),"q90":float(np.quantile(diffs,.9)),
                        "leave_one_out_min":min(loo) if loo else None,"leave_one_out_max":max(loo) if loo else None,"worst_assets":worst})
    failures=[]
    for family,label in ((returns,"RETURN"),(vol,"VOLATILITY")):
        for r in family["rows"]:
            if r["status"]!="RESEARCH_ONLY" or any(m["failures"] or m["status"]!="RESEARCH_ONLY" for m in r["candidates"]):
                failures.append({"family":label,"ticker":r["ticker"],"asset_id":r["asset_id"],"status":r["status"],
                    "sample_size":r["sample_size"],"models":[{"name":m["name"],"status":m["status"],"failures":m["failures"]}
                    for m in r["candidates"] if m["status"]!="RESEARCH_ONLY"]})
    # Inspect the biggest absolute local NAV price-return moves; no corrections.
    assets={a["asset_id"]:a for a in panel["assets"] if a.get("fund")}
    moves=defaultdict(list)
    previous={}
    for values in panel["rows"]:
        r=dict(zip(COLUMNS,values));aid=r["asset_id"]
        if aid not in assets:continue
        prev=previous.get(aid);previous[aid]=r
        v=r["local_price_return"]
        if v is None or not math.isfinite(v):continue
        moves[aid].append({"date":r["timestamp"],"return":v,"raw_price":r["raw_price"],
            "previous_raw_price":prev["raw_price"] if prev else None,"price_date":r["price_date"],
            "previous_price_date":prev["price_date"] if prev else None,"quality":r["quality"],"reason":r["reason"]})
    fund_audit=[{"asset_id":a,"ticker":assets[a]["ticker"],"largest_moves":sorted(m,key=lambda x:-abs(x["return"]))[:5]} for a,m in sorted(moves.items())]
    return {**envelope("1.3.4"),"loss_sensitivity":groups,"failure_rows":failures,"fund_price_audit":fund_audit,
        "notes":["Aligned latest eight weeks; baseline minus model loss. Fold diagnostics use squared error for RMSE family and QLIKE for volatility.",
            "Leave-one-asset-out is descriptive sensitivity, not independent significance or a data exclusion rule.",
            "Extreme NAV moves are observations to verify against provider data, not automatically classified as errors."]}

def covariance_diagnostics(cov):
    a=np.asarray(cov,float);a=(a+a.T)/2
    if not np.isfinite(a).all():return {"status":"NONFINITE_COVARIANCE","eigenvalues":[],"diagonal":[]}
    eig=np.linalg.eigvalsh(a);tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
    status="DESCRIPTIVE" if np.min(eig)>=-tol and np.all(np.diag(a)>0) else "INVALID_COVARIANCE"
    return {"status":status,"eigenvalues":[float(e) for e in eig],"diagonal":[float(v) for v in np.diag(a)],
            "tolerance":tol,"rank":int(np.sum(eig>tol))}

def fit_summary(fit,expected_n,features):
    if fit.nobs!=expected_n or set(fit.params.index)!=set(features) or not np.isfinite(fit.params.to_numpy()).all():
        raise ValueError("COMMON_SAMPLE_OR_SPEC_MISMATCH")
    cov=covariance_diagnostics(fit.cov.loc[list(features),list(features)])
    valid=cov["status"]=="DESCRIPTIVE"
    return {"status":"RESEARCH_ONLY","nobs":int(fit.nobs),"covariance":cov,
            "coefficients":[{"feature":k,"coefficient":float(fit.params[k]),"se":finite(fit.std_errors[k]) if valid else None,
                "p_value":finite(fit.pvalues[k]) if valid else None} for k in features]}

def fit_options(model,frame,features,options):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fit=model.fit(debiased=True,**options)
        out=fit_summary(fit,len(frame),features)
        out["warnings"]=list(dict.fromkeys(str(w.message)[:160] for w in caught))[:6]
    return fit,out

def safe_fit(model,frame,features,options):
    try:return fit_options(model,frame,features,options)
    except Exception as e:return None,{"status":"FIT_FAILED","reason":str(e)[:160],"coefficients":[]}

def joint_means_test(fit,means):
    a=np.asarray(fit.cov.loc[means,means],float);a=(a+a.T)/2
    b=np.asarray(fit.params.loc[means],float)
    if not np.isfinite(a).all() or not np.isfinite(b).all():return {"status":"INVALID_COVARIANCE"}
    eig=np.linalg.eigvalsh(a);tol=max(float(np.max(np.abs(eig)))*1e-10,1e-15)
    if np.min(eig)<=tol:return {"status":"SINGULAR_OR_INDEFINITE_COVARIANCE","minimum_eigenvalue":float(np.min(eig))}
    q=float(b@np.linalg.solve(a,b))
    if not math.isfinite(q) or q<0:return {"status":"INVALID_STATISTIC"}
    return {"status":"DESCRIPTIVE","statistic":q,"df":len(means),"p_value":float(chi2.sf(q,len(means)))}

def panel_extensions(panel,cross):
    from linearmodels.panel import PooledOLS,PanelOLS,RandomEffects
    frame,sample=make_sample(panel,cross)
    cov={**envelope("1.4.1","INSUFFICIENT_DATA"),"sample":sample,"models":[],"random_effects":None}
    cre={**envelope("1.4.2","INSUFFICIENT_DATA"),"sample":sample,"result":None,"joint_test":{"status":"UNAVAILABLE"}}
    extended,esample=make_sample(panel,cross,EXTENDED)
    robustness={**envelope("1.4.3","INSUFFICIENT_DATA"),"sample":esample,"specifications":[],"extended_features":list(EXTENDED),
        "notes":["Both fixed specs use the extended complete-case intersection. No filling, no tuning, no ranking by p-value.",
                 "Full retrospective association only; benchmark beta is a trailing proxy, not a verified factor exposure."]}
    if sample["entities"]>=MIN_ENTITIES and sample["dates"]>=MIN_DATES:
        x=frame[list(FEATURES)].copy();x.insert(0,"const",1.);y=frame["y"];keys=list(x.columns)
        constructors={"POOLED_OLS":lambda:PooledOLS(y,x),"ENTITY_FE":lambda:PanelOLS(y,x,entity_effects=True),
            "RANDOM_EFFECTS":lambda:RandomEffects(y,x),"TWO_WAY_FE":lambda:PanelOLS(y,x,entity_effects=True,time_effects=True)}
        for name,ctor in constructors.items():
            out={"name":name,"estimates":[]}
            try:
                model=ctor()
                for label,opt in COV_SPECS.items():
                    fit,result=safe_fit(model,frame,keys,opt)
                    out["estimates"].append({"method":label,**result})
                    if name=="RANDOM_EFFECTS" and label=="TWO_WAY" and fit is not None:
                        dec=fit.variance_decomposition
                        theta=np.asarray(fit.theta,float).ravel()
                        cov["random_effects"]={"variance_decomposition":{str(k):finite(v) for k,v in dec.items()},
                            "theta_min":finite(np.min(theta)),"theta_median":finite(np.median(theta)),"theta_max":finite(np.max(theta)),
                            "zero_entity_variance":bool(float(dec["Effects"])==0.)}
            except Exception as e:out["reason"]=str(e)[:160]
            cov["models"].append(out)
        cov["status"]="RESEARCH_ONLY" if any(e["status"]=="RESEARCH_ONLY" for m in cov["models"] for e in m["estimates"]) else "FIT_FAILED"
        # Means over each entity's observed retrospective estimation sample.
        # Not available as of historical signal dates; never an OOS feature.
        z=x.copy();means=[]
        for k in FEATURES:
            name="mean_"+k;means.append(name)
            z[name]=frame[k].groupby(level=0).transform("mean")
        try:
            fit,result=safe_fit(RandomEffects(y,z),frame,list(z.columns),COV_SPECS["TWO_WAY"])
            cre["result"]=result
            cre["status"]=result["status"]
            if fit is not None and result["covariance"]["status"]=="DESCRIPTIVE":
                cre["joint_test"]=joint_means_test(fit,means)
            elif fit is not None:cre["joint_test"]={"status":"INVALID_CLUSTER_COVARIANCE"}
        except Exception as e:
            cre.update(status="FIT_FAILED",result={"status":"FIT_FAILED","reason":str(e)[:160],"coefficients":[]})
    if esample["entities"]>=MIN_ENTITIES and esample["dates"]>=MIN_DATES:
        for name,features in (("BASE_ON_INTERSECTION",FEATURES),("EXTENDED_ON_INTERSECTION",EXTENDED)):
            x=extended[list(features)].copy();x.insert(0,"const",1.)
            try:
                _,out=safe_fit(PanelOLS(extended["y"],x,entity_effects=True),extended,list(x.columns),COV_SPECS["TWO_WAY"])
            except Exception as e:out={"status":"FIT_FAILED","reason":str(e)[:160],"coefficients":[]}
            robustness["specifications"].append({"name":name,**out})
        robustness["status"]="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in robustness["specifications"]) else "FIT_FAILED"
    return cov,cre,robustness

def validate_extensions(report,panel,cross,returns,vol):
    if report["model_failure_diagnostics"]!=model_outliers(panel,returns,vol):raise ValueError("Outlier diagnostics mismatch")
    _,sample=make_sample(panel,cross);_,extended=make_sample(panel,cross,EXTENDED)
    for key,version,expected in (("panel_covariance_diagnostics","1.4.1",sample),("panel_mundlak","1.4.2",sample),("panel_robustness","1.4.3",extended)):
        r=report[key]
        if r["version"]!=version or r["sample"]!=expected or r["research_only"] is not True or r["execution_permission"] is not False or r["forecast_permission"] is not False:
            raise ValueError("Panel extension contract mismatch")
        insufficient=expected["entities"]<MIN_ENTITIES or expected["dates"]<MIN_DATES
        if insufficient != (r["status"]=="INSUFFICIENT_DATA"):raise ValueError("Panel extension sample gate mismatch")
        if report["phases"][version]!=r["status"]:raise ValueError("Panel extension phase mismatch")
        results=[v for m in r.get("models",[]) for v in m["estimates"]]+r.get("specifications",[])+([r["result"]] if r.get("result") is not None else [])
        if insufficient and results:raise ValueError("Blocked panel extension results")
        for v in results:
            if v["status"]!="RESEARCH_ONLY":continue
            if v["nobs"]!=expected["observations"]:raise ValueError("Panel extension sample mismatch")
            for c in v["coefficients"]:
                if not math.isfinite(c["coefficient"]):raise ValueError("Invalid coefficient")
                if v["covariance"]["status"]!="DESCRIPTIVE" and (c["se"] is not None or c["p_value"] is not None):raise ValueError("Invalid inference")
                if c["p_value"] is not None and not 0<=c["p_value"]<=1:raise ValueError("Invalid p-value")
        test=r.get("joint_test",{})
        if test.get("status")=="DESCRIPTIVE":
            if test["df"]!=len(FEATURES) or not math.isfinite(test["statistic"]) or test["statistic"]<0 or not math.isclose(test["p_value"],float(chi2.sf(test["statistic"],test["df"])),rel_tol=1e-12,abs_tol=1e-15):
                raise ValueError("Invalid Mundlak statistic")
    if report["phases"]["1.3.4"]!="RESEARCH_ONLY":raise ValueError("Outlier phase mismatch")
    return True
