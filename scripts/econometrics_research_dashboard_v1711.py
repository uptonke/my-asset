"""Private research dashboard projection; lossless derived-index deduplication.
Never changes registered v1713 code or formal admission gates.
"""
import copy
import re
import zlib
import base64
from collections import Counter
from econometrics_research_governance_v174 import FLAGS,canonical,digest
from econometrics_trial_registry_v1713 import index_trials

VERSION="ECON_DASHBOARD_V1711"
REPRESENTATION="DERIVED_EXPORTED_INDEX_V1"
ARCHIVE_CAP=64_000_000
DASHBOARD_CAP=8_000_000
MAX_SUMMARY=32768

def encoded_size(x):
    return len(base64.b64encode(zlib.compress(canonical(x),9)))

def index_summary(index):
    return {**index,"families":[{k:v for k,v in f.items() if k!="records"} for f in index["families"]]}

def compact_registry(v,extras):
    """Original trials already live in registry and extra/{optimizer,panel,placebo}.
    Keep full index digest and summaries, reconstitute exact record order on read.
    Old archive rows and all underlying trials remain unchanged.
    """
    r=extras.get("trial_registry")
    if not r or "historical_index" not in r:return r,0
    index=r["historical_index"]
    if index!=index_trials(v,extras):raise ValueError("REGISTRY_INDEX_RECONCILIATION")
    c={**r,"historical_index":index_summary(index),"historical_index_representation":REPRESENTATION,
       "historical_index_sha256":digest(index)}
    if expand_registry(v,extras,c)!=r:raise ValueError("REGISTRY_ROUNDTRIP")
    saved=encoded_size(r)-encoded_size(c)
    # Do not change representation when it would consume more storage.
    return (c,saved) if saved>0 else (r,0)

def expand_registry(v,extras,r):
    if r.get("historical_index_representation")!=REPRESENTATION:return r
    index=index_trials(v,extras)
    if digest(index)!=r["historical_index_sha256"] or index_summary(index)!=r["historical_index"]:
        raise ValueError("DERIVED_INDEX_DIGEST")
    return {**{k:x for k,x in r.items() if k not in ("historical_index_representation","historical_index_sha256")},
            "historical_index":index}

def expand_archived_sections(sections):
    """Read both old full-index and new derived-index receipt formats."""
    v={**sections["metadata"],"trial_registry":sections["registry"]}
    extras={k[6:]:v for k,v in sections.items() if k.startswith("extra/")}
    if "trial_registry" in extras:
        extras["trial_registry"]=expand_registry(v,extras,extras["trial_registry"])
    return {**sections,**{"extra/"+k:v for k,v in extras.items()}}

