"""Private, aggregate-only runtime profiling and exact in-process fit reuse.

Never persist training vectors, cache entries or fingerprints in Actions logs.
The incremental metadata belongs only to the existing private report.
"""
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
import cProfile
import json
import math
import os
import platform
import pstats
import statistics
import sys
import numpy as np

CURRENT=ContextVar("econometrics_runtime",default=None)
MAX_CACHE=16000
KINDS=("models","volatility","walkforward")
MODEL_NAMES={"AR_1","AR_2","AR_5","MA_1","MA_2","MA_5","ARMA_1_1","ARMA_2_1","ARMA_1_2","ARIMA_0_1_0","ARIMA_1_1_0","ARIMA_1_1_1","GARCH_NORMAL","GARCH_T","GJR_GARCH_T","EGARCH_T"}

def input_key(family,name,train):
    a=np.ascontiguousarray(train,dtype="<f8")
    if a.ndim!=1:raise ValueError("Expected one-dimensional training sample")
    return (family,name,len(a),sha256(a.tobytes()).digest())

def new_stats():
    return {"requests":0,"duplicates":0,"cache_hits":0,"attempts":0,"failures":0,"precomputed":0,"times":[]}

class Runtime:
    def __init__(self,mode="NORMAL",cache=True,workers=1,incremental=False):
        self.mode=mode if mode in ("NORMAL","PROFILE","DEEP_PROFILE") else "NORMAL"
        self.cache_enabled=bool(cache)
        self.workers=workers if workers in (1,2,4) and self.cache_enabled else 1
        self.incremental=bool(incremental)
        self.cache={}
        self.seen=set()
        self.fits=defaultdict(new_stats)
        self.stages=defaultdict(list)
        self.prior=None
        self.reusable={}
        self.prior_predictions={}
        self.reused=defaultdict(int)
        self.parallel_status="DISABLED"
        self.diagnostic_cache={}
        self.diagnostic_stats=defaultdict(new_stats)
        self.diagnostic_parallel_status="DISABLED"
    def put(self,key,value):
        if self.cache_enabled and len(self.cache)<MAX_CACHE:self.cache[key]=deepcopy(value)
    def record_attempt(self,family,name,elapsed,failed,precomputed=False):
        s=self.fits[(family,name)];s["attempts"]+=1;s["failures"]+=int(failed)
        s["precomputed"]+=int(precomputed);s["times"].append(elapsed)
    def summary(self):
        rows=[]
        for (family,name),s in sorted(self.fits.items()):
            if name not in MODEL_NAMES:continue
            ts=sorted(s["times"]);n=len(ts)
            rows.append({"family":family,"model":name,**{k:v for k,v in s.items() if k!="times"},
                         "total_seconds":round(sum(ts),6),"mean_seconds":round(sum(ts)/n,6) if n else None,
                         "median_seconds":round(statistics.median(ts),6) if n else None,
                         "p95_seconds":round(ts[math.ceil(.95*n)-1],6) if n else None,
                         "max_seconds":round(ts[-1],6) if n else None})
        try:
            import resource
            rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            peak_rss_mib=round(rss/(1024 if sys.platform!="darwin" else 1024**2),2)
        except (ImportError,AttributeError):peak_rss_mib=None
        diagnostic_rows=[]
        for name,stat in sorted(self.diagnostic_stats.items()):
            diagnostic_rows.append({"test":name,**{k:v for k,v in stat.items() if k!="times"},"seconds":round(sum(stat["times"]),6)})
        return {"diagnostics":diagnostic_rows,"diagnostic_parallel_status":self.diagnostic_parallel_status,"mode":self.mode,"cache_enabled":self.cache_enabled,"workers":self.workers,"parallel_status":self.parallel_status,
                "incremental_enabled":self.incremental,"incremental_rows_reused":dict(self.reused),
                "peak_parent_rss_mib":peak_rss_mib,"stages":[{"stage":k,"calls":len(v),"seconds":round(sum(v),6)} for k,v in self.stages.items()],
                "fits":rows}
    def emit(self):
        report=self.summary()
        print("ECON_PROFILE "+json.dumps(report,separators=(",",":"),allow_nan=False),flush=True)
        path=os.getenv("GITHUB_STEP_SUMMARY")
        if not path:return
        lines=["## Econometrics runtime (aggregate only)","",
               f"Mode: {self.mode}; cache: {self.cache_enabled}; workers: {self.workers}; parallel: {self.parallel_status}",
               f"Incremental: {self.incremental}; reused rows: {sum(self.reused.values())}; peak parent RSS MiB: {report['peak_parent_rss_mib']}","",
               "Stage | Calls | Wall seconds","---|---:|---:"]
        lines += [f"{r['stage']} | {r['calls']} | {r['seconds']:.3f}" for r in report["stages"]]
        lines += ["","Model | Requests | Duplicate requests | Hits | Fits | Failed fits | Sum fit seconds | P95 seconds","---|---:|---:|---:|---:|---:|---:|---:"]
        lines += [f"{r['model']} | {r['requests']} | {r['duplicates']} | {r['cache_hits']} | {r['attempts']} | {r['failures']} | {r['total_seconds']:.3f} | {r['p95_seconds']}" for r in report["fits"]]
        lines += ["","Diagnostic parallel: "+self.diagnostic_parallel_status,"","Diagnostic | Requests | Cache hits | Computations | Failures | Sum seconds","---|---:|---:|---:|---:|---:"]
        lines += [f"{r['test']} | {r['requests']} | {r['cache_hits']} | {r['attempts']} | {r['failures']} | {r['seconds']:.3f}" for r in report["diagnostics"]]
        lines += ["","Fit seconds are summed worker time, not parallel wall time. Nested stage times are not additive. No asset identifiers, input hashes, returns, positions or fitted parameters are logged.",""]
        try:
            with open(path,"a",encoding="utf-8") as out:out.write("\n".join(lines)+"\n")
        except OSError:print("ECON_PROFILE_SUMMARY_UNAVAILABLE",flush=True)

