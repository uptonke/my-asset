"""MC 2.5: retrospective fixed-weight, train-only walk-forward risk research."""
from datetime import date
import math
import time
from collections import Counter
from monte_carlo_backtest_adapters import origin_adapter, EXTRA_MODELS

import numpy as np
from scipy.special import xlogy
from scipy.stats import binomtest, chi2
import monte_carlo_research as mc
from monte_carlo_history import rows_by_asset, asset_suffix, valid

VERSION="MC 2.6.7–2.6.10"
HS="HISTORICAL_SIMULATION"
HORIZONS=(1,13)
MAX_ORIGINS=104  # default compute budget, not statistical sample limit
HARD_ORIGIN_BUDGET=500
N_SIMS=5000
BASE_SEED=25100
MIN_SCORE_N=26


def likelihood(k,n,p):
    return float(xlogy(k,p)+xlogy(n-k,1-p))


def coverage_tests(hits,level):
    """Independent non-overlapping realized windows; tests still assume iid under null."""
    h=np.asarray(hits,dtype=int)
    if not len(h) or np.any((h!=0)&(h!=1)) or not 0<level<1:
        raise ValueError("INVALID_HITS")
    n=len(h);k=int(h.sum());p=1-level
    lr=max(0.,2*(likelihood(k,n,k/n)-likelihood(k,n,p)))
    asymptotic=min(n*p,n*(1-p))>=5-1e-10
    out={"n":n,"exceptions":k,"expected_exceptions":n*p,
         "exception_rate":k/n,"nominal_rate":p,
         "exact_binomial_p":float(binomtest(k,n,p).pvalue),
         "kupiec_lr":lr,"kupiec_p":float(chi2.sf(lr,1)) if asymptotic else None,
         "kupiec_status":"RESEARCH_ONLY" if asymptotic else "INSUFFICIENT_EXPECTED_TAIL",
         "independence_p":None,"conditional_coverage_p":None,
         "independence_status":"INSUFFICIENT_TRANSITIONS"}
    cells=np.zeros((2,2),dtype=int)
    for a,b in zip(h[:-1],h[1:]):cells[a,b]+=1
    out["transition_counts"]=cells.tolist()
    # Do not bridge missing origins. Caller only supplies contiguous complete sequences.
    m=int(cells.sum())
    if m:
        rs=cells.sum(axis=1);cs=cells.sum(axis=0)
        expected=np.outer(rs,cs)/m
        if np.all(expected>=5):
            pooled=cs[1]/m
            alt=sum(likelihood(int(cells[i,1]),int(rs[i]),cells[i,1]/rs[i]) for i in (0,1))
            null=likelihood(int(cs[1]),m,pooled)
            li=max(0.,2*(alt-null))
            out.update(independence_lr=li,independence_p=float(chi2.sf(li,1)),
                       independence_status="RESEARCH_ONLY")
            if asymptotic:out["conditional_coverage_p"]=float(chi2.sf(lr+li,2))
    return out


def scores(loss,q,e,level):
    """Upper-loss quantile score and FZ0 joint score (ES loss strictly positive)."""
    if not all(math.isfinite(v) for v in (loss,q,e)) or e<q-1e-12:
        raise ValueError("INVALID_RISK_FORECAST")
    pin=(level-float(loss<q))*(loss-q)
    # Equivalent to lower-return FZ0 with return VaR=-q, ES=-e.
    fz=(max(loss-q,0.)/((1-level)*e)+q/e+math.log(e)-1.) if e>0 else None
    return float(pin),float(fz) if fz is not None and math.isfinite(fz) else None


def historical(train,w,horizon):
    """Empirical contiguous compound fixed-weight portfolio blocks, train only."""
    gross=1+train@w
    if np.any(gross<=0):raise ValueError("INVALID_HISTORICAL_GROSS")
    paths=np.asarray([np.prod(gross[i:i+horizon])-1 for i in range(len(train)-horizon+1)])
    if not len(paths):raise ValueError("INSUFFICIENT_HISTORICAL_BLOCKS")
    return mc.risk_metrics(paths,np.zeros(len(paths)))["tail"]


