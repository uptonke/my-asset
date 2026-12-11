"""Private, aggregate-only runtime profiling and exact in-process fit reuse.

Never persist training vectors, cache entries or fingerprints in Actions logs.
The incremental metadata belongs only to the existing private report.
"""
from collections import defaultdict,Counter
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
        self.reused=defaultdict(int)  # current validated build; not yet published
        self.committed_reuse={}
        self.abandoned_reuse=defaultdict(int)
        self.reuse_rejected=defaultdict(int)
        self.reuse_reasons=defaultdict(int)
        self.incremental_status="PRIOR_UNAVAILABLE" if self.incremental else "DISABLED"
        self.incremental_fallbacks=0
        self.validation_failure_stage=None
        self.validation_failure_reason=None
        self.reuse_published=False
        self.parallel_status="DISABLED"
        self.diagnostic_cache={}
        self.diagnostic_stats=defaultdict(new_stats)
        self.diagnostic_parallel_status="DISABLED"
        self.rolling_parallel_status="DISABLED"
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
        return {"rolling_parallel_status":self.rolling_parallel_status,"diagnostics":diagnostic_rows,"diagnostic_parallel_status":self.diagnostic_parallel_status,"mode":self.mode,"cache_enabled":self.cache_enabled,"workers":self.workers,"parallel_status":self.parallel_status,
                "incremental_enabled":self.incremental,"incremental_status":self.incremental_status,"incremental_fallbacks":self.incremental_fallbacks,
                "incremental_rows_reused":{k:v for k,v in self.committed_reuse.items() if k!="walkforward_exact_fit"},
                "incremental_predictions_reused":self.committed_reuse.get("walkforward_exact_fit",0),
                "incremental_attempted":{k:self.reused.get(k,0)+self.abandoned_reuse.get(k,0) for k in set(self.reused)|set(self.abandoned_reuse)},
                "incremental_abandoned":dict(self.abandoned_reuse),"incremental_rejected_groups":dict(self.reuse_rejected),
                "incremental_rejection_reasons":dict(self.reuse_reasons),"incremental_published":self.reuse_published,
                "validation_failure_stage":self.validation_failure_stage,"validation_failure_reason":self.validation_failure_reason,
                "peak_parent_rss_mib":peak_rss_mib,"stages":[{"stage":k,"calls":len(v),"seconds":round(sum(v),6)} for k,v in self.stages.items()],
                "fits":rows}
    def emit(self):
        report=self.summary()
        print("ECON_PROFILE "+json.dumps(report,separators=(",",":"),allow_nan=False),flush=True)
        path=os.getenv("GITHUB_STEP_SUMMARY")
        if not path:return
        lines=["## Econometrics runtime (aggregate only)","",
               f"Mode: {self.mode}; cache: {self.cache_enabled}; workers: {self.workers}; parallel: {self.parallel_status}",
               f"Incremental: {self.incremental}; status: {self.incremental_status}; fallback rebuilds: {self.incremental_fallbacks}; peak parent RSS MiB: {report['peak_parent_rss_mib']}",
               f"Committed reused rows: {sum(report['incremental_rows_reused'].values())}; committed exact predictions: {report['incremental_predictions_reused']}; verified publication: {self.reuse_published}","",
               "Reuse unit | Attempted | Published | Abandoned","---|---:|---:|---:"]
        lines += [f"{k} | {report['incremental_attempted'].get(k,0)} | {self.committed_reuse.get(k,0)} | {self.abandoned_reuse.get(k,0)}" for k in sorted(report["incremental_attempted"])]
        lines += ["","Rejected cache groups (not published): "+json.dumps(report["incremental_rejected_groups"],sort_keys=True),
                  "Safe reason counts: "+json.dumps(report["incremental_rejection_reasons"],sort_keys=True),"",
               "Stage | Calls | Wall seconds","---|---:|---:"]
        lines += [f"{r['stage']} | {r['calls']} | {r['seconds']:.3f}" for r in report["stages"]]
        lines += ["","Family / Model | Requests | Duplicate requests | Hits | Fits | Failed fits | Sum fit seconds | P95 seconds","---|---:|---:|---:|---:|---:|---:|---:"]
        lines += [f"{r['family']} / {r['model']} | {r['requests']} | {r['duplicates']} | {r['cache_hits']} | {r['attempts']} | {r['failures']} | {r['total_seconds']:.3f} | {r['p95_seconds']}" for r in report["fits"]]
        lines += ["","Rolling GARCH parallel: "+self.rolling_parallel_status,"","Diagnostic parallel: "+self.diagnostic_parallel_status,"","Diagnostic | Requests | Cache hits | Computations | Failures | Sum seconds","---|---:|---:|---:|---:|---:"]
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
            if not runtime.reuse_published and runtime.reused:
                abandon_current_reuse(runtime)
                runtime.incremental_status="REUSE_NOT_PUBLISHED"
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
    except Exception as exc:
        if label.startswith("validate.") and runtime.validation_failure_stage is None:
            runtime.validation_failure_stage=label
            runtime.validation_failure_reason=safe_reuse_reason(exc)
        raise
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
    for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_CORETYPE","NPY_DISABLE_CPU_FEATURES"):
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


