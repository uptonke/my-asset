"""OPS 1.0: report routing, immutable-source reuse and inactive prior research.
No provider access, database writes or promotion permissions in this module.
"""
from datetime import datetime,timezone
import hashlib
import json

VERSION="OPS 1.0.8b"
MODES=("BASE","ECON","MC","MC_OPT","ALL","DIAGNOSTICS","LEGACY")
OPTIONAL=("monte_carlo_research","mc_optimizer_research","agent_mc_reference_v18610",
          "monte_carlo_prospective","monte_carlo_dcc_prospective","mc_optimizer_prospective")
MAX_RETAINED_BYTES=8_000_000

def source_hash(row):
    return hashlib.sha256(json.dumps({k:row.get(k) for k in ("ledger_data","history_data","attribution_benchmark_policy")},
        sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def base_stamp(report):
    meta=report.get("ops_metadata") or {}
    if not isinstance(meta,dict):raise ValueError("OPS_INVALID_METADATA")
    return meta.get("base_generated_at") or report.get("generated_at")

def reuse_report(row,detail,engine_version,refresh_reason,now=None):
    """Never use a historical or invalidated parent; caller verifies all chunks first."""
    parent=row.get("performance_attribution")
    if not isinstance(parent,dict) or parent.get("engine_version")!=engine_version:
        raise ValueError("OPS_BASE_MISSING_OR_ENGINE_CHANGED")
    if refresh_reason(row,now) is not None:
        raise ValueError("OPS_BASE_STALE_OR_INVALID")
    if (parent.get("production_diagnostics") or {}).get("source_fingerprint")!=source_hash(row):
        raise ValueError("OPS_BASE_SOURCE_MISMATCH")
    manifest=parent.get("financial_econometrics") or {}
    if (not isinstance(detail,dict) or detail.get("status")!="RESEARCH_ONLY" or
        detail.get("research_only") is not True or detail.get("execution_permission") is not False or
        manifest.get("version")!=detail.get("version")):
        raise ValueError("OPS_BASE_DETAIL_INVALID")
    return {**parent,"financial_econometrics":detail}

def reuse_failure_code(exc,runtime=None):
    # Only static safe codes; never emit exception payloads or hashes.
    allowed={"OPS_BASE_MISSING_OR_ENGINE_CHANGED","OPS_BASE_STALE_OR_INVALID",
             "OPS_BASE_SOURCE_MISMATCH","OPS_BASE_DETAIL_INVALID","OPS_INVALID_METADATA",
             "OPS_READ_ENGINE_MISMATCH","OPS_READ_MANIFEST_INVALID","OPS_READ_CHUNK_MISSING",
             "OPS_READ_SIZE_MISMATCH","OPS_READ_HASH_MISMATCH","OPS_READ_DETAIL_INVALID","OPS_READ_RPC_OR_DECODE_FAILED"}
    if type(exc) is ValueError and str(exc) in allowed:return str(exc)
    from econometrics_runtime import safe_reuse_reason
    if runtime is not None and runtime.validation_failure_stage:
        return runtime.validation_failure_reason or "VALIDATION_OTHER_ERROR"
    return safe_reuse_reason(exc)

def annotate(report,previous,mode,*,reuse,updated,now):
    """Track origin of each active module and keep one explicitly inactive prior result.
    No stale result is placed back into a live research/evidence key.
    """
    previous=previous if isinstance(previous,dict) else {}
    old=previous.get("ops_metadata") or {}
    old_meta=old.get("modules") or {}
    old_base=base_stamp(previous)
    original_base=base_stamp(report) if reuse else report.get("generated_at") or now
    updated=set(updated)
    modules={}
    retained={}
    total=0
    omitted=[]
    for key in OPTIONAL:
        if key in report:
            old_entry=old_meta.get(key) or {}
            if reuse and key not in updated:
                modules[key]={**old_entry,"generated_at":old_entry.get("generated_at") or old_base,
                    "nav_as_of":old_entry.get("nav_as_of") or previous.get("nav_as_of"),
                    "state":"RETAINED_SAME_BASE"}
            else:
                modules[key]={"generated_at":now,"nav_as_of":report.get("nav_as_of"),"state":"UPDATED"}
        else:
            candidate=None
            if key in previous:
                candidate={"state":"STALE_NOT_ACTIVE","generated_at":(old_meta.get(key) or {}).get("generated_at") or old_base,
                    "nav_as_of":previous.get("nav_as_of"),"source_report_id":previous.get("report_id"),"result":previous[key]}
            else:
                candidate=(previous.get("ops_retained_research") or {}).get(key)
            if candidate is not None:
                size=len(json.dumps(candidate,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode())
                if total+size<=MAX_RETAINED_BYTES:
                    retained[key]=candidate;total+=size
                    modules[key]={k:v for k,v in candidate.items() if k!="result"}
                else:
                    omitted.append(key)
                    modules[key]={"state":"STALE_RETENTION_SIZE_LIMIT","generated_at":candidate.get("generated_at"),
                                  "nav_as_of":candidate.get("nav_as_of")}
    report["ops_retained_research"]=retained
    report["ops_metadata"]={"version":VERSION,"mode":mode,"base_reused":reuse,
        "base_generated_at":original_base,"published_at":now,
        "base_source_sha256":(report.get("production_diagnostics") or {}).get("source_fingerprint"),
        "modules":modules,"retention_omitted":omitted,
        "retention_scope":"CURRENT_PARENT_ONLY_NO_RECOVERY_AFTER_SOURCE_INVALIDATION",
        "research_only":True,"execution_permission":False}
    return report
