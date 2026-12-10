"""MC 2.7: shrink-target DCC Gaussian QML, matched fixed-correlation controls."""
import math
import time
from collections import Counter
from itertools import combinations
import numpy as np
from scipy.optimize import minimize
from scipy.signal import lfilter
import monte_carlo_research as mc
import monte_carlo_backtest as bt
from monte_carlo_garch_benchmarks import conditional_variance

VERSION="MC 2.7.11c"
MODELS=("CCC_NORMAL","DCC_NORMAL","CCC_T5","DCC_T5")
MIN_WEEKS=104
BURN=26
SHRINK=.2
CAP=.995
DF=5.
MAX_ASSETS=30
BATCH=512


def correlation(q):
    q=np.asarray(q,dtype=float)
    diag=np.diagonal(q,axis1=-2,axis2=-1)
    if not np.isfinite(q).all() or np.any(diag<=0):
        raise ValueError("INVALID_DCC_VARIANCE")
    sd=np.sqrt(diag)
    return q/(sd[..., :,None]*sd[...,None,:])


def q_history(z,target,a,b,*,cap=CAP):
    if min(a,b)<0 or a+b>cap+1e-12:
        raise ValueError("INVALID_DCC_PARAMETERS")
    outer=z[:,:,None]*z[:,None,:]
    q=np.concatenate((target[None,:,:],lfilter([1.],[1.,-b],
        (1-a-b)*target+a*outer[:-1],axis=0,zi=(b*target)[None,:,:])[0]),axis=0)
    nxt=(1-a-b)*target+a*outer[-1]+b*q[-1]
    return q,nxt


def fit_correlation(z,*,cap=CAP,shrink=SHRINK):
    if not .94<=cap<1 or not 0<shrink<=1:
        raise ValueError("INVALID_DCC_PARAMETERS")
    z=np.asarray(z,dtype=float)
    if z.ndim!=2 or z.shape[1]<2 or len(z)<MIN_WEEKS-BURN or not np.isfinite(z).all():
        raise ValueError("INVALID_DCC_RESIDUAL_SAMPLE")
    moment=z.T@z/len(z)
    target=(1-shrink)*moment+shrink*np.diag(np.diag(moment))
    mc.factor(target)
    outer=z[:,:,None]*z[:,None,:]
    def objective(theta):
        p,share=theta
        a,b=p*share,p*(1-share)
        try:
            q=np.concatenate((target[None,:,:],lfilter([1.],[1.,-b],
                (1-a-b)*target+a*outer[:-1],axis=0,zi=(b*target)[None,:,:])[0]),axis=0)
            c=correlation(q)
            l=np.linalg.cholesky(c)
            u=np.linalg.solve(l,z[...,None])[...,0]
            loss=float(np.mean(np.log(np.diagonal(l,axis1=-2,axis2=-1)).sum(axis=1)
                               +.5*(u*u).sum(axis=1)))
            return loss if math.isfinite(loss) else 1e100
        except (ValueError,ArithmeticError,np.linalg.LinAlgError):
            return 1e100
    good=[]
    for initial in ((.94,.05),(.5,.2),(.1,.5)):
        res=minimize(objective,initial,method="L-BFGS-B",bounds=((0.,cap),(0.,1.)),
                     options={"maxiter":120,"ftol":1e-9})
        if res.success and np.isfinite(res.x).all() and math.isfinite(res.fun) and res.fun<1e99:
            good.append(res)
    if not good:raise ValueError("DCC_QML_NOT_CONVERGED")
    res=min(good,key=lambda f:f.fun)
    p,share=res.x;a,b=float(p*share),float(p*(1-share))
    q,nxt=q_history(z,target,a,b,cap=cap)
    mc.factor(correlation(nxt))
    return target,q,nxt,{"a":a,"b":b,"persistence":a+b,
        "at_cap":bool(abs(a+b-cap)<=1e-6),"near_constant":bool(a<=1e-6),
        "successful_starts":len(good),"dcc_mean_nll":float(res.fun),
        "ccc_mean_nll":objective((0.,0.))}