def project(v,extras):
    """Only bounded aggregate values, no asset IDs, raw predictions or secrets."""
    r=extras.get("trial_registry",{})
    index=r.get("historical_index",{})
    forward=r.get("forward")
    registry={"status":r.get("status","NOT_ENABLED"),"reason":r.get("reason"),
              "count":index.get("count"),"independent_trial_count":None,
              "families":[{k:f.get(k) for k in ("lane","status","count","status_counts")} for f in index.get("families",[])]}
    f={"status":"NOT_AVAILABLE","reason":r.get("reason"),"admission":None}
    if forward:
        registration=forward["registration"];spec=registration["spec"];weeks=forward["weeks"]
        f={"status":"REGISTERED","admission":forward["admission"],"protocol":spec["protocol"],
           "protocol_sha256":registration["protocol_sha256"],"registered_at":registration["registered_at"],
           "as_of":forward["as_of"],"start":spec["start"],"last_signal":next(w["origin"] for w in reversed(weeks) if w["phase"]=="SIGNAL"),
           "end":weeks[-1]["origin"],"scheduled_archive_weeks":forward["scheduled_archive_weeks"],
           "week_counts":dict(Counter(w["status"] for w in weeks)),
           "next_pending":next((w["origin"] for w in weeks if w["status"]=="PENDING"),None),
           "missing_dates":[w["origin"] for w in weeks if w["status"]=="MISSING_FINAL"],
           "pre_registration_archive_count":forward["pre_registration_archive_count"],
           "trial_definitions":len(forward["trial_definitions"]),
           "horizons":[{k:h[k] for k in ("horizon","scheduled","counts")} for h in forward["horizons"]],
           "complete_loss_family":forward["complete_loss_family"],
           "untouched_holdout_certified":False,"inference_permission":False}
    robustness=extras.get("robustness",{})
    rc={"status":robustness.get("status","NOT_ENABLED"),"reason":robustness.get("reason"),
        "tests":[{k:t.get(k) for k in ("horizon","test","raw_p","holm_p")} for t in robustness.get("family",[])],
        "origins":[{k:h.get(k) for k in ("horizon","common_origins","scheduled_origins","status")} for h in robustness.get("horizons",[])]}
    placebo=extras.get("placebo",{})
    pl={"status":placebo.get("status","NOT_ENABLED"),"reason":placebo.get("reason"),"horizons":[]}
    for h in placebo.get("horizons",[]):
        real=next((c for c in h.get("candidate_results",[]) if c["candidate"]=="REAL"),{})
        pl["horizons"].append({"horizon":h["horizon"],"status":h["status"],"common_origins":h.get("common_origins"),
           "real_r2":real.get("oos_r2_vs_train_mean"),"real_holm_p":real.get("holm_p"),
           "joint_rc_holm_p":h.get("joint_rc_holm_p"),
           "groups":[{k:g[k] for k in ("method","variants","at_least_real","beat_train_mean")} for g in h.get("placebo_groups",[])]})
    aligned=extras.get("calendar_alignment",{})
    ca={"status":aligned.get("status","NOT_ENABLED"),"reason":aligned.get("reason"),
        "rate_status":(aligned.get("rate") or {}).get("status"),"formal_blockers":aligned.get("formal_blockers",[]),"scenarios":[]}
    for s in aligned.get("scenarios",[]):
        q={k:s.get(k) for k in ("cost_multiplier","scheduled_weeks","valid_net_weeks","valid_excess_weeks","longest_net_weeks",
                               "longest_excess_weeks","conditional_status","conditional_pbo")}
        q["partitions"]=[{k:p.get(k) for k in ("blocks","used_weeks","valid_splits","conditional_pbo","status")} for p in s.get("partition_summaries",[])]
        q["dsr"]=[{"method":g["method"],"grid":[{k:t.get(k) for k in ("assumed_independent_trials","dispersion_scale","conditional_dsr")}
                     for t in g["sensitivity"] if t["dispersion_scale"]==1]} for g in s.get("conditional_dsr_grid",[])]
        ca["scenarios"].append(q)
    out={"version":VERSION,**FLAGS,"inference_permission":False,"report_id":v["report_id"],"commit":v["commit"],
         "status":"RESEARCH_ONLY","formal":{"dsr":"BLOCKED_INCOMPLETE_TRIAL_REGISTRY","pbo":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY",
           "rc":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY","spa":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY"},
         "registry":registry,"forward":f,"robustness":rc,"placebo":pl,"calendar":ca,
         "holdout_status":"CONTAMINATED_HOLDOUT","historical_search_complete":False,
         "source_sections_sha256":v["source_report_sections_sha256"]}
    if len(canonical(out))>MAX_SUMMARY:raise ValueError("DASHBOARD_PROJECTION_LIMIT")
    return out

def publish(client,summary,archive_status,saved_bytes):
    raw=canonical(summary).decode()
    ans=client.rpc("archive_econ_dashboard_v1711",{
        "p_report_id":summary["report_id"],"p_summary":raw,"p_sha256":digest(summary),
        "p_archive_status":archive_status,"p_index_saved_bytes":saved_bytes}).execute().data
    if not isinstance(ans,dict) or ans.get("status") not in ("ARCHIVED","ALREADY_ARCHIVED") or ans.get("report_id")!=summary["report_id"] or ans.get("summary_sha256")!=digest(summary):
        return "UNCONFIRMED"
    return ans["status"]
