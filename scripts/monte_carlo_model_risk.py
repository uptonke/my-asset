"""MC 2.6.1–6: separate simulation, parameter and model uncertainty research."""
import math
import time
from datetime import date
from itertools import combinations
import numpy as np
import monte_carlo_research as mc
import monte_carlo_backtest as bt

VERSION="MC 2.6.16"
PATHS=(5000,20000,50000,100000)
SEEDS=(42,2601,2602)
BOOTSTRAP_N=100
BOOTSTRAP_BLOCK=4
BOOTSTRAP_PATHS=5000
CAPS=(.98,.99,.995,.999)
STATIC=("NORMAL_SHRINK","STUDENT_T_SHRINK")
CONSTRAINED=("GARCH_CONSTRAINED_NORMAL","GARCH_CONSTRAINED_T")
RELIABLE=("NORMAL_SAMPLE","NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS",
          "HISTORICAL_SIMULATION","FHS_EWMA_BLOCK","FACTOR_SCENARIO","EWMA_SHRINK_0.25",
          "HYBRID_NORMAL_EWMA_SHRINK_0.25","HYBRID_T_EWMA_SHRINK_0.25")
BOUNDARY=("HISTORICAL_SIMULATION",)+mc.GARCH_BENCHMARKS
MCS_MIN_N=100
MCS_ALPHA=.10
MCS_REPS=1999


def tail_values(record):
    if record.get("status")!="RESEARCH_ONLY":return None
    try:
        vals={str(level):{k:float(record["tail"][str(level)][k]) for k in ("var_loss","es_loss")}
              for level in mc.LEVELS}
        if not all(math.isfinite(v) for r in vals.values() for v in r.values()):return None
        if any(r["es_loss"]<r["var_loss"]-1e-12 for r in vals.values()):return None
        return vals
    except (KeyError,TypeError,ValueError):return None


def run(dates,r,w,models,horizon,n,seed,minimum,cache=None,cap=.995):
    return mc.simulate(dates,r,w,dates[-1],models=models,horizon=horizon,n_sims=n,seed=seed,
                       minimum=minimum,benchmark_cache=cache,persistence_cap=cap)["models"]


def stats(values):
    a=np.asarray(values,dtype=float)
    return {"mean":float(a.mean()),"sd":float(a.std(ddof=1)) if len(a)>1 else None,
            "min":float(a.min()),"max":float(a.max()),
            "se_mean":float(a.std(ddof=1)/np.sqrt(len(a))) if len(a)>1 else None}


def convergence(dates,r,w,models,horizon,minimum,*,counts=PATHS,seeds=SEEDS,cache=None):
    out={"status":"RESEARCH_ONLY","horizon_weeks":horizon,"counts":list(counts),"seeds":list(seeds),
         "basis":"FIXED_FIT_INDEPENDENT_SEEDS_NONNESTED_PATH_COUNTS","models":{}}
    grid={}
    for n in counts:
        grid[n]=[]
        for seed in seeds:
            rec=run(dates,r,w,models,horizon,n,seed,minimum,cache)
            grid[n].append({m:tail_values(rec[m]) for m in models})
    for m in models:
        rows=[]
        for n in counts:
            valid=[x[m] for x in grid[n] if x[m] is not None]
            row={"paths":n,"valid_seeds":len(valid),"planned_seeds":len(seeds),"levels":{}}
            if len(valid)==len(seeds):
                row["levels"]={str(l):{k:stats([x[str(l)][k] for x in valid])
                               for k in ("var_loss","es_loss")} for l in mc.LEVELS}
            else:out["status"]="PARTIAL_RESEARCH"
            rows.append(row)
        ref=rows[-1]
        for row in rows:
            for lev,metrics in row["levels"].items():
                for k,v in metrics.items():
                    baseline=ref["levels"].get(lev,{}).get(k)
                    v["delta_vs_largest_mean"]=v["mean"]-baseline["mean"] if baseline else None
        out["models"][m]=rows
    return out


