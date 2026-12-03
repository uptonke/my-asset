"""Optional spawn-based parallel precomputation; serial builders remain authoritative."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from time import perf_counter
import numpy as np
from econometrics_runtime import CURRENT,MAX_CACHE,input_key,has_reuse,prior_prediction

def task_plan(panel,cross):
    from econometrics_models import ORDERS,MIN_TRAIN as RT,TEST_WEEKS as RW
    from econometrics_volatility import SPECS as VS,MIN_TRAIN as VT,TEST_WEEKS as VW
    from econometrics_advanced_volatility import TRAIN,MAX_TARGETS
    from econometrics_walkforward import grid_series,training_at,SPECS,WINDOWS,TARGET_WEEKS,valid_return
    tasks={}
    runtime=CURRENT.get()
    def add(family,name,train):
        if family=="RETURN" and np.ptp(train)<=1e-12:return
        key=input_key(family,name,train)
        if key not in runtime.cache and key not in tasks and len(tasks)+len(runtime.cache)<MAX_CACHE:
            tasks[key]=(family,name,np.asarray(train,dtype=float).copy())
    n=len(panel["timestamps"]);anchor=min(max(TRAIN,n-MAX_TARGETS),n)
    for meta,values in grid_series(panel,cross):
        asset=meta["asset_id"]
        end=n
        while end>0 and values[end-1] is None:end-=1
        start=end
        while start>0 and values[start-1] is not None:start-=1
        block=np.asarray(values[start:end],float)
        if len(block) and np.isfinite(block).all() and np.all(block>-1):
            if len(block)>=RT+RW and not has_reuse("models",asset):
                for i in range(len(block)-RW,len(block)):
                    for name in ORDERS:add("RETURN",name,block[:i])
            if len(block)>=VT+VW and not has_reuse("volatility",asset):
                for i in range(len(block)-VW,len(block)):
                    for name in VS:add("VOLATILITY",name,block[:i]*100)
        initial=values[anchor-TRAIN:anchor] if anchor>=TRAIN else []
        if anchor<n and len(initial)==TRAIN and all(valid_return(v) for v in initial):
            for name in ("GARCH_NORMAL","GARCH_T"):add("VOLATILITY",name,np.asarray(initial,float)*100)
        if not has_reuse("walkforward",asset):
            for family,spec in SPECS.items():
                for window in WINDOWS:
                    for i in range(max(0,n-TARGET_WEEKS),n):
                        plan=training_at(values,i,window,spec["min_train"])
                        if plan is None:continue
                        _,train=plan
                        for name in spec["names"][2:]:
                            if prior_prediction(family,name,train,count=False) is not None:continue
                            add(family,name,train if family=="RETURN" else train*100)
    return list(tasks.values())

def worker(task):
    family,name,train=task
    from econometrics_models import fit_candidate as returns
    from econometrics_volatility import fit_candidate as variance
    start=perf_counter()
    try:
        result=(returns if family=="RETURN" else variance)(train,name)
        return input_key(family,name,train),result,perf_counter()-start
    except Exception:
        # Do not return exception strings or cache failures. Serial caller
        # retains the original failure handling and gets a fresh attempt.
        return input_key(family,name,train),None,perf_counter()-start

def precompute(tasks,runtime):
    if not tasks:
        runtime.parallel_status="NO_TASKS";return
    try:
        with ProcessPoolExecutor(max_workers=runtime.workers,mp_context=get_context("spawn")) as executor:
            for key,result,seconds in executor.map(worker,tasks,chunksize=4):
                runtime.record_attempt(key[0],key[1],seconds,result is None,precomputed=True)
                if result is not None:runtime.put(key,result)
        runtime.parallel_status="COMPLETE"
    except Exception:
        # Already verified successful results may remain in the bounded
        # local cache. The original serial paths fill every missing result.
        runtime.parallel_status="FALLBACK_SERIAL"

def prewarm(panel,cross):
    runtime=CURRENT.get()
    if runtime is None or runtime.workers==1:return
    try:tasks=task_plan(panel,cross)
    except Exception:
        runtime.parallel_status="PLAN_FALLBACK_SERIAL";return
    precompute(tasks,runtime)
