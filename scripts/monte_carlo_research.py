"""MC 2.0–2.4: isolated research simulation; never writes production risk state."""
from datetime import date
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import scipy
from scipy.special import ndtr
from scipy.stats import t
from monte_carlo_garch_benchmarks import MODELS as GARCH_BENCHMARKS

VERSION = "MC 2.4"
MODELS = ("NORMAL_SAMPLE", "NORMAL_SHRINK", "STUDENT_T_SHRINK",
          "JUMP_STRESS", "GARCH_NORMAL", "GARCH_T", "FHS_EWMA_BLOCK")
LEVELS = (.95, .975, .99)
MIN_WEEKS = 104
SHORT_MIN_WEEKS = 52
SHORT_MODELS = ("NORMAL_SAMPLE", "NORMAL_SHRINK", "STUDENT_T_SHRINK", "JUMP_STRESS")
DECAY = .94
BURN = 26


def prepare(dates, returns, weights, as_of, *, minimum=MIN_WEEKS):
    """Contiguous 7-day, aligned TWD total/simple-return proxy; no gap filling."""
    dates = [date.fromisoformat(str(d)) for d in dates]
    cutoff = date.fromisoformat(str(as_of))
    r = np.asarray(returns, dtype=float)
    w = np.asarray(weights, dtype=float)
    if (r.ndim != 2 or r.shape[1] == 0 or r.shape[0] != len(dates)
            or w.shape != (r.shape[1],) or len(dates) < minimum):
        raise ValueError("INVALID_SHAPE_OR_INSUFFICIENT_HISTORY")
    if dates[-1] != cutoff or any((b-a).days != 7 for a, b in zip(dates, dates[1:])):
        raise ValueError("INVALID_WEEKLY_CUTOFF_OR_GAP")
    if not np.isfinite(r).all() or np.any(r <= -1):
        raise ValueError("INVALID_RETURN_DOMAIN")
    if not np.isfinite(w).all() or np.any(w <= 0) or w.sum() > 1 + 1e-12:
        raise ValueError("INVALID_LONG_ONLY_WEIGHTS")
    x = np.log1p(r)
    if np.any(x.std(axis=0, ddof=1) <= 1e-12):
        raise ValueError("ZERO_ASSET_VARIANCE")
    return x, w, max(0., float(1-w.sum()))


def covariance(x, shrink):
    s = np.atleast_2d(np.cov(x, rowvar=False, ddof=1))
    if not 0 <= shrink <= 1:
        raise ValueError("INVALID_SHRINKAGE")
    return (1-shrink)*s + shrink*np.diag(np.diag(s))


def factor(s):
    """No eigenvalue flooring or hidden covariance repair."""
    eig = np.linalg.eigvalsh(s)
    if not np.isfinite(eig).all() or eig[0] <= 1e-12*eig[-1]:
        raise ValueError("INVALID_OR_ILL_CONDITIONED_COVARIANCE")
    return np.linalg.cholesky(s)


def ewma_filter(y):
    v = np.mean(y[:BURN]**2, axis=0)
    residuals = []
    for row in y[BURN:]:
        if np.any(v <= 0) or not np.isfinite(v).all():
            raise ValueError("INVALID_FILTER_VARIANCE")
        residuals.append(row/np.sqrt(v))
        v = DECAY*v + (1-DECAY)*row**2
    z = np.asarray(residuals)
    scale = z.std(axis=0, ddof=0)
    if np.any(scale <= 0) or not np.isfinite(scale).all():
        raise ValueError("INVALID_FILTER_RESIDUALS")
    return (z-z.mean(axis=0))/scale, v


FIT_CODES=frozenset(("NONFINITE_PARAMETERS","UNSTABLE_LOG_VARIANCE","INVALID_VARIANCE_PARAMETERS",
    "NONSTATIONARY_VARIANCE","UNDEFINED_STUDENT_VARIANCE","ZERO_TRAINING_MOMENT",
    "NOT_CONVERGED","INVALID_LIKELIHOOD","INVALID_VARIANCE","INVALID_GARCH_PATH_PARAMETERS"))


def fit_failure_code(exc):
    return str(exc) if str(exc) in FIT_CODES else (
        "NUMERICAL_FIT_ERROR" if isinstance(exc,(ArithmeticError,np.linalg.LinAlgError)) else
        "GARCH_FIT_EXCEPTION")


