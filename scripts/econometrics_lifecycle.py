"""Private model lifecycle. No live promotion, execution or mutation of official artifacts."""
from pathlib import Path
import json
import math
import numpy as np
import pandas as pd
from econometrics_historical_research import FLAGS
from econometrics_prospective import digest
from econometrics_prospective_economic import dateplus,valid
from econometrics_panel_oos import MODELS
from econometrics_panel_factor import HORIZONS,compound
from econometrics_shadow_optimizer import inputs,collect_fits,build_shadow,RISK_NAMES,RETURN_NAMES,MIN_ASSETS
from econometrics_shadow_followups import synchronization,sensitivity

ROOT=Path(__file__).resolve().parents[1]
POLICY=ROOT/"config"/"econometrics_lifecycle.json"
REFERENCE=ROOT/"data"/"optimizer"/"skfolio_sandbox_latest.json"
PRIOR=ROOT/"data"/"optimizer"/"expected_return_model_latest.json"
VERSIONS=("1.6.1","1.6.2","1.6.3","1.6.4","1.6.5","1.6.6","1.6.7","1.6.8","1.6.9","1.6.10")
POLICY_VERSION="ECON_LIFECYCLE_V1"
DEFAULT={"version":POLICY_VERSION,"shadow_enabled":True,"review_request":None}
def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def load_policy():
    return json.loads(POLICY.read_text(encoding="utf-8"))

def check_policy(policy):
    if set(policy)!=set(DEFAULT) or policy["version"]!=POLICY_VERSION or type(policy["shadow_enabled"]) is not bool:
        raise ValueError("Lifecycle policy contract")
    r=policy["review_request"]
    if r is not None:
        import re
        if set(r)!={"model","evidence_sha256","action","reason"} or r["model"] not in (*RISK_NAMES,*RETURN_NAMES) or not re.fullmatch("[a-f0-9]{64}",r["evidence_sha256"]) or r["action"] not in ("REQUEST_REVIEW","REJECT") or not isinstance(r["reason"],str) or not 1<=len(r["reason"])<=500:
            raise ValueError("Invalid review request")
    return policy

def load_reference():
    out={"optimizer":None,"expected_return":None}
    try:
        p=json.loads(REFERENCE.read_text(encoding="utf-8"))
        if p.get("safe_mode") is True and p.get("sample",{}).get("currency")=="TWD":
            legs={}
            for n,x in (("CURRENT_WEIGHT",p.get("portfolios",{}).get("current_weight")),("CONSTRAINED_MIN_VARIANCE",p.get("phase2",{}).get("portfolios",{}).get("constrained_min_variance"))):
                if not x or x.get("status")!="OK":continue
                w={}
                for row in x["weights"]:
                    t=row["ticker"];v=row["weight_pct"]
                    if t in w or not finite(v) or v<0:raise ValueError("Bad published weights")
                    w[t]=v/100
                if abs(sum(w.values())-1)<=.001:legs[n]=w
            out["optimizer"]={"timestamp":p["timestamp_utc"],"sample_end":p["sample"]["strict_end"],
                "snapshot_id":p["sample"]["snapshot_id"],"weight_basis":p["sample"]["weight_basis"],"weights":legs}
    except (ValueError,KeyError,TypeError,OSError):pass
    try:
        p=json.loads(PRIOR.read_text(encoding="utf-8"))
        out["expected_return"]={"version":p["version"],"generated_at":p["generated_at"],"snapshot_id":p["snapshot_id"],
            "absolute_forecast_enabled":p["model_policy"]["absolute_expected_return_forecast_enabled"],
            "execution_permission":p["execution_permission"]}
    except (ValueError,KeyError,TypeError,OSError):pass
    return out

