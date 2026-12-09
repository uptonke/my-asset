"""AUDT 4.9.1–4: read-only historical P&L versus validated PIT marks."""
import math
import pandas as pd

TOL = .02
FLAGS = {"research_only": True, "execution_permission": False, "formal_attribution_permission": False}

def exact(series, day):
    # Never carry forward a missing captured session.
    if not day or series is None or not series.index.is_unique:
        raise ValueError("Missing or ambiguous quote date")
    value = float(series.loc[pd.Timestamp(day)])
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Invalid exact quote")
    return value

def compare_holding(h, c, market, fx_date):
    t = h["ticker"]
    q,p,f = (float(h[k]) for k in ("shares","native_price","fx_to_twd"))
    cq,cp,cf = (float(c[k]) for k in ("shares","native_price","fx_to_twd"))
    hv,cv = float(h["market_value_twd"]),float(c["market_value_twd"])
    r = {"ticker":t,"historical_mv_twd":hv,"captured_mv_twd":cv,
         "captured_minus_historical_twd":cv-hv,"historical_shares":q,"captured_shares":cq,
         "historical_price":p,"captured_price":cp,"historical_fx":f,"captured_fx":cf,
         "historical_quote_date":h.get("quote_date"),"captured_quote_date":c.get("quote_as_of"),
         "historical_fx_date":h.get("fx_quote_date"),"captured_fx_date":fx_date,
         "historical_source":h.get("source"),"captured_source":c.get("price_provider")}
    m = market["assets"].get(t,{})
    # Raw shares and split-normalized shares are not interchangeable.
    if abs(q-cq)>1e-5 or (m.get("instrument_id") and c.get("instrument_id") and m["instrument_id"]!=c["instrument_id"]):
        return {**r,"status":"HOLDING_BASIS_UNVERIFIED","unallocated_twd":cv-hv}
    if (not all(math.isfinite(x) and x>0 for x in (q,p,f,cq,cp,cf,hv,cv))
        or abs(q*p*f-hv)>TOL or abs(cq*cp*cf-cv)>TOL
        or c.get("currency") != ("USD" if m.get("foreign") else "TWD")):
        return {**r,"status":"MARK_IDENTITY_UNVERIFIED","unallocated_twd":cv-hv}
    # Fixed order Q -> native price -> FX. Effects are arithmetic, not causality.
    qty=(cq-q)*p*f
    price=cq*(cp-p)*f
    fx=cq*cp*(cf-f)
    r.update(quantity_effect_twd=qty,price_effect_twd=price,fx_effect_twd=fx,
             identity_error_twd=cv-hv-math.fsum((qty,price,fx)),
             status="DECOMPOSED_RESEARCH_ONLY")
    try:
        ap=exact(m.get("price"),c.get("quote_as_of"))
        af=exact(market.get("fx"),fx_date) if m.get("foreign") else 1.
        aligned=q*ap*af
        r.update(aligned_mv_twd=aligned,aligned_price=ap,aligned_fx=af,
                 cutoff_alignment_effect_twd=aligned-hv,
                 remaining_capture_difference_twd=cv-aligned,
                 replay_status="EXACT_CAPTURE_DATES_REPLAYED")
    except (KeyError,TypeError,ValueError,AttributeError,IndexError):
        r["replay_status"]="EXACT_CAPTURE_DATES_UNAVAILABLE"
    return r

def compare_endpoint(e,c,market):
    r={"date":e["date"],"status":"UNAVAILABLE","rows":[]}
    if c is None:
        return {**r,"status":"NO_VALID_AUTOMATED_CAPTURE"}
    if e.get("missing") or e.get("status")!="RECONSTRUCTED":
        return {**r,"status":"INCOMPLETE_HISTORICAL_ENDPOINT"}
    if (c.get("capture_mode")!="automated_completed_daily_marks"
        or c.get("quote_dates_verified") is not True or c.get("fallback_count")):
        return {**r,"status":"NO_VALID_AUTOMATED_CAPTURE"}
    hs={h["ticker"]:h for h in e["holdings"]}
    cs=c["holdings"]
    for t in sorted(set(hs)|set(cs)):
        if t not in hs or t not in cs:
            hv=hs.get(t,{}).get("market_value_twd",0.)
            cv=cs.get(t,{}).get("market_value_twd",0.)
            r["rows"].append({"ticker":t,"status":"HOLDING_SET_MISMATCH","historical_mv_twd":hv,
                              "captured_mv_twd":cv,"unallocated_twd":cv-hv})
            continue
        r["rows"].append(compare_holding(hs[t],cs[t],market,c.get("fx_quote_date")))
    rows=r["rows"]
    cash=float(c["cash_twd"])-float(e["ledger_implied_cash_twd"])
    rounding=float(e["recorded_nav_twd"])-float(c["nav"])
    baseline=float(e["complete_endpoint_gap_twd"])
    effects={k:math.fsum(z.get(k,0.) for z in rows) for k in
             ("quantity_effect_twd","price_effect_twd","fx_effect_twd","unallocated_twd","identity_error_twd")}
    error=baseline-math.fsum((*effects.values(),cash,rounding))
    r.update(status="RECONCILED_RESEARCH_ONLY" if abs(error)<=TOL else "IDENTITY_FAIL",
             baseline_gap_twd=baseline,cash_difference_twd=cash,rounding_twd=rounding,
             effects=effects,identity_error_twd=error,
             unresolved_tickers=[z["ticker"] for z in rows if z["status"]!="DECOMPOSED_RESEARCH_ONLY"])
    if abs(error)<=TOL and all(z.get("replay_status")=="EXACT_CAPTURE_DATES_REPLAYED" for z in rows):
        shift=math.fsum(z["cutoff_alignment_effect_twd"] for z in rows)
        after=baseline-shift
        remaining=math.fsum(z["remaining_capture_difference_twd"] for z in rows)+cash+rounding
        r.update(alignment_effect_twd=shift,aligned_gap_twd=after,
                 replay_identity_error_twd=after-remaining,
                 replay_status="ALIGNED_RESEARCH_ONLY" if abs(after-remaining)<=TOL else "IDENTITY_FAIL")
    else:r["replay_status"]="INCOMPLETE_REPLAY"
    return r