@contextmanager
def session(mode="NORMAL",cache=True,workers=1,incremental=False,emit=False):
    runtime=Runtime(mode,cache,workers,incremental)
    token=CURRENT.set(runtime)
    deep=cProfile.Profile() if runtime.mode=="DEEP_PROFILE" else None
    if deep:deep.enable()
    try:yield runtime
    finally:
        if deep:deep.disable()
        CURRENT.reset(token)
        if emit:
            runtime.emit()
            if deep:
                # Only project/library function names, not paths, arguments, or source data.
                rows=sorted(pstats.Stats(deep).stats.items(),key=lambda x:x[1][3],reverse=True)[:25]
                for (filename,line,name),(cc,nc,tt,ct,_) in rows:
                    if filename.startswith("~") or filename.startswith("<"):continue
                    print("ECON_DEEP_PROFILE",Path(filename).name,int(line),name,int(nc),round(tt,6),round(ct,6),flush=True)

def session_from_env():
    try:workers=int(os.getenv("ECON_WORKERS","1"))
    except ValueError:workers=1
    return session(os.getenv("ECON_PROFILE_MODE","NORMAL"),os.getenv("ECON_FIT_CACHE","true").lower()=="true",
                   workers,os.getenv("ECON_INCREMENTAL","false").lower()=="true",emit=True)

def timed(label,func,*args,**kwargs):
    runtime=CURRENT.get()
    if runtime is None:return func(*args,**kwargs)
    start=perf_counter()
    try:return func(*args,**kwargs)
    finally:runtime.stages[label].append(perf_counter()-start)

def fit_profile(family):
    def decorate(func):
        @wraps(func)
        def wrapped(train,name):
            runtime=CURRENT.get()
            if runtime is None:return func(train,name)
            s=runtime.fits[(family,name)];s["requests"]+=1
            key=input_key(family,name,train)
            if key in runtime.seen:s["duplicates"]+=1
            if len(runtime.seen)<MAX_CACHE:runtime.seen.add(key)
            if runtime.cache_enabled and key in runtime.cache:
                s["cache_hits"]+=1;return deepcopy(runtime.cache[key])
            start=perf_counter()
            try:
                result=func(train,name)
            except BaseException:
                runtime.record_attempt(family,name,perf_counter()-start,True)
                raise
            runtime.record_attempt(family,name,perf_counter()-start,False)
            runtime.put(key,result)
            return result
        return wrapped
    return decorate