def reference_comparison(shadow,reference,observed_at):
    result={"status":"UNAVAILABLE","reason":None,"rows":[]}
    r=reference["optimizer"];m=shadow["inputs"] if shadow else None
    if r is None or not m or not shadow["risk_matrices"]:return result
    at=pd.Timestamp(observed_at);stamp=pd.Timestamp(r["timestamp"]);age=(pd.Timestamp(m["origin"]).date()-pd.Timestamp(r["sample_end"]).date()).days
    if stamp.tzinfo is None or stamp>at or not 0<=age<=7:
        return {**result,"status":"BLOCKED","reason":"STALE_OR_FUTURE_REFERENCE"}
    tickers=m["tickers"]
    if len(set(tickers))!=len(tickers):return {**result,"status":"BLOCKED","reason":"DUPLICATE_TICKER"}
    for n,w in sorted(r["weights"].items()):
        if any(not finite(v) or v<0 for v in w.values()) or abs(sum(w.values())-1)>.001:raise ValueError("Reference weight contract")
        v=np.array([w.get(t,0.) for t in tickers]);coverage=float(v.sum())
        row={"name":n,"matched_original_weight":coverage,"status":"INSUFFICIENT_OVERLAP","normalized_sleeve_weights":None,
             "volatility_4w_by_risk_model":{},"gross_return_4w_by_model":{},"turnover_vs_shadow":{}}
        # An explicitly restricted equity sleeve, never compare against total-portfolio published metrics.
        if coverage>=.50:
            q=v/coverage
            row.update(status="SLEEVE_ONLY",normalized_sleeve_weights=q.tolist(),
                volatility_4w_by_risk_model={k:float(np.sqrt(max(0,q@np.asarray(c)@q))) for k,c in shadow["risk_matrices"].items()},
                gross_return_4w_by_model={k:float(q@np.asarray(mu)) for k,mu in m["return_vectors"].items()},
                turnover_vs_shadow={p["name"]:float(np.abs(np.asarray(p["weights"])-q).sum()/2) for p in shadow["portfolios"] if p["weights"] is not None})
        result["rows"].append(row)
    result["status"]="SLEEVE_ONLY" if any(r["status"]=="SLEEVE_ONLY" for r in result["rows"]) else "INSUFFICIENT_OVERLAP"
    return result

def forecast_monitor(report):
    ev=report["prospective_economic"]["evidence"];weeks=ev["weeks"]
    by={w["origin"]:{r["asset_id"]:r for r in w["rows"]} for w in weeks}
    out=[]
    # Non-overlapping one-week horizon, same dates/assets for all candidates and train-mean.
    for w in weeks:
        nxt=by.get(dateplus(w["origin"],1))
        if nxt is None:continue
        paired=[]
        for r in w["rows"]:
            y=nxt.get(r["asset_id"],{}).get("weekly_return");p=r["predictions"]
            if p is not None and valid(y):paired.append([(p[MODELS.index(n)][0]-y)**2 for n in ("TRAIN_MEAN",*RETURN_NAMES)])
        if len(paired)>=MIN_ASSETS:out.append({"origin":w["origin"],"n":len(paired),"mse":np.mean(paired,axis=0).tolist()})
    # Require 26 consecutive matured origins for fixed 13/13 comparison. No gap filling.
    tail=out[-26:]
    enough=len(tail)==26 and all(dateplus(a["origin"],1)==b["origin"] for a,b in zip(tail,tail[1:]))
    rows=[]
    for i,n in enumerate(RETURN_NAMES,1):
        r={"model":n,"mature_origins":len(out),"status":"INSUFFICIENT_DATA","previous_relative_mse":None,"recent_relative_mse":None}
        if enough:
            x=np.asarray([v["mse"] for v in tail]);old=x[:13].mean(axis=0);new=x[13:].mean(axis=0)
            if old[0]>1e-16 and new[0]>1e-16:
                a=float(old[i]/old[0]);b=float(new[i]/new[0])
                r.update(previous_relative_mse=a,recent_relative_mse=b,status="WATCH" if b>1.25*a and b>1 else "NO_THRESHOLD_BREACH")
        rows.append(r)
    return {"origins":out,"models":rows}

