"""PERF v4.7.1–4: recorded NAV change, read-only reconstructed attribution."""
import math
import pandas as pd
from performance_cashflow import interval

TOL=.02
KEYS=("price_twd","fx_twd","interaction_twd","execution_vs_close_twd")
def finite(v):
    x=float(v)
    if not math.isfinite(x): raise ValueError("Nonfinite amount")
    return x

def check(a,b):
    if abs(finite(a)-finite(b))>TOL: raise ValueError("NAV change identity failed")

def resolve_windows(nav):
    dates=sorted(nav)
    end=dates[-1]
    targets={"LATEST":dates[-2] if len(dates)>1 else end,
             "1D":end-pd.Timedelta(days=1),"1W":end-pd.Timedelta(days=7),
             "1M":end-pd.DateOffset(months=1),"3M":end-pd.DateOffset(months=3),
             "6M":end-pd.DateOffset(months=6),"1Y":end-pd.DateOffset(years=1),
             "YTD":pd.Timestamp(end.year-1,12,31),"ALL":dates[0]}
    for label,target in targets.items():
        eligible=[d for d in dates if d<end and d<=target]
        start=eligible[-1] if eligible else None
        if label=="1D" and start!=target: start=None
        yield label,target,start,end

def summarize(p,c):
    opening=finite(p["start_nav_twd"]); closing=finite(p["end_nav_twd"])
    external=finite(p["external_flow_twd"]); actual=finite(p["actual_pnl_twd"])
    residual=finite(p["unexplained_twd"]); sums=c["totals_twd"]
    check(closing-opening,external+actual)
    check(external,finite(sums.get("deposit",0))+finite(sums.get("withdraw",0)))
    other={k:finite(v) for k,v in sums.items() if k not in ("buy","sell","deposit","withdraw")}
    check(math.fsum(other.values()),p["explicit_other_cashflow_twd"])
    rows=[]; groups={}; parts=dict.fromkeys(KEYS,0.); unallocated=0.; seen=set()
    for r in p["rows"]:
        ticker=r["ticker"]
        if ticker in seen: raise ValueError("Duplicate ticker")
        seen.add(ticker)
        value=finite(r["pnl_twd"]); bucket=r.get("bucket") or "UNCLASSIFIED"
        row={"ticker":ticker,"bucket":bucket,"pnl_twd":value,
             "opening_mv_twd":finite(r["opening_mv_twd"]),"closing_mv_twd":finite(r["closing_mv_twd"])}
        complete=all(r.get(k) is not None for k in KEYS)
        if complete:
            row.update({k:finite(r[k]) for k in KEYS})
            check(value,math.fsum(row[k] for k in KEYS))
            for k in KEYS: parts[k]+=row[k]
        else:
            row.update(dict.fromkeys(KEYS,None))
            unallocated+=value
        row["status"]="DECOMPOSED" if complete else "ENDPOINT_ONLY"
        rows.append(row); groups[bucket]=groups.get(bucket,0.)+value
    check(math.fsum(r["pnl_twd"] for r in rows),p["asset_pnl_twd"])
    check(math.fsum(groups.values()),p["asset_pnl_twd"])
    check(math.fsum(parts.values())+unallocated,p["asset_pnl_twd"])
    components={"net_external_flow_twd":external,**parts,
                "unallocated_asset_pnl_twd":unallocated,
                "recorded_other_cashflow_twd":math.fsum(other.values()),"unexplained_twd":residual}
    error=closing-opening-math.fsum(components.values())
    check(error,0.)
    missing=p.get("missing",[])
    limit=max(10.,opening*.001)
    partial=(p.get("status")!="RECONCILED_WITH_RESIDUAL" or bool(missing) or
             any(r["status"]!="DECOMPOSED" for r in rows) or abs(residual)>limit)
    return {"status":"PARTIAL" if partial else "RESEARCH_ONLY",
            "source_status":p["status"],"start":p["start"],"end":p["end"],
            "start_nav_twd":opening,"end_nav_twd":closing,"nav_change_twd":closing-opening,
            "nav_change_pct":(closing-opening)/opening*100,
            "actual_pnl_twd":actual,"dietz_return_pct":p.get("dietz_return_pct"),
            "components_twd":components,"security_rows":sorted(rows,key=lambda r:r["pnl_twd"]),
            "bucket_pnl_twd":groups,"cashflow_totals_twd":dict(sums),"other_cashflow_twd":other,
            "unclassified_cashflow_count":len(c.get("unclassified",[])),
            "missing":missing,"residual_materiality_twd":limit,"identity_error_twd":error}

