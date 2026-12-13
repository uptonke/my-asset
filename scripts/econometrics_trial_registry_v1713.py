"""Unified exported-trial index and a forward-only registered research cohort.

Historical search completeness is not asserted. No trade or inference permission.
Registration fixes a future subset of the existing frozen forecast archive; it
does not initiate new forecasts or erase earlier observations.
"""
import hashlib
import json
import re
from collections import Counter
from datetime import date,datetime,time,timedelta,timezone
from pathlib import Path
from econometrics_research_governance_v174 import FLAGS,digest,canonical,trial_key

VERSION="ECON_1.7.13.1-1.7.13.7"
PROTOCOL="ECON_PANEL_FORWARD_48_V1"
START="2026-12-19"
SIGNALS=48
FOLLOWUP=12
HORIZONS=(1,4,12)
MODELS=("ZERO","TRAIN_MEAN","POOLED_OLS","ENTITY_FE","FAMA_MACBETH")
MIN_ASSETS=10
TABLE="econ_forward_protocol_v1713"
SOURCE_TABLE="econometrics_prospective_v1520"
TAIPEI=timezone(timedelta(hours=8))
ROOT=Path(__file__).resolve().parents[1]
CODE_FILES=("scripts/econometrics_prospective.py","scripts/econometrics_panel.py",
            "scripts/econometrics_panel_oos.py","scripts/econometrics_panel_factor.py",
            "scripts/econometrics_trial_registry_v1713.py")

def sha(s):return isinstance(s,str) and re.fullmatch(r"[a-f0-9]{64}",s) is not None
def day(s):
    d=date.fromisoformat(s)
    if d.isoformat()!=s:raise ValueError("DATE_IDENTITY")
    return d
