"""Optional process parallelism for exact diagnostic primitives.

No changes to statistical specifications or report order. Private series stay
inside the publishing process tree, never in workflow artifacts or logs.
"""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from time import perf_counter
import numpy as np
from econometrics_runtime import CURRENT,diagnostic_key,diagnostic_store,MAX_DIAGNOSTIC_CACHE

def worker(task):
    name,x,spec=task
    from econometrics_diagnostics import stationarity,dependence
    start=perf_counter()
    try:
        result=stationarity(x,spec) if name=="ADF_KPSS" else dependence(x,spec)
    except Exception:
        result=None
    return diagnostic_key(name,x,spec),result,perf_counter()-start

def prewarm_diagnostics(inputs,minimum,lags):
    runtime=CURRENT.get()
    if runtime is None or runtime.workers==1 or not runtime.cache_enabled:return
    try:
        tasks={}
        def add(name,x,spec):
            key=diagnostic_key(name,x,spec)
            if key not in tasks and key not in runtime.diagnostic_cache and len(tasks)+len(runtime.diagnostic_cache)<MAX_DIAGNOSTIC_CACHE:
                tasks[key]=(name,np.asarray(x,dtype=float).copy(),spec)
        for _,x,is_return in inputs:
            if len(x)<minimum or not np.isfinite(x).all() or np.ptp(x)<=1e-12:continue
            for spec in (("c",) if is_return else ("c","ct")):add("ADF_KPSS",x,spec)
            if is_return:add("DEPENDENCE",x,tuple(lags))
        if not tasks:
            runtime.diagnostic_parallel_status="NO_TASKS";return
        with ProcessPoolExecutor(max_workers=runtime.workers,mp_context=get_context("spawn")) as pool:
            for key,result,elapsed in pool.map(worker,tasks.values(),chunksize=4):
                diagnostic_store(runtime,key,result,elapsed,precomputed=True)
        runtime.diagnostic_parallel_status="COMPLETE"
    except Exception:
        # Successful exact results are still reusable; all others run serially.
        runtime.diagnostic_parallel_status="FALLBACK_SERIAL"