def source_signature():
    root=Path(__file__).resolve().parent
    h=sha256()
    # Include all econometrics source/configuration and numerical library versions.
    for path in sorted(root.glob("econometrics_*.py")):
        h.update(path.name.encode());h.update(path.read_bytes())
    for path in sorted((root.parent/"config").glob("econometrics*.json")):
        h.update(path.name.encode());h.update(path.read_bytes())
    for package in ("numpy","scipy","pandas","statsmodels","arch","linearmodels"):
        h.update((package+":"+version(package)).encode())
    h.update((platform.python_version()+platform.machine()+platform.system()).encode())
    for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
        h.update((name+"="+os.getenv(name,"")).encode())
    return h.hexdigest()

def fingerprints(panel,cross):
    from econometrics_walkforward import grid_series
    result={}
    for meta,values in grid_series(panel,cross):
        obj={"asset_id":meta["asset_id"],"ticker":meta["ticker"],"series":meta["series"],
             "dates":panel["timestamps"],"values":values}
        result[meta["asset_id"]]=sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return result

def reusable_model_row(row):
    # Never reuse unexpected fit failures. Insufficient-data rows are
    # deterministic when the entire input fingerprint is unchanged.
    if row.get("status")=="INSUFFICIENT_DATA":return not row.get("candidates")
    return row.get("status")=="RESEARCH_ONLY" and bool(row.get("candidates")) and all(not c.get("failures") for c in row["candidates"])

def reusable_walk_rows(rows):
    return len(rows)==4 and {(r["family"],r["window"]) for r in rows}=={(f,w) for f in ("RETURN","VOLATILITY") for w in ("EXPANDING","ROLLING_104")} and all(
        p["reason"] in (None,"INSUFFICIENT_CONTIGUOUS_TRAIN")
        for row in rows for f in row["folds"] for p in f["forecasts"])

def prepare_incremental(panel,cross):
    metadata={"revision":"PERF_4_EXACT_SERIES_V1","source_signature":source_signature(),"series_fingerprints":fingerprints(panel,cross)}
    runtime=CURRENT.get()
    if runtime is None:return metadata
    runtime.reusable={}
    runtime.prior_predictions={}
    old=runtime.prior if runtime.incremental else None
    if not isinstance(old,dict):return metadata
    oldmeta=old.get("runtime_reuse",{})
    if oldmeta.get("revision")!=metadata["revision"] or oldmeta.get("source_signature")!=metadata["source_signature"]:return metadata
    if old.get("research_only") is not True or old.get("execution_permission") is not False or old.get("model_promotion_enabled") is not False:return metadata
    previous=oldmeta.get("series_fingerprints",{})
    if not isinstance(previous,dict):return metadata
    eligible={k for k,v in metadata["series_fingerprints"].items() if previous.get(k)==v}
    try:
        # A verified private report also permits exact prior walk-forward
        # scalar predictions on unchanged training slices, even when a
        # series has gained a new week. Dates are reconstructed from the
        # original panel, never from a future target.
        from econometrics_walkforward import grid_series,training_at,SPECS,valid_prediction
        from econometrics_panel import validate_panel
        validate_panel(old["panel"])
        if fingerprints(old["panel"],old["cross_asset_summary"])!=previous:
            raise ValueError("Old panel fingerprint mismatch")
        old_dates=old["panel"]["timestamps"]
        old_grid={m["asset_id"]:(m,v) for m,v in grid_series(old["panel"],old["cross_asset_summary"])}
        date_index={d:i for i,d in enumerate(old_dates)}
        conflicts=set()
        for row in old["walkforward"]["rows"]:
            meta,values=old_grid[row["asset_id"]]
            family,window=row["family"],row["window"]
            spec=SPECS[family]
            for fold in row["folds"]:
                i=date_index[fold["target_date"]]
                plan=training_at(values,i,window,spec["min_train"])
                if plan is None:continue
                j,train=plan
                if (fold["train_start"],fold["train_end"],fold["train_n"])!=(old_dates[j],old_dates[i-1],len(train)):raise ValueError("Prior fold mismatch")
                for pred in fold["forecasts"]:
                    name=pred["name"]
                    if name not in spec["names"][2:] or pred["reason"] is not None or not valid_prediction(pred["value"],family):continue
                    key=input_key(family,name,train if family=="RETURN" else train*100)
                    value=pred["value"]
                    if key in runtime.prior_predictions and runtime.prior_predictions[key]!=value:
                        conflicts.add(key)
                    elif len(runtime.prior_predictions)<MAX_CACHE:runtime.prior_predictions[key]=value
        for key in conflicts:runtime.prior_predictions.pop(key,None)
        for kind,section in (("models","time_series_models"),("volatility","volatility_models")):
            rows=old[section]["rows"]
            if len({r["asset_id"] for r in rows})!=len(rows):raise ValueError("duplicate cached series")
            for r in rows:
                if r["asset_id"] in eligible and reusable_model_row(r):runtime.reusable[(kind,r["asset_id"])]=r
        by=defaultdict(list)
        for r in old["walkforward"]["rows"]:by[r["asset_id"]].append(r)
        for k,rows in by.items():
            if k in eligible and reusable_walk_rows(rows):runtime.reusable[("walkforward",k)]=rows
    except (KeyError,TypeError,ValueError,AttributeError,IndexError):
        runtime.reusable={}
        runtime.prior_predictions={}
    return metadata