def origin_indices(n,train,horizon,cap=MAX_ORIGINS):
    """Earliest eligible origin, step=horizon; cap most recent scheduled origins."""
    return list(range(train-1,n-horizon,horizon))[-cap:]


def safe_forecast(tail):
    result={}
    for level in mc.LEVELS:
        key=str(level);row=tail[key];q,e=float(row["var_loss"]),float(row["es_loss"])
        scores(0.,q,e,level)
        result[key]={"var":q,"es":e,"forecast_tail_mass":float(row["expected_tail_count"])}
    return result


def summarize(folds,names):
    """All requested candidates must be valid on a fold for matched score comparison."""
    matched=[f for f in folds if all(n in f["forecasts"] for n in names)]
    result={"matched_origins":len(matched),"planned_origins":len(folds),
            "matched_status":"DESCRIPTIVE_ONLY" if len(matched)>=MIN_SCORE_N else "INSUFFICIENT_SCORE_SAMPLE",
            "models":{}}
    for name in names:
        own=[f for f in folds if name in f["forecasts"]]
        info={"valid_origins":len(own),"failed_origins":len(folds)-len(own),"levels":{}}
        for level in mc.LEVELS:
            key=str(level)
            q={"coverage":None,"matched_pinball":None,"matched_fz0":None,"matched_fz0_n":0,
               "own_exception_count":None,"own_exception_rate":None}
            if own:
                hits=[f["realized_loss"]>f["forecasts"][name][key]["var"] for f in own]
                q["own_exception_count"]=sum(hits)
                q["own_exception_rate"]=sum(hits)/len(hits)
                # Never treat skipped/failed forecasts as adjacent observations.
                if len(own)==len(folds):q["coverage"]=coverage_tests(hits,level)
                else:q["coverage_status"]="INCOMPLETE_ORIGIN_SEQUENCE"
            if matched:
                values=[scores(f["realized_loss"],f["forecasts"][name][key]["var"],
                               f["forecasts"][name][key]["es"],level) for f in matched]
                q["matched_pinball"]=float(np.mean([a for a,b in values]))
                # The FZ0 domain must be valid for EVERY model at EVERY matched origin.
                joint_ok=all(f["forecasts"][m][key]["es"]>0 for f in matched for m in names)
                if joint_ok and all(b is not None for a,b in values):
                    q["matched_fz0"]=float(np.mean([b for a,b in values]))
                    q["matched_fz0_n"]=len(values)
                else:q["fz0_status"]="NONPOSITIVE_ES_OR_INVALID_COMMON_DOMAIN"
            info["levels"][key]=q
        result["models"][name]=info
    return result


