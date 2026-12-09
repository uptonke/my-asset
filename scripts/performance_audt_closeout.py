"""AUDT 4.9.14–18. Read-only closeout diagnostics; no historical repairs."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import math
from statistics import median
import pandas as pd
from performance_cutoff_audit import FLAGS,TOL

def dated(d):return str(pd.Timestamp(d).date())

def strict_snapshot_report(nav,captured,risk,holdings_dir=None):
    from performance_holdings_archive import select_snapshots
    from performance_lookthrough import combined_exposure
    latest=dated(max(nav));c=captured.get(latest) or {};ex=risk.get("exposure") or {}
    retro=risk.get("combined_lookthrough") or {}
    out={"version":"v4.9.14",**FLAGS,"status":"UNAVAILABLE","as_of":latest,
         "retrospective_unmapped_pct":retro.get("unmapped_pct"),"strict_unmapped_pct":None,
         "notes":["Strict observation-time lane requires an offset-aware valid automated NAV capture. Snapshot fetched_at must be no later than capture; source as-of must not be future.",
                  "Retrospective date-matched lane remains separate. Current curated equity master is excluded from strict calculation. Archived classifications are provisional; exact source publication/ingestion and market quote timestamps are not independently certified."]}
    if (ex.get("basis")!="VALID_AUTOMATED_CAPTURE" or ex.get("as_of")!=latest or
        c.get("capture_mode")!="automated_completed_daily_marks" or c.get("quote_dates_verified") is not True or c.get("fallback_count")!=0):
        out["reason"]="NO_VALID_AUTOMATED_CAPTURE";return out
    stamp=datetime.fromisoformat(c["captured_at"].replace("Z","+00:00"))
    if stamp.tzinfo is None or stamp.astimezone(ZoneInfo("Asia/Taipei")).date()!=max(nav).date():
        out["reason"]="CAPTURE_TIMESTAMP_UNVERIFIED";return out
    kwargs={"observed_by":stamp}
    if holdings_dir is not None:kwargs["holdings_dir"]=holdings_dir
    snapshots,selection=select_snapshots(max(nav).date(),**kwargs)
    look=combined_exposure(ex,snapshots,allow_retrospective_master=False)
    held={h["ticker"] for h in ex["holdings"] if float(h["weight"])>0}
    rby={r["ticker"]:r for r in retro.get("snapshot_selection",[])}
    for r in selection:
        r["held"]=r["ticker"] in held
        prior=rby.get(r["ticker"],{})
        r["retrospective_fetched_at"]=prior.get("fetched_at")
        r["retrospective_as_of"]=prior.get("as_of")
        if prior.get("fetched_at"):
            t=datetime.fromisoformat(prior["fetched_at"].replace("Z","+00:00"))
            r["retrospective_after_capture"]=t>stamp if t.tzinfo else None
    held_missing=[r["ticker"] for r in selection if r["held"] and r["status"]!="AVAILABLE"]
    unknown=look["unmapped_pct"]
    out.update(status="REVIEW_REQUIRED" if held_missing or unknown>10 else "OBSERVATION_TIME_SCREEN_PASS",
               captured_at=stamp.isoformat(),strict_unmapped_pct=unknown,mapped_equity_pct=look["mapped_equity_pct"],
               non_equity_pct=look["non_equity_pct"],strict_snapshot_selection=selection,held_missing=held_missing,
               unmapped=look["unmapped"],warnings=look["warnings"],strict_funds=look["funds"],
               max_unmapped_pct=10.,mass_identity_error_pp=math.fsum(look[k] for k in ("mapped_equity_pct","non_equity_pct","unmapped_pct"))-100.)
    return out

def cash_settlement_report(nav,tx,reconciliation,top=10):
    loc=reconciliation.get("residual_localization") or {}
    ep={r["date"]:r for r in loc.get("endpoints",[])}
    periods=loc.get("periods",[])
    selected=sorted([r for r in periods if r.get("status") in ("RECONSTRUCTED","REVIEW_REQUIRED") and r.get("residual_twd") is not None],
                    key=lambda r:abs(r["residual_twd"]),reverse=True)
    rows=[]
    for r in selected[:top]:
        s,e=r["start"],r["end"];a,b=map(pd.Timestamp,(s,e));A,B=ep.get(s,{}),ep.get(e,{})
        if any(x.get("complete_endpoint_gap_twd") is None for x in (A,B)):continue
        events=[x for x in tx if a<x["date"]<=b]
        totals={k:math.fsum(x["flow"] for x in events if x["type"]==k) for k in sorted({x["type"] for x in events})}
        cash0,cash1=A["ledger_implied_cash_twd"],B["ledger_implied_cash_twd"]
        implied0,implied1=nav[a]-A["known_assets_twd"],nav[b]-B["known_assets_twd"]
        residual=r["residual_twd"];next_r=next((z for z in periods if z["start"]==e and z.get("status") in ("RECONSTRUCTED","REVIEW_REQUIRED")),None)
        hypotheses=[]
        # Cash-only timing test: omit one recorded external flow from this endpoint
        # and add it to the next interval. Trades, prices and total two-period cash
        # flows stay unchanged. Not a claim of delayed settlement.
        for x in events:
            if x["type"] not in ("deposit","withdraw") or not x["flow"]:continue
            f=x["flow"];after=residual+f
            z={"date":dated(x["date"]),"type":x["type"],"recorded_flow_twd":f,"scenario_residual_twd":after,
               "abs_residual_reduction_twd":abs(residual)-abs(after),"scenario":"DEFER_EXTERNAL_FLOW_ONE_OBSERVED_INTERVAL",
               "next_interval_residual_twd":None,"two_interval_abs_residual_reduction_twd":None}
            if next_r and next_r.get("residual_twd") is not None:
                n=next_r["residual_twd"];z.update(next_interval_end=next_r["end"],next_interval_residual_twd=n-f,
                    two_interval_abs_residual_reduction_twd=abs(residual)+abs(n)-abs(after)-abs(n-f),
                    two_interval_identity_error_twd=(after+n-f)-(residual+n))
            hypotheses.append(z)
        event_rows=[{"date":dated(x["date"]),"type":x["type"],"ticker":x["ticker"],"quantity":x["qty"],
                     "flow_twd":x["flow"],"settlement_status":"NOT_INDEPENDENTLY_VERIFIED"} for x in events]
        err=max(abs((cash1-cash0)-math.fsum(totals.values())),abs((implied1-implied0)-(cash1-cash0)-residual))
        rows.append({"start":s,"end":e,"status":"SOURCE_EVIDENCE_REQUIRED" if err<=TOL else "IDENTITY_FAIL",
                     "baseline_residual_twd":residual,"ledger_cash_start_twd":cash0,"ledger_cash_end_twd":cash1,
                     "nav_implied_cash_start_twd":implied0,"nav_implied_cash_end_twd":implied1,
                     "opening_gap_twd":implied0-cash0,"closing_gap_twd":implied1-cash1,
                     "flow_by_type_twd":totals,"events":event_rows,"identity_error_twd":err,
                     "materiality_twd":max(10.,nav[a]*.001),"external_flow_timing_scenarios":hypotheses})
    return {"version":"v4.9.15",**FLAGS,"status":"RESEARCH_ONLY" if rows else "UNAVAILABLE","rows":rows,
            "independent_settlement_evidence":False,"notes":["Ledger date is not independently verified trade, settlement or bank booking time. NAV-implied cash is residual, not observed bank balance.",
            "Each external-flow deferral is an isolated counterfactual, not a proposed ledger correction. Neighboring residuals must be considered jointly. No fabricated settlement dates or transfers."]}

def historical_anomalies(nav,reconciliation,pit):
    loc=reconciliation.get("residual_localization") or {}
    states={r["date"]:r["status"] for r in pit.get("snapshots",[])}
    rows=[];eligible=[]
    for r in loc.get("endpoints",[]):
        if states.get(r["date"])!="LEGACY" or r.get("complete_endpoint_gap_twd") is None:continue
        d=pd.Timestamp(r["date"]);gap=r["complete_endpoint_gap_twd"]
        if d not in nav or not math.isfinite(gap):continue
        eligible.append({"date":r["date"],"gap_twd":gap,"gap_pct":100*gap/nav[d]})
    values=[r["gap_pct"] for r in eligible]
    center=median(values) if values else None
    mad=median(abs(x-center) for x in values) if values else None
    scale=1.4826*mad if mad and len(values)>=8 else None
    periods={r["end"]:r for r in loc.get("periods",[])}
    following={r["start"]:r for r in loc.get("periods",[])}
    for r in eligible:
        d=r["date"];score=(r["gap_pct"]-center)/scale if scale else None
        prev,nxt=periods.get(d,{}),following.get(d,{})
        x,y=prev.get("residual_twd"),nxt.get("residual_twd")
        complete=lambda z:z.get("status") in ("RECONSTRUCTED","REVIEW_REQUIRED")
        reversal=(x is not None and y is not None and complete(prev) and complete(nxt) and x*y<0)
        reversal_pct=min(abs(x),abs(y))/max(abs(x),abs(y))*100 if reversal else None
        flags=[]
        if abs(r["gap_pct"])>1.:flags.append("ABS_ENDPOINT_GAP_ABOVE_1_PERCENT")
        if score is not None and abs(score)>3.5:flags.append("ROBUST_GAP_OUTLIER")
        if reversal and reversal_pct>=50 and min(abs(x),abs(y))>max(10.,nav[pd.Timestamp(d)]*.001):flags.append("ADJACENT_RESIDUAL_REVERSAL")
        rows.append({**r,"robust_z":score,"flags":flags,"incoming_residual_twd":x,"outgoing_residual_twd":y,
                     "reversal_ratio_pct":reversal_pct,"status":"REVIEW_REQUIRED" if flags else "NO_FLAG"})
    return {"version":"v4.9.16",**FLAGS,"status":"RESEARCH_ONLY" if rows else "UNAVAILABLE","sample_count":len(rows),
            "flagged_count":sum(bool(r["flags"]) for r in rows),"median_gap_pct":center,"mad_gap_pct":mad,
            "robust_scale_pct":scale,"rows":sorted(rows,key=lambda r:abs(r["gap_pct"]),reverse=True),
            "notes":["Full-sample descriptive legacy endpoint NAV-minus-model gap divided by recorded NAV; not a forward test. MAD requires >=8 and nonzero scale. Fixed engineering thresholds, not a probability or proof of erroneous NAV.",
            "Adjacent complete residual reversals flag a possible isolated endpoint discrepancy; cash, trades, source marks and statements still require review."]}

def capture_fingerprint_report(history,tx,pit):
    from performance_pit_nav import ledger_fingerprint
    status={r["date"]:r for r in pit.get("snapshots",[])}
    rows=[]
    for r in history:
        key=dated(r["date"]);original=status.get(key,{})
        v=r.get("valuation")
        if not isinstance(v,dict) or v.get("version")!="v2":continue
        d=pd.Timestamp(key);prior=[x for x in tx if x["date"]<=d];cutoff=d-pd.Timedelta(days=1)
        checks={}
        def check(name,value):checks[name]="PASS" if value is True else "FAIL" if value is False else "UNAVAILABLE"
        try:
            stamp=datetime.fromisoformat(v["captured_at"].replace("Z","+00:00"))
            local=stamp.astimezone(ZoneInfo("Asia/Taipei")) if stamp.tzinfo else None
        except (ValueError,TypeError,KeyError,AttributeError):local=None
        check("capture_timestamp",bool(local and local.date()==d.date() and local.hour>=10 and v.get("date")==key))
        check("capture_mode",v.get("capture_mode")=="automated_completed_daily_marks")
        check("cutoff_date",v.get("cutoff_date")==dated(cutoff))
        check("ledger_count",v.get("ledger_count")==len(prior))
        check("ledger_fingerprint",v.get("ledger_fingerprint")==ledger_fingerprint(prior) if isinstance(v.get("ledger_fingerprint"),str) else None)
        check("no_same_day_ledger_events",not any(x["date"]>cutoff for x in prior))
        check("quote_dates_verified",v.get("quote_dates_verified") is True)
        check("quote_timestamps_flag",v.get("quote_timestamps_verified") is False)
        try:
            expected=math.fsum(x["flow"] for x in prior)
            actual=float(v["cash_twd"]);cash_delta=actual-expected
            check("cash_match",math.isfinite(actual) and abs(cash_delta)<=TOL and actual>=-.01)
        except (ValueError,TypeError,KeyError):cash_delta=None;check("cash_match",None)
        inventory={}
        for x in prior:
            if x["qty"]:inventory[x["ticker"]]=inventory.get(x["ticker"],0.)+x["qty"]
        try:
            hs={h["ticker"]:float(h["shares"]) for h in v["holdings"]}
            diffs=[{"ticker":t,"captured_minus_current_ledger_shares":hs.get(t,0.)-inventory.get(t,0.)}
                   for t in sorted(set(hs)|set(inventory)) if abs(hs.get(t,0.)-inventory.get(t,0.))>1e-5]
            check("inventory_match",not diffs and len(hs)==len(v["holdings"]) and not any(n< -1e-7 for n in inventory.values()))
        except (KeyError,ValueError,TypeError):diffs=[];check("inventory_match",None)
        failures=[k for k,x in checks.items() if x!="PASS"]
        rows.append({"date":key,"original_status":original.get("status"),"original_reason":original.get("reason"),
                     "status":"REVIEW_REQUIRED" if original.get("status")!="CAPTURED" or failures else "PROVENANCE_CHECK_PASS",
                     "checks":checks,"failed_or_unavailable_checks":failures,"stored_ledger_count":v.get("ledger_count"),
                     "current_ledger_count":len(prior),"cash_difference_twd":cash_delta,"inventory_differences":diffs,
                     "same_day_event_count":sum(x["date"]==d for x in prior)})
    return {"version":"v4.9.17",**FLAGS,"status":"RESEARCH_ONLY" if rows else "UNAVAILABLE","rows":rows,
            "notes":["Recompute original canonical ledger fingerprint and check each bundled provenance condition separately. Current ledger vs stored hash cannot identify edited historical row without prior ledger vintage. Existing PIT validator remains authoritative; no hash replacement or repaired snapshot."]}

def integrate_remediation(audit):
    """Annotate legacy cases with research outcomes; never erase open source issues."""
    old=audit.get("remediation") or {}
    if old.get("status")=="UNAVAILABLE" or not isinstance(old.get("cases"),list):
        return {**old,"version":"v4.9.18","status":"UNAVAILABLE",**FLAGS,
                "closeout":{"status":"LEGACY_REMEDIATION_UNAVAILABLE","legacy_open_count":None}}
    cut=audit.get("cutoff_audit") or {};attr=audit.get("cutoff_attribution") or {}
    guard=audit.get("source_quality_guard") or {};strict=audit.get("strict_pit_snapshot") or {}
    cash=audit.get("cash_settlement_reconciliation") or {};anomaly=audit.get("historical_nav_anomalies") or {}
    fp=audit.get("capture_fingerprint_diagnostics") or {}
    proven={(r["start"],r["end"]):r for r in cut.get("validated_pair_pnl",[]) if r.get("status")=="RECONCILED_RESEARCH_ONLY" and r.get("material") is False}
    bf={(r["start"],r["end"]):r for r in attr.get("price",{}).get("periods",[]) if r.get("quality",{}).get("status")=="RESEARCH_SCREEN_PASS"}
    by_date={r["date"]:r for r in fp.get("rows",[])}
    cases=[]
    for original in old.get("cases",[]):
        r=dict(original);key=(r.get("start"),r.get("end"))
        state="WAITING_SAMPLE" if r.get("route")=="SAMPLE" else "OPEN"
        evidence={}
        if r.get("scope")=="PNL" and key in proven and r.get("route")=="SOURCE":
            # Not closed: legacy report still uses different marks.
            state="RESEARCH_RECONCILED_LEGACY_OPEN"
            evidence={"aligned_residual_twd":proven[key]["aligned_residual_twd"],"original_residual_twd":proven[key]["baseline_residual_twd"],
                      "aligned_bf_screen_pass":key in bf}
        if r.get("scope")=="RISK" and guard.get("current",{}).get("lookthrough_unmapped_pct") is not None:
            evidence={"retrospective_unmapped_pct":guard["current"]["lookthrough_unmapped_pct"],"strict_unmapped_pct":strict.get("strict_unmapped_pct"),
                      "strict_status":strict.get("status")}
        if r.get("scope")=="CAPTURE" and r.get("end") in by_date:
            evidence={"fingerprint_checks":by_date[r["end"]]["checks"]}
        r.update(resolution_state=state,additional_research_evidence=evidence)
        cases.append(r)
    return {**old,"version":"v4.9.18","status":"REVIEW_REQUIRED","cases":cases,
            "closeout":{"status":"RESEARCH_CLOSEOUT_ONLY",**FLAGS,"legacy_open_count":len(cases),
                        "research_reconciled_count":sum(r["resolution_state"]=="RESEARCH_RECONCILED_LEGACY_OPEN" for r in cases),
                        "waiting_sample_count":sum(r["resolution_state"]=="WAITING_SAMPLE" for r in cases),
                        "strict_snapshot_status":strict.get("status"),"cash_settlement_status":cash.get("status"),
                        "legacy_anomaly_count":anomaly.get("flagged_count"),"fingerprint_review_count":sum(r["status"]=="REVIEW_REQUIRED" for r in fp.get("rows",[])),
                        "aligned_price_screen_pass":len(bf),"source_quality_status":guard.get("status"),
                        "notes":["Existing remediation cases and priority counts retained. A research reconciliation does not certify source evidence, close legacy issues or authorize trading."]}}