REUSE_REVISION="PERF_4_1_EXACT_SERIES_V2"
# No raw exception text, asset identity, input data, hashes or parameters in logs.
SAFE_VALIDATION_MESSAGES={
    "Model sample does not match panel":"MODEL_SAMPLE",
    "Baseline not tied to panel":"MODEL_BASELINE",
    "Parameter stability mismatch":"MODEL_PARAMETER_STABILITY",
    "Invalid metric contract":"MODEL_METRIC",
    "Invalid baseline comparison":"MODEL_RELATIVE_METRIC",
    "Forecast error mismatch":"MODEL_FORECAST_ERROR",
    "Invalid prediction interval":"MODEL_INTERVAL",
    "Likelihood comparison mismatch":"MODEL_LIKELIHOOD",
    "Volatility sample mismatch":"VOLATILITY_SAMPLE",
    "Volatility target or chronology mismatch":"VOLATILITY_CHRONOLOGY",
    "Volatility metrics mismatch":"VOLATILITY_METRIC",
    "Baseline mismatch":"BASELINE_MISMATCH",
    "Invalid fold loss":"WALKFORWARD_LOSS",
    "Invalid train or actual":"WALKFORWARD_TRAIN_OR_ACTUAL",
    "Invalid walk-forward targets":"WALKFORWARD_TARGETS",
    "Invalid cached identity":"CACHED_IDENTITY",
    "Old panel fingerprint mismatch":"PRIOR_PANEL_FINGERPRINT",
    "Invalid private runtime reuse metadata":"PROVENANCE",
    "Runtime reuse revision mismatch":"PROVENANCE_REVISION",
    "Runtime reuse source signature mismatch":"PROVENANCE_SOURCE_SIGNATURE",
    "Runtime reuse numerical probe mismatch":"PROVENANCE_NUMERICAL_PROBE",
    "Runtime reuse series fingerprints mismatch":"PROVENANCE_SERIES_FINGERPRINTS",
    "Runtime reuse metadata shape mismatch":"PROVENANCE_SHAPE",
    "Prior fold mismatch":"PRIOR_FOLD",
}
def safe_reuse_reason(exc):
    if type(exc) is ValueError:
        return SAFE_VALIDATION_MESSAGES.get(str(exc),"VALIDATION_VALUE_ERROR")
    if type(exc) in (KeyError,TypeError,IndexError,AttributeError,ArithmeticError,RuntimeError):
        return type(exc).__name__.upper()
    return "OTHER_ERROR"

def reject_reuse(runtime,kind,exc):
    runtime.reuse_rejected[kind]+=1
    runtime.reuse_reasons[kind+":"+safe_reuse_reason(exc)]+=1

def abandon_current_reuse(runtime):
    for kind,count in runtime.reused.items():runtime.abandoned_reuse[kind]+=count
    runtime.reused.clear()
    runtime.committed_reuse={}
    runtime.reuse_published=False

