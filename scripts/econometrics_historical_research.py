"""Isolated current-vintage history and ledger-implied NAV research lanes.

Never feeds the canonical model panel, official NAV, PIT admission or prospective archive.
"""
from collections import Counter
import math
import pandas as pd
from econometrics_panel import build_panel, validate_panel, pit_training_rows, ds
from econometrics_extensions import align_benchmark_history
from performance_portfolio_risk import mark
from performance_coverage import prepare_subscriptions

EXTENDED_WEEKS = 520
MAX_DAYS = 3660
EPS = 1e-8
FLAGS = {"research_only": True, "execution_permission": False, "forecast_permission": False,
         "historical_pit_training_rows": 0}
NAV_BASIS = "CURRENT_VINTAGE_EOD_LEDGER_IMPLIED_SINGLE_RECORDED_ANCHOR"

def coverage_delta(old, extended):
    old_dates=set(old["timestamps"])
    old_rows={ (r[0],r[1]):r for r in old["rows"] }
    cols=extended["columns"]; k=cols.index("twd_total_return_proxy")
    a=cols.index("raw_price"); b=cols.index("twd_price_return")
    out={}
    for x in extended["assets"]:
        out[x["asset_id"]]={"asset_id":x["asset_id"],"ticker":x["ticker"],"kind":x["kind"],
          "earlier_raw_marks":0,"earlier_price_returns":0,"earlier_total_returns":0,
          "overlap_total_return_changed":0,"overlap_total_return_pairs":0,
          "extended_total_returns":0,"first_total_return":None,"last_total_return":None}
    for r in extended["rows"]:
        row=out[r[0]]
        if r[k] is not None:
            row["extended_total_returns"]+=1
            if row["first_total_return"] is None:row["first_total_return"]=r[1]
            row["last_total_return"]=r[1]
        if r[1]<old["timestamps"][0]:
            row["earlier_raw_marks"]+=int(r[a] is not None)
            row["earlier_price_returns"]+=int(r[b] is not None)
            row["earlier_total_returns"]+=int(r[k] is not None)
        elif r[1] in old_dates:
            prior=old_rows.get((r[0],r[1]))
            if prior is not None and prior[k] is not None and r[k] is not None:
                row["overlap_total_return_pairs"]+=1
                row["overlap_total_return_changed"]+=int(not math.isclose(prior[k],r[k],rel_tol=1e-9,abs_tol=1e-12))
    return list(out.values())

def extended_history(old, nav, raw_tx, governance, captured, inputs=None):
    base={"version":"1.0.10",**FLAGS,"requested_weeks":EXTENDED_WEEKS,
          "status":"NOT_ATTEMPTED","panel":None,"coverage":[],"reason":None,
          "basis":"INDEPENDENT_CURRENT_VINTAGE_NOT_CERTIFIED_PIT"}
    if inputs is None:return base
    if inputs is False:return {**base,"status":"UNAVAILABLE","reason":"EXTENDED_SOURCE_LOAD_FAILED"}
    try:
        extended_market, extended_bmarket, adjusted = inputs
        aligned,_=align_benchmark_history(extended_market,extended_bmarket,governance)
        panel=build_panel(nav,raw_tx,adjusted,extended_market,aligned,governance,captured,
                          weeks=EXTENDED_WEEKS,observed_at=old["observed_at"])
        coverage=coverage_delta(old,panel)
        status="RESEARCH_ONLY" if any(r["earlier_total_returns"] for r in coverage if r["kind"]=="asset") else "PARTIAL"
        return {**base,"status":status,"panel":panel,"coverage":coverage}
    except Exception:
        return {**base,"status":"UNAVAILABLE","reason":"EXTENDED_PANEL_BUILD_FAILED"}

