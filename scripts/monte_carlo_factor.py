"""MC 2.4.7/8: separate factor and eligible-cohort scenarios; no history backfill."""
import math
import numpy as np
import monte_carlo_research as mc
from monte_carlo_history import valid, rows_by_asset, asset_suffix

MIN_TRAIN=26
HOLDOUT=8
FACTOR_WINDOW=104
MAX_ASSETS=80


def frame(panel, ids):
    rows={a:{} for a in ids}
    for raw in panel["rows"]:
        r=dict(zip(panel["columns"],raw))
        if r["asset_id"] in rows:
            rows[r["asset_id"]][r["timestamp"]]=r.get("twd_total_return_proxy")
    return rows


def suffix(panel,rows,ids):
    values=[]
    for d in reversed(panel["timestamps"]):
        v=[rows[a].get(d) for a in ids]
        if not all(valid(x) for x in v):break
        values.append(v)
    return np.asarray(values[::-1],dtype=float).reshape(-1,len(ids))


def fit(x,y):
    a=np.column_stack((np.ones(len(x)),x))
    if len(x)<MIN_TRAIN or np.linalg.matrix_rank(a)!=2:
        raise ValueError("FACTOR_TRAINING_UNAVAILABLE")
    beta=np.linalg.lstsq(a,y,rcond=None)[0]
    if not np.isfinite(beta).all():raise ValueError("FACTOR_FIT_INVALID")
    return beta