def build_nav_change(nav,raw_tx,adjusted,categories,market,pnl,window_pnl):
    out={"version":"v4.7.6","status":"RESEARCH_ONLY","execution_permission":False,
         "formal_attribution_permission":False,"valuation_basis":"RECORDED_NAV_LEGACY_MARKS",
         "windows":{},"notes":[
         "Recorded snapshots only; reconstructed security P&L, not broker-certified or synchronized PIT marks.",
         "Calendar lookback from latest recorded NAV; select latest snapshot on or before target. 1D requires exact previous calendar date. No extrapolation.",
         "Date-only ledger convention (start,end]; use normalized quantities and quarantines from existing P&L engine.",
         "Security, asset class and price/FX are alternative views, not additive with each other. Buys/sells are internal flows; execution vs close includes timing and embedded costs.",
         "Unclassified cash, missing marks and residual are not inferred dividends, fees or alpha. No ledger/NAV writes."]}
    cache={(p["start"],p["end"]):p for p in pnl.values()}
    for label,target,start,end in resolve_windows(nav):
        metadata={"target_start":str(target.date()),"end":str(end.date())}
        if start is None:
            out["windows"][label]={**metadata,"status":"UNAVAILABLE","reason":"NO_ELIGIBLE_SNAPSHOT"}
            continue
        metadata.update(start=str(start.date()),start_lag_days=(target-start).days,actual_days=(end-start).days)
        try:
            key=(str(start.date()),str(end.date()))
            if key not in cache: cache[key]=window_pnl(nav,adjusted,categories,market,start,end)
            p=cache[key]
            out["windows"][label]={**metadata,**summarize(p,interval(nav,raw_tx,categories,p))}
        except Exception:
            out["windows"][label]={**metadata,"status":"UNAVAILABLE","reason":"RECONCILIATION_FAILED"}
    # Adjacent observed intervals support arbitrary exact-snapshot ranges in
    # the browser. Keep the preset direct-window convention unchanged.
    dates=sorted(nav)
    out["custom_basis"]="ADJACENT_OBSERVED_MONEY_SUM"
    out["custom_intervals"]=[]
    for start,end in zip(dates[:-1],dates[1:]):
        key=(str(start.date()),str(end.date()))
        try:
            if key not in cache: cache[key]=window_pnl(nav,adjusted,categories,market,start,end)
            p=cache[key]
            r=summarize(p,interval(nav,raw_tx,categories,p))
            # No redundant marks/ratios; custom return is not a Dietz estimate.
            out["custom_intervals"].append({k:r[k] for k in (
                "status","start","end","start_nav_twd","end_nav_twd","nav_change_twd",
                "actual_pnl_twd","components_twd","security_rows","bucket_pnl_twd",
                "cashflow_totals_twd","missing","residual_materiality_twd","identity_error_twd")})
        except Exception:
            out["custom_intervals"].append({"start":key[0],"end":key[1],"status":"UNAVAILABLE","reason":"RECONCILIATION_FAILED"})
    if all(w["status"]=="UNAVAILABLE" for w in out["windows"].values()): out["status"]="UNAVAILABLE"
    elif any(w["status"]=="PARTIAL" for w in out["windows"].values()): out["status"]="PARTIAL"
    return out