class GarchFitFailure(ValueError):
    def __init__(self, failures):
        super().__init__("GARCH_MARGINAL_FIT_FAILED")
        self.failures=failures


def garch_fit(y, name):
    # Diagnose all marginals, without relaxing the original estimator or substituting.
    from econometrics_volatility import fit_candidate
    v, omega, a, b, nu = [], [], [], [], []
    failures=[]
    for i,col in enumerate(y.T):
        try:
            first, diag = fit_candidate(col*100, name)
            p = diag["parameters_normalized"]
            values=(first/10000,p["omega"]*(diag["training_rms_pp"]/100)**2,
                    p["alpha[1]"],p["beta[1]"],p.get("nu",0.))
            vv,oo,aa,bb,nn=values
            if (not np.isfinite(values).all() or vv<=0 or oo<=0 or aa<0 or bb<0 or
                    aa+bb>=1 or (name=="GARCH_T" and nn<=2)):
                raise ValueError("INVALID_GARCH_PATH_PARAMETERS")
            for dest,value in zip((v,omega,a,b,nu),values):dest.append(value)
        except (ValueError,KeyError,TypeError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
            item={"asset_index":i,"reason":fit_failure_code(exc)}
            params=getattr(exc,"parameters_normalized",None)
            if isinstance(params,dict) and "alpha[1]" in params and "beta[1]" in params:
                a0,b0=params["alpha[1]"],params["beta[1]"]
                p0=a0+b0
                if np.isfinite(p0):
                    item["rejected_parameters"]={"alpha":a0,"beta":b0,"persistence":p0,
                        "distance_from_one":p0-1.,
                        "boundary_class":"WITHIN_1E_8_OF_ONE" if abs(p0-1.)<=1e-8 else
                                         "ABOVE_ONE" if p0>1. else "BELOW_ONE"}
            failures.append(item)
    if failures:raise GarchFitFailure(failures)
    return tuple(np.asarray(z, dtype=float) for z in (v, omega, a, b, nu))



def benchmark_fit(y,name,cache=None,*,persistence_cap=.995):
    from monte_carlo_garch_benchmarks import fit_marginal
    key=(name,persistence_cap,hashlib.sha256(np.ascontiguousarray(y,dtype=np.float64).tobytes()).hexdigest(),y.shape)
    if cache is not None and key in cache:return cache[key]
    values=[];evidence=[];failures=[]
    for i,col in enumerate(y.T):
        try:
            fit,diag=fit_marginal(col,name,persistence_cap=persistence_cap)
            values.append(fit);evidence.append({"asset_index":i,**diag})
        except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
            failures.append({"asset_index":i,"reason":str(exc) if str(exc) in
                ("CONSTRAINED_NOT_CONVERGED","INVALID_BENCHMARK_PARAMETERS","INVALID_BENCHMARK_SAMPLE","INVALID_VARIANCE","ZERO_TRAINING_MOMENT") else "BENCHMARK_FIT_FAILED"})
    if failures:raise GarchFitFailure(failures)
    result=tuple(np.asarray(z,dtype=float) for z in zip(*values)),evidence
    if cache is not None:cache[key]=result
    return result


def risk_metrics(terminal, drawdown):
    loss = np.sort(-terminal)[::-1]
    n = len(loss)
    metrics = {}
    for level in LEVELS:
        mass = n*(1-level)
        k = int(np.floor(mass))
        es = (loss[:k].sum() + (mass-k)*loss[min(k, n-1)])/mass
        metrics[str(level)] = {"var_loss": float(np.quantile(loss, level, method="inverted_cdf")),
                               "es_loss": float(es),
                               "expected_tail_count": float(mass)}
    return {"tail": metrics, "terminal_return_quantiles":
            {str(q): float(np.quantile(terminal,q)) for q in (.05,.5,.95)},
            "max_drawdown_quantiles": {str(q): float(np.quantile(drawdown,q)) for q in (.5,.95,.99)},
            "loss_probability": float(np.mean(terminal<0))}


def simulate(dates, returns, weights, as_of, *, models=MODELS, horizon=13,
             n_sims=20000, seed=42, shrink=.2, df=5., block=4, jump_specs=None,
             minimum=MIN_WEEKS, benchmark_cache=None, persistence_cap=.995, audit_sink=None):
    if (not isinstance(horizon,int) or not 1 <= horizon <= 52
            or not isinstance(n_sims,int) or not 1000 <= n_sims <= 100000
            or not isinstance(seed,int) or seed < 0
            or not isinstance(block,int) or not 1 <= block <= 26
            or not np.isfinite(df) or df <= 2 or not 0 <= shrink <= 1):
        raise ValueError("INVALID_SIMULATION_CONFIG")
    if not np.isfinite(persistence_cap) or not .95<=persistence_cap<1:
        raise ValueError("INVALID_PERSISTENCE_CAP")
    if not models or len(set(models)) != len(models) or any(m not in MODELS+GARCH_BENCHMARKS for m in models):
        raise ValueError("INVALID_MODELS")
    if minimum not in (MIN_WEEKS, SHORT_MIN_WEEKS) or (minimum==SHORT_MIN_WEEKS and any(m not in SHORT_MODELS for m in models)):
        raise ValueError("INVALID_MODEL_SAMPLE_ELIGIBILITY")
    x,w,cash = prepare(dates,returns,weights,as_of,minimum=minimum)
    mu=x.mean(axis=0)
    y=x-mu
    n_assets=len(w)
    s=covariance(x,shrink)
    sig=np.sqrt(np.diag(s))
    corr=s/np.outer(sig,sig)
    # Hash exact ordered input, not only count or endpoint.
    digest=hashlib.sha256(json.dumps({"dates":list(map(str,dates)),"as_of":str(as_of),
        "returns":np.asarray(returns,dtype=float).tolist(),"weights":w.tolist()},
        sort_keys=True,allow_nan=False).encode()).hexdigest()
    output={"version":VERSION,"status":"RESEARCH_ONLY","execution_permission":False,
            "trade_signal_enabled":False,"input_sha256":digest,"as_of":str(as_of),
            "sample_weeks":len(x),"minimum_weeks":minimum,"asset_count":n_assets,"cash_weight":cash,
            "horizon_weeks":horizon,"simulation_count":n_sims,"seed":seed,
            "numpy_version":np.__version__,"scipy_version":scipy.__version__,"shrinkage":shrink,"student_df":df,
            "fhs_block_weeks":block,"ewma_decay":DECAY,"benchmark_persistence_cap":persistence_cap,
            "basis":"TWD_SIMPLE_INPUT_LOG_ASSET_PATH_WEEKLY_CONSTANT_WEIGHT_ZERO_CASH_RETURN",
            "drift":"HISTORICAL_MEAN_LOG_RETURN_NOT_A_CERTIFIED_FORECAST",
            "data_provenance":"CALLER_SUPPLIED_NOT_PIT_CERTIFIED",
            "models":{}}
    for name in models:
        try:
            rng=np.random.default_rng(seed)
            wealth=np.ones(n_sims)
            peak=wealth.copy()
            dd=np.zeros(n_sims)
            v=None
            benchmark_evidence=None
            if name == "NORMAL_SAMPLE":
                l=factor(covariance(x,0.))
            elif name in ("NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS"):
                l=factor(s)
            elif name.startswith("GARCH"):
                l=factor(corr)
                if name in GARCH_BENCHMARKS:
                    (initial,omega,a,b,nu),benchmark_evidence=benchmark_fit(y,name,benchmark_cache,persistence_cap=persistence_cap)
                else:
                    initial,omega,a,b,nu=garch_fit(y,name)
                v=np.broadcast_to(initial,(n_sims,n_assets)).copy()
            else:
                z_pool,initial=ewma_filter(y)
                v=np.broadcast_to(initial,(n_sims,n_assets)).copy()
            if name=="JUMP_STRESS":
                if jump_specs is None:
                    raise ValueError("EXPLICIT_LOG_JUMP_POLICY_REQUIRED")
                j=np.asarray(jump_specs,dtype=float)
                if j.shape!=(n_assets,3) or not np.isfinite(j).all() or np.any(j[:,[0,2]]<0):
                    raise ValueError("INVALID_JUMP_POLICY")
                lam,mean,std=j.T
                lam=lam/52
            trace=[]
            for h in range(horizon):
                if name=="FHS_EWMA_BLOCK":
                    if h%block==0:
                        start=rng.integers(0,len(z_pool),size=n_sims)
                    z=z_pool[(start+h%block)%len(z_pool)]
                    shock=np.sqrt(v)*z
                    v=DECAY*v+(1-DECAY)*shock**2
                else:
                    z=rng.normal(size=(n_sims,n_assets))@l.T
                    if name=="STUDENT_T_SHRINK":
                        z*=np.sqrt((df-2)/rng.chisquare(df,size=n_sims))[:,None]
                    if name in ("GARCH_T","GARCH_CONSTRAINED_T"):
                        # Gaussian copula on latent historical log-return correlation;
                        # fitted per-asset standardized t margins, NOT a t-copula.
                        u=ndtr(z)
                        if np.any((u<=0)|(u>=1)):
                            raise ValueError("UNREPRESENTABLE_COPULA_PROBABILITY")
                        z=t.ppf(u,nu)*np.sqrt((nu-2)/nu)
                    if v is not None:
                        shock=np.sqrt(v)*z
                        v=omega+a*shock**2+b*v
                    else:
                        shock=z
                    if name=="JUMP_STRESS":
                        k=rng.poisson(lam,size=(n_sims,n_assets))
                        shock+=k*mean+np.sqrt(k)*std*rng.normal(size=k.shape)-lam*mean
                if audit_sink is not None and name in ("NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS"):
                    trace.append(np.asarray(shock[:8],dtype=float).tolist())
                with np.errstate(over="raise",invalid="raise"):
                    gross=cash+np.exp(mu+shock)@w
                    wealth*=gross
                    peak=np.maximum(peak,wealth)
                    dd=np.maximum(dd,1-wealth/peak)
                if not np.isfinite(wealth).all() or np.any(wealth<=0):
                    raise ValueError("UNREPRESENTABLE_WEALTH")
                if v is not None and (not np.isfinite(v).all() or np.any(v<=0)):
                    raise ValueError("INVALID_PATH_VARIANCE")
            output["models"][name]={"status":"RESEARCH_ONLY",**risk_metrics(wealth-1,dd)}
            if audit_sink is not None and trace:
                audit_sink(name,{"mu":mu.tolist(),"weights":w.tolist(),"cash":cash,"shocks":trace,"terminal":(wealth[:8]-1).tolist(),"drawdown":dd[:8].tolist()},wealth-1,dd,output["models"][name])
            if name=="JUMP_STRESS":
                output["models"][name]["jump_policy_annual_log_units"]=j.tolist()
            if benchmark_evidence is not None:
                output["models"][name]["benchmark_fit_evidence"]=benchmark_evidence
        except GarchFitFailure as exc:
            output["models"][name]={"status":"UNAVAILABLE","reason":"GARCH_MARGINAL_FIT_FAILED",
                                    "marginal_failures":exc.failures}
        except (ValueError,ArithmeticError,ImportError,np.linalg.LinAlgError) as exc:
            reason=("LINEAR_ALGEBRA_ERROR" if isinstance(exc,np.linalg.LinAlgError) else
                    "NUMERICAL_PATH_ERROR" if isinstance(exc,ArithmeticError) else str(exc)[:200])
            output["models"][name]={"status":"UNAVAILABLE","reason":reason}
    output["status"]="RESEARCH_ONLY" if all(m["status"]=="RESEARCH_ONLY" for m in output["models"].values()) else "PARTIAL_RESEARCH"
    return output


def main():
    import pandas as pd
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv",required=True,help="weekly aligned TWD returns; date column, decimal returns")
    p.add_argument("--weights",required=True,help="JSON object of strictly positive held asset weights")
    p.add_argument("--as-of",required=True)
    p.add_argument("--output",required=True,help="local private output; do not commit personal data")
    p.add_argument("--models",nargs="+",choices=MODELS+GARCH_BENCHMARKS,default=[m for m in MODELS if m!="JUMP_STRESS"])
    p.add_argument("--horizon",type=int,default=13)
    p.add_argument("--n-sims",type=int,default=20000)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--jump-policy",help="JSON object: ticker -> [annual intensity, log jump mean, log jump std]")
    a=p.parse_args()
    w=json.loads(a.weights)
    frame=pd.read_csv(a.csv,dtype={"date":str})
    j=json.loads(a.jump_policy) if a.jump_policy else None
    out=simulate(frame["date"].tolist(),frame[list(w)].to_numpy(),list(w.values()),a.as_of,
        models=a.models,horizon=a.horizon,n_sims=a.n_sims,seed=a.seed,
        jump_specs=[j[k] for k in w] if j is not None else None)
    out["assets"]=list(w)
    out["ordered_asset_input_sha256"]=hashlib.sha256(json.dumps({"assets":list(w),"input_sha256":out["input_sha256"]},sort_keys=True).encode()).hexdigest()
    Path(a.output).write_text(json.dumps(out,indent=2,allow_nan=False)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