def has_reuse(kind,asset):
    runtime=CURRENT.get()
    return runtime is not None and (kind,asset) in runtime.reusable

def reuse(kind,asset):
    runtime=CURRENT.get()
    if runtime is None or (kind,asset) not in runtime.reusable:return None
    value=runtime.reusable[(kind,asset)]
    runtime.reused[kind]+=len(value) if isinstance(value,list) else 1
    return deepcopy(value)

def validate_reuse_metadata(metadata,panel,cross):
    if metadata.get("revision")!="PERF_4_EXACT_SERIES_V1" or metadata.get("source_signature")!=source_signature() or metadata.get("series_fingerprints")!=fingerprints(panel,cross):
        raise ValueError("Invalid private runtime reuse metadata")
    return True


def prior_prediction(family,name,train,count=True):
    runtime=CURRENT.get()
    if runtime is None or not runtime.prior_predictions:return None
    key=input_key(family,name,train if family=="RETURN" else train*100)
    value=runtime.prior_predictions.get(key)
    if value is not None and count:runtime.reused["walkforward_exact_fit"]+=1
    return value


MAX_DIAGNOSTIC_CACHE=4096

def diagnostic_key(name,x,spec):
    return input_key("DIAGNOSTICS",name,x)+(spec,)

def diagnostic_success(result):
    return isinstance(result,dict) and result.get("status") in ("RESEARCH_ONLY","NON_STATIONARY")

def diagnostic_store(runtime,key,result,seconds,precomputed=False):
    stat=runtime.diagnostic_stats[key[1]]
    stat["attempts"]+=1;stat["times"].append(seconds)
    stat["precomputed"]+=int(precomputed)
    success=diagnostic_success(result)
    stat["failures"]+=int(not success)
    if success and runtime.cache_enabled and len(runtime.diagnostic_cache)<MAX_DIAGNOSTIC_CACHE:
        runtime.diagnostic_cache[key]=deepcopy(result)

def diagnostic_cached(name,x,spec,compute):
    runtime=CURRENT.get()
    if runtime is None:return compute()
    stat=runtime.diagnostic_stats[name]
    stat["requests"]+=1
    key=diagnostic_key(name,x,spec)
    if runtime.cache_enabled and key in runtime.diagnostic_cache:
        stat["cache_hits"]+=1
        return deepcopy(runtime.diagnostic_cache[key])
    start=perf_counter()
    try:result=compute()
    except BaseException:
        diagnostic_store(runtime,key,None,perf_counter()-start)
        raise
    diagnostic_store(runtime,key,result,perf_counter()-start)
    return result
