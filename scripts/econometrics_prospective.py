"""Private prospective freeze and first-observed weekly return collection.

No past origin is reconstructed. A service-only append RPC is optional.
The initial fit uses retrospective training; only subsequent archived
predictions and weekly return observations constitute prospective evidence.
"""
import hashlib
import json
from collections import Counter
import numpy as np
import pandas as pd
from econometrics_panel import COLUMNS,decision
from econometrics_panel_oos import panel_inputs,training_rows,fit_models,model_params,FEATURES,MODELS
from econometrics_panel_factor import HORIZONS,finite,compound
from econometrics_vintage_archive import canonical
from econometrics_research_extensions import envelope

PROTOCOL="PANEL_FIXED_COEFFICIENTS_1520_V1"
START="2026-12-05"
SIGNAL_WEEKS=52
FOLLOWUP=12
MIN_SCORED=26
TABLE="econometrics_prospective_v1520"

def digest(v):return hashlib.sha256(canonical(v)).hexdigest()
def blank(status="NOT_ENABLED"):
    return {**envelope("1.5.20",status),"protocol":PROTOCOL,"first_origin":None,"last_origin":None,
            "archived_weeks":0,"signal_weeks":0,"freeze_sha256":None,"scores":[],
            "notes":["Fixed initial coefficients and eligible universe; 52 scheduled signal weeks plus 12 outcome weeks. No historical backfill or retraining.",
                     "Capture only within 24 hours after the Saturday Taipei decision cutoff, before the next Monday. Weekly outcomes use first archived current-vintage TWD return observations; not provider-certified historical vintages. Forecast scoring only, not a certified trading backtest."]}

def freeze(panel,cross):
    _,dates,x,y,_=panel_inputs(panel,cross)
    records,eligible,cutoff=training_rows(x,y,len(dates)-1)
    fit=fit_models(records,eligible)
    params=model_params(fit,eligible)
    if fit is None or not all(p["status"]=="RESEARCH_ONLY" for p in params):return None
    return {"protocol":PROTOCOL,"first_origin":dates[-1],"features":list(FEATURES),"horizons":list(HORIZONS),
            "eligible":eligible,"models":params,"sample_sha256":digest(records),
            "train_rows":len(records),"latest_allowed_train_origin":dates[cutoff] if cutoff>=0 else None,
            "signal_weeks":SIGNAL_WEEKS,"followup_weeks":FOLLOWUP,
            "joint_research_settings":{"vol_window":26,"beta_window":52,"cap":.15,"directional_turnover_cap":.10,"cost_bps":25,"delay_weeks":1}}

def forecast(f,a,x):
    params=f["models"];z=np.asarray([1.,*x])
    result=[]
    for p in params:
        c=np.asarray(p["coefficients"],float)
        if p["name"] in ("ZERO","TRAIN_MEAN"):v=c
        elif p["name"]=="ENTITY_FE":v=np.asarray(x)@c+np.asarray(p["entity_intercepts"][a])
        else:v=z@c
        result.append([float(q) for q in v])
    return result

