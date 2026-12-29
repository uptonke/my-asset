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
        fill_forecasts(out, ds, r, w)
    except (ValueError,KeyError,ArithmeticError,RuntimeError,np.linalg.LinAlgError):
        pass
    return out


def fill_forecasts(out, dates, returns, weights):
    for horizon in HORIZONS:
        forecasts = {}
        sim = mc.simulate(dates, returns, weights, out["origin"], models=MODELS[:2], horizon=horizon,
                          n_sims=N_SIMS, seed=42, minimum=52)
        method = {k: sim[k] for k in ("version", "basis", "drift", "shrinkage", "student_df",
                                      "numpy_version", "scipy_version")}
        if out.setdefault("method", method) != method:
            raise ValueError("INCONSISTENT_FORECAST_METHOD")
        for name in MODELS[:2]:
            rec = sim["models"][name]
            if rec["status"] == "RESEARCH_ONLY":
                forecasts[name] = bt.safe_forecast(rec["tail"])
        forecasts[bt.HS] = bt.safe_forecast(bt.historical(returns, weights, horizon))
        out["forecasts"][str(horizon)] = forecasts
    if all(set(out["forecasts"][str(h)]) == set(MODELS) for h in HORIZONS):
        out["forecast_status"] = "RESEARCH_ONLY"


def weekly_comparison(records, nav_date):
    if not records or records[-1]["origin"] != nav_date:
        return {"status": "CURRENT_MISSING"}
    previous = str(date.fromisoformat(nav_date) - timedelta(weeks=1))
    out = {"previous": previous, "current": nav_date}
    if len(records) < 2 or records[-2]["origin"] != previous:
        return dict(out, status="PREVIOUS_MISSING")
    pair = records[-2:]
    for record in pair:
        if (record.get("protocol") != PROTOCOL or record.get("research_only") is not True
                or record.get("execution_permission") is not False or record.get("forecast_status") != "RESEARCH_ONLY"):
            return dict(out, status="FORECAST_BLOCKED")
        method = record.get("method")
        if (not isinstance(method, dict) or not all(isinstance(method.get(k), str) and method[k]
                for k in ("version", "basis", "drift", "numpy_version", "scipy_version"))
                or "shrinkage" not in method or "student_df" not in method):
            return dict(out, status="METHOD_MISSING")
        if (method != pair[0]["method"] or method["version"] != mc.VERSION
                or method["basis"] != "TWD_SIMPLE_INPUT_LOG_ASSET_PATH_WEEKLY_CONSTANT_WEIGHT_ZERO_CASH_RETURN"
                or method["drift"] != "HISTORICAL_MEAN_LOG_RETURN_NOT_A_CERTIFIED_FORECAST"
                or method["shrinkage"] != .2 or method["student_df"] != 5
                or record.get("training_weeks") != 52 or record.get("seed") != 42 or record.get("paths") != N_SIMS):
            return dict(out, status="METHOD_CHANGED")
        weights = record.get("weights")
        panel = record.get("panel_sha256")
        if (not isinstance(panel, str) or len(panel) != 64 or any(c not in "0123456789abcdef" for c in panel)
                or not isinstance(weights, dict) or not weights
                or not all(valid(w) and w > 0 for w in weights.values()) or math.fsum(weights.values()) > 1+1e-12):
            return dict(out, status="INPUT_INVALID")
        forecasts = record.get("forecasts")
        if not isinstance(forecasts, dict) or set(forecasts) != {str(h) for h in HORIZONS}:
            return dict(out, status="GRID_CHANGED")
        for h in HORIZONS:
            models = forecasts[str(h)]
            if not isinstance(models, dict) or set(models) != set(MODELS):
                return dict(out, status="GRID_CHANGED")
            for name, levels in models.items():
                if not isinstance(levels, dict) or set(levels) != {str(level) for level in mc.LEVELS}:
                    return dict(out, status="GRID_CHANGED")
                paths = 52-h+1 if name == bt.HS else N_SIMS
                for level in mc.LEVELS:
                    cell = levels[str(level)]
                    if (not isinstance(cell, dict) or not all(type(cell.get(k)) in (float, int) and math.isfinite(cell[k])
                            for k in ("var", "es", "forecast_tail_mass")) or cell["var"] > cell["es"] + 1e-12
                            or cell["es"] > 1 or not math.isclose(cell["forecast_tail_mass"], paths*(1-level), rel_tol=1e-12)):
                        return dict(out, status="FORECAST_INVALID")
    if pair[0]["panel_sha256"] == pair[1]["panel_sha256"]:
        return dict(out, status="INPUT_INVALID")
    rows = []
    for h in HORIZONS:
        for name in MODELS:
            for level in mc.LEVELS:
                a, b = [r["forecasts"][str(h)][name][str(level)] for r in pair]
                row = dict(horizon=h, model=name, level=level)
                for metric in ("var", "es"):
                    row[metric] = dict(previous_pct=100*a[metric], current_pct=100*b[metric],
                                       delta_pp=100*(b[metric]-a[metric]))
                rows.append(row)
    return dict(out, status="COMPARABLE", rows=rows, weights_changed=pair[0]["weights"] != pair[1]["weights"],
                panel_sha256=[r["panel_sha256"] for r in pair], version=pair[0]["method"]["version"])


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
        comparison = weekly_comparison(records, parent.get("nav_as_of"))
        out.update(status=status,archived_weeks=len(records),weekly_comparison=comparison,
                   first_origin=records[0]["origin"] if records else None,
                   last_origin=records[-1]["origin"] if records else None,scores=score_records(records))
    except Exception as exc:
        out["status"]="SCHEMA_NOT_INSTALLED" if getattr(exc,"code",None) in ("PGRST205","42P01") else "ARCHIVE_FAILED"
    return out