def coverage_matrix(folds,names,asset_ids=()):
    """Every scheduled origin remains in the denominator, including failed forecasts."""
    matrix={}
    for name in names:
        reasons=Counter();marginals=Counter();fallback=Counter();factor_blockers=Counter();degenerate=0
        valid_n=0;fallback_n=0;fallback_weights=[]
        for f in folds:
            if name in f["forecasts"]:valid_n+=1
            else:reasons[f.get("failures",{}).get(name,"FORECAST_MISSING")]+=1
            for entry in f.get("marginal_failures",{}).get(name,[]):
                idx=entry["asset_index"]
                aid=asset_ids[idx] if 0<=idx<len(asset_ids) else "INDEX_"+str(idx)
                marginals[(aid,entry["reason"])]+=1
            diag=f.get("auxiliary",{}).get("models",{}).get(name,{})
            if diag.get("status")=="DEGENERATES_TO_EWMA":degenerate+=1
            if diag.get("fallback_count",0):
                fallback_n+=1
                if isinstance(diag.get("fallback_weight"),(int,float)):
                    fallback_weights.append(diag["fallback_weight"])
            for a in diag.get("blocked_assets",[]):
                factor_blockers[(a["asset_id"],a.get("reason") or "UNKNOWN")]+=1
            for a in diag.get("fallback_assets",[]):
                fallback[(a["asset_id"],a.get("reason") or "UNKNOWN")]+=1
        matrix[name]={"valid":valid_n,"failed":len(folds)-valid_n,
                      "completion":valid_n/len(folds) if folds else None,
                      "failure_reasons":dict(reasons),
                      "marginal_failures":[{"asset_id":a,"reason":r,"origins":n}
                          for (a,r),n in sorted(marginals.items())],
                      "hybrid_fallback_origins":fallback_n,"hybrid_degenerate_origins":degenerate,
                      "mean_fallback_weight_on_fallback_origins":float(np.mean(fallback_weights)) if fallback_weights else None,
                      "factor_blockers":[{"asset_id":a,"reason":r,"origins":n}
                          for (a,r),n in sorted(factor_blockers.items())],
                      "hybrid_fallback_reasons":[{"asset_id":a,"reason":r,"origins":n}
                          for (a,r),n in sorted(fallback.items())]}
    return matrix


def failure_code(record):
    # Operational research codes only, not arbitrary provider or optimizer exception text.
    reason=record.get("reason")
    allowed=mc.FIT_CODES|{"GARCH_MARGINAL_FIT_FAILED","INVALID_OR_ILL_CONDITIONED_COVARIANCE",
        "LINEAR_ALGEBRA_ERROR","NUMERICAL_PATH_ERROR",
        "CONSTRAINED_NOT_CONVERGED","INVALID_BENCHMARK_PARAMETERS","INVALID_BENCHMARK_SAMPLE","BENCHMARK_FIT_FAILED",
        "UNREPRESENTABLE_COPULA_PROBABILITY","UNREPRESENTABLE_WEALTH","INVALID_PATH_VARIANCE",
        "INVALID_FILTER_VARIANCE","INVALID_FILTER_RESIDUALS","EXPLICIT_LOG_JUMP_POLICY_REQUIRED",
        "INVALID_JUMP_POLICY","ZERO_ASSET_VARIANCE","BUCKET_PROXY_UNAVAILABLE",
        "DIRECT_FACTOR_IDENTITY_UNVERIFIED","DIRECT_FACTOR_HISTORY_INSUFFICIENT",
        "DIRECT_FACTOR_RETURN_CONFLICT","FACTOR_HISTORY_INSUFFICIENT",
        "ASSET_FACTOR_HISTORY_INSUFFICIENT","RESIDUAL_COMMON_HISTORY_INSUFFICIENT",
        "FACTOR_TRAINING_UNAVAILABLE","FACTOR_FIT_FAILED","FACTOR_PATH_FAILED",
        "FACTOR_INPUT_FAILED","FACTOR_FIT_INVALID","INVALID_WEALTH","ASSET_COUNT_UNSUPPORTED",
        "FACTOR_ADAPTER_FAILED","CONDITIONAL_ADAPTER_FAILED","CONDITIONAL_MODEL_MISSING",
        "CONDITIONAL_COVARIANCE_INPUT_FAILED","COVARIANCE_OR_PATH_FAILED"}
    return reason if isinstance(reason,str) and reason in allowed else "MODEL_FORECAST_UNAVAILABLE"


