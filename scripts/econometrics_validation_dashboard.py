"""1.3.3: descriptive validation dashboard from existing historical fold results."""
from collections import Counter,defaultdict
import math
from econometrics_models import NAMES as RETURN_NAMES,BASELINES as RETURN_BASELINES
from econometrics_volatility import NAMES as VOL_NAMES

def avg(x):return float(sum(x)/len(x)) if x else None

def compare_family(report,names,metric,latest_dates,baselines=None):
    baselines=names[:2] if baselines is None else baselines
    rows=report["rows"];counts=Counter(r["status"] for r in rows)
    failures=[]; coverage=[]
    for name in names:
        attempted=[];reasons=Counter()
        for r in rows:
            c=next((c for c in r["candidates"] if c["name"]==name),None)
            if c is None:continue
            attempted.append((r,c))
            for f in c["failures"]:reasons[f["reason"]]+=1
        folds=sum(len(r["folds"]) for r,c in attempted)
        failed=sum(len(c["failures"]) for r,c in attempted)
        coverage.append({"name":name,"attempted_assets":len(attempted),
            "complete_assets":sum(c["status"]=="RESEARCH_ONLY" for r,c in attempted),
            "attempted_folds":folds,"valid_folds":folds-failed,
            "explicit_nonconvergence_folds":reasons.get("NOT_CONVERGED",0),
            "failure_counts":dict(sorted(reasons.items()))})
    groups=defaultdict(list)
    for r in rows:
        if r["status"]!="RESEARCH_ONLY" or any(c["failures"] or c["status"]!="RESEARCH_ONLY" for c in r["candidates"]):
            failures.append({"asset_id":r["asset_id"],"ticker":r["ticker"],"series":r["series"],
                "sample_size":r["sample_size"],"status":r["status"],"models":[
                    {"name":c["name"],"status":c["status"],"failure_counts":dict(Counter(f["reason"] for f in c["failures"]))}
                    for c in r["candidates"] if c["status"]!="RESEARCH_ONLY"]})
        groups[r["series"]].append(r)
    comparisons=[]
    for series,group in sorted(groups.items()):
        aligned=[r for r in group if [f["target_date"] for f in r["folds"]]==latest_dates]
        maps=[(r,{c["name"]:c["metrics"][metric] for c in r["candidates"]
                 if c["status"]=="RESEARCH_ONLY" and c["metrics"] is not None
                 and math.isfinite(c["metrics"][metric])}) for r in aligned]
        common=[(r,m) for r,m in maps if all(k in m for k in names)]
        def comparison(name,base,subset):
            diffs=[m[base]-m[name] for r,m in subset]
            return {"baseline":base,"assets":len(subset),"wins":sum(d>0 for d in diffs),
                "ties":sum(d==0 for d in diffs),"losses":sum(d<0 for d in diffs),
                "mean_loss_difference":avg(diffs),"mean_model_loss":avg([m[name] for r,m in subset]),
                "mean_baseline_loss":avg([m[base] for r,m in subset])}
        table=[]
        for name in names:
            table.append({"name":name,"common_mean_loss":avg([m[name] for r,m in common]),
                "common_comparisons":[comparison(name,b,common) for b in baselines],
                "pairwise_comparisons":[comparison(name,b,[(r,m) for r,m in maps if name in m and b in m]) for b in baselines]})
        comparisons.append({"series":series,"series_count":len(group),"aligned_assets":len(aligned),
            "excluded_not_aligned":len(group)-len(aligned),"common_assets":len(common),
            "common_asset_ids":[r["asset_id"] for r,m in common],"models":table})
    return {"metric":metric,"status_counts":dict(counts),"coverage":coverage,
            "comparisons":comparisons,"failure_rows":failures}

def build_dashboard(panel,models,volatility):
    dates=panel["timestamps"][-8:]
    return {"version":"1.3.3","status":"RESEARCH_ONLY","research_only":True,
        "execution_permission":False,"forecast_permission":False,"target_dates":dates,
        "return_models":compare_family(models,RETURN_NAMES,"rmse_pp",dates,RETURN_BASELINES),
        "volatility_models":compare_family(volatility,VOL_NAMES,"qlike",dates),
        "notes":["Eight latest panel target dates only; stale and incomplete series excluded from loss comparisons, retained in coverage.",
                 "All-candidate common sample and candidate/baseline pairwise samples are separate. Equal asset weights; loss differences are baseline minus model.",
                 "Valid-fold rate is not a pure optimizer convergence rate; only explicit NOT_CONVERGED failures are counted separately.",
                 "Current vintage, descriptive only; no significance, economic validation or model selection."]}

def validate_dashboard(value,panel,models,volatility):
    if value!=build_dashboard(panel,models,volatility):raise ValueError("Validation dashboard mismatch")
    return True