def commit_reuse(runtime):
    # Called only after the publisher's verified database readback.
    runtime.committed_reuse=dict(runtime.reused)
    runtime.reuse_published=True
    if runtime.incremental:
        if runtime.incremental_fallbacks:runtime.incremental_status="FULL_REBUILD_PUBLISHED"
        elif runtime.committed_reuse:runtime.incremental_status="REUSE_PUBLISHED"
        elif runtime.incremental_status=="READY":runtime.incremental_status="NO_REUSE_PUBLISHED"

def numerical_probe():
    """Exact fingerprint of fixed, public synthetic float64 operations.
    This detects some differences between runners, not proof of identical
    numerical optimization. Actual cached rows still undergo strict checks.
    """
    from scipy.stats import norm
    x=np.linspace(-.07,.09,137,dtype=np.float64)
    y=np.log1p(x)
    z=np.array([np.mean(x),np.std(x,ddof=1),np.mean(y),np.expm1(np.mean(y)),
                np.dot(x,y),np.sqrt(np.mean(y*y)),norm.ppf(.975)],dtype="<f8")
    matrix=np.array([[2.,.3,.1],[.3,3.,.2],[.1,.2,1.5]],dtype=np.float64)
    solution=np.linalg.solve(matrix,np.array([.2,.8,-.4]))
    return sha256(z.tobytes()+np.asarray(solution,dtype="<f8").tobytes()).hexdigest()

def reuse_metadata(panel,cross):
    return {"revision":REUSE_REVISION,"source_signature":source_signature(),
            "numerical_probe":numerical_probe(),"series_fingerprints":fingerprints(panel,cross)}

def asset_views(panel,cross):
    from econometrics_panel import COLUMNS
    index=COLUMNS.index("asset_id")
    by=defaultdict(list)
    for row in panel["rows"]:by[row[index]].append(row)
    return {s["asset_id"]:({**panel,"rows":by[s["asset_id"]]},{"rows":[s]})
            for s in cross["rows"] if not s["duplicate_identity"]}

def validate_cached_group(kind,section,rows,view):
    """Use the unchanged full validators on exactly one asset's section.
    Rebuild only section-level counts; do not modify any cached row values.
    """
    panel,cross=view
    meta=cross["rows"][0]
    if not rows or any(r["asset_id"]!=meta["asset_id"] or r["ticker"]!=meta["ticker"] or r["series"]!=meta["series"] for r in rows):
        raise ValueError("Invalid cached identity")
    subset={**section,"rows":rows}
    if kind=="models":
        from econometrics_models import validate_models
        validator=validate_models
    elif kind=="volatility":
        from econometrics_volatility import validate_volatility
        validator=validate_volatility
    else:
        from econometrics_walkforward import validate_walkforward,TARGET_WEEKS
        validator=validate_walkforward
        subset["status"]="RESEARCH_ONLY" if len(subset["target_dates"])==TARGET_WEEKS and any(
            f["loss"] is not None for r in rows for fold in r["folds"] for f in fold["forecasts"][2:]) else "INSUFFICIENT_DATA"
        return validator(subset,panel,cross)
    subset["status"]="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows) else "INSUFFICIENT_DATA"
    subset["status_counts"]=dict(Counter(r["status"] for r in rows))
    return validator(subset,panel,cross)

