"""1.0.4: read-only as-of evidence audit, not a historical universe certificate."""
import json
import math
import re
from datetime import date,timedelta
import pandas as pd
from econometrics_panel import COLUMNS,decision,validate_panel
from econometrics_vintage_archive import ARCHIVE_COLUMNS,MAX_BYTES,as_of_vintage

AUDIT_WEEKS=8
TABLE="econometrics_market_vintages"
META=("vintage_week","observed_at","recorded_at","payload_sha256")
STATUSES=("NOT_ATTEMPTED","AUDITED","NOT_ENABLED","AUDIT_FAILED")
ROW_STATUSES=("NOT_ATTEMPTED","NO_ASOF_ARCHIVE","ARCHIVE_VERIFIED","NOT_ENABLED","AUDIT_FAILED")
NOTES=[
    "Recent eight panel decision weeks only; archive availability is the database recorded_at, never the historical quote date or observed_at alone.",
    "Latest archived snapshot available at or before each cutoff is verified by original text SHA-256; exact decision-week marks are counted separately from older archived rows.",
    "An archived provider-adjusted proxy is evidence of an observed data vintage, not proof of vendor original publication, full exchange coverage, or investable membership.",
    "Recorded holding/weight evidence and retrospective ledger membership are separate; neither certifies the historical opportunity set.",
    "No historical universe certificate source is connected. No retrospective backfill, PIT admission, forecast, optimizer or model promotion."]

def aware(v):
    z=pd.Timestamp(v)
    if pd.isna(z) or z.tzinfo is None:raise ValueError("Invalid archive timestamp")
    return z

def metadata(record):
    r={k:record[k] for k in META}
    obs,rec=aware(r["observed_at"]),aware(r["recorded_at"])
    wk=date.fromisoformat(r["vintage_week"])
    if wk!=rec.tz_convert("UTC").date()-timedelta(days=rec.tz_convert("UTC").weekday()) or obs>rec or not re.fullmatch("[a-f0-9]{64}",r["payload_sha256"]):
        raise ValueError("Invalid vintage metadata")
    return r

def cutoffs(panel):
    observed=aware(panel["observed_at"])
    return [(d,min(decision(d),observed)) for d in panel["timestamps"][-AUDIT_WEEKS:]]

def capture_counts(panel):
    dates={d for d,_ in cutoffs(panel)}
    ids={a["asset_id"] for a in panel["assets"] if a["kind"]=="asset"}
    result={d:{"current_panel_asset_rows":0,"captured_price_rows":0,"captured_weight_rows":0,"ledger_held_rows":0,"ledger_unknown_rows":0} for d in dates}
    for row in panel["rows"]:
        r=dict(zip(COLUMNS,row))
        if r["asset_id"] not in ids or r["timestamp"] not in result:continue
        q=result[r["timestamp"]];q["current_panel_asset_rows"]+=1
        q["captured_price_rows"]+=int(r["captured_price_available_at"] is not None)
        q["captured_weight_rows"]+=int(r["weight_available_at"] is not None)
        q["ledger_held_rows"]+=int(r["ledger_held_before_signal"] is True)
        q["ledger_unknown_rows"]+=int(r["ledger_held_before_signal"] is None)
    return result

def blank(panel,status="NOT_ATTEMPTED"):
    if status not in STATUSES:raise ValueError("Invalid audit status")
    counts=capture_counts(panel)
    return {"version":"1.0.4","status":"PARTIAL","audit_status":status,"research_only":True,
        "execution_permission":False,"forecast_permission":False,"historical_universe_certified":False,
        "historical_pit_training_rows":0,"audit_weeks":AUDIT_WEEKS,"universe_evidence":"NO_CERTIFIED_HISTORICAL_UNIVERSE_SOURCE",
        "rows":[{"date":d,"cutoff":t.isoformat(),"status":"NO_ASOF_ARCHIVE" if status=="AUDITED" else status,
                 "archive":None,"archive_asset_count":0,"latest_grid_date":None,"grid_age_days":None,"exact_asset_rows":0,"exact_mark_rows":0,"exact_total_return_proxy_rows":0,
                 **counts[d]} for d,t in cutoffs(panel)],
        "notes":NOTES.copy()}