def boundary_summary(folds,asset_ids):
    result={}
    for name in ("GARCH_NORMAL","GARCH_T"):
        groups={}
        missing=0
        for f in folds:
            for item in f.get("marginal_failures",{}).get(name,[]):
                if item["reason"]!="NONSTATIONARY_VARIANCE":continue
                evidence=item.get("rejected_parameters")
                if not evidence:missing+=1;continue
                idx=item["asset_index"]
                aid=asset_ids[idx] if 0<=idx<len(asset_ids) else "INDEX_"+str(idx)
                groups.setdefault(aid,[]).append(evidence)
        result[name]={"without_parameter_evidence":missing,"assets":[]}
        for aid,values in sorted(groups.items()):
            p=[v["persistence"] for v in values]
            result[name]["assets"].append({"asset_id":aid,"rejections":len(p),
                "near_boundary":sum(v["boundary_class"]=="WITHIN_1E_8_OF_ONE" for v in values),
                "min_persistence":min(p),"max_persistence":max(p),
                "max_excess":max(p)-1.,
                "example":max(values,key=lambda v:v["persistence"])})
    return result


def training_window_sensitivity(dates,r,w,folds,*,n_sims):
    """Compare strict GARCH at identical one-week origins, longer history only."""
    models=("GARCH_NORMAL","GARCH_T")
    index={d:i for i,d in enumerate(dates)}
    out=[]
    for length in (156,208):
        eligible=[f for f in folds if index[f["origin"]]+1>=length]
        result={"train_weeks":length,"planned_matched_origins":len(eligible),"models":{}}
        out.append(result)
        if not eligible:
            result["status"]="INSUFFICIENT_HISTORY";continue
        compared=[]
        for old in eligible:
            i=index[old["origin"]];start=i-length+1
            f={"origin":old["origin"],"realized_loss":old["realized_loss"],"forecasts":{},"failures":{}}
            for name in models:
                if name in old["forecasts"]:f["forecasts"][name+"_104"]=old["forecasts"][name]
                else:f["failures"][name+"_104"]=old.get("failures",{}).get(name,"FORECAST_MISSING")
            try:
                sim=mc.simulate(dates[start:i+1],r[start:i+1],w,dates[i],models=models,
                    horizon=1,n_sims=n_sims,seed=old["seed"],minimum=104)
                for name in models:
                    rec=sim["models"][name]
                    if rec["status"]=="RESEARCH_ONLY":f["forecasts"][name+"_"+str(length)]=safe_forecast(rec["tail"])
                    else:f["failures"][name+"_"+str(length)]=failure_code(rec)
            except (ValueError,ArithmeticError,KeyError,np.linalg.LinAlgError):pass
            compared.append(f)
        for name in models:
            pair=(name+"_104",name+"_"+str(length))
            result["models"][name]=summarize(compared,pair)
        result["status"]="RESEARCH_ONLY"
    return out


