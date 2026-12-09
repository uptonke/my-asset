"""MC 2.7.12: private first-vintage prospective DCC forecasts, no backfill."""
import json
import math
import os
import re
import subprocess
from collections import Counter
from datetime import date,timedelta
from pathlib import Path
import numpy as np
import pandas as pd
import monte_carlo_dcc as dcc
import monte_carlo_backtest as bt
import monte_carlo_dcc_specification as spec
from monte_carlo_prospective import encode,digest,valid
from econometrics_panel import decision,validate_panel

VERSION="MC 2.7.12"
TABLE="mc_dcc_prospective_v2712"
PROTOCOL="MC_DCC_SHRINKAGE_LEAD1_V1"
START=date(2026,12,12)
LEAD=1
HORIZONS=(1,13)
N_SIMS=20000
SEED=42
PAGE=200
NAMES=tuple(label+"_"+m for _,label in spec.SPECS for m in dcc.MODELS)
ERRORS=(ValueError,KeyError,ArithmeticError,RuntimeError,np.linalg.LinAlgError)


def checked_commit():
    sha=subprocess.check_output(["git","rev-parse","HEAD"],
        cwd=Path(__file__).resolve().parent.parent,text=True,timeout=5).strip().lower()
    expected=os.getenv("GITHUB_SHA","").strip().lower()
    if not re.fullmatch(r"[a-f0-9]{40}",sha) or (expected and expected!=sha):
        raise ValueError("UNVERIFIED_CODE_REVISION")
    return sha


def target_dates(origin,h):
    anchor=origin+timedelta(weeks=LEAD)
    return {"target_anchor":str(anchor),"target_first_return":str(anchor+timedelta(weeks=1)),
            "target_end":str(anchor+timedelta(weeks=h))}


def capture_payload(parent,detail,*,now,commit):
    from monte_carlo_acceptance import panel_inputs
    if detail.get("status")!="RESEARCH_ONLY":return None
    panel=detail["panel"];validate_panel(panel)
    origin=date.fromisoformat(panel["timestamps"][-1]);cut=decision(str(origin))
    obs=pd.Timestamp(panel["observed_at"])
    if origin<START or origin.weekday()!=5 or not cut<=obs<=now<cut+pd.Timedelta(days=1):
        return None
    if parent.get("nav_as_of")!=str(origin):return None
    eligible={a["asset_id"]:a for a in panel["assets"] if a.get("kind")=="asset"
              and a.get("identity_status")=="VERIFIED_PROVIDER_ID"}
    actual={}
    for raw in panel["rows"]:
        row=dict(zip(panel["columns"],raw));aid=row["asset_id"]
        if row["timestamp"]==str(origin) and aid in eligible and valid(row.get("twd_total_return_proxy")):
            a=eligible[aid]
            actual[aid]={"return":float(row["twd_total_return_proxy"]),
                         "currency":a["currency"],"source":a.get("source")}
    out={"protocol":PROTOCOL,"origin":str(origin),"observed_at":panel["observed_at"],
         "research_only":True,"execution_permission":False,"trade_signal_enabled":False,
         "lead_weeks":LEAD,"paths":N_SIMS,"seed":SEED,"training_weeks":dcc.MIN_WEEKS,
         "panel_sha256":digest(encode(panel)),"code_sha":commit,"returns":actual,
         "forecast_status":"BLOCKED","reason":"EXPOSURE_OR_TRAINING_UNAVAILABLE",
         "weights":{},"identities":{},"forecasts":{},"failures":{},"provenance":{},
         "targets":{str(h):target_dates(origin,h) for h in HORIZONS}}
    try:
        inputs=panel_inputs(parent,detail,minimum=0)
        ex=inputs[-1]
        if ex["basis"]!="VALID_AUTOMATED_CAPTURE":
            out["reason"]="AUTOMATED_CAPTURE_REQUIRED";return out
        ds,r,w,_,assets,excluded,frozen=bt.cohort(panel,inputs,dcc.MIN_WEEKS)
        if len(ds)<dcc.MIN_WEEKS or len(assets)<2 or ds[-1]!=str(origin):
            out["reason"]="INSUFFICIENT_DCC_HISTORY_OR_ASSETS";return out
        ds=list(ds[-dcc.MIN_WEEKS:]);r=np.asarray(r[-dcc.MIN_WEEKS:],dtype=float);w=np.asarray(w,dtype=float)
        d=dcc.fit(ds,r,w)
        ids=[a["asset_id"] for a in assets]
        training={"dates":ds,"assets":ids,"simple_twd_total_return_proxy":r.tolist()}
        weights={a:float(x) for a,x in zip(ids,w)}
        identities={a["asset_id"]:{"currency":a["currency"],"source":a.get("source")} for a in assets}
        provenance={"training":training,"training_sha256":digest(encode(training)),
            "exposure_basis":ex["basis"],"exposure_sha256":digest(encode(ex)),
            "excluded_assets":excluded,"frozen_weight":float(frozen),"zero_return_weight":float(d["cash"]),
            "marginal":{k:np.asarray(d[k]).tolist() for k in ("mu","initial","omega","alpha","beta")},
            "specifications":{},"student_df":dcc.DF,"persistence_cap":dcc.CAP}
        out.update(weights=weights,identities=identities,provenance=provenance)
        variants=spec.variants(d)
        for h in HORIZONS:
            forecasts={};failures={}
            out["forecasts"][str(h)]=forecasts;out["failures"][str(h)]=failures
            for shrink,label in spec.SPECS:
                v=variants[label]
                if isinstance(v,str):
                    failures.update({label+"_"+m:v for m in dcc.MODELS});continue
                out["provenance"]["specifications"][label]={"shrinkage":shrink,"diag":v["diag"],
                    "target":v["target"].tolist(),"next":v["next"].tolist()}
                for m in dcc.MODELS:
                    key=label+"_"+m
                    try:
                        rec=dcc.simulate(v,m,h,N_SIMS,SEED,lead_weeks=LEAD)
                        forecasts[key]=bt.safe_forecast(rec["tail"])
                    except ERRORS as exc:failures[key]=dcc.failure(exc)
        out["forecast_status"]="RESEARCH_ONLY" if all(set(out["forecasts"][str(h)])==set(NAMES)
            for h in HORIZONS) else "PARTIAL_RESEARCH"
        out["reason"]=None if out["forecast_status"]=="RESEARCH_ONLY" else "INCOMPLETE_FORECASTS"
    except Exception:
        # Observation can still settle prior forecasts; no arbitrary error text or silent substitute.
        out["forecast_status"]="PARTIAL_RESEARCH" if any(out["forecasts"].values()) else "BLOCKED"
        out["reason"]="EXPOSURE_OR_TRAINING_UNAVAILABLE"
    return out


