"""Isolated same-cohort shadow portfolio construction; never a production input."""
import math
from collections import Counter
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from econometrics_extended_cov_cash import _eligible_assets,_series
from econometrics_advanced_volatility import TRAIN,covariance_matrix
from econometrics_volatility import baseline,positive
from econometrics_walkforward import valid_return
from econometrics_rolling_covariance import boundary_fit,_validate_fit
from econometrics_rolling_perf import verify_success
from econometrics_panel_oos import MODELS
from econometrics_panel_factor import HORIZONS
from econometrics_prospective import digest
from econometrics_historical_research import FLAGS

HOLD=4
CAP=.15
TURN=.10
COST=.0025
RISK_AVERSION=3.
MIN_ASSETS=10
RETURN_NAMES=("POOLED_OLS","ENTITY_FE","FAMA_MACBETH")
RISK_NAMES=("SAMPLE_COV","EWMA","HYBRID_NORMAL_EWMA","HYBRID_T_EWMA")
PROTOCOL="EQUITY_SHADOW_MATCHED_4W_V1"
def finite(v):return isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v)

def inputs(report):
    p=report["panel"];dates=p["timestamps"];assets=_eligible_assets(p)
    origin=dates[-1] if dates else None
    by=_series(p,assets);excluded=[];ids=[];training=[]
    for a in sorted(assets):
        t=by[a][-TRAIN:]
        if len(t)!=TRAIN or not all(valid_return(v) for v in t) or np.std(t)<=1e-12:
            excluded.append({"asset_id":a,"reason":"INCOMPLETE_OR_CONSTANT_104W_HISTORY"})
        else:ids.append(a);training.append(t)
    evidence=report["prospective_economic"]["evidence"]
    # No replay of an outdated forecast at a new origin. Risk-only still available.
    archived=next((w for w in evidence["weeks"] if w["origin"]==origin),None)
    mu={}
    if archived:
        rows={r["asset_id"]:r["predictions"] for r in archived["rows"]}
        matched=[i for i,a in enumerate(ids) if rows.get(a) is not None]
        if len(matched)>=MIN_ASSETS:
            excluded.extend({"asset_id":a,"reason":"NO_COMMON_ARCHIVED_FORECAST"} for a in ids if rows.get(a) is None)
            ids=[ids[i] for i in matched];training=[training[i] for i in matched]
            for n in RETURN_NAMES:
                mu[n]=[rows[a][MODELS.index(n)][HORIZONS.index(HOLD)] for a in ids]
    return {"origin":origin,"asset_ids":ids,"tickers":[assets[a]["ticker"] for a in ids],
            "excluded":excluded,"training_sha256":digest({"asset_ids":ids,"dates":dates[-TRAIN:],"values":training}),
            "forecast_archive_origin":archived["origin"] if archived and mu else None,
            "freeze_sha256":evidence["freeze_sha256"] if mu else None,"return_vectors":mu},np.asarray(training,float)

def collect_fits(report):
    meta,z=inputs(report)
    if len(meta["asset_ids"])<MIN_ASSETS:return {}
    if not np.all(np.isfinite(z)):return {}
    try:covariance_matrix(np.corrcoef(z),np.ones(len(z)))
    except (ValueError,np.linalg.LinAlgError):return {}
    out={}
    for n in ("GARCH_NORMAL","GARCH_T"):
        out[n]={}
        for a,t in zip(meta["asset_ids"],z):
            rec=boundary_fit(t*100,n)
            if rec["reason"] is None and not verify_success(t*100,n,rec):
                rec={**rec,"reason":"FIXED_PARAMETER_REPLAY_FAILED","variance_pp2":None}
            out[n][a]=rec
    return out

def _covariances(meta,z,fits):
    ids=meta["asset_ids"]
    if len(ids)<MIN_ASSETS:
        if fits:raise ValueError("Unexpected shadow fits")
        return {},{}
    corr=np.corrcoef(z)
    try:covariance_matrix(corr,np.ones(len(ids)))
    except (ValueError,np.linalg.LinAlgError):
        if fits:raise ValueError("Unexpected invalid correlation fits")
        return {},{}
    ew=[baseline(t*100,"EWMA") for t in z]
    sample=np.cov(z,ddof=1)*HOLD
    # 4 * one-week covariance is a horizon-scaling assumption, not a
    # multi-step GARCH forecast or a claim of independent future returns.
    def mat(v):return covariance_matrix(corr,v)[0]*HOLD/10000
    matrices={"SAMPLE_COV":sample,"EWMA":mat(ew)}
    fallbacks={}
    if set(fits)!={"GARCH_NORMAL","GARCH_T"}:raise ValueError("Incomplete shadow fit evidence")
    for n,h in (("GARCH_NORMAL","HYBRID_NORMAL_EWMA"),("GARCH_T","HYBRID_T_EWMA")):
        if set(fits[n])!=set(ids):raise ValueError("Shadow fit identity")
        vs=[];fallback=[]
        for a,t,v in zip(ids,z,ew):
            rec=fits[n][a];_validate_fit(rec,n)
            if rec["reason"] is None:
                if not verify_success(t*100,n,rec):raise ValueError("Shadow fixed-parameter replay failed")
                vs.append(rec["variance_pp2"])
            else:
                vs.append(v);fallback.append(a)
        matrices[h]=mat(vs);fallbacks[h]=fallback
    return matrices,fallbacks

