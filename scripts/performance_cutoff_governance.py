"""AUDT 4.9.11–13: separate verified-cutoff research lane and durable source guard."""
import math
from datetime import datetime, timezone
import pandas as pd
from performance_quality_gate import interval_quality, LIMITS
from performance_actual_reconciliation import endpoint
from performance_cutoff_audit import source_guard, metrics, FLAGS, TOL

def cutoff_attribution(nav,tx,captured,brinson,price,total_return,bmarket,valuation,cutoff,limits=LIMITS):
    """No-flow verified PIT pairs only. Never splice into legacy linked returns."""
    from performance_brinson import build_brinson
    from performance_total_return import trim_policy_history
    proven={(r["start"],r["end"]):r for r in cutoff.get("validated_pair_pnl",[])
            if r.get("status")=="RECONCILED_RESEARCH_ONLY"}
    endpoints={r["date"]:r for r in valuation.get("endpoints",[]) if r.get("replay_status")=="ALIGNED_RESEARCH_ONLY"}
    def lane(bf,baseline,cfg,scope):
        base={(r["start"],r["end"]):r for r in baseline.get("periods",[])}
        match={(r["start"],r["end"]):r for r in bf.get("periods",[])}
        rows=[];skipped=[]
        for key,p in sorted(proven.items()):
            s,e=key;a,b=map(pd.Timestamp,key)
            if a not in scope or b not in scope:continue
            try:
                A,B=endpoints[s],endpoints[e]
                c0,c1=captured[s],captured[e]
                if any(a<x["date"]<=b for x in tx):raise ValueError("Ledger events: no-flow lane only")
                if not all(abs(z.get("remaining_capture_difference_twd",math.inf))<=TOL for x in (A,B) for z in x["rows"]):
                    raise ValueError("Vendor replay disagrees with captured marks")
                if any(abs(x["aligned_gap_twd"]-(nav[d]-c["nav"]))>TOL for x,d,c in ((A,a,c0),(B,b,c1))):
                    raise ValueError("Endpoint gap does not match captured NAV")
                if key not in match:raise ValueError("Matched captured benchmark result unavailable")
                r=match[key];actual=(nav[b]/nav[a]-1)*100
                effect={k:r[k+"_pp"] for k in ("allocation","selection","interaction")}
                effect.update(execution_other=0.,nav_bridge=actual-r["portfolio_return_pct"])
                active=actual-r["benchmark_return_pct"]
                error=math.fsum(effect.values())-active
                if abs(error)>limits["max_identity_error_pp"]:raise ValueError("Attribution identity")
                aligned={"start":s,"end":e,"status":"RECONCILED_RESEARCH_ONLY","portfolio_return_pct":actual,
                         "reconstructed_return_pct":r["portfolio_return_pct"],"benchmark_return_pct":r["benchmark_return_pct"],
                         "active_return_pp":active,"effects_pp":effect,"start_nav_gap_twd":A["aligned_gap_twd"],
                         "end_nav_gap_twd":B["aligned_gap_twd"],"identity_error_pp":error,"rows":r["rows"],
                         "cutoff_start":c0["cutoff_date"],"cutoff_end":c1["cutoff_date"],
                         "aligned_pnl_residual_twd":p["aligned_residual_twd"]}
                q=interval_quality(aligned,nav,limits)
                # Cash tolerance remains an explicit review condition.
                if p.get("material"):
                    q["reasons"].append("MATERIAL_UNEXPLAINED_PNL");q["status"]="REVIEW_REQUIRED"
                if min(c0["cash_twd"],c1["cash_twd"])<0:
                    q["reasons"].append("MICRO_CASH");q["status"]="REVIEW_REQUIRED"
                prior=base.get(key)
                aligned["quality"]=q
                if prior and baseline.get("benchmark")==cfg:
                    aligned["legacy_comparison"]={"quality":interval_quality(prior,nav,limits),
                        "benchmark_return_pct":prior["benchmark_return_pct"],"nav_bridge_pp":prior["effects_pp"]["nav_bridge"],
                        "active_return_pp":prior["active_return_pp"],"same_vendor_vintage_certified":False}
                rows.append(aligned)
            except (KeyError,TypeError,ValueError,ZeroDivisionError) as exc:
                skipped.append({"start":s,"end":e,"reason":str(exc)[:160]})
        return {"status":"RESEARCH_ONLY" if rows else "NO_ELIGIBLE_ALIGNED_PAIR","benchmark":cfg,
                "eligible_intervals":len(rows),"screen_pass_intervals":sum(x["quality"]["status"]=="RESEARCH_SCREEN_PASS" for x in rows),
                "periods":rows,"skipped":skipped}
    cfg=brinson.get("benchmark") or {}
    price_lane=lane(brinson,price,cfg,nav)
    cfg2=total_return.get("benchmark") or {}
    scope=trim_policy_history(nav,cfg2) if cfg2 else {}
    # Adjusted proxy only within actual policy effective scope. No price substitution.
    if len(scope)>=2 and any(pd.Timestamp(a) in scope and pd.Timestamp(b) in scope for a,b in proven):
        adjusted=build_brinson(captured,tx,scope,cfg2,market=bmarket)
        adjusted_lane=lane(adjusted,total_return,cfg2,scope)
    else:
        adjusted_lane={"status":"WAITING_POLICY_EFFECTIVE_HISTORY" if cfg2.get("effective_date") else "NO_ELIGIBLE_ALIGNED_PAIR",
                       "benchmark":cfg2,"eligible_intervals":0,"screen_pass_intervals":0,"periods":[],"skipped":[]}
    return {"version":"v4.9.11",**FLAGS,"status":"RESEARCH_ONLY" if price_lane["periods"] or adjusted_lane["periods"] else "UNAVAILABLE",
            "price":price_lane,"adjusted":adjusted_lane,
            "notes":["Use validated automated capture marks and their exact cutoff/FX dates only after replay and P&L agreement. No-flow pairs only.",
                     "Legacy gate, original P&L and linked BF remain separate. Do not concatenate different cutoff conventions. No benchmark approval or formal attribution.",
                     "Price baseline comparisons share config, not independently certified quote vintage."]}

