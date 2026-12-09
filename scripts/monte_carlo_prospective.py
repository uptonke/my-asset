"""Optional service-only prospective risk forecast archive. Never backfill."""
import hashlib
import json
import math
from datetime import date,timedelta
import numpy as np
import pandas as pd
import monte_carlo_backtest as bt
import monte_carlo_research as mc
from econometrics_panel import decision,validate_panel

TABLE="mc_prospective_v2616"
PROTOCOL="MC_STATIC_HS_ROLLING52_V1"
START="2026-12-12"
MODELS=("NORMAL_SHRINK","STUDENT_T_SHRINK",bt.HS)
HORIZONS=(1,13)
N_SIMS=20000
PAGE=200


def encode(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=False)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def valid(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>-1


def capture_payload(parent,detail):
    from monte_carlo_acceptance import panel_inputs
    panel=detail["panel"];validate_panel(panel)
    origin=panel["timestamps"][-1];obs=pd.Timestamp(panel["observed_at"])
    now=pd.Timestamp.now(tz="UTC");cut=decision(origin)
    if origin<START or date.fromisoformat(origin).weekday()!=5 or not cut<=obs<=now<cut+pd.Timedelta(days=1):
        return None
    if parent.get("nav_as_of")!=origin:return None
    eligible={a["asset_id"] for a in panel["assets"] if a.get("kind")=="asset"
              and a.get("identity_status")=="VERIFIED_PROVIDER_ID"}
    returns={}
    for raw in panel["rows"]:
        r=dict(zip(panel["columns"],raw))
        if r["timestamp"]==origin and r["asset_id"] in eligible:
            v=r.get("twd_total_return_proxy")
            if valid(v):returns[r["asset_id"]]=float(v)
    out={"protocol":PROTOCOL,"origin":origin,"observed_at":panel["observed_at"],
         "research_only":True,"execution_permission":False,"returns":returns,
         "forecast_status":"BLOCKED","weights":{},"forecasts":{},
         "training_weeks":52,"paths":N_SIMS,"seed":42,
         "panel_sha256":digest(encode(panel))}
    try:
        ds,r,w,_,assets,ex=panel_inputs(parent,detail,minimum=52)
        if ex["basis"]!="VALID_AUTOMATED_CAPTURE":return out
        ds=ds[-52:];r=r[-52:];w=np.asarray(w,dtype=float)
        out["weights"]={a["asset_id"]:float(x) for a,x in zip(assets,w)}
        for h in HORIZONS:
            forecasts={}
            sim=mc.simulate(ds,r,w,origin,models=MODELS[:2],horizon=h,
                            n_sims=N_SIMS,seed=42,minimum=52)
            for name in MODELS[:2]:
                rec=sim["models"][name]
                if rec["status"]=="RESEARCH_ONLY":forecasts[name]=bt.safe_forecast(rec["tail"])
            forecasts[bt.HS]=bt.safe_forecast(bt.historical(r,w,h))
            out["forecasts"][str(h)]=forecasts
        if all(set(out["forecasts"].get(str(h),{}))==set(MODELS) for h in HORIZONS):
            out["forecast_status"]="RESEARCH_ONLY"
    except (ValueError,KeyError,ArithmeticError,RuntimeError,np.linalg.LinAlgError):
        pass
    return out


def read_records(client):
    records=[];last=None
    while True:
        q=client.table(TABLE).select("origin,observed_at,recorded_at,payload_sha256,payload").order("origin")
        if last is not None:q=q.gt("origin",last)
        page=q.limit(PAGE).execute().data
        if not isinstance(page,list):raise ValueError("ARCHIVE_READ_FAILED")
        for row in page:
            raw=row["payload"];v=json.loads(raw);origin=row["origin"]
            cut=decision(origin)
            obs=pd.Timestamp(row["observed_at"]);stamp=pd.Timestamp(row["recorded_at"])
            if (digest(raw)!=row["payload_sha256"] or v["origin"]!=origin or
                v["protocol"]!=PROTOCOL or v["research_only"] is not True or v["execution_permission"] is not False or
                pd.Timestamp(v["observed_at"])!=obs or not cut<=obs<=stamp<cut+pd.Timedelta(days=1) or
                origin<START or date.fromisoformat(origin).weekday()!=5 or (last is not None and origin<=last)):
                raise ValueError("ARCHIVE_INTEGRITY_FAILED")
            records.append(v);last=origin
        if not page:break
    return records


def score_records(records):
    """Use only first-captured future observations, original origin weights; no gap filling."""
    by={r["origin"]:r for r in records}
    if not records:return []
    first=date.fromisoformat(START);last=date.fromisoformat(records[-1]["origin"])
    results=[]
    for h in HORIZONS:
        scheduled=matured=matched=0;folds=[]
        for r in records:
            origin=date.fromisoformat(r["origin"])
            # Fixed non-overlapping phase even when scheduled observations are missing.
            if ((origin-first).days//7)%h:continue
            scheduled+=1
            if origin+timedelta(weeks=h)>last:continue
            matured+=1
            weights=r.get("weights",{});forecasts=r.get("forecasts",{}).get(str(h),{})
            if not weights or set(forecasts)!=set(MODELS):continue
            if not all(valid(w) and w>0 for w in weights.values()) or sum(weights.values())>1+1e-10:continue
            days=[str(origin+timedelta(weeks=i)) for i in range(1,h+1)]
            if not all(d in by for d in days):continue
            gross=1.;ok=True
            for d in days:
                actual=by[d]["returns"]
                if not all(valid(actual.get(a)) for a in weights):ok=False;break
                gross*=1+sum(w*actual[a] for a,w in weights.items())
            if not ok or not math.isfinite(gross) or gross<=0:continue
            folds.append({"origin":r["origin"],"realized_loss":1-gross,"forecasts":forecasts})
            matched+=1
        # Summarize matched descriptive losses only; never run independence tests on gaps.
        metrics={}
        common_domain={str(level):all(
            f["forecasts"][m][str(level)]["es"]>0 for f in folds for m in MODELS)
            for level in mc.LEVELS}
        for name in MODELS:
            metrics[name]={}
            for level in mc.LEVELS:
                vals=[bt.scores(f["realized_loss"],f["forecasts"][name][str(level)]["var"],
                                f["forecasts"][name][str(level)]["es"],level) for f in folds]
                metrics[name][str(level)]={"pinball":float(np.mean([p for p,_ in vals])) if vals else None,
                    "fz0":float(np.mean([z for _,z in vals])) if vals and common_domain[str(level)] and all(z is not None for _,z in vals) else None}
        total_matured=max(0,((last-first).days//7)//h)
        results.append({"horizon_weeks":h,"archived_origins":scheduled,"matured_archived_origins":matured,
                        "scheduled_matured_since_protocol_start":total_matured,"matched":matched,
                        "missing_matured_since_protocol_start":max(0,total_matured-matched),
                        "metrics":metrics,"status":"DESCRIPTIVE_ONLY" if matched else "WAITING_FOR_OUTCOMES"})
    return results


def capture_status(parent,detail,client,*,enabled):
    out={"version":"MC 2.6.16","protocol":PROTOCOL,"status":"NOT_ENABLED",
         "research_only":True,"execution_permission":False,"archived_weeks":0,
         "first_origin":None,"last_origin":None,"scores":[],"models":list(MODELS)}
    if not enabled:return out
    try:
        records=read_records(client)
        status="WAITING_FOR_FRESH_WEEK"
        v=capture_payload(parent,detail) if detail.get("status")=="RESEARCH_ONLY" else None
        if v is not None:
            if any(r["origin"]==v["origin"] for r in records):status="WEEK_ALREADY_ARCHIVED"
            else:
                raw=encode(v)
                # INSERT only. A race or lost response is resolved by readback, never upsert.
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
                   first_origin=records[0]["origin"] if records else None,
                   last_origin=records[-1]["origin"] if records else None,scores=score_records(records))
    except Exception as exc:
        out["status"]="SCHEMA_NOT_INSTALLED" if getattr(exc,"code",None) in ("PGRST205","42P01") else "ARCHIVE_FAILED"
    return out