def fit(dates,r,w):
    x,w,cash=mc.prepare(dates,r,w,dates[-1],minimum=MIN_WEEKS)
    if not 2<=len(w)<=MAX_ASSETS:raise ValueError("DCC_ASSET_COUNT_UNSUPPORTED")
    mu=x.mean(axis=0);y=x-mu
    (initial,omega,alpha,beta,_),ev=mc.benchmark_fit(y,"GARCH_CONSTRAINED_NORMAL")
    v=[]
    for i in range(len(w)):
        vv,nxt=conditional_variance(y[:,i],omega[i],alpha[i],beta[i])
        if not np.isclose(nxt,initial[i],rtol=1e-8,atol=1e-15):
            raise ValueError("DCC_MARGINAL_FILTER_MISMATCH")
        v.append(vv)
    z=y[BURN:]/np.sqrt(np.column_stack(v)[BURN:])
    target,q,nxt,diag=fit_correlation(z)
    return {"mu":mu,"w":w,"cash":cash,"initial":initial,"omega":omega,
            "alpha":alpha,"beta":beta,"target":target,"q":q,"next":nxt,
            "diag":{**diag,"training_weeks":len(dates),"residual_weeks":len(z),
                    "marginal_at_cap":sum(x["at_cap"] for x in ev)},
            "history_dates":list(dates[BURN:]),"residuals":z}


def simulate(fit_data,name,horizon,n_sims,seed,pairs=(),*,lead_weeks=0):
    if name not in MODELS or not 1<=horizon<=52 or not 1000<=n_sims<=100000 or type(lead_weeks) is not int or not 0<=lead_weeks<=1:

        raise ValueError("INVALID_DCC_SIM_CONFIG")
    d=fit_data;dynamic=name.startswith("DCC");heavy=name.endswith("T5")
    a,b=d["diag"]["a"],d["diag"]["b"]
    ccc=correlation(d["target"]);l0=mc.factor(ccc)
    rng=np.random.default_rng(seed)
    tails=[];drawdowns=[];corr_sums=np.zeros((horizon,len(pairs)))
    for start in range(0,n_sims,BATCH):
        n=min(BATCH,n_sims-start);k=len(d["w"])
        wealth=np.ones(n);peak=wealth.copy();dd=np.zeros(n)
        v=np.broadcast_to(d["initial"],(n,k)).copy()
        q=np.broadcast_to(d["next"],(n,k,k)).copy() if dynamic else None
        for step in range(horizon+lead_weeks):
            h=step-lead_weeks
            # Identical draws and batches for CCC and DCC of same innovation family.
            e=rng.normal(size=(n,k))
            if dynamic:
                c=correlation(q);l=np.linalg.cholesky(c)
                z=(l@e[...,None])[...,0]
            else:
                c=ccc;z=e@l0.T
            if heavy:z*=np.sqrt((DF-2)/rng.chisquare(DF,size=n))[:,None]
            if h>=0:
                for j,(i,k2) in enumerate(pairs):
                    corr_sums[h,j]+=np.sum(c[:,i,k2]) if dynamic else n*c[i,k2]
            shock=np.sqrt(v)*z
            with np.errstate(over="raise",invalid="raise",divide="raise"):
                if h>=0:
                    wealth*=d["cash"]+np.exp(d["mu"]+shock)@d["w"]
                    peak=np.maximum(peak,wealth);dd=np.maximum(dd,1-wealth/peak)
                v=d["omega"]+d["alpha"]*shock**2+d["beta"]*v
                if dynamic:q=(1-a-b)*d["target"]+a*z[:,:,None]*z[:,None,:]+b*q
            if not np.isfinite(wealth).all() or np.any(wealth<=0):
                raise ValueError("DCC_INVALID_WEALTH")
            if not np.isfinite(v).all() or np.any(v<=0):
                raise ValueError("DCC_INVALID_PATH_VARIANCE")
        tails.append(wealth-1);drawdowns.append(dd)
    return {"status":"RESEARCH_ONLY",**mc.risk_metrics(np.concatenate(tails),np.concatenate(drawdowns)),
            "mean_pair_correlations":(corr_sums/n_sims).tolist()}


