"""Historical consistency and cash diagnostics. No edits, fills or promotion."""
from collections import Counter, defaultdict
import math
from econometrics_historical_research import FLAGS, EPS, ds

BPS=10000.
THRESHOLDS=(1,5,10)
def _mean(xs):
    return math.fsum(xs)/len(xs) if xs else None
def _metrics(xs):
    return {"n":len(xs),"mean_bp":_mean(xs),"mae_bp":_mean([abs(x) for x in xs]),
            "rmse_bp":math.sqrt(_mean([x*x for x in xs])) if xs else None,
            "max_abs_bp":max(map(abs,xs),default=None),
            "exceedance_counts":{str(t):sum(abs(x)>t for x in xs) for t in THRESHOLDS}}
def _map(panel):
    return {(r[0],r[1]):dict(zip(panel["columns"],r)) for r in panel["rows"]}
def vintage_audit(canonical,history):
    out={"version":"1.0.10.1",**FLAGS,"status":"UNAVAILABLE","thresholds_bp":list(THRESHOLDS),
         "series":[],"notes":["Both sources are current-vintage, not certified historical publications. Difference = extended minus canonical.",
         "Threshold counts use strict greater-than; one bp = 0.0001 decimal return.",
         "Cumulative comparison only on one contiguous common run; gaps are not compressed.",
         "Local/FX attribution uses local difference times old FX plus FX difference times new local gross return. Raw/adjusted spread is a proxy, not proof of corporate action. No source selected or replaced."]}
    ext=history["panel"]
    if ext is None:return out
    old=_map(canonical);new=_map(ext);dates=sorted(set(canonical["timestamps"]) & set(ext["timestamps"]))
    for a in canonical["assets"]:
        aid=a["asset_id"];kind=a["kind"]
        field="fx_return" if kind=="fx" else "twd_price_return" if kind=="portfolio" else "twd_total_return_proxy"
        diffs=[];local=[];fx=[];raw=[];spread=[];matched=[];only_old=only_new=quote_diff=fx_date_diff=0
        components=[];details=[]
        for d in dates:
            x=old.get((aid,d),{});y=new.get((aid,d),{})
            u=x.get(field);v=y.get(field)
            if u is None or v is None:
                only_old+=int(u is not None);only_new+=int(v is not None);continue
            delta=(v-u)*BPS;diffs.append(delta);matched.append((d,u,v))
            pdiff=x.get("price_date")!=y.get("price_date")
            fdiff=x.get("fx_date")!=y.get("fx_date")
            quote_diff+=int(pdiff);fx_date_diff+=int(fdiff)
            l0,l1=x.get("local_total_return_proxy"),y.get("local_total_return_proxy")
            f0,f1=x.get("fx_return"),y.get("fx_return")
            r0,r1=x.get("local_price_return"),y.get("local_price_return")
            lp=fp=sp=rp=None
            if kind in ("asset","benchmark") and all(z is not None for z in (l0,l1,f0,f1)):
                lp=(l1-l0)*(1+f0)*BPS;fp=(f1-f0)*(1+l1)*BPS
                local.append(lp);fx.append(fp);components.append(abs(delta-lp-fp))
            if r0 is not None and r1 is not None:
                rp=(r1-r0)*BPS;raw.append(rp)
                if l0 is not None and l1 is not None:
                    sp=((l1-r1)-(l0-r0))*BPS;spread.append(sp)
            details.append({"date":d,"canonical_return":u,"extended_return":v,"difference_bp":delta,
                            "local_contribution_bp":lp,"fx_contribution_bp":fp,"raw_local_difference_bp":rp,
                            "adjusted_minus_raw_spread_difference_bp":sp,"canonical_price_date":x.get("price_date"),
                            "extended_price_date":y.get("price_date"),"canonical_fx_date":x.get("fx_date"),
                            "extended_fx_date":y.get("fx_date")})
        contiguous=bool(matched) and all((__import__("datetime").date.fromisoformat(b[0])-__import__("datetime").date.fromisoformat(a0[0])).days==7 for a0,b in zip(matched,matched[1:]))
        cum=None
        if contiguous and all(min(u,v)>-1 for _,u,v in matched):
            c0=math.expm1(math.fsum(math.log1p(u) for _,u,v in matched))
            c1=math.expm1(math.fsum(math.log1p(v) for _,u,v in matched))
            cum={"start":matched[0][0],"end":matched[-1][0],"canonical_return":c0,"extended_return":c1,"difference_bp":(c1-c0)*BPS}
        out["series"].append({"asset_id":aid,"ticker":a["ticker"],"kind":kind,"basis":field,
            "scheduled_overlap":len(dates),"canonical_only":only_old,"extended_only":only_new,
            "both_missing":len(dates)-len(diffs)-only_old-only_new,
            "twd_or_series_difference":_metrics(diffs),"local_contribution":_metrics(local),"fx_contribution":_metrics(fx),
            "raw_local_difference":_metrics(raw),"adjustment_spread_difference":_metrics(spread),
            "max_decomposition_error_bp":max(components,default=None),"price_date_mismatch":quote_diff,
            "fx_date_mismatch":fx_date_diff,"cumulative":cum,
            "largest_differences":sorted(details,key=lambda r:(-abs(r["difference_bp"]),r["date"]))[:5]})
    out["status"]="RESEARCH_ONLY" if any(r["twd_or_series_difference"]["n"] for r in out["series"]) else "INSUFFICIENT_DATA"
    return out