def prepare_incremental(panel,cross):
    metadata=reuse_metadata(panel,cross)
    runtime=CURRENT.get()
    if runtime is None:return metadata
    runtime.reusable={}
    runtime.prior_predictions={}
    old=runtime.prior if runtime.incremental else None
    if not isinstance(old,dict):return metadata
    oldmeta=old.get("runtime_reuse",{})
    if not isinstance(oldmeta,dict) or oldmeta.get("revision")!=metadata["revision"] or oldmeta.get("source_signature")!=metadata["source_signature"]:
        runtime.incremental_status="PROVENANCE_MISMATCH";return metadata
    if oldmeta.get("numerical_probe")!=metadata["numerical_probe"]:
        runtime.incremental_status="NUMERICAL_PROBE_MISMATCH";return metadata
    if old.get("research_only") is not True or any(old.get(k) is not False for k in ("execution_permission","model_promotion_enabled","production_optimizer_enabled","official_expected_returns_enabled","trade_signal_enabled")):
        runtime.incremental_status="UNSAFE_PRIOR";return metadata
    previous=oldmeta.get("series_fingerprints",{})
    if not isinstance(previous,dict):
        runtime.incremental_status="INVALID_PRIOR";return metadata
    eligible={k for k,v in metadata["series_fingerprints"].items() if previous.get(k)==v}
    try:
        from econometrics_walkforward import grid_series,training_at,SPECS,valid_prediction
        from econometrics_panel import validate_panel
        validate_panel(old["panel"])
        if fingerprints(old["panel"],old["cross_asset_summary"])!=previous:
            raise ValueError("Old panel fingerprint mismatch")
        old_dates=old["panel"]["timestamps"]
        old_grid={m["asset_id"]:(m,v) for m,v in grid_series(old["panel"],old["cross_asset_summary"])}
        date_index={d:i for i,d in enumerate(old_dates)}
        current_views=asset_views(panel,cross)
        old_views=asset_views(old["panel"],old["cross_asset_summary"])
        # Validate candidate rows before the parallel planner can skip them.
        # Recompute rejected groups on the current runner, not with looser tolerances.
        for kind,section_name in (("models","time_series_models"),("volatility","volatility_models")):
            section=old[section_name]
            grouped=defaultdict(list)
            for r in section["rows"]:grouped[r["asset_id"]].append(r)
            for k,rows in grouped.items():
                if k not in eligible:continue
                try:
                    if len(rows)!=1:raise ValueError("Invalid cached identity")
                    if not reusable_model_row(rows[0]):continue
                    validate_cached_group(kind,section,rows,current_views[k])
                    runtime.reusable[(kind,k)]=rows[0]
                except (ValueError,KeyError,TypeError,IndexError,AttributeError,ArithmeticError) as exc:
                    reject_reuse(runtime,kind,exc)
        section=old["walkforward"]
        grouped=defaultdict(list)
        for r in section["rows"]:grouped[r["asset_id"]].append(r)
        conflicts=set()
        for k,rows in grouped.items():
            if k not in current_views or k not in old_views:continue
            # Verify complete per-asset contracts before any scalar is imported.
            # A rejected group cannot contribute prior predictions.
            try:
                view=current_views[k] if k in eligible else old_views[k]
                validate_cached_group("walkforward",section,rows,view)
                if k in eligible and reusable_walk_rows(rows):
                    runtime.reusable[("walkforward",k)]=rows
                _,values=old_grid[k]
                local={}
                local_conflicts=set()
                for row in rows:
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
                            if key in local and local[key]!=value:local_conflicts.add(key)
                            else:local[key]=value
                conflicts.update(local_conflicts)
                for key,value in local.items():
                    if key in runtime.prior_predictions and runtime.prior_predictions[key]!=value:conflicts.add(key)
                    elif len(runtime.prior_predictions)<MAX_CACHE:runtime.prior_predictions[key]=value
            except (ValueError,KeyError,TypeError,IndexError,AttributeError,ArithmeticError) as exc:
                runtime.reusable.pop(("walkforward",k),None)
                reject_reuse(runtime,"walkforward",exc)
        for key in conflicts:runtime.prior_predictions.pop(key,None)
        runtime.incremental_status="READY"
    except (KeyError,TypeError,ValueError,AttributeError,IndexError,ArithmeticError) as exc:
        runtime.reusable={}
        runtime.prior_predictions={}
        runtime.incremental_status="INVALID_PRIOR"
        reject_reuse(runtime,"prior",exc)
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
    expected=reuse_metadata(panel,cross)
    if not isinstance(metadata,dict) or set(metadata)!=set(expected):
        raise ValueError("Runtime reuse metadata shape mismatch")
    # No hash or private input values in exceptions/logs. Fail closed.
    for key,message in (("revision","Runtime reuse revision mismatch"),
                        ("source_signature","Runtime reuse source signature mismatch"),
                        ("series_fingerprints","Runtime reuse series fingerprints mismatch"),
                        ("numerical_probe","Runtime reuse numerical probe mismatch")):
        if metadata[key]!=expected[key]:raise ValueError(message)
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
