"""MC 2.7.7–2.7.11: DCC diagnostics, fixed-correlation scenarios and MC noise."""
from itertools import combinations
import numpy as np
import monte_carlo_dcc as dcc

LEVELS=("0.95","0.975","0.99")
FAMILIES=("NORMAL","T5")
SPECS=((.98,.2),(.995,.2),(.999,.2),(.995,.1),(.995,.4))
MAX_DIAGNOSTIC_PATHS=5000
SEED_COUNT=5


def sensitivity(d):
    rows=[]
    for cap,shrink in SPECS:
        row={"cap":cap,"shrinkage":shrink}
        try:
            _,_,_,diag=dcc.fit_correlation(d["residuals"],cap=cap,shrink=shrink)
            row.update(status="RESEARCH_ONLY",**diag)
        except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
            row.update(status="UNAVAILABLE",reason=dcc.failure(exc))
        rows.append(row)
    return {"status":"RESEARCH_ONLY" if all(x["status"]=="RESEARCH_ONLY" for x in rows)
            else "PARTIAL_RESEARCH","specifications":rows,
            "basis":"SAME_RESIDUALS_ONE_FACTOR_AT_A_TIME_NOT_MODEL_SELECTION"}


def matrices(d,ids):
    target=dcc.correlation(d["target"])
    nxt=dcc.correlation(d["next"])
    history=dcc.correlation(d["q"][-26:])
    return {"status":"RESEARCH_ONLY","assets":ids,"ccc":target.tolist(),
            "next":nxt.tolist(),"difference":(nxt-target).tolist(),
            "history":[{"date":day,"matrix":c.tolist()} for day,c in
                       zip(d["history_dates"][-26:],history)],
            "basis":"RETROSPECTIVE_FITTED_NOT_PIT"}


def attribution(d,ids):
    """Exact conditional log-return variance bridge, not nonlinear portfolio ES."""
    x=d["w"]*np.sqrt(d["initial"])
    c0=dcc.correlation(d["target"]);c1=dcc.correlation(d["next"])
    rows=[]
    for i,j in combinations(range(len(ids)),2):
        value=float(2*x[i]*x[j]*(c1[i,j]-c0[i,j]))
        rows.append({"asset_a":ids[i],"asset_b":ids[j],"ccc":float(c0[i,j]),
                     "dcc":float(c1[i,j]),"variance_delta":value})
    v0=float(x@c0@x);v1=float(x@c1@x)
    total=sum(p["variance_delta"] for p in rows)
    residual=v1-v0-total
    if abs(residual)>1e-12*max(1.,abs(v0),abs(v1)):
        raise ValueError("VARIANCE_BRIDGE_NOT_CLOSED")
    return {"status":"RESEARCH_ONLY","ccc_variance":v0,"dcc_variance":v1,
            "delta_variance":v1-v0,"sum_pair_contributions":total,
            "residual":residual,"pairs":sorted(rows,key=lambda p:-abs(p["variance_delta"])),
            "basis":"NEXT_WEEK_WEIGHTED_ASSET_LOG_RETURN_VARIANCE_NOT_NAV_VAR_OR_ES"}


def tail_delta(a,b):
    return {level:{k:b["tail"][level][k]-a["tail"][level][k]
                   for k in ("var_loss","es_loss")} for level in LEVELS}


def stress(d,horizon,n_sims,seed):
    # Fixed correlation throughout each path; all scenarios preserve the same marginal
    # initial variance, variance dynamics, means, weights and paired random draws.
    c=dcc.correlation(d["next"]);k=len(c)
    targets=(("NEXT_FIXED",c),("TOWARD_IDENTITY_25",.75*c+.25*np.eye(k)),
             ("TOWARD_ONE_25",.75*c+.25*np.ones_like(c)),
             ("TOWARD_ONE_50",.5*c+.5*np.ones_like(c)))
    n=min(n_sims,MAX_DIAGNOSTIC_PATHS);rows=[]
    for family in FAMILIES:
        baseline=None
        for label,matrix in targets:
            row={"family":family,"scenario":label}
            try:
                scenario=dict(d,target=matrix)
                rec=dcc.simulate(scenario,"CCC_"+family,horizon,n,seed)
                row.update(status="RESEARCH_ONLY",tail=rec["tail"],
                           min_eigenvalue=float(np.linalg.eigvalsh(matrix).min()))
                if label=="NEXT_FIXED":baseline=rec
                elif baseline is not None:row["delta"]=tail_delta(baseline,rec)
            except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
                row.update(status="UNAVAILABLE",reason=dcc.failure(exc))
            rows.append(row)
    return {"status":"RESEARCH_ONLY" if all(x["status"]=="RESEARCH_ONLY" for x in rows)
            else "PARTIAL_RESEARCH","paths_per_scenario":n,"seed":seed,"horizon_weeks":horizon,
            "rows":rows,"basis":"FIXED_STRESSED_NEXT_DCC_CORRELATION_NOT_DYNAMIC_DCC_FORECAST"}


def simulation_noise(d,horizon,n_sims,seed):
    n=min(n_sims,MAX_DIAGNOSTIC_PATHS)
    seeds=[int(seed)+104729*i for i in range(SEED_COUNT)]
    runs=[];paired={f:[] for f in FAMILIES}
    for s in seeds:
        models=dcc.run_models(d,horizon,n,s)
        runs.append({"seed":s,"models":{k:{"status":v["status"],
            **({"tail":v["tail"]} if v["status"]=="RESEARCH_ONLY" else {"reason":v["reason"]})}
            for k,v in models.items()}})
        for f in FAMILIES:
            a,b=models["CCC_"+f],models["DCC_"+f]
            if a["status"]==b["status"]=="RESEARCH_ONLY":
                paired[f].append(tail_delta(a,b))
    summary=[]
    for family in FAMILIES:
        v=paired[family]
        for level in LEVELS:
            for metric in ("var_loss","es_loss"):
                x=np.array([t[level][metric] for t in v])
                summary.append({"family":family,"level":level,"metric":metric,
                    "paired_seeds":len(x),"mean_delta":float(x.mean()) if len(x) else None,
                    "sd_delta":float(x.std(ddof=1)) if len(x)>1 else None,
                    "min_delta":float(x.min()) if len(x) else None,
                    "max_delta":float(x.max()) if len(x) else None})
    return {"status":"RESEARCH_ONLY" if all(len(v)==SEED_COUNT for v in paired.values())
            else "PARTIAL_RESEARCH","paths_per_seed":n,"seeds":seeds,"runs":runs,"summary":summary,
            "basis":"PAIRED_CCC_DCC_MONTE_CARLO_SEED_DISPERSION_NOT_PARAMETER_OR_PREDICTION_CI"}


def build(d,ids,horizon,n_sims,seed):
    from monte_carlo_dcc_specification import risk_sensitivity
    out={}
    for key,fn,args in (
        ("specification_risk",risk_sensitivity,(d,horizon,n_sims,seed)),
        ("parameter_stability",sensitivity,(d,)),("correlation_heatmap",matrices,(d,ids)),
        ("correlation_stress",stress,(d,horizon,n_sims,seed)),
        ("correlation_attribution",attribution,(d,ids)),
        ("simulation_uncertainty",simulation_noise,(d,horizon,n_sims,seed))):
        try:out[key]=fn(*args)
        except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
            out[key]={"status":"UNAVAILABLE","reason":dcc.failure(exc)}
    return out