def payload(panel,f):
    origin=panel["timestamps"][-1]
    offset=(pd.Timestamp(origin)-pd.Timestamp(f["first_origin"])).days
    if offset<0 or offset%7 or offset//7>=SIGNAL_WEEKS+FOLLOWUP:return None
    ix={k:COLUMNS.index(k) for k in COLUMNS}
    by={r[0]:r for r in panel["rows"] if r[1]==origin}
    rows=[]
    for a in f["eligible"]:
        r=by.get(a);x=[r[ix[k]] if r else None for k in FEATURES]
        v=r[ix["twd_total_return_proxy"]] if r else None
        rows.append({"asset_id":a,"weekly_return":float(v) if finite(v) and v>-1 else None,
                     "predictions":forecast(f,a,x) if offset//7<SIGNAL_WEEKS and all(finite(q) for q in x) else None})
    return {"protocol":PROTOCOL,"research_only":True,"execution_permission":False,"origin":origin,
            "observed_at":panel["observed_at"],"freeze":f,"freeze_sha256":digest(f),"rows":rows}

def read_records(client):
    result=client.table(TABLE).select("origin,observed_at,recorded_at,payload_sha256,payload").order("origin").limit(65).execute().data
    if not isinstance(result,list) or len(result)>64:raise ValueError("Archive count")
    out=[];first=None
    for r in result:
        v=json.loads(r["payload"])
        if hashlib.sha256(r["payload"].encode("utf-8")).hexdigest()!=r["payload_sha256"] or v["freeze_sha256"]!=digest(v["freeze"]):
            raise ValueError("Prospective digest")
        if v["protocol"]!=PROTOCOL or v["origin"]!=r["origin"] or v["execution_permission"] is not False or v["research_only"] is not True:
            raise ValueError("Prospective identity")
        obs=pd.Timestamp(r["observed_at"]);stamp=pd.Timestamp(r["recorded_at"])
        if pd.Timestamp(v["observed_at"])!=obs or not decision(r["origin"])<=obs<=stamp<decision(r["origin"])+pd.Timedelta(days=1):
            raise ValueError("Prospective time")
        if first is None:first=v["freeze_sha256"]
        if v["freeze_sha256"]!=first:raise ValueError("Frozen coefficients changed")
        out.append(v)
    if out and out[0]["origin"]!=out[0]["freeze"]["first_origin"]:raise ValueError("Freeze anchor")
    return out

def scores(records):
    if not records:return []
    by={r["origin"]:{x["asset_id"]:x for x in r["rows"]} for r in records}
    result=[]
    for j,h in enumerate(HORIZONS):
        losses=[];dates=[];obs=0;scheduled=0
        for r in records:
            origin=pd.Timestamp(r["origin"])
            if (origin-pd.Timestamp(r["freeze"]["first_origin"])).days//7>=SIGNAL_WEEKS:continue
            scheduled+=1
            needed=[str((origin+pd.Timedelta(weeks=i)).date()) for i in range(1,h+1)]
            if not all(d in by for d in needed):continue
            matched=[]
            for row in r["rows"]:
                if row["predictions"] is None:continue
                a=row["asset_id"];v=[by[d].get(a,{}).get("weekly_return") for d in needed]
                y=compound(v)
                if y is not None:matched.append([(p[j]-y)**2 for p in row["predictions"]])
            if len(matched)>=10:
                losses.append(np.mean(matched,axis=0));dates.append(r["origin"]);obs+=len(matched)
        mse=np.mean(losses,axis=0) if len(losses)>=MIN_SCORED else None
        result.append({"weeks":h,"scheduled_archived_signals":scheduled,"scored_origins":len(losses),"matched_observations":obs,
                       "status":"RESEARCH_ONLY" if mse is not None else "INSUFFICIENT_DATA",
                       "models":[{"name":n,"rmse":float(np.sqrt(mse[k])) if mse is not None else None,
                                  "oos_r2":float(1-mse[k]/mse[1]) if mse is not None and mse[1]>0 else None} for k,n in enumerate(MODELS)]})
    return result

def capture_status(report,client,*,allow_write=True):
    base=blank()
    try:
        records=read_records(client)
        panel=report["panel"];origin=panel["timestamps"][-1];obs=pd.Timestamp(panel["observed_at"])
        status="WAITING_FOR_FRESH_WEEK"
        if origin>=START and decision(origin)<=obs<decision(origin)+pd.Timedelta(days=1):
            if any(r["origin"]==origin for r in records):status="WEEK_ALREADY_ARCHIVED"
            elif allow_write is not True:status="CAPTURE_NOT_AUTHORIZED"
            else:
                f=records[0]["freeze"] if records else freeze(panel,report["cross_asset_summary"])
                v=payload(panel,f) if f is not None else None
                if v is not None:
                    answer=client.rpc("archive_econometrics_prospective_v1520",{"p_origin":origin,"p_observed_at":v["observed_at"],
                        "p_sha256":digest(v),"p_payload":canonical(v).decode("utf-8")}).execute().data
                    if answer not in ("ARCHIVED","WEEK_ALREADY_ARCHIVED"):raise ValueError("Prospective receipt")
                    records=read_records(client)
                    if not any(r["origin"]==origin for r in records):raise ValueError("Missing prospective readback")
                    status=answer
                else:status="WAITING_FOR_INITIAL_FIT" if not records else "COLLECTION_WINDOW_ENDED"
        if records:
            f=records[0]["freeze"];base.update(first_origin=f["first_origin"],last_origin=records[-1]["origin"],
                archived_weeks=len(records),signal_weeks=sum((pd.Timestamp(r["origin"])-pd.Timestamp(f["first_origin"])).days//7<SIGNAL_WEEKS for r in records),
                freeze_sha256=records[0]["freeze_sha256"],scores=scores(records))
        base["status"]=status
        return base
    except Exception as exc:
        return blank("NOT_ENABLED" if getattr(exc,"code",None) in ("PGRST202","PGRST205","42P01","42883") else "ARCHIVE_FAILED")


def validate_status(value):
    if value["version"]!="1.5.20" or value["protocol"]!=PROTOCOL or value["research_only"] is not True or value["execution_permission"] is not False or value["forecast_permission"] is not False:
        raise ValueError("Unsafe prospective status")
    n=value["archived_weeks"];signals=value["signal_weeks"]
    if type(n) is not int or type(signals) is not int or not 0<=signals<=min(n,SIGNAL_WEEKS) or n>SIGNAL_WEEKS+FOLLOWUP:
        raise ValueError("Prospective counts")
    if not n:
        if any(value[k] is not None for k in ("first_origin","last_origin","freeze_sha256")) or value["scores"] or signals:
            raise ValueError("Empty prospective archive mismatch")
        if value["status"] in ("ARCHIVED","WEEK_ALREADY_ARCHIVED","COLLECTION_WINDOW_ENDED"):
            raise ValueError("Prospective receipt missing")
        return True
    first=pd.Timestamp(value["first_origin"]);last=pd.Timestamp(value["last_origin"])
    span=(last-first).days
    if str(first.date())<START or first.dayofweek!=5 or span<0 or span%7 or n>span//7+1 or span//7>=SIGNAL_WEEKS+FOLLOWUP or signals<1:
        raise ValueError("Prospective archive bounds")
    import re
    if not re.fullmatch("[a-f0-9]{64}",value["freeze_sha256"] or "") or [s["weeks"] for s in value["scores"]]!=list(HORIZONS):
        raise ValueError("Prospective score contract")
    for s in value["scores"]:
        if s["scheduled_archived_signals"]!=signals or not 0<=s["scored_origins"]<=signals or [m["name"] for m in s["models"]]!=list(MODELS):
            raise ValueError("Prospective score counts")
        enough=s["scored_origins"]>=MIN_SCORED
        if s["status"]!=("RESEARCH_ONLY" if enough else "INSUFFICIENT_DATA"):
            raise ValueError("Prospective score gate")
        for m in s["models"]:
            if enough:
                if not finite(m["rmse"]) or m["rmse"]<0 or (m["oos_r2"] is not None and not finite(m["oos_r2"])):
                    raise ValueError("Invalid prospective score")
            elif m["rmse"] is not None or m["oos_r2"] is not None:
                raise ValueError("Premature prospective score")
    return True