def factor_scenario(panel,inputs,horizon,n_sims,seed):
    """One predeclared bucket proxy per asset; synchronized empirical shocks.

    Long factor history + short overlap fit, not synthetic historical asset
    returns. No asset can be missing from the full-portfolio scenario.
    """
    _,_,weights,holdings,assets,_=inputs
    w=np.asarray(weights,dtype=float)
    out={"status":"BLOCKED","execution_permission":False,"trade_signal_enabled":False,
         "basis":"CURRENT_VINTAGE_BUCKET_PROXY_LOG_FACTOR_SCENARIO_NOT_PIT_OR_FORECAST",
         "minimum_fit_weeks":MIN_TRAIN,"holdout_weeks":HOLDOUT,"factor_window":FACTOR_WINDOW,
         "assumptions":["one bucket benchmark per asset, no proxy selection by fit",
            "same instrument/currency with 104 matched returns uses direct factor exposure, no OLS or residual",
            "independent draws of joint historical factor vectors and joint centered residual vectors",
            "constant weekly weights including zero-return TWD cash; no costs",
            "holdout uses coefficients fitted only before its eight targets; final fit descriptive",
            "no historical backfill, no actual NAV reconstruction, no optimizer"]}
    stage="FACTOR_INPUT_FAILED"
    try:
        if not 1<=len(w)<=MAX_ASSETS:raise ValueError("ASSET_COUNT_UNSUPPORTED")
        asset_ids=[a["asset_id"] for a in assets]
        proxies=[]
        diagnostics=[]
        out["diagnostics"]={"assets":diagnostics,"factors":[],"blocking_reasons":[],
                            "minimum_pair_weeks":MIN_TRAIN+HOLDOUT}
        diag=out["diagnostics"]
        for a,h in zip(assets,holdings):
            proxy_id="benchmark:"+h["bucket"]
            matches=[p for p in panel["assets"] if p.get("asset_id")==proxy_id and p.get("kind")=="benchmark"
                     and p.get("identity_status")=="CONFIGURED_PROXY"]
            item={"asset_id":a["asset_id"],"proxy_id":proxy_id,"weight":h["weight"],
                  "pair_weeks":None,"provider_symbol":a.get("provider_symbol"),
                  "proxy_symbol":matches[0].get("provider_symbol") if len(matches)==1 else None,
                  "status":"ELIGIBLE","reason":None,"mode":"OLS"}
            diagnostics.append(item)
            if len(matches)!=1:
                item.update(status="BLOCKED",reason="BUCKET_PROXY_UNAVAILABLE")
            elif a.get("provider_symbol") and a.get("provider_symbol").upper()==str(matches[0].get("provider_symbol") or "").upper():
                if a.get("currency") not in ("USD","TWD") or a.get("currency")!=matches[0].get("currency"):
                    item.update(status="BLOCKED",reason="DIRECT_FACTOR_IDENTITY_UNVERIFIED")
                else:
                    item["mode"]="DIRECT_FACTOR"
                    proxies.append(proxy_id)
            else:
                proxies.append(proxy_id)
        factor_ids=sorted(set(proxies))
        rows=frame(panel,asset_ids+factor_ids)
        for item in diagnostics:
            if item["status"]=="BLOCKED":continue
            pair=suffix(panel,rows,[item["asset_id"],item["proxy_id"]])
            item["pair_weeks"]=len(pair)
            if item["mode"]=="DIRECT_FACTOR":
                # Verify the entire factor simulation calibration window, not just a short overlap.
                check=pair[-FACTOR_WINDOW:]
                item["direct_verified_weeks"]=len(check)
                item["direct_max_abs_difference_bp"]=float(np.max(np.abs(check[:,0]-check[:,1]))*10000) if len(check) else None
                if len(check)<FACTOR_WINDOW:
                    item.update(status="BLOCKED",reason="DIRECT_FACTOR_HISTORY_INSUFFICIENT")
                elif not np.all(np.isclose(check[:,0],check[:,1],rtol=1e-9,atol=1e-12)):
                    item.update(status="BLOCKED",reason="DIRECT_FACTOR_RETURN_CONFLICT")
                continue
            if len(pair)<MIN_TRAIN+HOLDOUT:
                item.update(status="BLOCKED",reason="ASSET_FACTOR_HISTORY_INSUFFICIENT")
            else:
                p=np.log1p(pair[-FACTOR_WINDOW:])
                for x in (p[:-HOLDOUT,1],p[:,1]):
                    if np.linalg.matrix_rank(np.column_stack((np.ones(len(x)),x)))!=2:
                        item.update(status="BLOCKED",reason="FACTOR_TRAINING_UNAVAILABLE")
                        break
        diag["factors"]=[{"proxy_id":p,"contiguous_weeks":len(suffix(panel,rows,[p]))}
                         for p in factor_ids]
        reasons=list(dict.fromkeys(a["reason"] for a in diagnostics if a["reason"]))
        if factor_ids:
            factors=suffix(panel,rows,factor_ids)[-FACTOR_WINDOW:]
            diag["common_factor_weeks"]=len(factors)
            if len(factors)<FACTOR_WINDOW:reasons.append("FACTOR_HISTORY_INSUFFICIENT")
        else:
            factors=np.empty((0,0))
            diag["common_factor_weeks"]=None
        common=suffix(panel,rows,asset_ids+factor_ids) if factor_ids else np.empty((0,0))
        diag["common_residual_weeks"]=len(common) if factor_ids else None
        if len(factor_ids) and len(common)<MIN_TRAIN+HOLDOUT:
            reasons.append("RESIDUAL_COMMON_HISTORY_INSUFFICIENT")
        diag["blocking_reasons"]=list(dict.fromkeys(reasons))
        if reasons:
            out["reason"]=reasons[0]
            return out
        f=np.log1p(factors)
        coeff=[];res=[];evidence=[]
        stage="FACTOR_FIT_FAILED"
        for a,p,item in zip(asset_ids,proxies,diagnostics):
            pair=np.log1p(suffix(panel,rows,[a,p])[-FACTOR_WINDOW:])
            if item["mode"]=="DIRECT_FACTOR":
                coeff.append((0.,1.,factor_ids.index(p)))
                res.append(np.zeros(min(len(common),FACTOR_WINDOW)))
                evidence.append({"asset_id":a,"proxy_id":p,"mode":"DIRECT_FACTOR",
                    "fit_weeks":None,"verified_weeks":len(pair),"alpha_log":0.,"beta":1.,
                    "conditional_holdout_rmse":None,"intercept_holdout_rmse":None,
                    "holdout_basis":"IDENTITY_CHECK_NOT_REGRESSION_OR_HOLDOUT"})
                continue
            if len(pair)<MIN_TRAIN+HOLDOUT:raise ValueError("ASSET_FACTOR_HISTORY_INSUFFICIENT")
            train=pair[:-HOLDOUT];test=pair[-HOLDOUT:]
            b=fit(train[:,1],train[:,0])
            forecast=b[0]+b[1]*test[:,1]
            # Realized factor values are used for conditional reconstruction,
            # not ex ante predictions. Compare against train-only intercept.
            rmse=float(np.sqrt(np.mean((test[:,0]-forecast)**2)))
            base=float(np.sqrt(np.mean((test[:,0]-train[:,0].mean())**2)))
            final=fit(pair[:,1],pair[:,0])
            ix=factor_ids.index(p)
            coeff.append((float(final[0]),float(final[1]),ix))
            common_x=np.log1p(common[:,len(asset_ids)+ix])
            common_y=np.log1p(common[:,asset_ids.index(a)])
            # Residual pool cannot predate the final estimation sample.
            rr=common_y-final[0]-final[1]*common_x
            res.append(rr[-FACTOR_WINDOW:])
            evidence.append({"asset_id":a,"proxy_id":p,"fit_weeks":len(pair),
                "mode":"OLS","alpha_log":float(final[0]),"beta":float(final[1]),
                "conditional_holdout_rmse":rmse,"intercept_holdout_rmse":base,
                "holdout_basis":"REALIZED_FACTOR_CONDITIONAL_RECONSTRUCTION_NOT_FORECAST"})
        residual=np.column_stack(res)
        residual-=residual.mean(axis=0)
        intercept=np.array([c[0] for c in coeff]);beta=np.array([c[1] for c in coeff])
        idx=np.array([c[2] for c in coeff])
        stage="FACTOR_PATH_FAILED"
        rng=np.random.default_rng(seed)
        wealth=np.ones(n_sims);peak=wealth.copy();dd=np.zeros(n_sims)
        cash=max(0.,1-w.sum())
        with np.errstate(over="raise",invalid="raise"):
            for _ in range(horizon):
                shocks=f[rng.integers(0,len(f),n_sims)][:,idx]
                e=residual[rng.integers(0,len(residual),n_sims)]
                wealth*=cash+np.exp(intercept+beta*shocks+e)@w
                if not np.isfinite(wealth).all() or np.any(wealth<=0):
                    raise ValueError("INVALID_WEALTH")
                peak=np.maximum(peak,wealth);dd=np.maximum(dd,1-wealth/peak)
        out.update(status="RESEARCH_ONLY",factor_weeks=len(f),residual_weeks=len(residual),
                   evidence=evidence,**mc.risk_metrics(wealth-1,dd))
    except (ValueError,KeyError,ArithmeticError,np.linalg.LinAlgError) as exc:
        known={"ASSET_COUNT_UNSUPPORTED","FACTOR_TRAINING_UNAVAILABLE","FACTOR_FIT_INVALID","ASSET_FACTOR_HISTORY_INSUFFICIENT","INVALID_WEALTH"}
        out["reason"]=str(exc) if str(exc) in known else stage
        if "diagnostics" in out:
            out["diagnostics"]["blocking_reasons"].append(out["reason"])
    return out