def validate_record(row):
    raw=row["payload"];v=json.loads(raw);origin=date.fromisoformat(row["origin"])
    obs=pd.Timestamp(row["observed_at"]);stamp=pd.Timestamp(row["recorded_at"]);cut=decision(str(origin))
    if (digest(raw)!=row["payload_sha256"] or v["origin"]!=str(origin) or
        v["protocol"]!=PROTOCOL or v["research_only"] is not True or
        v["execution_permission"] is not False or v["trade_signal_enabled"] is not False or
        v["lead_weeks"]!=LEAD or v["paths"]!=N_SIMS or v["seed"]!=SEED or
        v["training_weeks"]!=dcc.MIN_WEEKS or not re.fullmatch(r"[a-f0-9]{40}",v["code_sha"]) or
        not re.fullmatch(r"[a-f0-9]{64}",v["panel_sha256"]) or
        pd.Timestamp(v["observed_at"])!=obs or not cut<=obs<=stamp<cut+pd.Timedelta(days=1) or
        origin<START or origin.weekday()!=5 or v["targets"]!={str(h):target_dates(origin,h) for h in HORIZONS}):
        raise ValueError("ARCHIVE_INTEGRITY_FAILED")
    weights=v["weights"];identities=v["identities"];prov=v["provenance"]
    if set(weights)!=set(identities) or not all(valid(w) and w>0 for w in weights.values()) or sum(weights.values())>1+1e-10:
        raise ValueError("ARCHIVE_INVALID_WEIGHTS")
    if weights:
        t=prov["training"]
        if (digest(encode(t))!=prov["training_sha256"] or set(t["assets"])!=set(weights) or
            len(t["dates"])!=dcc.MIN_WEEKS or t["dates"][-1]!=str(origin) or
            any(date.fromisoformat(b)-date.fromisoformat(a)!=timedelta(weeks=1) for a,b in zip(t["dates"],t["dates"][1:])) or
            len(t["simple_twd_total_return_proxy"])!=dcc.MIN_WEEKS or
            any(len(x)!=len(weights) or not all(valid(y) for y in x) for x in t["simple_twd_total_return_proxy"]) or
            prov["exposure_basis"]!="VALID_AUTOMATED_CAPTURE" or
            not math.isclose(sum(weights.values())+prov["zero_return_weight"],1.,abs_tol=1e-10)):
            raise ValueError("ARCHIVE_INVALID_PROVENANCE")
    elif any(v["forecasts"].values()):
        raise ValueError("ARCHIVE_FORECAST_WITHOUT_WEIGHTS")
    complete=all(set(v["forecasts"].get(str(h),{}))==set(NAMES) for h in HORIZONS)
    if (v["forecast_status"]=="RESEARCH_ONLY")!=complete or v["forecast_status"] not in ("RESEARCH_ONLY","PARTIAL_RESEARCH","BLOCKED"):
        raise ValueError("ARCHIVE_FORECAST_STATUS_MISMATCH")
    for h,models in v["forecasts"].items():
        if h not in ("1","13") or not set(models)<=set(NAMES):raise ValueError("ARCHIVE_INVALID_MODELS")
        for name,levels in models.items():
            if name.split("_",1)[0] not in prov["specifications"] or set(levels)!={str(l) for l in dcc.mc.LEVELS}:
                raise ValueError("ARCHIVE_INVALID_FORECAST")
            for level in dcc.mc.LEVELS:
                rec=levels[str(level)];bt.scores(0.,rec["var"],rec["es"],level)
                if not math.isclose(rec["forecast_tail_mass"],N_SIMS*(1-level),abs_tol=1e-7):
                    raise ValueError("ARCHIVE_INVALID_TAIL_MASS")
    for a in v["returns"].values():
        if not valid(a["return"]) or not isinstance(a["currency"],str):raise ValueError("ARCHIVE_INVALID_OBSERVATION")
    return v