def input_monitor(report):
    m,z=inputs(report);rows=[]
    for a,t in zip(m["asset_ids"],z):
        x=t[:-26];y=t[-26:];sd=float(np.std(x,ddof=1));r={"asset_id":a,"mean_shift_sd":None,"volatility_ratio":None,"status":"INSUFFICIENT_DATA"}
        if sd>1e-12:
            shift=float((np.mean(y)-np.mean(x))/sd);ratio=float(np.std(y,ddof=1)/sd)
            r.update(mean_shift_sd=shift,volatility_ratio=ratio,status="WATCH" if abs(shift)>2 or not .5<=ratio<=2 else "NO_THRESHOLD_BREACH")
        rows.append(r)
    return rows

def registry(report,shadow):
    e=report["prospective_economic"];p=report["prospective"];hybrid=report["hybrid_covariance"];shrink=report["shrinkage_covariance"]
    entries=[]
    for n in (*RISK_NAMES,*RETURN_NAMES):
        if n in RISK_NAMES:
            h=hybrid if n.startswith("HYBRID") else shrink
            comparison="primary" if n.startswith("HYBRID") else "comparison"
            name="EWMA_SHRINK_0" if n=="EWMA" else n
            scores=[{"cohort":x["name"],"scheduled_targets":x["scheduled_targets"],**r} for x in h["experiments"] for r in x[comparison]["rows"] if r["name"]==name]
            evidence={"source":h["version"],"scores":scores}
        else:
            scores=[{"weeks":s["weeks"],"scored_origins":s["scored_origins"],**m} for s in p["scores"] for m in s["models"] if m["name"]==n]
            evidence={"source":"1.5.20/1.5.21","freeze_sha256":p["freeze_sha256"],"scores":scores,
                      "completed_blocks":e["completed_blocks"],"economic_metrics":[m for m in e["metrics"] if m["name"]==n]}
        identity={"name":n,"source_signature":report["runtime_reuse"]["source_signature"],"evidence":evidence}
        entries.append({**identity,"evidence_sha256":digest(identity),"type":"RISK" if n in RISK_NAMES else "RETURN",
                        "state":"SHADOW_ONLY" if shadow and (n in shadow["risk_matrices"] or n in shadow["inputs"]["return_vectors"]) else "RESEARCH_ONLY",
                        "promotion_permission":False})
    return entries