def eligible_comparison(panel,inputs,horizon,n_sims,seed):
    """Keep original weights; excluded assets frozen at zero return, not sold.

    Compare full vs frozen subset on the exact same shared window/seed using
    one simulation engine and the same active universe covariance. Separate
    long-history subset is diagnostic only, not an equal-baseline comparison.
    """
    dates,r,weights,_,assets,_=inputs
    w=np.asarray(weights,dtype=float)
    out={"status":"BLOCKED","execution_permission":False,
         "basis":"EXCLUDED_EXPOSURE_FROZEN_NOT_CASH_REALLOCATION",
         "comparison_model":"NORMAL_SHRINK","required_eligible_weeks":mc.MIN_WEEKS}
    by=rows_by_asset(panel,assets)
    eligible=[i for i,a in enumerate(assets) if len(asset_suffix(panel,by[a["asset_id"]]))>=mc.MIN_WEEKS]
    excluded=[i for i in range(len(w)) if i not in eligible]
    out.update(eligible_assets=[assets[i]["asset_id"] for i in eligible],
               excluded_assets=[assets[i]["asset_id"] for i in excluded],
               eligible_weight=float(w[eligible].sum()),excluded_weight=float(w[excluded].sum()))
    if not eligible or not excluded:
        out["reason"]="NO_DISTINCT_ELIGIBLE_SUBCOHORT"
        return out
    if len(dates)<mc.SHORT_MIN_WEEKS:
        out["reason"]="COMMON_COMPARISON_WINDOW_INSUFFICIENT"
        return out
    try:
        x=np.log1p(r);mu=x.mean(axis=0)
        l=mc.factor(mc.covariance(x,.2))
        rng=np.random.default_rng(seed)
        full=np.ones(n_sims);sub=full.copy();pf=full.copy();ps=sub.copy()
        df=np.zeros(n_sims);ds=df.copy();cash=max(0.,1-w.sum())
        with np.errstate(over="raise",invalid="raise"):
            for _ in range(horizon):
                gross=np.exp(mu+rng.normal(size=(n_sims,len(w)))@l.T)
                full*=cash+gross@w
                sub*=cash+w[excluded].sum()+gross[:,eligible]@w[eligible]
                if any(not np.isfinite(v).all() or np.any(v<=0) for v in (full,sub)):
                    raise ValueError("INVALID_WEALTH")
                pf=np.maximum(pf,full);ps=np.maximum(ps,sub)
                df=np.maximum(df,1-full/pf);ds=np.maximum(ds,1-sub/ps)
        out.update(status="RESEARCH_ONLY",comparison_weeks=len(dates),
                   full=mc.risk_metrics(full-1,df),frozen_subset=mc.risk_metrics(sub-1,ds))
        long=suffix(panel,frame(panel,[assets[i]["asset_id"] for i in eligible]),
                    [assets[i]["asset_id"] for i in eligible])
        if len(long)>=mc.MIN_WEEKS:
            q=mc.simulate(panel["timestamps"][-len(long):],long,w[eligible],panel["timestamps"][-1],
                        models=("NORMAL_SHRINK",),n_sims=n_sims,horizon=horizon,seed=seed)
            out["separate_long_window_subset"]={"weeks":len(long),"not_directly_comparable":True,
                                             "model":q["models"]["NORMAL_SHRINK"]}
    except (ValueError,ArithmeticError,np.linalg.LinAlgError):
        out["reason"]="SUBCOHORT_SCENARIO_UNAVAILABLE"
    return out