def block_indices(n,block,reps,seed):
    if not 1<=block<=n or reps<1:raise ValueError("INVALID_BOOTSTRAP_CONFIG")
    rng=np.random.default_rng(seed)
    starts=rng.integers(0,n,size=(reps,(n+block-1)//block))
    return ((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]


def parameter_bootstrap(dates,r,w,models,horizon,minimum,*,reps=BOOTSTRAP_N,
                        block=BOOTSTRAP_BLOCK,n_sims=BOOTSTRAP_PATHS,seed=2603):
    """Resample synchronized historical rows, refit each replicate; conditional on fixed MC seed."""
    out={"status":"RESEARCH_ONLY","replicates":reps,"block_weeks":block,"paths":n_sims,
         "bootstrap_seed":seed,"simulation_seed":42,"models":{},
         "basis":"CIRCULAR_BLOCK_JOINT_RETURN_REFIT_FIXED_MC_SEED_NOT_PURE_PARAMETER_CI"}
    values={m:[] for m in models}
    for ix in block_indices(len(dates),block,reps,seed):
        try:
            rec=run(dates,np.asarray(r)[ix],w,models,horizon,n_sims,42,minimum)
            for m in models:
                val=tail_values(rec[m])
                if val is not None:values[m].append(val)
        except (ValueError,ArithmeticError,np.linalg.LinAlgError):continue
    for m in models:
        v=values[m];row={"valid":len(v),"failed":reps-len(v),"levels":{}}
        if len(v)==reps:
            for l in mc.LEVELS:
                row["levels"][str(l)]={}
                for k in ("var_loss","es_loss"):
                    a=[x[str(l)][k] for x in v]
                    row["levels"][str(l)][k]={**stats(a),"p05":float(np.quantile(a,.05)),
                                             "median":float(np.median(a)),"p95":float(np.quantile(a,.95))}
        else:out["status"]="PARTIAL_RESEARCH"
        out["models"][m]=row
    # Common per-cohort axis for 95% ES bootstrap interval (not a probability CI).
    rows=[{"model":m,**row["levels"]["0.95"]["es_loss"]} for m,row in out["models"].items()
          if "0.95" in row["levels"]]
    if rows:
        lo=min(0.,min(x["p05"] for x in rows))
        hi=max(0.,max(x["p95"] for x in rows))
        if hi==lo:hi=lo+.01
        for x in rows:
            x["left"]=100*(x["p05"]-lo)/(hi-lo)
            x["width"]=100*(x["p95"]-x["p05"])/(hi-lo)
            x["median_position"]=100*(x["median"]-lo)/(hi-lo)
        out["interval_chart"]={"min":lo,"max":hi,"rows":rows}
    return out


def cap_sensitivity(dates,r,w,horizon,*,cache=None,n_sims=5000,caps=CAPS):
    out={"status":"RESEARCH_ONLY","paths":n_sims,"seed":42,"horizon_weeks":horizon,
         "basis":"LATEST_FIXED_COHORT_REFIT_CAP_GRID_NOT_WALK_FORWARD_SELECTION","rows":[]}
    for cap in caps:
        rec=run(dates,r,w,CONSTRAINED,horizon,n_sims,42,104,cache,cap)
        for name in CONSTRAINED:
            row=rec[name];tail=tail_values(row);ev=row.get("benchmark_fit_evidence",[])
            out["rows"].append({"cap":cap,"model":name,"status":row["status"],
                "reason":row.get("reason"),"tail":tail,"at_cap":sum(x["at_cap"] for x in ev),
                "fitted_assets":len(ev),"max_persistence":max((x["persistence"] for x in ev),default=None)})
            if tail is None:out["status"]="PARTIAL_RESEARCH"
    return out


def dispersion(groups):
    """Equal snapshot/horizon/cohort, descriptive range, no probability interpretation."""
    vals={}
    for group,records in groups.items():
        for name,rec in records.items():
            value=tail_values(rec)
            if value is not None:vals[group+":"+name]=value
    out={"status":"RESEARCH_ONLY" if len(vals)>=2 else "INSUFFICIENT_MODELS",
         "models":list(vals),"levels":{},"basis":"DESCRIPTIVE_CROSS_MODEL_SPREAD_NOT_CONFIDENCE_INTERVAL"}
    if len(vals)<2:return out
    for l in mc.LEVELS:
        out["levels"][str(l)]={}
        for k in ("var_loss","es_loss"):
            a={name:v[str(l)][k] for name,v in vals.items()}
            z=list(a.values())
            out["levels"][str(l)][k]={**stats(z),"median":float(np.median(z)),
                "iqr":float(np.quantile(z,.75)-np.quantile(z,.25)),"range":max(z)-min(z),
                "min_model":min(a,key=a.get),"max_model":max(a,key=a.get)}
    return out


MODEL_LABELS={"NORMAL_SAMPLE":"Normal Sample","NORMAL_SHRINK":"Normal Shrink","STUDENT_T_SHRINK":"Student-t Shrink",
              "JUMP_STRESS":"跳躍壓力","HISTORICAL_SIMULATION":"歷史模擬","FHS_EWMA_BLOCK":"EWMA-FHS",
              "FACTOR":"因子情境","FACTOR_SCENARIO":"因子情境",
              "EWMA_SHRINK_0":"EWMA 0%","EWMA_SHRINK_0.25":"EWMA 25%",
              "EWMA_SHRINK_0.5":"EWMA 50%","EWMA_SHRINK_1":"EWMA 100%",
              "HYBRID_NORMAL_EWMA_SHRINK_0.25":"Hybrid Normal","HYBRID_T_EWMA_SHRINK_0.25":"Hybrid t",
              "GARCH_CONSTRAINED_NORMAL":"受約束 Normal","GARCH_CONSTRAINED_T":"受約束 t",
              "GARCH_IGARCH_NORMAL":"IGARCH Normal","GARCH_NORMAL":"GARCH Normal","GARCH_T":"GARCH-t"}


SENSITIVITY_NAMES=frozenset(("EWMA_SHRINK_0","EWMA_SHRINK_0.5","EWMA_SHRINK_1","JUMP_STRESS"))


def split_dispersion(groups):
    # Predeclared by specification, never by the magnitude of estimated loss.
    primary={g:{n:r for n,r in records.items() if n not in SENSITIVITY_NAMES}
             for g,records in groups.items()}
    sensitivity={g:{n:r for n,r in records.items() if n in SENSITIVITY_NAMES}
                 for g,records in groups.items()}
    result={"all":dispersion(groups),"primary":dispersion(primary),
            "sensitivity":dispersion(sensitivity)}
    return {**result,"status":"RESEARCH_ONLY" if all(r["status"]=="RESEARCH_ONLY" for r in result.values()) else "PARTIAL_RESEARCH",
            "excluded_from_primary":sorted(SENSITIVITY_NAMES),
            "basis":"PREDECLARED_SPECIFICATION_GROUPS_NOT_MODEL_SELECTION"}


def research_summary(lanes,mcs):
    rows=[]
    for model in STATIC:
        conv=lanes.get("convergence_full",{}).get("models",{}).get(model,[])
        row=next((r for r in conv if r["paths"]==20000),{})
        c=row.get("levels",{}).get("0.95",{}).get("es_loss",{})
        b=lanes.get("parameter_full",{}).get("models",{}).get(model,{}).get("levels",{}).get("0.95",{}).get("es_loss",{})
        rows.append({"model":model,"simulation_sd_bp":c["sd"]*10000 if c.get("sd") is not None else None,
                     "bootstrap_sd_bp":b["sd"]*10000 if b.get("sd") is not None else None,
                     "bootstrap_p05":b.get("p05"),"bootstrap_p95":b.get("p95")})
    spreads=lanes.get("dispersion_groups",{})
    return {"basis":"SAME_FULL_COHORT_ES95_DESCRIPTIVE_NOT_VARIANCE_DECOMPOSITION",
            "models":rows,"all_model_range_pp":_range_pp(spreads.get("all")),
            "primary_range_pp":_range_pp(spreads.get("primary")),
            "mcs_total":len(mcs),"mcs_completed":sum(r["status"]=="RESEARCH_ONLY" for r in mcs),
            "mcs_blocked":sum(r["status"]=="BLOCKED" for r in mcs),
            "mcs_partial":sum(r["status"]=="PARTIAL_RESEARCH" for r in mcs)}


def _range_pp(row):
    value=(row or {}).get("levels",{}).get("0.95",{}).get("es_loss",{}).get("range")
    return None if value is None else 100*value


def mcs_range(losses,names,*,block,reps=MCS_REPS,seed=2604,alpha=MCS_ALPHA):
    """Range-statistic equal predictive ability test, sequential worst t elimination.

    Circular-block bootstrap joint loss rows; center bootstrap pairwise means
    at sample differences. No iid resampling of each model separately.
    """
    a=np.asarray(losses,dtype=float)
    if a.ndim!=2 or a.shape[1]!=len(names) or len(names)<2 or not np.isfinite(a).all():
        raise ValueError("INVALID_LOSS_MATRIX")
    n=len(a);mu=a.mean(axis=0)
    boots=a[block_indices(n,block,reps,seed)].mean(axis=1)-mu
    active=list(range(len(names)));steps=[];adjusted_p=0.
    while len(active)>1:
        t_obs=[];t_boot=[];worst={i:-np.inf for i in active}
        for i,j in combinations(active,2):
            dif=boots[:,i]-boots[:,j];se=float(dif.std(ddof=1))
            delta=float(mu[i]-mu[j])
            if se<=1e-14:
                if abs(delta)>1e-14:
                    return {"status":"BLOCKED","reason":"DEGENERATE_NONZERO_LOSS_DIFFERENCE","steps":steps,"retained":None}
                obs=0.;sim=np.zeros(reps)
            else:obs=delta/se;sim=dif/se
            t_obs.append(abs(obs));t_boot.append(np.abs(sim))
            worst[i]=max(worst[i],obs);worst[j]=max(worst[j],-obs)
        stat=max(t_obs);null=np.max(np.column_stack(t_boot),axis=1)
        p=float((1+np.count_nonzero(null>=stat))/(reps+1))
        adjusted_p=max(adjusted_p,p)
        step={"active":[names[i] for i in active],"statistic":float(stat),
              "p":p,"monotone_p":adjusted_p,"eliminated":None}
        steps.append(step)
        if p>=alpha:break
        loser=max(active,key=lambda i:worst[i])
        step["eliminated"]=names[loser];active.remove(loser)
    return {"status":"RESEARCH_ONLY","steps":steps,"retained":[names[i] for i in active]}


def mcs_window(win,names,level,score,*,blocks=(4,8),reps=MCS_REPS):
    folds=win.get("folds",[]);n=len(folds);h=win.get("horizon_weeks",1)
    out={"status":"BLOCKED","n":n,"level":level,"score":score,"models":list(names),
         "expected_tail":n*(1-level),"alpha":MCS_ALPHA,"bootstrap_reps":reps,
         "basis":"RETROSPECTIVE_DATA_INFORMED_CANDIDATES_NOT_INDEPENDENT_SELECTION"}
    out["minimum_n"]=max(MCS_MIN_N,math.ceil(5/(1-level)-1e-9))
    out["missing_n"]=max(0,out["minimum_n"]-n)
    if n<MCS_MIN_N or n*(1-level)<5-1e-10:
        out["reason"]="INSUFFICIENT_SAMPLE_OR_EXPECTED_TAIL";return out
    if n!=win.get("planned_origins") or any(not all(m in f["forecasts"] for m in names) for f in folds):
        out["reason"]="INCOMPLETE_COMMON_SEQUENCE";return out
    ds=[date.fromisoformat(f["origin"]) for f in folds]
    if any((b-a).days!=7*h for a,b in zip(ds,ds[1:])):
        out["reason"]="NONCONTIGUOUS_ORIGINS";return out
    try:
        matrix=[]
        for f in folds:
            row=[]
            for m in names:
                q=f["forecasts"][m][str(level)]
                p,z=bt.scores(f["realized_loss"],q["var"],q["es"],level)
                v=p if score=="PINBALL" else z
                if v is None or not math.isfinite(v):
                    out["reason"]="INVALID_COMMON_SCORE_DOMAIN";return out
                row.append(v)
            matrix.append(row)
        out["results"]=[{"block_weeks":b,**mcs_range(matrix,names,block=b,reps=reps)} for b in blocks]
        out["status"]="RESEARCH_ONLY" if all(x["status"]=="RESEARCH_ONLY" for x in out["results"]) else "PARTIAL_RESEARCH"
        out["stable_retained_set"]=bool(out["status"]=="RESEARCH_ONLY" and
            all(set(x["retained"])==set(out["results"][0]["retained"]) for x in out["results"]))
    except (ValueError,KeyError,ArithmeticError,np.linalg.LinAlgError):
        out["reason"]="MCS_INPUT_OR_NUMERICAL_FAILURE"
    return out


def build(panel,inputs,report,*,horizon=13):
    started=time.perf_counter()
    dates,r,w,_,assets,_=inputs
    out={"version":VERSION,"status":"PARTIAL_RESEARCH","execution_permission":False,"research_only":True,
         "trade_signal_enabled":False,"lanes":{},"mcs":[],"horizon_weeks":horizon,
         "model_labels":MODEL_LABELS,
         "notes":["Fixed current weights, uncertified current data vintage, no trade or optimizer promotion.",
                  "Simulation seed spread is conditional on the fitted inputs; standard error is of the seed-average estimator, not portfolio loss.",
                  "Bootstrap intervals describe refitted historical-sample sensitivity at a fixed simulation seed; not formal calibrated confidence intervals.",
                  "MCS thresholds are conservative engineering eligibility, not statistical power certification. No candidate recommendation.",
                  "Convergence/parameter bootstrap cover named candidates only; other path models are not validated by these results."]}
    cache={}
    def section(name,fn):
        try:out["lanes"][name]=fn()
        except Exception:out["lanes"][name]={"status":"BLOCKED","reason":"RESEARCH_SECTION_FAILED"}
    if len(dates)>=52:
        section("convergence_full",lambda:convergence(dates,r,w,STATIC,horizon,52,cache=cache))
        section("parameter_full",lambda:parameter_bootstrap(dates,r,w,STATIC,horizon,52))
        groups={"BASE":report.get("simulation",{}).get("models",{}),
                "CONDITIONAL":report.get("conditional_covariance_research",{}).get("models",{}),
                "FACTOR":{"FACTOR":report.get("factor_scenario",{})}}
        section("dispersion_full",lambda:dispersion(groups))
        section("dispersion_groups",lambda:split_dispersion(groups))
    else:out["lanes"]["full_eligibility"]={"status":"BLOCKED","reason":"INSUFFICIENT_HISTORY"}
    ds,rr,ww,_,aa,excluded,frozen=bt.cohort(panel,inputs,104)
    out["long_cohort"]={"weeks":len(ds),"assets":len(aa),"frozen_weight":frozen,"excluded_assets":excluded}
    if len(ds)>=104 and aa:
        section("convergence_constrained_normal",lambda:convergence(ds,rr,ww,(CONSTRAINED[0],),horizon,104,cache=cache))
        section("parameter_constrained_normal_pilot",lambda:parameter_bootstrap(ds,rr,ww,(CONSTRAINED[0],),horizon,104,reps=32))
        section("persistence_caps",lambda:cap_sensitivity(ds,rr,ww,horizon,cache=cache))
    else:out["lanes"]["long_eligibility"]={"status":"BLOCKED","reason":"INSUFFICIENT_HISTORY"}
    for lane in report.get("backtesting",{}).get("lanes",[]):
        if lane.get("name")!="LONG_HISTORY_FROZEN_SUBSET_104":continue
        for win in lane.get("windows",[]):
            for group,names in (("RELIABLE_10",RELIABLE),("BOUNDARY_AND_HS",BOUNDARY)):
                for level in mc.LEVELS:
                    for score in ("PINBALL","FZ0"):
                        out["mcs"].append({"group":group,"horizon_weeks":win.get("horizon_weeks"),
                                          **mcs_window(win,names,level,score)})
    # Status describes research completeness, not eligibility to trade.
    if (out["lanes"] and all(v.get("status")=="RESEARCH_ONLY" for v in out["lanes"].values())
            and out["mcs"] and all(x["status"]=="RESEARCH_ONLY" for x in out["mcs"])):
        out["status"]="RESEARCH_ONLY"
    out["summary"]=research_summary(out["lanes"],out["mcs"])
    out["elapsed_seconds"]=time.perf_counter()-started
    return out