def read_records(client):
    result=[];last=None
    while True:
        q=client.table(TABLE).select("origin,observed_at,recorded_at,payload_sha256,payload").order("origin")
        if last is not None:q=q.gt("origin",last)
        page=q.limit(PAGE).execute().data
        if not isinstance(page,list):raise ValueError("ARCHIVE_READ_FAILED")
        if not page:return result
        for row in page:
            v=validate_record(row)
            if last is not None and v["origin"]<=last:raise ValueError("ARCHIVE_ORDER_FAILED")
            result.append(v);last=v["origin"]


def realized_loss(v,by,h):
    weights=v["weights"]
    if not weights:return None,"ORIGIN_WEIGHTS_UNAVAILABLE"
    origin=date.fromisoformat(v["origin"]);gross=1.
    for i in range(LEAD+1,LEAD+h+1):
        obs=by.get(str(origin+timedelta(weeks=i)))
        if obs is None:return None,"MISSING_FIRST_VINTAGE_WEEK"
        for aid in weights:
            a=obs["returns"].get(aid);ident=v["identities"][aid]
            if not a or not valid(a.get("return")) or a["currency"]!=ident["currency"] or a.get("source")!=ident.get("source"):
                return None,"ASSET_RETURN_OR_IDENTITY_UNAVAILABLE"
        gross*=1+sum(w*obs["returns"][aid]["return"] for aid,w in weights.items())
    if not math.isfinite(gross) or gross<=0:return None,"INVALID_REALIZED_GROSS"
    return 1-gross,None