def positive(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0

def valid_return(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>-1

def verified_payload(record,cutoff):
    raw=record.get("payload")
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_BYTES:
        raise ValueError("Invalid archive payload")
    if as_of_vintage([record],cutoff) is None:raise ValueError("Future archive")
    p=json.loads(raw)
    if p.get("research_only") is not True or p.get("frequency")!="W-SAT" or p.get("columns")!=ARCHIVE_COLUMNS:
        raise ValueError("Invalid archive contract")
    ds=[date.fromisoformat(v) for v in p["timestamps"]]
    if not ds or any(d.weekday()!=5 for d in ds) or any((b-a).days!=7 for a,b in zip(ds,ds[1:])):
        raise ValueError("Invalid archive grid")
    # The snapshot cannot contain a decision week after its observed date.
    if ds[-1]>aware(record["observed_at"]).tz_convert("Asia/Taipei").date():
        raise ValueError("Future archive grid")
    assets={a["asset_id"]:a for a in p["assets"]}
    if len(assets)!=len(p["assets"]) or any(a["kind"] not in ("asset","benchmark","fx") for a in assets.values()):
        raise ValueError("Invalid archived asset identities")
    dates=set(p["timestamps"]);seen=set();rows=[]
    for row in p["rows"]:
        if len(row)!=len(ARCHIVE_COLUMNS):raise ValueError("Invalid archive row")
        r=dict(zip(ARCHIVE_COLUMNS,row));key=(r["asset_id"],r["timestamp"])
        if key in seen or key[0] not in assets or key[1] not in dates:raise ValueError("Invalid archive row key")
        seen.add(key)
        last=date.fromisoformat(key[1])-timedelta(days=1)
        for k in ("price_date","fx_date"):
            if r[k] is not None and date.fromisoformat(r[k])>last:raise ValueError("Future archived mark")
        rows.append(r)
    if len(seen)!=len(assets)*len(dates):raise ValueError("Incomplete archive grid")
    return assets,rows,p["timestamps"][-1]

def audit_records(panel,records):
    """Select newest actually recorded vintage at each cutoff, never look forward."""
    validate_panel(panel)
    out=blank(panel,"AUDITED");entries=[(metadata(r),r) for r in records]
    if len({m["vintage_week"] for m,r in entries})!=len(entries):raise ValueError("Duplicate vintage")
    cache={}
    for row,(d,t) in zip(out["rows"],cutoffs(panel)):
        eligible=[(m,r) for m,r in entries if aware(m["recorded_at"])<=t]
        if not eligible:continue
        m,r=max(eligible,key=lambda v:aware(v[0]["recorded_at"]))
        wk=m["vintage_week"]
        if wk not in cache:cache[wk]=verified_payload(r,t)
        assets,rows,latest=cache[wk]
        age=(date.fromisoformat(d)-date.fromisoformat(latest)).days
        if age<0:raise ValueError("Archive contains future decision grid")
        ids={a for a,v in assets.items() if v["kind"]=="asset" and v.get("identity_status")=="VERIFIED_PROVIDER_ID"}
        exact=[v for v in rows if v["timestamp"]==d and v["asset_id"] in ids]
        marks=[v for v in exact if (positive(v["raw_price"]) or positive(v["adjusted_price"])) and positive(v["fx_rate"]) and v["price_date"] is not None]
        total=[v for v in marks if positive(v["adjusted_price"]) and valid_return(v["twd_total_return_proxy"])]
        row.update(status="ARCHIVE_VERIFIED",archive=m,archive_asset_count=len(ids),latest_grid_date=latest,grid_age_days=age,exact_asset_rows=len(exact),
                   exact_mark_rows=len(marks),exact_total_return_proxy_rows=len(total))
    return out

def read_audit(panel,client):
    """Use only existing service-role archive SELECT; no new write or migration.
    One bounded metadata read, at most eight distinct payload reads.
    """
    try:
        dates=cutoffs(panel)
        if not dates:return blank(panel,"AUDITED")
        # A maximum seven-week span and one row/UTC week: 16 newest
        # records suffice to include the most recent predecessor if present.
        latest=dates[-1][1]
        rows=client.table(TABLE).select(",".join(META)).lte("recorded_at",latest.isoformat()).order("recorded_at",desc=True).limit(16).execute().data
        if not isinstance(rows,list) or len(rows)>16:raise ValueError("Invalid archive listing")
        meta=[metadata(r) for r in rows]
        if any(aware(r["recorded_at"])>latest for r in meta) or len({r["vintage_week"] for r in meta})!=len(meta):
            raise ValueError("Invalid archive listing")
        selected={}
        for _,t in dates:
            eligible=[r for r in meta if aware(r["recorded_at"])<=t]
            if eligible:
                m=max(eligible,key=lambda r:aware(r["recorded_at"]))
                selected[m["vintage_week"]]=m
        records=[]
        for wk,m in selected.items():
            rec=client.table(TABLE).select(",".join(META)+",payload").eq("vintage_week",wk).single().execute().data
            if metadata(rec)!=m:raise ValueError("Archive changed during audit")
            records.append(rec)
        return audit_records(panel,records)
    except Exception as exc:
        return blank(panel,"NOT_ENABLED" if getattr(exc,"code",None) in ("42P01","PGRST205") else "AUDIT_FAILED")

def validate_audit(value,panel):
    if value["version"]!="1.0.4" or value["status"]!="PARTIAL" or value["audit_status"] not in STATUSES or value["research_only"] is not True or value["execution_permission"] is not False or value["forecast_permission"] is not False or value["historical_universe_certified"] is not False or value["historical_pit_training_rows"]!=0 or value["audit_weeks"]!=AUDIT_WEEKS or value["universe_evidence"]!="NO_CERTIFIED_HISTORICAL_UNIVERSE_SOURCE" or value["notes"]!=NOTES:
        raise ValueError("Invalid PIT evidence audit")
    expected=blank(panel,value["audit_status"])
    if len(value["rows"])!=len(expected["rows"]):raise ValueError("PIT audit date count")
    last=None
    for r,b in zip(value["rows"],expected["rows"]):
        if any(r[k]!=b[k] for k in ("date","cutoff","current_panel_asset_rows","captured_price_rows","captured_weight_rows","ledger_held_rows","ledger_unknown_rows")):
            raise ValueError("PIT audit panel binding")
        if r["status"]=="ARCHIVE_VERIFIED":
            if value["audit_status"]!="AUDITED":raise ValueError("Unexpected archive verification")
            m=metadata(r["archive"])
            stamp=aware(m["recorded_at"])
            if stamp>aware(r["cutoff"]) or (last is not None and stamp<last):raise ValueError("PIT audit lookahead")
            last=stamp
            age=(date.fromisoformat(r["date"])-date.fromisoformat(r["latest_grid_date"])).days
            if age<0 or age%7 or type(r["grid_age_days"]) is not int or r["grid_age_days"]!=age or (age>0 and r["exact_asset_rows"]!=0):raise ValueError("Invalid archive grid age")
            vals=[r[k] for k in ("exact_total_return_proxy_rows","exact_mark_rows","exact_asset_rows","archive_asset_count")]
            if any(type(v) is not int or v<0 for v in vals) or vals!=sorted(vals):raise ValueError("Invalid archived coverage")
        elif r!=b or (last is not None and value["audit_status"]=="AUDITED"):
            raise ValueError("Invalid unavailable archive row")
    return True
