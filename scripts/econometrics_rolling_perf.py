"""PERF 6: exact-input rolling boundary GARCH precomputation and verified reuse."""
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from multiprocessing import get_context
from time import perf_counter
import math
import numpy as np
from econometrics_runtime import CURRENT,input_key,MAX_CACHE
from econometrics_walkforward import valid_return
from econometrics_advanced_volatility import TRAIN,covariance_matrix
from econometrics_extended_cov_cash import _eligible_assets,_series

FAMILY="ROLLING_BOUNDARY_GARCH_V1"
NAMES=("GARCH_NORMAL","GARCH_T")
def key(name,train):return input_key(FAMILY,name,train)

def verify_success(train,name,record):
    """Recompute the conditional variance using frozen params, never optimize."""
    from econometrics_rolling_covariance import _validate_fit
    from arch import arch_model
    if record["reason"] is not None:return False
    try:
        _validate_fit(record,name)
        scale=float(np.sqrt(np.mean(train**2)))
        if not math.isfinite(scale) or scale<=0:return False
        model=arch_model(train/scale,mean="Zero",vol="GARCH",p=1,o=0,q=1,
                         dist="normal" if name=="GARCH_NORMAL" else "t",rescale=False)
        p=record["params"]
        order=["omega","alpha[1]","beta[1]"]+([] if name=="GARCH_NORMAL" else ["nu"])
        if set(p)!=set(order):return False
        fixed=model.fix([p[k] for k in order])
        if not math.isfinite(fixed.loglikelihood):return False
        v=float(fixed.forecast(horizon=1,method="analytic",reindex=False).variance.iloc[-1,0])*scale**2
        return math.isfinite(v) and v>0 and math.isclose(v,record["variance_pp2"],rel_tol=1e-8,abs_tol=1e-8)
    except (ValueError,KeyError,TypeError,ArithmeticError,AttributeError,IndexError):return False

def plan(history,revalidation):
    p=history["panel"]
    if p is None:return []
    dates=p["timestamps"];values=_series(p,_eligible_assets(p));out=[]
    for x in revalidation["experiments"]:
        if x["name"]!="ORIGINAL_MATCH" or len(x["eligible_asset_ids"])<2 or x["reason"]=="ORIGINAL_COHORT_NOT_FULLY_ELIGIBLE" or not x["target_start"]:continue
        ids=x["eligible_asset_ids"]
        for i in range(dates.index(x["target_start"]),len(dates)):
            train=[values[a][i-TRAIN:i] for a in ids]
            if any(len(v)!=TRAIN or not all(valid_return(q) for q in v) for v in train):continue
            z=np.asarray(train,float)*100
            if np.any(np.std(z,axis=1)<=1e-12):continue
            try:covariance_matrix(np.corrcoef(z),np.ones(len(ids)))
            except (ValueError,np.linalg.LinAlgError):continue
            for name in NAMES:
                for a,t in zip(ids,z):out.append(((dates[i],name,a),t.copy()))
    return out

def worker(task):
    from econometrics_rolling_covariance import boundary_fit
    slot,t=task;start=perf_counter()
    try:return slot,boundary_fit(t,slot[1]),perf_counter()-start
    except Exception:return slot,None,perf_counter()-start

def prior_candidates(runtime,tasks):
    # prepare_incremental has already checked source signature, numerical probe,
    # original panel fingerprints and permissions. Extended history is validated separately.
    if not runtime.incremental or runtime.incremental_status!="READY" or not runtime.prior:return {}
    try:
        from econometrics_panel import validate_panel
        old=runtime.prior;h=old["extended_history"];p=h["panel"]
        if p is None:return {}
        validate_panel(p)
        old_tasks=dict(plan(h,old["extended_covariance_revalidation"]))
        records={}
        for e in old["rolling_covariance"]["experiments"]:
            if e["name"]!="ORIGINAL_MATCH":continue
            for f in e["folds"]:
                for name,rows in f["fit_records"].items():
                    for a,rec in rows.items():
                        slot=(f["date"],name,a)
                        if slot in records:raise ValueError("Duplicate prior rolling slot")
                        records[slot]=rec
        out={}
        for slot,t in tasks:
            if slot not in old_tasks or slot not in records:continue
            name=slot[1];rec=records[slot]
            if rec.get("reason") is not None or key(name,t)!=key(name,old_tasks[slot]):continue
            if verify_success(t,name,rec):out[slot]=deepcopy(rec)
            else:runtime.reuse_rejected["rolling_garch"]+=1
        return out
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,ArithmeticError):
        runtime.reuse_rejected["rolling_garch"]+=1
        return {}

class Planner:
    def __init__(self,history,revalidation):
        self.runtime=CURRENT.get();self.ready={};self.prior={}
        rt=self.runtime
        if rt is None:return
        tasks=plan(history,revalidation)
        self.prior=prior_candidates(rt,tasks) if rt.cache_enabled else {}
        if rt.workers<=1:
            rt.rolling_parallel_status="SERIAL";return
        # One task per slot. Identical successful fits may be reused in memory;
        # failure records never serve another slot or subsequent run.
        todo=[];seen=set()
        for slot,t in tasks:
            k=key(slot[1],t)
            if slot in self.prior or k in rt.cache or k in seen:continue
            seen.add(k);todo.append((slot,t))
        if not todo:rt.rolling_parallel_status="NO_TASKS";return
        try:
            with ProcessPoolExecutor(max_workers=rt.workers,mp_context=get_context("spawn")) as ex:
                for slot,rec,elapsed in ex.map(worker,todo,chunksize=4):
                    rt.record_attempt(FAMILY,slot[1],elapsed,rec is None or rec["reason"] is not None,precomputed=True)
                    if rec is not None:
                        self.ready[slot]=rec
            rt.rolling_parallel_status="COMPLETE"
        except Exception:
            rt.rolling_parallel_status="FALLBACK_SERIAL"
    def fit(self,slot,t):
        from econometrics_rolling_covariance import boundary_fit,_validate_fit
        rt=self.runtime;name=slot[1]
        if rt is None:return boundary_fit(t,name)
        k=key(name,t);s=rt.fits[(FAMILY,name)];s["requests"]+=1
        if k in rt.seen:s["duplicates"]+=1
        if len(rt.seen)<MAX_CACHE:rt.seen.add(k)
        if slot in self.prior:
            rec=self.prior.pop(slot);rt.reused["rolling_garch"]+=1
        elif rt.cache_enabled and k in rt.cache:
            s["cache_hits"]+=1;rec=deepcopy(rt.cache[k])
        elif slot in self.ready:
            rec=self.ready.pop(slot)
        else:
            start=perf_counter();rec=boundary_fit(t,name)
            rt.record_attempt(FAMILY,name,perf_counter()-start,rec["reason"] is not None)
        _validate_fit(rec,name)
        if rec["reason"] is None:rt.put(k,rec)
        return rec