def build_valuation_reconciliation(reconciliation,pit,captured,market,nav):
    loc=reconciliation.get("residual_localization",{})
    endpoints=[compare_endpoint(e,captured.get(e["date"]),market) for e in loc.get("endpoints",[])]
    by={e["date"]:e for e in endpoints}
    periods={(r["start"],r["end"]):r for r in loc.get("periods",[])}
    pairs=[]
    for p in pit.get("adjacent_pairs",[]):
        key=p["start"],p["end"]
        a,b=(by.get(d,{}) for d in key)
        prior=periods.get(key,{})
        r={"start":key[0],"end":key[1],"status":"INCOMPLETE_PAIR"}
        pairs.append(r)
        if p.get("status")!="OK" or any(x.get("status")!="RECONCILED_RESEARCH_ONLY" for x in (a,b)) or prior.get("residual_twd") is None:
            continue
        before=prior["residual_twd"]
        expected=b["baseline_gap_twd"]-a["baseline_gap_twd"]
        components={k:b["effects"][k]-a["effects"][k] for k in a["effects"]}
        components.update(cash_difference_twd=b["cash_difference_twd"]-a["cash_difference_twd"],
                          rounding_twd=b["rounding_twd"]-a["rounding_twd"])
        err=before-math.fsum(components.values())
        r.update(status="RECONCILED_RESEARCH_ONLY" if abs(err)<=TOL and abs(before-expected)<=TOL else "IDENTITY_FAIL",
                 baseline_residual_twd=before,endpoint_residual_twd=expected,components_twd=components,
                 identity_error_twd=err,pit_asset_pnl_twd=p["asset_pnl_twd"],
                 pit_actual_pnl_twd=p["actual_pnl_twd"])
        if r["status"]=="RECONCILED_RESEARCH_ONLY" and all(x.get("replay_status")=="ALIGNED_RESEARCH_ONLY" for x in (a,b)):
            after=b["aligned_gap_twd"]-a["aligned_gap_twd"]
            shift=b["alignment_effect_twd"]-a["alignment_effect_twd"]
            limit=max(10.,float(nav[pd.Timestamp(key[0])])*.001)
            r["replay"]={"status":"SAME_CAPTURE_DATES_RESEARCH_ONLY","before_residual_twd":before,
                         "after_residual_twd":after,"alignment_effect_twd":shift,
                         "identity_error_twd":before-after-shift,"materiality_twd":limit,
                         "before_material":abs(before)>limit,"after_material":abs(after)>limit,
                         "absolute_residual_reduction_twd":abs(before)-abs(after),
                         "diagnosis":"DATE_ALIGNMENT_REDUCES_RESIDUAL" if abs(after)<abs(before)-TOL else
                         "DATE_ALIGNMENT_WORSENS_RESIDUAL" if abs(after)>abs(before)+TOL else "NO_MATERIAL_CHANGE"}
    return {"version":"v4.9.4",**FLAGS,"status":"RESEARCH_ONLY" if endpoints else "UNAVAILABLE",
            "endpoint_count":len(endpoints),"comparable_endpoints":sum(r["status"]=="RECONCILED_RESEARCH_ONLY" for r in endpoints),
            "pairs":pairs,"endpoints":endpoints,
            "notes":["Historical gap = recorded NAV minus same-date historical valuation; effects use captured minus historical sign.",
                     "Exact-date replay uses current vendor history, not independently verified historical quotes. Quantity basis mismatch is unallocated.",
                     "Before/after uses the same observed pair and unchanged materiality threshold. No quality-gate promotion or ledger/NAV writes."]}