def build(report,policy,reference,*,run_shadow=False,fits=None):
    check_policy(policy)
    shadow=None
    if run_shadow and policy["shadow_enabled"]:
        shadow=build_shadow(report,collect_fits(report) if fits is None else fits)
    reg=registry(report,shadow)
    gov=report["governance"]
    # Existing authorization remains authoritative. No statistical threshold can grant permission.
    gate=[]
    for r in reg:
        blockers=list(gov["blocking_reasons"])
        blockers += ["FIXED_INPUT_NUMERICAL_EQUIVALENCE_NOT_CERTIFIED","INDEPENDENT_APPROVAL_NOT_AVAILABLE","PRODUCTION_INTERFACE_NOT_AUTHORIZED"]
        if r["type"]=="RETURN" and report["prospective_economic"]["status"]!="RESEARCH_ONLY":blockers.append("PROSPECTIVE_ECONOMIC_PATH_INCOMPLETE")
        if r["type"]=="RISK":blockers.append("NO_PROSPECTIVE_COVARIANCE_ECONOMIC_VALIDATION")
        gate.append({"model":r["name"],"status":"BLOCKED","blockers":list(dict.fromkeys(blockers)),
            "historical_pit_training_rows":gov["historical_pit_training_rows"],"production_permission":False})
    monitor={"input_distribution":input_monitor(report),"prospective_forecast":forecast_monitor(report),
             "thresholds":{"mean_shift_sd":2,"volatility_ratio_min":.5,"volatility_ratio_max":2,"relative_mse_deterioration":1.25,"minimum_forecast_origins":26},
             "notes":["Descriptive mean/volatility shift between preceding 78 and recent 26 weeks, same current-vintage shadow cohort; not formal drift inference.",
                      "First-observed one-week forecast MSE relative to TRAIN_MEAN on latest 26 contiguous matured origins split 13/13. WATCH is not promotion or an automated trading action."]}
    r=policy["review_request"];review={"status":"NOT_SUBMITTED","request":r,"production_approved":False}
    if r is not None:
        expected=next(x["evidence_sha256"] for x in reg if x["name"]==r["model"])
        review["status"]="STALE_EVIDENCE" if expected!=r["evidence_sha256"] else ("REJECTED" if r["action"]=="REJECT" else "REVIEW_BLOCKED")
    review["rollback"]={"status":"SHADOW_ENABLED" if policy["shadow_enabled"] else "SHADOW_DISABLED",
                        "procedure":"Set shadow_enabled=false by reviewed Git policy change; recompute private report. Existing optimizer/expected-return artifacts remain unchanged.",
                        "production_route":"EXISTING_UNCHANGED"}
    phases={"1.6.1":"RESEARCH_ONLY","1.6.2":"BLOCKED","1.6.3":shadow["status"] if shadow else ("DISABLED" if not policy["shadow_enabled"] else "NOT_ATTEMPTED"),
            "1.6.4":"RESEARCH_ONLY","1.6.5":review["status"],
            "1.6.6":"SHADOW_ONLY" if shadow and shadow["risk_matrices"] else "BLOCKED",
            "1.6.7":"SHADOW_ONLY" if shadow and shadow["inputs"]["return_vectors"] and shadow["risk_matrices"] else "BLOCKED"}
    comparison=reference_comparison(shadow,reference,report["panel"]["observed_at"])
    sync=synchronization(report,shadow,reference,comparison)
    sens=sensitivity(shadow)
    diagnostics=shadow["solver_diagnostics"] if shadow else {}
    phases.update({"1.6.8":("RESEARCH_ONLY" if all(x["status"]=="CERTIFIED" for x in diagnostics.values()) else "PARTIAL") if diagnostics else "NOT_ATTEMPTED",
                   "1.6.9":sync["status"],"1.6.10":sens["status"]})
    return {"version":"1.6",**FLAGS,"status":"PARTIAL","production_status":"BLOCKED","phases":phases,
            "reference_sync":sync,"shadow_sensitivity":sens,
            "policy":policy,"policy_sha256":digest(policy),"registry":reg,"promotion_gate":gate,"shadow":shadow,
            "monitoring":monitor,"review":review,"reference_evidence":reference,
            "reference_comparison":comparison,
            "official_expected_return":{"status":"BLOCKED","existing_model":reference["expected_return"],"absolute_return_export":False},
            "optimizer_integration":{"status":"BLOCKED","production_input_changed":False},
            "notes":["Private registry for four covariance and three frozen panel return candidates; legacy time-series, VaR and other research models are not registered for promotion.",
                     "Review request is a versioned Git policy record, not an authenticated approval system; production activation is deliberately impossible.",
                     "Reference weights are dated existing sandbox evidence; only a normalized overlapping sleeve is compared if >=50% coverage and <=7 calendar days old. No claim of actual full-portfolio performance."]}

def initial(report):return build(report,DEFAULT,{"optimizer":None,"expected_return":None})

def final(report):return build(report,load_policy(),load_reference(),run_shadow=True)

def validate(value,report):
    expected=build(report,value["policy"],value["reference_evidence"],run_shadow=value["shadow"] is not None,
                   fits=value["shadow"]["fit_records"] if value["shadow"] is not None else None)
    if value!=expected:raise ValueError("Lifecycle replay mismatch")
    return True