def _finite(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def daily_nav(nav,raw_tx,adjusted,market):
    """EOD calendar-date convention, one anchor, no future anchor/backfill or re-anchoring."""
    days=pd.date_range(max(min(nav),max(nav)-pd.Timedelta(days=MAX_DAYS-1)),max(nav),freq="D")
    lots,subscription_errors=prepare_subscriptions(adjusted,market)
    quantities=Counter(); cash=0.; tx_by={}; trades_by={}
    for x in raw_tx:tx_by.setdefault(x["date"],[]).append(x)
    for x in adjusted:
        if x["qty"]:trades_by.setdefault(x["date"],[]).append(x)
    for x in raw_tx:
        if x["date"]<days[0]:cash+=x["flow"]
    for x in adjusted:
        if x["date"]<days[0] and x["qty"]:quantities[x["ticker"]]+=x["qty"]
    offset=None; anchor=None; rows=[]; previous=None
    for d in days:
        events=tx_by.get(d,[])
        cash=math.fsum([cash,*[x["flow"] for x in events]])
        external=math.fsum(x["flow"] for x in events if x["type"] in ("deposit","withdraw"))
        for x in trades_by.get(d,[]):quantities[x["ticker"]]+=x["qty"]
        recorded=nav.get(d); marked=[]; missing=[]
        for t,q in sorted(quantities.items()):
            if abs(q)<EPS:continue
            m=market.get("assets",{}).get(t,{})
            try:
                if q<0:raise ValueError("NEGATIVE_INVENTORY")
                if t in market.get("quarantined",{}):raise ValueError("QUARANTINED_INVENTORY")
                if t in subscription_errors:raise ValueError("SUBSCRIPTION_UNVERIFIED")
                lot=lots.get(t)
                if lot and lot["paid"]<=d<lot["switch"]:raise ValueError("PENDING_SUBSCRIPTION")
                if m.get("splits") is None or any(s>d for s in m["splits"]):raise ValueError("SPLIT_BASIS_UNVERIFIED")
                v=q*mark(t,m,market.get("fx"),d)
                if not math.isfinite(v) or v<=0:raise ValueError("INVALID_ASSET_MARK")
                marked.append(v)
            except Exception as exc:
                # CoverageIssue may carry a structured reason; never log private details.
                missing.append({"ticker":t,"reason":str(getattr(exc,"detail",{}).get("code") or str(exc))[:140]})
        mv=math.fsum(marked) if not missing else None
        if offset is None and recorded is not None and mv is not None and recorded-mv>=-EPS:
            offset=recorded-mv-cash;anchor=ds(d)
        implied_cash=cash+offset if offset is not None else None
        estimate=None; reason=None
        if missing:reason="INCOMPLETE_MARKS"
        elif offset is None:reason="NO_VALID_RECORDED_ANCHOR"
        elif implied_cash < -EPS:reason="NEGATIVE_IMPLIED_CASH"
        elif mv+implied_cash<=0:reason="NONPOSITIVE_NAV"
        else:estimate=mv+implied_cash
        ret=(estimate-previous-external)/previous if estimate is not None and previous is not None else None
        if ret is not None and (not math.isfinite(ret) or ret<=-1):ret=None
        rows.append({"date":ds(d),"recorded_nav_twd":recorded,"reconstructed_nav_twd":estimate,
                     "marked_assets_twd":mv,"ledger_cashflow_cumulative_twd":cash,
                     "implied_cash_twd":implied_cash,"external_flow_twd":external,
                     "daily_return_eod_flow_proxy":ret,"recorded_difference_twd":estimate-recorded if estimate is not None and recorded is not None else None,
                     "reason":reason,"missing":missing})
        previous=estimate
    matched=[r for r in rows if r["recorded_difference_twd"] is not None and r["date"]!=anchor]
    valid=sum(r["reconstructed_nav_twd"] is not None for r in rows)
    returns=sum(r["daily_return_eod_flow_proxy"] is not None for r in rows)
    return {"version":"1.0.11",**FLAGS,"status":"RESEARCH_ONLY" if valid==len(rows) and returns and matched else "PARTIAL" if valid else "INSUFFICIENT_DATA",
            "basis":NAV_BASIS,"anchor_date":anchor,"opening_cash_offset_twd":offset,
            "opening_cash_independently_verified":False,"days":len(rows),"valid_days":valid,
            "daily_returns":returns,"independent_recorded_comparisons":len(matched),
            "mean_abs_difference_twd":math.fsum(abs(r["recorded_difference_twd"]) for r in matched)/len(matched) if matched else None,
            "max_abs_difference_twd":max((abs(r["recorded_difference_twd"]) for r in matched),default=None),
            "reason_counts":dict(Counter(r["reason"] for r in rows if r["reason"])),
            "rows":rows,"notes":["Date-only ledger and end-of-calendar-date completed market sessions; recorded snapshot may have different cutoff.",
               "Cash offset inferred once from first mark-complete nonnegative-cash recorded NAV; not observed cash. No preceding estimates, no later re-anchors.",
               "Raw cash flows include explicit fees/dividends, normalized ledger quantities mark raw prices. Pending or unverified subscriptions and missing marks block NAV.",
               "Daily return assumes external flows at end of day; no gap bridging, no interpolated NAV, not official TWR or PIT."]}

def validate_history(history, daily, canonical):
    for obj,version in ((history,"1.0.10"),(daily,"1.0.11")):
        if obj["version"]!=version or any(obj.get(k)!=v for k,v in FLAGS.items()):
            raise ValueError("Unsafe historical research contract")
    p=history["panel"]
    if history["requested_weeks"]!=EXTENDED_WEEKS:raise ValueError("Invalid historical window")
    if p is not None:
        validate_panel(p)
        if len(p["timestamps"])!=EXTENDED_WEEKS+1 or p["timestamps"][-1]!=canonical["timestamps"][-1] or p["observed_at"]!=canonical["observed_at"]:
            raise ValueError("Invalid extended calendar")
        if pit_training_rows(p,p["observed_at"]) or history["coverage"]!=coverage_delta(canonical,p):
            raise ValueError("Invalid extended coverage")
        expected="RESEARCH_ONLY" if any(r["earlier_total_returns"] for r in history["coverage"] if r["kind"]=="asset") else "PARTIAL"
        if history["status"]!=expected:raise ValueError("Invalid extended status")
    elif history["coverage"] or history["status"] not in ("NOT_ATTEMPTED","UNAVAILABLE"):
        raise ValueError("Invalid unavailable historical panel")
    if daily["basis"]!=NAV_BASIS or daily["opening_cash_independently_verified"] is not False:
        raise ValueError("Unsafe NAV basis")
    rows=daily["rows"]; anchor=daily["anchor_date"]; offset=daily["opening_cash_offset_twd"]
    if len(rows)!=daily["days"] or not 1<=len(rows)<=MAX_DAYS or rows[-1]["date"]!=canonical["nav_as_of"]:
        raise ValueError("Invalid daily grid")
    if any((pd.Timestamp(b["date"])-pd.Timestamp(a["date"])).days!=1 for a,b in zip(rows,rows[1:])):
        raise ValueError("Noncontiguous daily grid")
    previous=None; anchor_seen=False; matched=[]
    def eq(a,b):
        return (a is None and b is None) or (_finite(a) and _finite(b) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-7))
    for r in rows:
        est=r["reconstructed_nav_twd"]; mv=r["marked_assets_twd"]; recorded=r["recorded_nav_twd"]
        if r["date"]==anchor:
            if offset is None or mv is None or recorded is None or not eq(recorded,est) or not eq(offset,recorded-mv-r["ledger_cashflow_cumulative_twd"]):
                raise ValueError("Invalid NAV anchor")
            anchor_seen=True
        implied=r["ledger_cashflow_cumulative_twd"]+offset if anchor_seen else None
        if not eq(r["implied_cash_twd"],implied):raise ValueError("Invalid implied cash")
        if r["missing"] and mv is not None:raise ValueError("Partial market value admitted")
        expected=mv+implied if mv is not None and implied is not None and implied>=-EPS and mv+implied>0 else None
        if not eq(est,expected):raise ValueError("NAV identity mismatch")
        ret=(est-previous-r["external_flow_twd"])/previous if est is not None and previous is not None else None
        if ret is not None and (not math.isfinite(ret) or ret<=-1):ret=None
        if not eq(ret,r["daily_return_eod_flow_proxy"]):raise ValueError("Daily return identity mismatch")
        diff=est-recorded if est is not None and recorded is not None else None
        if not eq(diff,r["recorded_difference_twd"]):raise ValueError("Recorded NAV residual mismatch")
        if diff is not None and r["date"]!=anchor:matched.append(abs(diff))
        previous=est
    if anchor_seen!=(anchor is not None) or (anchor is None)!=(offset is None):raise ValueError("Missing anchor")
    valid=sum(r["reconstructed_nav_twd"] is not None for r in rows)
    returns=sum(r["daily_return_eod_flow_proxy"] is not None for r in rows)
    expected_status="RESEARCH_ONLY" if valid==len(rows) and returns and matched else "PARTIAL" if valid else "INSUFFICIENT_DATA"
    if (daily["valid_days"]!=valid or daily["daily_returns"]!=returns or daily["independent_recorded_comparisons"]!=len(matched)
        or daily["status"]!=expected_status or daily["reason_counts"]!=dict(Counter(r["reason"] for r in rows if r["reason"]))
        or not eq(daily["mean_abs_difference_twd"],math.fsum(matched)/len(matched) if matched else None)
        or not eq(daily["max_abs_difference_twd"],max(matched,default=None))):
        raise ValueError("Daily coverage mismatch")
    return True