EXPECTED={"美股":"USD","加密貨幣":"USD","台股":"TWD","基金":"TWD"}
def cash_evidence(raw_tx,market,captured):
    events=[]
    for x in raw_tx:
        t=x["type"];category=x.get("category","");ticker=x.get("ticker","")
        expected=EXPECTED.get(category) if t in ("buy","sell") else None
        actual=market.get("assets",{}).get(ticker,{}).get("currency") if t in ("buy","sell") else None
        identity=("MATCH" if actual==expected else "MISMATCH") if expected and actual else "UNVERIFIED" if t in ("buy","sell") else "NOT_APPLICABLE"
        events.append({"date":ds(x["date"]),"type":t,"ticker":ticker,"category":category,"amount_twd":float(x["flow"]),
                       "expected_instrument_currency":expected,"provider_instrument_currency":actual,
                       "instrument_currency_status":identity,"settlement_evidence":"UNAVAILABLE",
                       "transaction_fx_evidence":"UNAVAILABLE"})
    captures=[]
    for d,c in sorted(captured.items()):
        if c.get("cash_twd") is None:continue
        captures.append({"date":d,"capture_mode":c.get("capture_mode"),"captured_at":c.get("captured_at"),
                         "cutoff_date":c.get("cutoff_date"),"quote_dates_verified":c.get("quote_dates_verified") is True,
                         "captured_cash_twd":float(c["cash_twd"])})
    return {"events":events,"captures":captures}