LIMITS_SOURCE={"min_price_benchmark_coverage_pct":90.,"min_complete_pnl_coverage_pct":100.,"max_unmapped_pct":10.}
MAX_BASELINES=8

def persistent_source_guard(previous,fingerprint,nav,audit,reconciliation,gate,historical,market,risk):
    result=source_guard(previous,fingerprint,nav,audit,reconciliation,gate,historical,market,risk)
    current=result["current"]
    prior_audit=previous.get("actual_portfolio_audit") or {}
    prev_guard=prior_audit.get("source_quality_guard") or {}
    old=metrics(prior_audit,previous.get("actual_portfolio_reconciliation") or {},previous.get("attribution_quality_gate") or {})
    # Always use the price lane, not a gate that can change to adjusted scope.
    current["benchmark_eligible"]=(audit.get("modules",{}).get("price_benchmark",{}).get("eligible_intervals",
                                    historical.get("eligible_intervals",0 if historical.get("status")=="BENCHMARK_UNAVAILABLE" else current["benchmark_eligible"])))
    old["benchmark_eligible"]=prior_audit.get("modules",{}).get("price_benchmark",{}).get("eligible_intervals",old["benchmark_eligible"])
    asof=str(max(nav).date());key=fingerprint+":"+asof
    history=dict(prev_guard.get("persistent_baselines") or {})
    ref=history.pop(key,None)
    if not ref and result["matched_ledger_nav_policy"]:
        ref={"metrics":old,"first_seen":previous.get("generated_at"),"scope":"PRICE_BENCHMARK_AND_MATCHED_INPUT"}
    if not ref:ref={"metrics":{},"first_seen":None,"scope":"PRICE_BENCHMARK_AND_MATCHED_INPUT"}
    baseline=dict(ref.get("metrics") or {})
    regressions=[]
    for k in ("benchmark_eligible","complete_pnl_intervals"):
        x,y=baseline.get(k),current.get(k)
        if isinstance(x,int) and (y is None or y<x):regressions.append(k)
    x,y=baseline.get("lookthrough_unmapped_pct"),current.get("lookthrough_unmapped_pct")
    if x is not None and (y is None or y>x+1e-6):regressions.append("lookthrough_coverage")
    if "missing_fund_tickers" in baseline and set(current["missing_fund_tickers"])-set(baseline["missing_fund_tickers"]):regressions.append("new_missing_assets")
    expected=max(0,len(nav)-1)
    cov=lambda x: x/expected*100 if expected and isinstance(x,int) else None
    bc,pc=cov(current["benchmark_eligible"]),cov(current["complete_pnl_intervals"])
    unmapped=current["lookthrough_unmapped_pct"]
    absolute=[]
    if bc is None or bc<LIMITS_SOURCE["min_price_benchmark_coverage_pct"]:absolute.append("PRICE_BENCHMARK_COVERAGE_BELOW_LIMIT")
    if pc is None or pc<LIMITS_SOURCE["min_complete_pnl_coverage_pct"]:absolute.append("PNL_COVERAGE_BELOW_LIMIT")
    if unmapped is None or unmapped>LIMITS_SOURCE["max_unmapped_pct"]:absolute.append("LOOKTHROUGH_UNMAPPED_ABOVE_LIMIT")
    if current["missing_fund_tickers"]:absolute.append("MISSING_ASSET_PNL")
    # Independent metric watermarks are explicit, not a fabricated single report.
    best=dict(baseline)
    for k in ("benchmark_eligible","complete_pnl_intervals"):
        y=current.get(k)
        if isinstance(y,int):best[k]=max(y,best[k]) if isinstance(best.get(k),int) else y
    if unmapped is not None:best["lookthrough_unmapped_pct"]=min(unmapped,best["lookthrough_unmapped_pct"]) if best.get("lookthrough_unmapped_pct") is not None else unmapped
    if "missing_fund_tickers" not in best:best["missing_fund_tickers"]=current["missing_fund_tickers"]
    else:best["missing_fund_tickers"]=sorted(set(best["missing_fund_tickers"])&set(current["missing_fund_tickers"]))
    # JSONB can reorder object keys; evict by observed timestamp, not key order.
    now=datetime.now(timezone.utc).isoformat()
    history[key]={**ref,"first_seen":ref.get("first_seen") or now,"last_seen":now,"metrics":best}
    history=dict(sorted(history.items(),key=lambda item:(item[1].get("last_seen") or "",item[0]))[-MAX_BASELINES:])
    alerts=sorted(set(result["alerts"]+absolute))
    result.update(version="v4.9.12",status="SOURCE_REGRESSION" if regressions else "SOURCE_ALERT" if alerts else
                  "NO_DETECTED_REGRESSION" if baseline else "NO_MATCHED_BASELINE",
                  matched_persistent_baseline=bool(baseline),baseline=baseline or None,regressions=regressions,alerts=alerts,
                  absolute_limits=LIMITS_SOURCE,absolute_coverage={"price_benchmark_pct":bc,"complete_pnl_pct":pc,"unmapped_pct":unmapped},
                  persistent_baselines=history,baseline_method="INDEPENDENT_BEST_OBSERVED_METRIC_WATERMARKS_BY_INPUT_FINGERPRINT",
                  source_promotion_allowed=False)
    result["notes"].append("Watermarks persist in the previous private report, capped at eight input fingerprints; no additional database table. Engineering limits are not approved policy; changed inputs are not compared. Screen-pass count remains descriptive.")
    lt=risk.get("combined_lookthrough") or {}
    result["snapshot_selection"]=lt.get("snapshot_selection",[])
    result["direct_identity_audit"]=lt.get("direct_identity_audit",[])
    return result