def failure(exc):
    if isinstance(exc,mc.GarchFitFailure):return "DCC_MARGINAL_FIT_FAILED"
    if isinstance(exc,np.linalg.LinAlgError):return "DCC_LINEAR_ALGEBRA_FAILED"
    if isinstance(exc,ArithmeticError):return "DCC_NUMERICAL_PATH_FAILED"
    return str(exc) if str(exc) in ("INVALID_DCC_VARIANCE","INVALID_DCC_PARAMETERS",
        "INVALID_DCC_RESIDUAL_SAMPLE","DCC_QML_NOT_CONVERGED","DCC_ASSET_COUNT_UNSUPPORTED",
        "DCC_MARGINAL_FILTER_MISMATCH","DCC_INVALID_WEALTH","DCC_INVALID_PATH_VARIANCE",
        "INVALID_SHAPE_OR_INSUFFICIENT_HISTORY","INVALID_WEEKLY_CUTOFF_OR_GAP",
        "INVALID_RETURN_DOMAIN","INVALID_LONG_ONLY_WEIGHTS","ZERO_ASSET_VARIANCE",
        "INVALID_OR_ILL_CONDITIONED_COVARIANCE") else "DCC_RESEARCH_FAILED"


def run_models(d,h,n,seed,pairs=()):
    out={}
    for name in MODELS:
        try:out[name]=simulate(d,name,h,n,seed,pairs)
        except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
            out[name]={"status":"UNAVAILABLE","reason":failure(exc)}
    return out