def walk_forward(dates,r,w,*,train,horizon,models,jump_specs,n_sims=N_SIMS,cap=MAX_ORIGINS,
                 auxiliary=None,asset_ids=(),boundary_benchmarks=False,benchmark_cache=None):
    names=tuple(models)+(HS,)
    all_names=names+EXTRA_MODELS if auxiliary is not None else names
    benchmark_names=mc.GARCH_BENCHMARKS if boundary_benchmarks else ()
    requested=all_names+benchmark_names
    out={"status":"INSUFFICIENT_SAMPLE","train_weeks":train,"horizon_weeks":horizon,
         "stride_weeks":horizon,"n_sims":n_sims,"models_requested":list(requested),"folds":[]}
    r=np.asarray(r,dtype=float);w=np.asarray(w,dtype=float)
    if horizon not in HORIZONS or train not in (52,104) or type(cap) is not int or not 1<=cap<=HARD_ORIGIN_BUDGET:
        raise ValueError("INVALID_BACKTEST_CONFIGURATION")
    if len(dates)<train+horizon:
        out["reason"]="INSUFFICIENT_TRAIN_AND_TARGET"
        out.update(summarize([],names))
        out["coverage_matrix"]=coverage_matrix([],requested,asset_ids)
        return out
    ds=[date.fromisoformat(str(d)) for d in dates]
    if (r.ndim!=2 or r.shape!=(len(ds),len(w)) or not len(w)
            or any((b-a).days!=7 for a,b in zip(ds,ds[1:]))
            or not np.isfinite(r).all() or np.any(r<=-1)
            or not np.isfinite(w).all() or np.any(w<=0) or w.sum()>1+1e-12):
        raise ValueError("INVALID_BACKTEST_INPUT")
    origins=origin_indices(len(dates),train,horizon,cap)
    out["eligible_origins_before_budget"]=max(0,(len(dates)-train)//horizon)
    out["omitted_for_compute_budget"]=out["eligible_origins_before_budget"]-len(origins)
    for i in origins:
        start=i-train+1
        tr=r[start:i+1]
        td=dates[start:i+1]
        realized=float(1-np.prod(1+r[i+1:i+horizon+1]@w))
        if not math.isfinite(realized):raise ValueError("INVALID_REALIZED_LOSS")
        seed=BASE_SEED+i
        f={"train_start":td[0],"origin":td[-1],"target_start":dates[i+1],
           "target_end":dates[i+horizon],"realized_loss":realized,
           "seed":seed,"forecasts":{},"failures":{}}
        try:
            sim=mc.simulate(td,tr,w,td[-1],models=models,horizon=horizon,
                            n_sims=n_sims,seed=seed,minimum=train,jump_specs=jump_specs)
            for name in models:
                try:
                    record=sim["models"][name]
                    if record["status"]!="RESEARCH_ONLY":
                        f["failures"][name]=failure_code(record)
                        if record.get("marginal_failures"):
                            f.setdefault("marginal_failures",{})[name]=record["marginal_failures"]
                        continue
                    f["forecasts"][name]=safe_forecast(record["tail"])
                except (KeyError,ValueError,ArithmeticError):
                    f["failures"][name]="MODEL_FORECAST_UNAVAILABLE"
        except (ValueError,ArithmeticError,np.linalg.LinAlgError):
            for name in models:f["failures"][name]="TRAINING_OR_SIMULATION_FAILED"
        try:
            f["forecasts"][HS]=safe_forecast(historical(tr,w,horizon))
        except (ValueError,ArithmeticError,KeyError):
            f["failures"][HS]="HISTORICAL_FORECAST_UNAVAILABLE"
        if auxiliary is not None:
            try:
                extra,diag=auxiliary(td,tr,horizon,n_sims,seed)
                f["auxiliary"]=diag
                for name in EXTRA_MODELS:
                    record=extra.get(name,{})
                    # A fully substituted hybrid is EWMA, not a successful distinct hybrid.
                    if record.get("status")!="RESEARCH_ONLY":
                        f["failures"][name]="HYBRID_DEGENERATES_TO_EWMA" if record.get("status")=="DEGENERATES_TO_EWMA" else failure_code(record)
                        continue
                    try:f["forecasts"][name]=safe_forecast(record["tail"])
                    except (ValueError,ArithmeticError,KeyError):f["failures"][name]="INVALID_RISK_FORECAST"
            except Exception:
                for name in EXTRA_MODELS:
                    if name not in f["forecasts"]:f["failures"][name]="AUXILIARY_ADAPTER_FAILED"
        if benchmark_names:
            try:
                trial=mc.simulate(td,tr,w,td[-1],models=benchmark_names,horizon=horizon,
                                  n_sims=n_sims,seed=seed,minimum=train,benchmark_cache=benchmark_cache)
                for name in benchmark_names:
                    rec=trial["models"][name]
                    if rec["status"]=="RESEARCH_ONLY":
                        try:
                            f["forecasts"][name]=safe_forecast(rec["tail"])
                            evidence=rec.get("benchmark_fit_evidence",[])
                            f.setdefault("benchmark_diagnostics",{})[name]={
                                "marginals":len(evidence),"at_cap":sum(v["at_cap"] for v in evidence),
                                "min_persistence":min(v["persistence"] for v in evidence) if evidence else None,
                                "max_persistence":max(v["persistence"] for v in evidence) if evidence else None}
                        except (ValueError,ArithmeticError,KeyError):
                            f["failures"][name]="INVALID_RISK_FORECAST"
                    else:
                        f["failures"][name]=failure_code(rec)
                        if rec.get("marginal_failures"):f.setdefault("marginal_failures",{})[name]=rec["marginal_failures"]
            except (ValueError,ArithmeticError,KeyError,np.linalg.LinAlgError):
                for name in benchmark_names:
                    if name not in f["forecasts"]:f["failures"][name]="BENCHMARK_SIMULATION_FAILED"
        out["folds"].append(f)
    out.update(summarize(out["folds"],names))
    out["coverage_matrix"]=coverage_matrix(out["folds"],requested,asset_ids)
    out["boundary_diagnostics"]=boundary_summary(out["folds"],asset_ids)
    if benchmark_names:
        out["boundary_benchmark_comparison"]=summarize(out["folds"],(HS,)+benchmark_names)
        out["boundary_benchmark_vs_hs"]={name:summarize(out["folds"],(HS,name)) for name in benchmark_names}
        out["benchmark_fit_summary"]={name:{"cap_origins":sum(f.get("benchmark_diagnostics",{}).get(name,{}).get("at_cap",0)>0 for f in out["folds"]),
            "cap_marginal_fits":sum(f.get("benchmark_diagnostics",{}).get(name,{}).get("at_cap",0) for f in out["folds"])} for name in benchmark_names}
    if auxiliary is not None:
        out["extended_comparison"]=summarize(out["folds"],all_names)
        out["auxiliary_vs_hs"]={name:summarize(out["folds"],(HS,name)) for name in EXTRA_MODELS}
    if train==104:
        reliable=tuple(n for n in all_names if n not in ("GARCH_NORMAL","GARCH_T"))
        out["reliable_coverage_comparison"]=summarize(out["folds"],reliable)
        out["reliable_coverage_comparison"]["basis"]="DATA_INFORMED_FIXED_EXCLUSION_OF_PURE_GARCH_NOT_INDEPENDENT_MODEL_SELECTION"
        out["static_comparison"]=summarize(out["folds"],tuple(mc.SHORT_MODELS)+(HS,))
    out["core_status"]="RESEARCH_ONLY" if out["matched_origins"]==len(origins) else "PARTIAL_RESEARCH"
    out["status"]="RESEARCH_ONLY" if out["core_status"]=="RESEARCH_ONLY" and (
        auxiliary is None or out["extended_comparison"]["matched_origins"]==len(origins)) else "PARTIAL_RESEARCH"
    return out


def cohort(panel,inputs,minimum):
    """Ex-POST membership; retain weights, freeze excluded capital, never call actual NAV."""
    dates,r,w,holdings,assets,_=inputs
    if minimum==52:return dates,r,w,holdings,assets,[],0.
    by=rows_by_asset(panel,assets)
    keep=[i for i,a in enumerate(assets) if len(asset_suffix(panel,by[a["asset_id"]]))>=104]
    excluded=[i for i in range(len(w)) if i not in keep]
    ids=[assets[i]["asset_id"] for i in keep]
    rows=[];ds=[]
    if keep:
        for d in reversed(panel["timestamps"]):
            z=[by[a].get(d,{}).get("twd_total_return_proxy") for a in ids]
            if not all(valid(v) for v in z):break
            ds.append(d);rows.append(z)
    return ds[::-1],np.asarray(rows[::-1],dtype=float).reshape(len(ds),len(keep)),[w[i] for i in keep],\
           [holdings[i] for i in keep],[assets[i] for i in keep],\
           [assets[i]["asset_id"] for i in excluded],float(sum(w[i] for i in excluded))


def build(panel,inputs,policy,*,n_sims=N_SIMS,cap=MAX_ORIGINS):
    """Separate research lanes; no current-weight scenario is a genuine historical portfolio."""
    started=time.perf_counter()
    out={"version":VERSION,"status":"PARTIAL_RESEARCH","research_only":True,
         "execution_permission":False,"trade_signal_enabled":False,
         "basis":"RETROSPECTIVE_CURRENT_WEIGHT_FIXED_COHORT_CURRENT_VENDOR_VINTAGE_NOT_PIT_NOT_ACTUAL_NAV",
         "minimum_score_sample":MIN_SCORE_N,"origin_cap":cap,"hard_origin_budget":HARD_ORIGIN_BUDGET,"lanes":[],
         "deferred_models":["EWMA_SHRINK_0","EWMA_SHRINK_0.5","EWMA_SHRINK_1"],
         "auxiliary_basis":"AT_MOST_104_ORIGIN_CENSORED_WEEKS; CORE_CORRELATION_TRAIN_WINDOW; NO FUTURE_ROWS",
         "notes":["No target return enters training; cohort and weights are selected at current snapshot, not historical PIT.",
                  "One-week and nonoverlapping 13-week forecasts evaluated separately; historical simulation uses only contiguous training blocks.",
                  "Exact binomial assumes iid hits; asymptotic tests withheld for sparse expected counts; no acceptance by p-value.",
                  "Common-origin mean losses are descriptive; no significance ranking or production promotion.",
                  "Historical simulation tail mass can be below one; Monte Carlo paths do not increase realized validation sample."]}
    benchmark_cache={}
    for minimum in (52,104):
        dates,r,w,h,assets,excluded,frozen=cohort(panel,inputs,minimum)
        lane={"name":"FULL_CURRENT_WEIGHT_52" if minimum==52 else "LONG_HISTORY_FROZEN_SUBSET_104",
              "status":"INSUFFICIENT_SAMPLE","sample_weeks":len(dates),"asset_count":len(assets),
              "included_assets":[a["asset_id"] for a in assets],"excluded_assets":excluded,
              "invested_weight":float(sum(w)),"frozen_weight":frozen,"windows":[]}
        out["lanes"].append(lane)
        if not assets:continue
        models=mc.SHORT_MODELS if minimum==52 else mc.MODELS
        spec=[policy(v["ticker"],v["bucket"]) for v in h]
        jump=[[a,math.log1p(b),c/(1+b)] for a,b,c in spec]
        adapter=origin_adapter(panel,h,assets,w)
        for horizon in HORIZONS:
            try:
                win=walk_forward(dates,r,w,train=minimum,horizon=horizon,
                                 models=models,jump_specs=jump,n_sims=n_sims,cap=cap,
                                 auxiliary=adapter,asset_ids=[a["asset_id"] for a in assets],
                                 boundary_benchmarks=minimum==104,benchmark_cache=benchmark_cache)
                if minimum==104 and horizon==1:
                    win["training_window_sensitivity"]=training_window_sensitivity(dates,r,w,win["folds"],n_sims=n_sims)
            except (ValueError,ArithmeticError,np.linalg.LinAlgError):
                win={"status":"BLOCKED","reason":"BACKTEST_INPUT_OR_NUMERICAL_FAILURE",
                     "train_weeks":minimum,"horizon_weeks":horizon,"folds":[]}
            lane["windows"].append(win)
        if all(x["status"]=="RESEARCH_ONLY" for x in lane["windows"]):
            lane["status"]="RESEARCH_ONLY"
        elif any(x["status"] in ("RESEARCH_ONLY","PARTIAL_RESEARCH") for x in lane["windows"]):
            lane["status"]="PARTIAL_RESEARCH"
    if all(l["status"]=="RESEARCH_ONLY" for l in out["lanes"]):out["status"]="RESEARCH_ONLY"
    out["elapsed_seconds"]=time.perf_counter()-started
    return out