def legacy_residual_diagnostics(nav,tx,categories,market,reconciliation,cutoff,close,top=10):
    loc=reconciliation.get("residual_localization",{})
    eps={r["date"]:r for r in loc.get("endpoints",[])}
    candidates=sorted(cutoff.get("legacy_adjacent_sensitivity",[]),key=lambda r:abs(r["scenario_residual_twd"]),reverse=True)
    rows=[]
    for candidate in candidates[:top]:
        s,e=candidate["start"],candidate["end"];a,b=map(pd.Timestamp,(s,e))
        try:
            A,B=eps[s],eps[e]
            C,D=(endpoint(nav,tx,categories,market,d,close,valuation_date=d-pd.Timedelta(days=1)) for d in (a,b))
            if any(x.get("complete_endpoint_gap_twd") is None for x in (A,B,C,D)):raise ValueError("Incomplete endpoint")
            hs=[{z["ticker"]:z for z in x["holdings"]} for x in (A,B,C,D)]
            tickers=sorted(set().union(*(set(h) for h in hs)))
            def mv(h,t):return h.get(t,{}).get("market_value_twd",0.)
            contributions=[]
            for t in tickers:
                v0,v1,u0,u1=(mv(h,t) for h in hs)
                # Scenario effects change marks only; holdings stay at recorded endpoint dates.
                contributions.append({"ticker":t,"baseline_model_mv_change_twd":v1-v0,"scenario_model_mv_change_twd":u1-u0,
                                      "cutoff_residual_effect_twd":(v1-v0)-(u1-u0),
                                      "opening_quote_date":hs[0].get(t,{}).get("quote_date"),
                                      "closing_quote_date":hs[1].get(t,{}).get("quote_date"),
                                      "scenario_open_quote_date":hs[2].get(t,{}).get("quote_date"),
                                      "scenario_close_quote_date":hs[3].get(t,{}).get("quote_date")})
            cash=B["ledger_implied_cash_twd"]-A["ledger_implied_cash_twd"]
            scash=D["ledger_implied_cash_twd"]-C["ledger_implied_cash_twd"]
            actual=nav[b]-nav[a]
            base=actual-cash-math.fsum(x["baseline_model_mv_change_twd"] for x in contributions)
            scenario=actual-scash-math.fsum(x["scenario_model_mv_change_twd"] for x in contributions)
            shift=math.fsum(x["cutoff_residual_effect_twd"] for x in contributions)
            error=max(abs(base-candidate["baseline_residual_twd"]),abs(scenario-candidate["scenario_residual_twd"]),abs(scenario-base-shift),abs(cash-scash))
            events=[x for x in tx if a<x["date"]<=b]
            rows.append({"start":s,"end":e,"status":"UNRESOLVED_RESEARCH_ONLY" if error<=TOL else "IDENTITY_FAIL",
                         "actual_nav_change_twd":actual,"ledger_cash_change_twd":cash,"baseline_residual_twd":base,
                         "scenario_residual_twd":scenario,"cutoff_effect_twd":shift,"identity_error_twd":error,
                         "opening_gap_twd":A["complete_endpoint_gap_twd"],"closing_gap_twd":B["complete_endpoint_gap_twd"],
                         "external_flow_twd":math.fsum(x["flow"] for x in events if x["type"] in ("deposit","withdraw")),
                         "trade_count":sum(x["qty"]!=0 for x in events),"endpoint_trade_count":sum(x["qty"]!=0 and x["date"] in (a,b) for x in tx),
                         "ledger_events_by_type":{k:sum(x["type"]==k for x in events) for k in sorted({x["type"] for x in events})},
                         "rows":sorted(contributions,key=lambda x:abs(x["cutoff_residual_effect_twd"]),reverse=True),
                         "materiality_twd":max(10.,nav[a]*.001),"remaining_material":abs(scenario)>max(10.,nav[a]*.001)})
        except (KeyError,ValueError,TypeError) as exc:rows.append({"start":s,"end":e,"status":"INCOMPLETE","reason":str(exc)[:160]})
    return {"version":"v4.9.13",**FLAGS,"status":"RESEARCH_ONLY" if rows else "UNAVAILABLE","candidate_intervals":len(candidates),"rows":rows,
            "notes":["Rank by absolute residual after predeclared prior-day sensitivity; not fit or select quote dates to minimize residual.",
                     "Per-asset mark shift reconciles the scenario, not the remaining unexplained residual. Endpoint quantities and cash unchanged; same-date trades may not align with prior-day marks.",
                     "No inferred missing deposit, broker price, or official ledger repair."]}
