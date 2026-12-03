"""1.4.4: fixed Mundlak covariance sensitivity on the original matched sample."""
import math
import numpy as np
from scipy.stats import chi2
from econometrics_panel_regression import make_sample,FEATURES,MIN_ENTITIES,MIN_DATES
from econometrics_research_extensions import COV_SPECS,envelope,safe_fit,covariance_diagnostics,joint_means_test

def build_mundlak_sensitivity(panel,cross):
    from linearmodels.panel import RandomEffects
    frame,sample=make_sample(panel,cross)
    out={**envelope("1.4.4","INSUFFICIENT_DATA"),"sample":sample,"methods":[],
         "notes":["Same retrospective CRE design and sample for every fixed covariance estimator.",
                  "Full covariance and tested mean-coefficient block diagnosed separately; joint test requires both valid full covariance and positive definite restriction block.",
                  "Rank-deficient PSD full covariance may support individual contrasts; no matrix repair, pseudo-inverse or selection by p-value.",
                  "Full-sample entity means are not historical predictive features. Alternative inference assumptions are not interchangeable."]}
    if sample["entities"]<MIN_ENTITIES or sample["dates"]<MIN_DATES:return out
    x=frame[list(FEATURES)].copy();x.insert(0,"const",1.)
    means=[]
    for k in FEATURES:
        m="mean_"+k;means.append(m);x[m]=frame[k].groupby(level=0).transform("mean")
    try:
        model=RandomEffects(frame["y"],x)
    except Exception as exc:
        out.update(status="FIT_FAILED",reason=str(exc)[:160]);return out
    for name,options in COV_SPECS.items():
        fit,result=safe_fit(model,frame,list(x.columns),options)
        row={"method":name,"estimate":result,"restriction_covariance":None,"joint_test":{"status":"UNAVAILABLE"}}
        if fit is not None:
            try:
                row["restriction_covariance"]=covariance_diagnostics(fit.cov.loc[means,means])
                if result["covariance"]["status"]!="DESCRIPTIVE":
                    row["joint_test"]={"status":"INVALID_CLUSTER_COVARIANCE"}
                else:row["joint_test"]=joint_means_test(fit,means)
            except (ValueError,KeyError,np.linalg.LinAlgError):
                row["joint_test"]={"status":"INVALID_COVARIANCE"}
        out["methods"].append(row)
    out["status"]="RESEARCH_ONLY" if any(r["estimate"]["status"]=="RESEARCH_ONLY" for r in out["methods"]) else "FIT_FAILED"
    return out

def validate_mundlak_sensitivity(value,panel,cross):
    _,sample=make_sample(panel,cross)
    if value["version"]!="1.4.4" or value["sample"]!=sample or value["research_only"] is not True or value["execution_permission"] is not False or value["forecast_permission"] is not False:
        raise ValueError("Mundlak sensitivity contract")
    insufficient=sample["entities"]<MIN_ENTITIES or sample["dates"]<MIN_DATES
    if insufficient:
        if value["status"]!="INSUFFICIENT_DATA" or value["methods"]:raise ValueError("Mundlak sample gate")
        return True
    if not value["methods"]:
        if value["status"]!="FIT_FAILED" or not value.get("reason"):raise ValueError("Missing Mundlak results")
        return True
    if [r["method"] for r in value["methods"]]!=list(COV_SPECS):raise ValueError("Mundlak method order")
    status="RESEARCH_ONLY" if any(r["estimate"]["status"]=="RESEARCH_ONLY" for r in value["methods"]) else "FIT_FAILED"
    if value["status"]!=status:raise ValueError("Mundlak status")
    anchor=None
    for row in value["methods"]:
        r=row["estimate"];test=row["joint_test"]
        if r["status"]!="RESEARCH_ONLY":
            if r["status"]!="FIT_FAILED" or r["coefficients"] or test["status"]!="UNAVAILABLE":raise ValueError("Invalid failed fit")
            continue
        if r["nobs"]!=sample["observations"] or [c["feature"] for c in r["coefficients"]]!=["const",*FEATURES,*["mean_"+k for k in FEATURES]]:raise ValueError("Mundlak specification")
        coeff=[c["coefficient"] for c in r["coefficients"]]
        if not all(math.isfinite(v) for v in coeff):raise ValueError("Nonfinite Mundlak coefficient")
        if anchor is None:anchor=coeff
        elif not np.allclose(anchor,coeff,rtol=1e-9,atol=1e-12):raise ValueError("Covariance changed coefficients")
        if r["covariance"]["status"]!="DESCRIPTIVE":
            if any(c["se"] is not None or c["p_value"] is not None for c in r["coefficients"]) or test["status"]=="DESCRIPTIVE":raise ValueError("Invalid full covariance inference")
        for c in r["coefficients"]:
            if c["se"] is not None and (not math.isfinite(c["se"]) or c["se"]<=0):raise ValueError("Invalid SE")
            if c["p_value"] is not None and not 0<=c["p_value"]<=1:raise ValueError("Invalid p")
        if test["status"]=="DESCRIPTIVE":
            block=row["restriction_covariance"]
            if block is None or block["status"]!="DESCRIPTIVE" or block["rank"]!=len(FEATURES) or test["df"]!=len(FEATURES) or not math.isfinite(test["statistic"]) or test["statistic"]<0 or not math.isclose(test["p_value"],float(chi2.sf(test["statistic"],test["df"])),rel_tol=1e-12,abs_tol=1e-15):raise ValueError("Invalid Wald test")
    return True