def walk_forward(dates,r,w,*,cap,n_sims=5000,specification=False):
    if specification:
        import monte_carlo_dcc_specification as spec
    cache={};windows=[]
    for h in (1,13):
        origins=bt.origin_indices(len(dates),MIN_WEEKS,h,cap)
        folds=[];failures=Counter();fits=[]
        spec_folds=[]
        spec_origins=set(origins[-spec.ORIGIN_CAP:]) if specification else set()
        for i in origins:
            f={"origin":dates[i],"forecasts":{},"failures":{},
               "realized_loss":float(1-np.prod(1+r[i+1:i+h+1]@w))}
            folds.append(f)
            # Only the 104 weeks ending at this origin. Reuse for matching horizons.
            if i not in cache:
                try:cache[i]=fit(dates[i-MIN_WEEKS+1:i+1],r[i-MIN_WEEKS+1:i+1],w)
                except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
                    cache[i]=failure(exc)
            d=cache[i]
            if isinstance(d,str):
                failures[d]+=1
                f["failures"]={m:d for m in MODELS}
                if i in spec_origins:
                    spec_folds.append(spec.fold(d,f["origin"],f["realized_loss"],h,n_sims,bt.BASE_SEED+i,{}))
                continue
            fits.append(d["diag"])
            records=run_models(d,h,n_sims,bt.BASE_SEED+i)
            if i in spec_origins:
                spec_folds.append(spec.fold(d,f["origin"],f["realized_loss"],h,n_sims,bt.BASE_SEED+i,records))
            for m,rec in records.items():
                if rec["status"]=="RESEARCH_ONLY":
                    try:f["forecasts"][m]=bt.safe_forecast(rec["tail"])
                    except (ValueError,ArithmeticError,KeyError):f["failures"][m]="INVALID_RISK_FORECAST"
                else:f["failures"][m]=rec["reason"]
        comparison=bt.summarize(folds,MODELS)
        windows.append({"horizon_weeks":h,"planned_origins":len(origins),
            "eligible_origins_before_budget":max(0,(len(dates)-MIN_WEEKS)//h),
            "status":"RESEARCH_ONLY" if origins and comparison["matched_origins"]==len(origins) else
                "PARTIAL_RESEARCH" if origins else "INSUFFICIENT_HISTORY",
            "comparison":comparison,"pairs":{"NORMAL":bt.summarize(folds,MODELS[:2]),
                                              "T5":bt.summarize(folds,MODELS[2:])},
            "fit_failure_reasons":dict(failures),"fit_success":len(fits),
            "fit_at_cap":sum(v["at_cap"] for v in fits),"fit_near_constant":sum(v["near_constant"] for v in fits),
            "model_failure_reasons":{m:dict(Counter(f["failures"][m] for f in folds if m in f["failures"])) for m in MODELS}})
        if specification:
            windows[-1]["specification_scores"]=spec.summarize(spec_folds,h,n_sims,len(origins))
    return windows


def build(panel,inputs,*,horizon=13,n_sims=20000,seed=42,cap=104):
    started=time.perf_counter()
    out={"version":VERSION,"status":"BLOCKED","research_only":True,"execution_permission":False,
         "trade_signal_enabled":False,"models":{},"windows":[],"horizon_weeks":horizon,
         "simulation_count":n_sims,"seed":seed,"training_weeks":MIN_WEEKS,
         "target_shrinkage":SHRINK,"dcc_persistence_cap":CAP,"student_df":DF,
         "basis":"RETROSPECTIVE_CURRENT_WEIGHT_LONG_HISTORY_FROZEN_SUBSET_NOT_PIT",
         "notes":["共同使用受約束 Normal GARCH 邊際波動率，DCC 採 Gaussian QML；t5 是固定自由度的共同尺度厚尾情境，不是 t 概似估計。",
                  "CCC 和 DCC 使用相同邊際、目標相關矩陣、漂移、路徑數及隨機抽樣；差異來自相關性遞迴與起始條件。",
                  "固定目前子組合與權重，排除曝險凍結於零報酬；未核證歷史版本，非實際 NAV 或前瞻驗證。",
                  "t5 對數報酬無有限指數矩，不解讀期望財富；不截斷尾部，不作交易或模型晉級。"]}
    try:
        if type(cap) is not int or not 1<=cap<=bt.HARD_ORIGIN_BUDGET:
            raise ValueError("INVALID_DCC_BUDGET")
        ds,r,w,_,assets,excluded,frozen=bt.cohort(panel,inputs,MIN_WEEKS)
        r=np.asarray(r,dtype=float);w=np.asarray(w,dtype=float)
        out["cohort"]={"weeks":len(ds),"assets":len(assets),"invested_weight":float(w.sum()),
                       "frozen_weight":frozen,"excluded_assets":excluded}
        if len(ds)<MIN_WEEKS or len(assets)<2:
            out["reason"]="INSUFFICIENT_DCC_HISTORY_OR_ASSETS";return out
        ids=[a["asset_id"] for a in assets]
        pairs=sorted(combinations(range(len(ids)),2),key=lambda p:(-w[p[0]]*w[p[1]],p))[:6]
        try:
            d=fit(ds[-MIN_WEEKS:],r[-MIN_WEEKS:],w)
            out["fit"]=d["diag"]
            out["pair_history"]=[{"asset_a":ids[i],"asset_b":ids[j],
                "weight_product":float(w[i]*w[j]),"ccc":float(correlation(d["target"])[i,j]),
                "next":float(correlation(d["next"])[i,j]),
                "history":[{"date":day,"correlation":float(c)} for day,c in
                    zip(d["history_dates"][-26:],correlation(d["q"])[-26:,i,j])]}
                for i,j in pairs]
            out["models"]=run_models(d,horizon,n_sims,seed,pairs)
            from monte_carlo_dcc_diagnostics import build as build_diagnostics
            out["diagnostics"]=build_diagnostics(d,ids,horizon,n_sims,seed)
        except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
            out["snapshot_failure"]=failure(exc)
        out["windows"]=walk_forward(ds,r,w,cap=cap,specification=True)
        out["status"]="RESEARCH_ONLY" if len(out["models"])==len(MODELS) and all(
            v["status"]=="RESEARCH_ONLY" for v in out["models"].values()) and all(
            win["status"]=="RESEARCH_ONLY" for win in out["windows"]) and all(
            v["status"]=="RESEARCH_ONLY" for v in out.get("diagnostics",{}).values()) else "PARTIAL_RESEARCH"
    except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as exc:
        out["reason"]=failure(exc)
    finally:out["elapsed_seconds"]=time.perf_counter()-started
    return out