def score_records(records,*,now):
    by={r["origin"]:r for r in records};out=[]
    for h in HORIZONS:
        # Fixed protocol phase, even when an origin is absent. Never bridge gaps.
        origin=START;folds=[];pending=0;scheduled=0;reasons=Counter();archived=0
        while decision(str(origin))<=now:
            end=origin+timedelta(weeks=LEAD+h);key=str(origin);v=by.get(key)
            scheduled+=1;archived+=int(v is not None)
            if str(end) not in by and now<decision(str(end))+pd.Timedelta(days=1):
                pending+=1;origin+=timedelta(weeks=h);continue
            f={"origin":key,"realized_loss":None,"forecasts":{}}
            if v is None:reasons["ORIGIN_NOT_ARCHIVED"]+=1
            else:
                loss,reason=realized_loss(v,by,h)
                if reason:reasons[reason]+=1
                else:
                    f["realized_loss"]=loss;f["forecasts"]=v["forecasts"].get(str(h),{})
                    if set(f["forecasts"])!=set(NAMES):reasons["INCOMPLETE_FORECASTS"]+=1
            folds.append(f);origin+=timedelta(weeks=h)
        groups={}
        for family in ("NORMAL","T5"):
            names=[n for n in NAMES if n.endswith("_"+family)]
            summary=bt.summarize(folds,names)
            matched=[f for f in folds if all(n in f["forecasts"] for n in names)]
            for name in names:
                for level in dcc.mc.LEVELS:
                    l=str(level);q=summary["models"][name]["levels"][l]
                    n=len(matched);p=1-level
                    hits=[f["realized_loss"]>f["forecasts"][name][l]["var"] for f in matched]
                    q["matched_exception_count"]=sum(hits) if n else None
                    q["matched_exception_rate"]=sum(hits)/n if n else None
                    q["expected_exceptions"]=n*p
                    q["additional_origins_for_5_expected_exceptions"]=max(0,math.ceil(5/p-1e-9)-n)
                    q["es_calibration_residual"]=float(np.mean([
                        f["forecasts"][name][l]["var"]+max(f["realized_loss"]-f["forecasts"][name][l]["var"],0.)/p
                        -f["forecasts"][name][l]["es"] for f in matched])) if n else None
                    q["calibration_status"]="DESCRIPTIVE_ONLY" if n>=bt.MIN_SCORE_N and n*p>=5-1e-9 else "INSUFFICIENT_EXPECTED_TAIL"
                    # Report only full contiguous matched sequences; no p-value promotion.
                    q["coverage"]=bt.coverage_tests(hits,level) if n and n==len(folds) and n*p>=5-1e-9 else None
            groups[family]=summary
        out.append({"horizon_weeks":h,"scheduled_origins":scheduled,"archived_origins":archived,
                    "pending":pending,"matured":len(folds),"missing_reasons":dict(reasons),
                    "groups":groups,"status":"WAITING_FOR_OUTCOMES" if not folds else
                    "DESCRIPTIVE_ONLY" if all(g["matched_origins"]>=bt.MIN_SCORE_N for g in groups.values()) else "INSUFFICIENT_SCORE_SAMPLE"})
    return out


def capture_status(parent,detail,client,*,enabled,now=None):
    out={"version":VERSION,"protocol":PROTOCOL,"status":"NOT_ENABLED",
         "research_only":True,"execution_permission":False,"trade_signal_enabled":False,
         "start":str(START),"lead_weeks":LEAD,"models":list(NAMES),"paths":N_SIMS,
         "archived_weeks":0,"forecast_weeks":0,"first_origin":None,"last_origin":None,"scores":[]}
    if not enabled:return out
    try:
        now=pd.Timestamp.now(tz="UTC") if now is None else now
        records=read_records(client);status="WAITING_FOR_FRESH_WEEK"
        origin=detail.get("panel",{}).get("timestamps",[])
        if origin and any(r["origin"]==origin[-1] for r in records):
            status="WEEK_ALREADY_ARCHIVED"
        elif detail.get("status")=="RESEARCH_ONLY":
            v=capture_payload(parent,detail,now=now,commit=checked_commit())
            if v is not None:
                raw=encode(v)
                try:
                    client.table(TABLE).insert({"origin":v["origin"],"observed_at":v["observed_at"],
                        "payload_sha256":digest(raw),"payload":raw}).execute()
                except Exception:
                    records=read_records(client)
                    if not any(r["origin"]==v["origin"] for r in records):raise
                records=read_records(client)
                if not any(r["origin"]==v["origin"] for r in records):raise ValueError("ARCHIVE_READBACK_MISSING")
                status="ARCHIVED"
        out.update(status=status,archived_weeks=len(records),
                   forecast_weeks=sum(r["forecast_status"]=="RESEARCH_ONLY" for r in records),
                   first_origin=records[0]["origin"] if records else None,
                   last_origin=records[-1]["origin"] if records else None,
                   latest_forecast_status=records[-1]["forecast_status"] if records else None,
                   latest_reason=records[-1]["reason"] if records else None,
                   latest_target_dates=records[-1]["targets"] if records else {},
                   scores=score_records(records,now=now))
    except Exception as exc:
        out["status"]="SCHEMA_NOT_INSTALLED" if getattr(exc,"code",None) in ("PGRST205","42P01") else "ARCHIVE_FAILED"
    return out