def cash_audit(daily,evidence):
    events=evidence["events"];captures={c["date"]:c for c in evidence["captures"]}
    by=defaultdict(list)
    for e in events:by[e["date"]].append(e)
    first=daily["rows"][0]["date"];anchor=daily["anchor_date"];offset=daily["opening_cash_offset_twd"]
    prior=math.fsum(e["amount_twd"] for e in events if e["date"]<first)
    rows=[];first_negative=None;minimum=None;negative_days=0;negative_events=0;max_bridge_error=0.;anchor_checks=[]
    currency=Counter(e["instrument_currency_status"] for e in events if e["type"] in ("buy","sell"))
    for r in daily["rows"]:
        d=r["date"];ev=by[d];sums=defaultdict(list)
        for e in ev:sums[e["type"]].append(e["amount_twd"])
        totals={k:math.fsum(v) for k,v in sorted(sums.items())}
        net=math.fsum(totals.values());close=math.fsum([prior,net])
        bridge_error=close-r["ledger_cashflow_cumulative_twd"]
        max_bridge_error=max(max_bridge_error,abs(bridge_error))
        implied=r["implied_cash_twd"];opening=prior+offset if anchor is not None and d>anchor else None
        deficit=max(0.,-implied) if implied is not None else None
        if implied is not None:
            minimum=implied if minimum is None else min(minimum,implied)
            if implied < -EPS:
                negative_days+=1
                if opening is None or opening>=-EPS:
                    negative_events+=1
                    if first_negative is None:
                        first_negative={"date":d,"opening_implied_cash_twd":opening,"closing_implied_cash_twd":implied,
                                        "deficit_twd":deficit,"net_flow_twd":net,"flows_by_type_twd":totals,"events":ev}
        recorded=r["recorded_nav_twd"];mv=r["marked_assets_twd"]
        snapshot_cash=recorded-mv if recorded is not None and mv is not None else None
        # Even if original NAV is blocked for negative cash, compute the diagnostic residual only.
        residual=snapshot_cash-implied if snapshot_cash is not None and implied is not None else None
        candidate_offset=snapshot_cash-close if snapshot_cash is not None else None
        cap=captures.get(d)
        if snapshot_cash is not None:
            anchor_checks.append({"date":d,"recorded_nav_twd":recorded,"marked_assets_twd":mv,
                                  "nav_implied_cash_twd":snapshot_cash,"ledger_implied_cash_twd":implied,
                                  "cash_residual_twd":residual,"candidate_offset_twd":candidate_offset,
                                  "offset_difference_twd":candidate_offset-offset if offset is not None and d>=anchor else None,
                                  "capture":cap,"capture_minus_ledger_cash_twd":cap["captured_cash_twd"]-close if cap else None,
                                  "same_date_ledger_events":len(ev),"reconstruction_block_reason":r["reason"]})
        rows.append({"date":d,"ledger_opening_twd":prior,"net_flow_twd":net,"flows_by_type_twd":totals,
                     "ledger_closing_twd":close,"ledger_bridge_error_twd":bridge_error,
                     "opening_implied_cash_twd":opening,"closing_implied_cash_twd":implied,"deficit_twd":deficit,
                     "event_count":len(ev),"recorded_nav_implied_cash_twd":snapshot_cash,"cash_residual_twd":residual})
        prior=close
    gaps=[abs(r["cash_residual_twd"]) for r in anchor_checks if r["date"]!=anchor and r["cash_residual_twd"] is not None]
    return {"version":"1.0.11.1",**FLAGS,"status":"RESEARCH_ONLY" if anchor is not None and max_bridge_error<=.01 else "PARTIAL",
            "anchor_date":anchor,"opening_cash_offset_twd":offset,"opening_cash_independently_verified":False,
            "negative_cash_days":negative_days,"negative_cash_episodes":negative_events,"first_negative_event":first_negative,
            "minimum_implied_cash_twd":minimum,"max_deficit_twd":max(0.,-minimum) if minimum is not None else None,
            "max_ledger_bridge_error_twd":max_bridge_error,"currency_status_counts":dict(currency),
            "nonanchor_snapshot_comparisons":len(gaps),"mean_abs_cash_residual_twd":_mean(gaps),
            "max_abs_cash_residual_twd":max(gaps,default=None),"rows":rows,"snapshot_checks":anchor_checks,"evidence":evidence,
            "notes":["Cash bridge uses original recorded TWD flows, no re-anchor, synthetic cash, or official NAV change.",
                     "First negative event identifies date-level net flows only; same-day transaction ordering and settlement dates are not verified.",
                     "Recorded NAV minus reconstructed marked assets is an implied residual, not a verified cash balance; captured cash is ledger-derived too.",
                     "Instrument currency comparison is not proof of transaction conversion or settlement; native execution amount, FX and settlement evidence are unavailable in normalized ledger.",
                     "EOD reconstruction may differ from recorded prior-day or browser capture. Residual cannot identify missing deposits, fees or timing without independent evidence."]}

def validate_audits(report):
    v=report["historical_vintage_audit"];c=report["historical_cash_audit"]
    if v!=vintage_audit(report["panel"],report["extended_history"]):
        raise ValueError("Historical vintage audit mismatch")
    if c!=cash_audit(report["daily_nav_reconstruction"],c["evidence"]):
        raise ValueError("Historical cash audit mismatch")
    if c["max_ledger_bridge_error_twd"]>.01:raise ValueError("Cash ledger bridge identity failed")
    return True