def plus(s,n):return (day(s)+timedelta(weeks=n)).isoformat()
def stamp(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None:raise ValueError("NAIVE_TIMESTAMP")
    return d
def boundary(d):return datetime.combine(day(d),time(23,59,59),TAIPEI)
def deadline(d):return boundary(d)+timedelta(days=1)
def code_hash():
    # Bind the loss implementation, not unrelated future archive UI changes.
    import inspect
    from econometrics_research_governance_v1745 import prospective_losses,loss_row,compound,diagnostics,effective_n,finite,plus
    parts={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in CODE_FILES}
    for fn in (prospective_losses,loss_row,compound,diagnostics,effective_n,finite,plus):
        parts["v1745:"+fn.__name__]=hashlib.sha256(inspect.getsource(fn).encode()).hexdigest()
    return digest(parts)

def spec(freeze_sha,implementation_sha):
    if not sha(freeze_sha) or not sha(implementation_sha):raise ValueError("PROTOCOL_HASH")
    return {"protocol":PROTOCOL,"start":START,"signal_weeks":SIGNALS,"followup_weeks":FOLLOWUP,
            "models":list(MODELS),"horizons":list(HORIZONS),"baseline":"TRAIN_MEAN","loss":"MSE",
            "min_assets":MIN_ASSETS,"missing_policy":"NO_BACKFILL_NO_FAVORABLE_SUBSET",
            "freeze_sha256":freeze_sha,"implementation_sha256":implementation_sha,
            "research_only":True,"inference_permission":False}

def index_trials(v,extras):
    """Index exactly the trial records exported in this receipt, not inferred trials."""
    families=[("legacy",v["trial_registry"]["trials"],"trial_key"),
              ("optimizer",extras.get("optimizer",{}).get("trials"),"trial_id"),
              ("panel",extras.get("panel",{}).get("trials"),"trial_id"),
              ("placebo",extras.get("placebo",{}).get("trials"),"trial_id")]
    out=[]
    for lane,rows,key in families:
        if not isinstance(rows,list) or not rows:
            out.append({"lane":lane,"status":"SOURCE_UNAVAILABLE_OR_EMPTY","count":0,"records":[]})
            continue
        records=[];seen=set()
        for t in rows:
            s=t["specification"];identity=t[key]
            expected=trial_key(v["commit"],v["source_panel_sha256"],s) if lane=="legacy" else digest(s)
            if identity!=expected or identity in seen:raise ValueError("TRIAL_IDENTITY")
            seen.add(identity)
            status=t["status"]
            if not isinstance(status,str) or not status:raise ValueError("TRIAL_STATUS")
            # Record exact source status, no mapping a fallback to success.
            r={"source_trial_id":identity,"registry_id":digest([lane,identity]),
               "spec_sha256":digest(s),"status":status,"source_record_sha256":digest(t)}
            for k in ("source_status","fallback_or_hold_periods","parameter_sha256","coefficient_sha256"):
                if k in t:r[k]=t[k]
            records.append(r)
        out.append({"lane":lane,"status":"EXPORTED_RECORDS_INDEXED","count":len(records),
                    "status_counts":dict(Counter(r["status"] for r in records)),"records":records})
    return {"coverage":"EXPORTED_FAMILIES_ONLY_NOT_ALL_PARAMETER_SEARCH","families":out,
            "count":sum(f["count"] for f in out),"independent_trial_count":None,
            "unobserved_search_is_unknown":True}

def source_records(raw):
    """Verify original source database hashes and server recorded_at, not a report clock."""
    if not isinstance(raw,list) or len(raw)>64:raise ValueError("SOURCE_COUNT")
    out=[];freeze=None;seen=set()
    for r in raw:
        o=r["origin"];p=json.loads(r["payload"]);obs=stamp(r["observed_at"]);rec=stamp(r["recorded_at"])
        if o in seen or hashlib.sha256(r["payload"].encode()).hexdigest()!=r["payload_sha256"]:
            raise ValueError("SOURCE_DIGEST")
        seen.add(o)
        if not boundary(o)<=obs<=rec<deadline(o) or stamp(p["observed_at"])!=obs or p["origin"]!=o:
            raise ValueError("SOURCE_TIME")
        if p["protocol"]!="PANEL_FIXED_COEFFICIENTS_1520_V1" or p["research_only"] is not True or p["execution_permission"] is not False:
            raise ValueError("SOURCE_PROTOCOL")
        f=p["freeze"];h=digest(f)
        if h!=p["freeze_sha256"]:raise ValueError("SOURCE_FREEZE")
        if freeze is None:freeze=f
        if f!=freeze or [m["name"] for m in f["models"]]!=list(MODELS) or f["horizons"]!=list(HORIZONS):
            raise ValueError("SOURCE_FAMILY")
        ids=f["eligible"]
        if len(set(ids))!=len(ids) or [a["asset_id"] for a in p["rows"]]!=ids:raise ValueError("SOURCE_ASSETS")
        out.append({"origin":o,"recorded_at":r["recorded_at"],"observed_at":r["observed_at"],
                    "payload_sha256":r["payload_sha256"],"rows":p["rows"]})
    if out:
        ds=[r["origin"] for r in out]
        if ds!=sorted(ds) or ds[0]!=freeze["first_origin"] or freeze["signal_weeks"]!=52 or freeze["followup_weeks"]!=12:
            raise ValueError("SOURCE_ANCHOR")
        if any((day(d)-day(ds[0])).days%7 or not 0<=(day(d)-day(ds[0])).days<448 for d in ds):
            raise ValueError("SOURCE_WINDOW")
    return freeze,out

def audit_forward(reg,now,freeze,records,losses,implementation):
    p=reg["spec"];asof=stamp(now);registered=stamp(reg["registered_at"])
    if p!=spec(digest(freeze),implementation) or digest(p)!=reg["protocol_sha256"]:
        raise ValueError("REGISTERED_SPEC_MISMATCH")
    if not registered<datetime.combine(day(START),time(0),TAIPEI) or registered>asof:
        raise ValueError("REGISTRATION_TIME")
    if START<plus(freeze["first_origin"],1) or plus(START,SIGNALS-1)>plus(freeze["first_origin"],51) or plus(START,SIGNALS+FOLLOWUP-1)>plus(freeze["first_origin"],63):
        raise ValueError("FROZEN_SOURCE_WINDOW")
    by={r["origin"]:r for r in records}
    if any(stamp(r["recorded_at"])>asof for r in records):raise ValueError("FUTURE_ARCHIVE_RECORD")
    loss_by={h["horizon"]:{r["origin"]:r for r in h["origins"]} for h in losses.get("horizons",[])}
    if losses.get("freeze_sha256")!=p["freeze_sha256"] or losses.get("candidate_names")!=list(MODELS):
        raise ValueError("LOSS_SOURCE_IDENTITY")
    if set(loss_by)!=set(HORIZONS):raise ValueError("LOSS_HORIZONS")
    weeks=[]
    for k in range(SIGNALS+FOLLOWUP):
        d=plus(START,k);r=by.get(d)
        if r:
            if stamp(r["recorded_at"])<=registered:raise ValueError("PRE_REGISTRATION_RECORD")
            status="ARCHIVED"
        else:status="MISSING_FINAL" if asof>=deadline(d) else "PENDING"
        weeks.append({"origin":d,"phase":"SIGNAL" if k<SIGNALS else "FOLLOWUP","status":status,
                      "source_payload_sha256":r["payload_sha256"] if r else None,
                      "recorded_at":r["recorded_at"] if r else None})
    status_by={w["origin"]:w["status"] for w in weeks}
    outcomes=[]
    for h in HORIZONS:
        rr=[]
        for k in range(SIGNALS):
            d=plus(START,k);target=plus(d,h);needed=[plus(d,i) for i in range(h+1)]
            # Record signal/outcome failures regardless of overall maturity.
            if status_by[d]=="MISSING_FINAL":status="MISSING_SIGNAL_FINAL"
            elif any(status_by[x]=="MISSING_FINAL" for x in needed[1:]):status="MISSING_OUTCOME_FINAL"
            elif any(status_by[x]!="ARCHIVED" for x in needed):status="PENDING"
            else:
                row=loss_by[h].get(d)
                if not row or row.get("target")!=target:raise ValueError("MATURE_LOSS_IDENTITY")
                values=row.get("losses")
                if row.get("asset_count",0)<MIN_ASSETS or values is None:status="INSUFFICIENT_COMMON_ASSETS_FINAL"
                else:
                    import math
                    if len(values)!=len(MODELS) or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in values):
                        raise ValueError("LOSS_DOMAIN")
                    status="OBSERVED_PROXY"
            rr.append({"origin":d,"target":target,"status":status,
                       "asset_count":loss_by[h].get(d,{}).get("asset_count",0) if status=="OBSERVED_PROXY" else 0,
                       "losses":loss_by[h][d]["losses"] if status=="OBSERVED_PROXY" else None})
        counts=dict(Counter(r["status"] for r in rr))
        outcomes.append({"horizon":h,"scheduled":SIGNALS,"counts":counts,"origins":rr})
    definitions=[]
    for h in HORIZONS:
        for m in MODELS:
            identity={"protocol_sha256":reg["protocol_sha256"],"model":m,"horizon":h,
                      "parameter_sha256":digest(next(q for q in freeze["models"] if q["name"]==m))}
            definitions.append({"trial_id":digest(identity),"specification":identity})
    complete=all(h["counts"].get("OBSERVED_PROXY",0)==SIGNALS for h in outcomes)
    failed=any(w["status"]=="MISSING_FINAL" for w in weeks) or any(
        any(k.endswith("_FINAL") and n for k,n in h["counts"].items()) for h in outcomes)
    elapsed=asof>=deadline(plus(START,SIGNALS+FOLLOWUP-1))
    admission="BLOCKED_MISSING_MATURE_EVIDENCE" if failed else "DATA_COMPLETE_RESEARCH_ONLY" if complete and elapsed and all(w["status"]=="ARCHIVED" for w in weeks) else "COLLECTING"
    return {"registration":reg,"as_of":now,"scheduled_archive_weeks":len(weeks),"weeks":weeks,
            "pre_registration_archive_count":sum(r["origin"]<START for r in records),
            "trial_definitions":definitions,"horizons":outcomes,"admission":admission,
            "complete_loss_family":complete,"full_followup_elapsed":elapsed,
            "untouched_holdout_certified":False,"historical_search_complete":False,
            "independent_trial_count":None,"inference_permission":False}