def solve(cov,mu,w0):
    n=len(w0);base=np.asarray(w0,float)
    # u bounds absolute weight changes. Same feasible set and fee convention.
    # Cost penalty applies to return-aware scenario; risk-only minimizes variance.
    def objective(x):
        w=x[:n];u=x[n:]
        return 1000*(float(w@cov@w) if mu is None else
                     float(RISK_AVERSION/2*w@cov@w-w@mu+COST*np.sum(u)))
    def jac(x):
        w=x[:n]
        return 1000*np.r_[2*cov@w if mu is None else RISK_AVERSION*cov@w-mu,
                          np.zeros(n) if mu is None else np.full(n,COST)]
    constraints=[{"type":"eq","fun":lambda x:np.sum(x[:n])-1,
                  "jac":lambda x:np.r_[np.ones(n),np.zeros(n)]},
                 {"type":"ineq","fun":lambda x:x[n:]-x[:n]+base,
                  "jac":lambda x:np.c_[-np.eye(n),np.eye(n)]},
                 {"type":"ineq","fun":lambda x:x[n:]+x[:n]-base,
                  "jac":lambda x:np.c_[np.eye(n),np.eye(n)]},
                 {"type":"ineq","fun":lambda x:2*TURN-np.sum(x[n:]),
                  "jac":lambda x:np.r_[np.zeros(n),-np.ones(n)]}]
    r=minimize(objective,np.r_[base,np.zeros(n)],jac=jac,bounds=[(0,CAP)]*n+[(0,2*TURN)]*n,
               constraints=constraints,method="SLSQP",options={"maxiter":300,"ftol":1e-10})
    w=np.asarray(r.x[:n],float)
    if not r.success or not np.isfinite(w).all() or abs(w.sum()-1)>1e-8 or w.min()<-1e-9 or w.max()>CAP+1e-9 or np.abs(w-base).sum()/2>TURN+1e-8:
        return None
    if objective(np.r_[w,np.abs(w-base)])>objective(np.r_[base,np.zeros(n)])+1e-6:return None
    return w

def _score(w,w0,covs,mus):
    turnover=float(np.abs(w-w0).sum()/2)
    fee=COST*2*turnover
    return {"weights":[float(x) for x in w],"one_way_turnover":turnover,
            "estimated_fee_fraction":fee,
            "volatility_4w_by_risk_model":{k:float(np.sqrt(max(0,w@v@w))) for k,v in covs.items()},
            "gross_return_4w_by_model":{k:float(w@v) for k,v in mus.items()},
            "net_return_proxy_4w_by_model":{k:float(w@v-fee) for k,v in mus.items()}}

def build_shadow(report,fits):
    meta,z=inputs(report)
    out={"version":"1.6.3",**FLAGS,"protocol":PROTOCOL,"status":"INSUFFICIENT_DATA","inputs":meta,
         "fit_records":fits,"risk_matrices":{},"fallback_assets":{},"portfolios":[],
         "settings":{"weeks":HOLD,"risk_aversion":RISK_AVERSION,"single_cap":CAP,"one_way_turnover_cap":TURN,"fee_bps_per_side":25},
         "notes":["Private current-vintage equity-only shadow, not a prospective executed strategy. 104 complete weeks through origin; no imputation. Same asset order for every scenario.",
                  "Same-origin immutable 1.5.20 four-week predictions only; no new forecasts or stale signal reuse. Covariance reconstructed today, not frozen at signal. Four-week risk is 4 times one-week covariance, not a multi-step GARCH estimate.",
                  "Fully invested long-only, 15% per asset and 10% one-way turnover vs hypothetical equal-weight reference. Return-aware objective includes 25bp per side; risk-only objective minimizes variance. Fee proxy not actual execution.",
                  "All portfolios scored under every risk and return model. No policy constraints from full portfolio, no cash/bonds/crypto sleeve, no live trade, no official weights."]}
    covs,fall=_covariances(meta,z,fits)
    if not covs:return out
    out["risk_matrices"]={k:v.tolist() for k,v in covs.items()};out["fallback_assets"]=fall
    mus={k:np.asarray(v,float) for k,v in meta["return_vectors"].items()}
    w0=np.full(len(z),1/len(z))
    out["portfolios"].append({"name":"EQUAL_WEIGHT","risk_model":None,"return_model":None,"status":"SHADOW_ONLY",**_score(w0,w0,covs,mus)})
    for rn,cov in covs.items():
        for mn,mu in [(None,None),*mus.items()]:
            w=solve(cov,mu,w0);name=rn+"__"+(mn or "MIN_VARIANCE")
            out["portfolios"].append({"name":name,"risk_model":rn,"return_model":mn,
                "status":"SHADOW_ONLY" if w is not None else "SOLVER_BLOCKED",
                **(_score(w,w0,covs,mus) if w is not None else {"weights":None,"one_way_turnover":None,
                "estimated_fee_fraction":None,"volatility_4w_by_risk_model":{},"gross_return_4w_by_model":{},"net_return_proxy_4w_by_model":{}})})
    out["status"]="SHADOW_ONLY" if all(x["status"]=="SHADOW_ONLY" for x in out["portfolios"]) else "PARTIAL"
    return out