def collect(client,v,extras):
    out={"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
         "historical_search_complete":False,"status":"BLOCKED","formal_dsr":None,"formal_pbo":None,
         "reason":None,"forward":None,"notes":["Only exported historical trial families indexed; unknown discarded searches remain unknown.",
           "Fixed future subset of existing coefficient freeze; previous observations excluded. First-observed proxies, not certified PIT.",
           "No model or parameter search is launched. Missing mature signals/outcomes are retained and block complete-family admission.",
           "Even full coverage permits research only, not formal inference, ranking, model promotion or trades."]}
    try:out["historical_index"]=index_trials(v,extras)
    except (ValueError,KeyError,TypeError,ArithmeticError):return {**out,"reason":"HISTORICAL_INDEX_INVALID"}
    try:
        raw=client.table(SOURCE_TABLE).select("origin,observed_at,recorded_at,payload_sha256,payload").order("origin").limit(65).execute().data
        freeze,records=source_records(raw)
        if not freeze:return {**out,"reason":"NO_EXISTING_FREEZE"}
        implementation=code_hash();p=spec(digest(freeze),implementation);h=digest(p)
        ans=client.rpc("register_econ_forward_v1713",{"p_spec":canonical(p).decode(),"p_sha256":h}).execute().data
        if not isinstance(ans,dict) or ans.get("status") not in ("REGISTERED","ALREADY_REGISTERED"):
            return {**out,"reason":ans.get("status","REGISTRATION_UNCONFIRMED") if isinstance(ans,dict) else "REGISTRATION_UNCONFIRMED"}
        reg=ans["registration"]
        # Verify persisted DB row independently of RPC answer.
        got=client.table(TABLE).select("protocol,protocol_sha256,spec,registered_at").eq("protocol",PROTOCOL).limit(2).execute().data
        if not isinstance(got,list) or len(got)!=1:raise ValueError("REGISTRATION_READBACK")
        row=got[0]
        if row["protocol_sha256"]!=h or json.loads(row["spec"])!=p or stamp(row["registered_at"])!=stamp(reg["registered_at"]):
            raise ValueError("REGISTRATION_READBACK")
        # Rebuild losses from the verified source archive (not mutable report snapshot).
        from econometrics_research_governance_v1745 import prospective_losses
        e={"freeze":freeze,"freeze_sha256":digest(freeze),"weeks":records}
        losses=prospective_losses(e,MODELS,HORIZONS)
        forward=audit_forward(reg,ans["as_of"],freeze,records,losses,implementation)
        return {**out,"status":"READINESS_DIAGNOSTIC","forward":forward}
    except Exception as exc:
        code=getattr(exc,"code",None)
        return {**out,"reason":"REGISTRATION_SQL_NOT_INSTALLED" if code in ("PGRST202","42P01","42883") else "REGISTRY_OR_SOURCE_VALIDATION_FAILED"}
