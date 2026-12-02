"""v4.8 read-only production diagnostics. No history or transaction edits."""
import math
from collections import defaultdict
import numpy as np
import pandas as pd
from performance_coverage import asset_mark, prepare_subscriptions, CASH_TOLERANCE_TWD, quote
from performance_calendar import benchmark_calendar
from performance_benchmark_governance import policy_at
from performance_decision_attribution import strict_direction_mark

def ds(d):return str(pd.Timestamp(d).date())

def endpoint_diagnostics(nav, tx, market, captured, bridge):
    """Reconstruct the identical BF endpoint; split only with validated capture."""
    pending,errors=prepare_subscriptions(tx,market)
    market={**market,"subscriptions":pending,"subscription_errors":errors}
    expected=defaultdict(list)
    for r in bridge.get("illustrative",{}).get("periods",[]):
        if r.get("status")=="RECONCILED_RESEARCH_ONLY":
            expected[r["start"]].append(r["start_gap_twd"])
            expected[r["end"]].append(r["end_gap_twd"])
    rows=[]
    for d,actual in sorted(nav.items()):
        key=ds(d);q=defaultdict(float)
        prior=[x for x in tx if x["date"]<=d]
        cash=math.fsum(x["flow"] for x in prior)
        for x in prior:
            if x["qty"]:q[x["ticker"]]+=x["qty"]
        r={"date":key,"recorded_nav_twd":actual,"ledger_cash_twd":cash,"status":"UNAVAILABLE","holdings":[]}
        rows.append(r)
        try:
            if cash < -CASH_TOLERANCE_TWD:raise ValueError("Negative ledger cash")
            marks={}
            for t,n in sorted(q.items()):
                if abs(n)<1e-8:continue
                mv,proxy=asset_mark(t,n,d,market)
                m=market["assets"][t]
                px=m.get("price");fx=market.get("fx")
                marks[t]={"ticker":t,"model_shares":n,"model_mv_twd":mv,"subscription_proxy":proxy,
                          "model_price_date":None if proxy else ds(px.loc[:d].index[-1]),
                          "model_fx_date":ds(fx.loc[:d].index[-1]) if m.get("foreign") and not proxy else None,
                          "source":m.get("source"),"instrument_id":m.get("instrument_id")}
            reconstructed=math.fsum(z["model_mv_twd"] for z in marks.values())+max(0.,cash)
            gap=actual-reconstructed
            match=expected.get(key,[])
            err=max((abs(gap-v) for v in match),default=None)
            r.update(model_nav_twd=reconstructed,gap_twd=gap,gap_pct=100*gap/actual,bf_identity_error_twd=err,
                     status="BF_ENDPOINT_MATCH" if err is not None and err<=.02 else "BF_ENDPOINT_MISMATCH" if err is not None else "UNMATCHED_RECONSTRUCTION",
                     holdings=list(marks.values()))
            c=captured.get(key)
            if not c:
                r.update(capture_status="NO_VALID_CAPTURE",unallocated_gap_twd=gap)
                continue
            holdings=c["holdings"]
            # Captured shares may use a different split basis. Compare values, never infer price attribution.
            for t in sorted(set(marks)|set(holdings)):
                z=marks.get(t,{"ticker":t,"model_mv_twd":0.,"model_shares":0.})
                if t not in marks:r["holdings"].append(z)
                h=holdings.get(t,{})
                v=h.get("market_value_twd",0.)
                z.update(captured_mv_twd=v,captured_shares=h.get("shares",0.),
                         captured_source=h.get("price_source"),captured_quote_date=h.get("quote_as_of"),
                         captured_minus_model_twd=v-z["model_mv_twd"])
            cash_gap=max(0.,c["cash_twd"])-max(0.,cash)
            rounding=actual-c["nav"]
            residual=gap-math.fsum(z["captured_minus_model_twd"] for z in r["holdings"])-cash_gap-rounding
            r.update(capture_status="VALUE_COMPARISON_RESEARCH_ONLY" if abs(residual)<=.02 else "IDENTITY_FAIL",
                     capture_mode=c.get("capture_mode"),capture_cutoff=c.get("cutoff_date"),
                     cash_gap_twd=cash_gap,rounding_gap_twd=rounding,unallocated_gap_twd=residual)
        except Exception as e:r.update(status="UNAVAILABLE",reason=str(e)[:180])
    by={r["date"]:r for r in rows}
    changes=[]
    for a,b in zip(sorted(nav)[:-1],sorted(nav)[1:]):
        x,y=by[ds(a)],by[ds(b)]
        if x.get("gap_twd") is None or y.get("gap_twd") is None:continue
        changes.append({"start":ds(a),"end":ds(b),"gap_change_twd":y["gap_twd"]-x["gap_twd"],
                        "both_bf_matched":x["status"]==y["status"]=="BF_ENDPOINT_MATCH"})
    return {"version":"v4.8.1","status":"RESEARCH_ONLY","rows":rows,
            "largest_changes":sorted(changes,key=lambda r:abs(r["gap_change_twd"]),reverse=True)[:15],
            "notes":["Only validated recorded capture allows security-level value comparison. Legacy NAV residual remains unallocated. No cost fallback or inferred cause. BF mark dates may differ from automated capture cutoff."]}

def fund_diagnostics(trading,market):
    rows=[];nonfund=[]
    for e in trading.get("events",[]):
        m=market.get("assets",{}).get(e["ticker"],{})
        diff=e.get("execution_vs_close_twd")
        if not m.get("fund"):
            if diff is not None:nonfund.append(diff)
            continue
        cash=abs(e["cashflow_twd"]);qty=abs(e["shares"])
        mark=e.get("marked_notional_twd")
        implied=cash/qty if qty>0 else None
        nav=mark/qty if mark is not None and qty>0 else None
        deviation=(implied/nav-1)*100 if implied is not None and nav and nav>0 else None
        rows.append({"date":e["date"],"ticker":e["ticker"],"side":e["side"],"units":qty,"cash_twd":cash,
                     "implied_net_unit_price_twd":implied,"legacy_unit_nav_twd":nav,"legacy_quote_date":e.get("quote_date"),
                     "legacy_difference_twd":diff,"net_unit_price_difference_pct":deviation,
                     "instrument_id":m.get("instrument_id"),"source":m.get("source"),
                     "status":"UNAVAILABLE" if deviation is None else "REVIEW_REQUIRED" if abs(deviation)>5 else "UNVERIFIED_FUND_SETTLEMENT",
                     "required_evidence":["confirmed units","applicable valuation date and NAV","gross/net redemption or subscription cash","fees/tax","fund identity"]})
    return {"version":"v4.8.2","status":"RESEARCH_ONLY","events":sorted(rows,key=lambda r:abs(r["legacy_difference_twd"] or 0),reverse=True),
            "fund_legacy_difference_twd":math.fsum(r["legacy_difference_twd"] for r in rows if r["legacy_difference_twd"] is not None),
            "nonfund_legacy_difference_twd":math.fsum(nonfund),"nonfund_marked_count":len(nonfund),
            "notes":["5% is an engineering review flag, not an error or fee estimate. Cash per unit is net implied price, not confirmed NAV. No nearest-price fitting, automatic trade correction or exclusion from legacy P&L."]}


def fund_execution_gate(trading,market,categories,raw_tx,nav_as_of):
    """Separate legacy marks by instrument class; never rewrite accounting P&L."""
    from performance_market_data import FUND_CODES
    raw_tx=[x for x in raw_tx if x["date"]<=nav_as_of]
    def kind(t):
        m=market.get("assets",{}).get(t,{})
        cat=categories.get(t)
        if m.get("fund") is True or t in FUND_CODES or cat=="基金":
            return "UNVERIFIED_FUND_EXECUTION"
        if cat in ("台股","美股","加密貨幣") and not m.get("error") and m.get("instrument_id"):
            return "NONFUND_LEGACY"
        return "UNCLASSIFIED"
    def amount(e):
        v=e.get("execution_vs_close_twd")
        return float(v) if e.get("status")=="MARKED_LEGACY_BASIS" and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) else None
    def summarize(events):
        vals=[amount(e) for e in events if amount(e) is not None]
        return {"events":len(events),"marked":len(vals),"unmarked":len(events)-len(vals),
                "net_twd":math.fsum(vals) if vals else None,
                "gross_abs_difference_twd":math.fsum(abs(v) for v in vals) if vals else None,
                "marked_trade_cash_twd":math.fsum(abs(e["cashflow_twd"]) for e in events if amount(e) is not None) if vals else None}
    lanes=("UNVERIFIED_FUND_EXECUTION","NONFUND_LEGACY","UNCLASSIFIED")
    out={"version":"v4.8.5","status":"UNAVAILABLE","execution_permission":False,
         "windows":{},"fund_events":[],"closed_fund_cycles":[],"nav_as_of":ds(nav_as_of),
         "notes":["All fund marks lack confirmed settlement date/NAV, including small deviations. Non-fund legacy marks are not verified slippage. Unknown classifications are excluded from the non-fund lane.",
                  "Same (start,end] event window. Marked-event net differences may differ from original comparable or reported P&L amounts when coverage is incomplete. Missing marks are not zero. Gross absolute differences are not losses.",
                  "Closed fund cycles use recorded raw units and net trade cash only. No assumed opening lots, reinvested distributions, or standalone fees; not broker-certified realized P&L. Open or inconsistent cycles receive no profit estimate. No data edits."]}
    events=trading.get("events",[])
    for e in events:
        if kind(e["ticker"])==lanes[0]:
            out["fund_events"].append({"event_index":e.get("event_index"),"date":e["date"],"ticker":e["ticker"],
                "side":e["side"],"status":lanes[0],"legacy_mark_status":e.get("status"),
                "legacy_difference_twd":amount(e),"cash_twd":e["cashflow_twd"]})
    for k,w in trading.get("windows",{}).items():
        rr=[e for e in events if w["start"]<e["date"]<=w["end"]]
        original=summarize(rr)
        groups={name:summarize([e for e in rr if kind(e["ticker"])==name]) for name in lanes}
        legacy=w.get("marked_execution_twd")
        grouped_sum=math.fsum(z["net_twd"] for z in groups.values() if z["net_twd"] is not None)
        err=grouped_sum-(original["net_twd"] if original["net_twd"] is not None else 0.)
        old_err=grouped_sum-legacy if isinstance(legacy,(float,int)) and math.isfinite(legacy) else None
        valid=(abs(err)<=.02 and old_err is not None and abs(old_err)<=.02
               and len(rr)==w.get("trade_count") and original["marked"]==w.get("marked_count")
               and sum(z["events"] for z in groups.values())==len(rr)
               and sum(z["marked"] for z in groups.values())==original["marked"]
               and w.get("status")!="IDENTITY_FAIL")
        out["windows"][k]={"start":w["start"],"end":w["end"],
             "status":"IDENTITY_FAIL" if not valid else "NO_MARKED_EVENTS" if not original["marked"] else "PARTIAL_RESEARCH_ONLY" if original["unmarked"] or groups["UNCLASSIFIED"]["events"] else "RESEARCH_ONLY",
             "original_marked_events":original,"lanes":groups,
             "legacy_comparable_twd":w.get("comparable_execution_twd"),"legacy_reported_total_twd":w.get("reported_total_execution_twd"),
             "partition_error_twd":err,"legacy_marked_error_twd":old_err}
    # Use raw ledger quantities, never substitute model NAV for the cash basis.
    # Aggregate entire flat-to-flat cycles; same-day events retain ledger order.
    for t in sorted({x["ticker"] for x in raw_tx if x.get("qty") and kind(x["ticker"])==lanes[0]}):
        trades=sorted([x for x in raw_tx if x["ticker"]==t and x.get("qty")],key=lambda x:x["date"])
        q=0.;cycle=[];cycles=[];bad=False
        for x in trades:
            if x["type"] not in ("buy","sell") or (x["qty"]>0)!=(x["type"]=="buy"):
                bad=True;break
            q+=x["qty"];cycle.append(x)
            if q < -1e-7:
                bad=True;break
            if abs(q)<=1e-7:
                buy=-math.fsum(z["flow"] for z in cycle if z["type"]=="buy")
                sell=math.fsum(z["flow"] for z in cycle if z["type"]=="sell")
                if buy<=0 or sell<=0:
                    bad=True;break
                cycles.append({"ticker":t,"start":ds(cycle[0]["date"]),"end":ds(x["date"]),
                               "status":"LEDGER_CLOSED_CYCLE_RESEARCH_ONLY","buy_cash_twd":buy,"sell_cash_twd":sell,
                               "net_trade_cash_twd":sell-buy,"trade_count":len(cycle)})
                q=0.;cycle=[]
        if bad:
            out["closed_fund_cycles"].append({"ticker":t,"status":"UNVERIFIED_INVENTORY","net_trade_cash_twd":None})
        else:
            out["closed_fund_cycles"].extend(cycles)
            if cycle:out["closed_fund_cycles"].append({"ticker":t,"start":ds(cycle[0]["date"]),"status":"OPEN_CYCLE","net_trade_cash_twd":None})
    if out["windows"]:
        states={w["status"] for w in out["windows"].values()}
        out["status"]="IDENTITY_FAIL" if "IDENTITY_FAIL" in states else "RESEARCH_ONLY" if states=={"RESEARCH_ONLY"} else "PARTIAL_RESEARCH_ONLY" if states&{"RESEARCH_ONLY","PARTIAL_RESEARCH_ONLY"} else "NO_MARKED_EVENTS"
    return out

def quality_comparison(previous,current,nav,source_same=None,scope=None):
    old=(previous or {}).get("attribution_quality_gate")
    result={"version":"v4.8.3","status":"NO_PREVIOUS_REPORT","current":{k:current.get(k) for k in ("basis","eligible_intervals","expected_intervals","screen_pass_intervals","limits")},
            "current_scope":scope,"previous_generated_at":(previous or {}).get("generated_at"),"source_inputs_match":source_same,"transitions":[]}
    if not isinstance(old,dict):return result
    result["previous"]={k:old.get(k) for k in ("basis","eligible_intervals","expected_intervals","screen_pass_intervals","limits")}
    old_scope=(previous.get("production_diagnostics") or {}).get("quality_regression",{}).get("current_scope")
    comparable=source_same is True and old_scope is not None and old_scope==scope and old.get("basis")==current.get("basis") and old.get("limits")==current.get("limits")
    result.update(status="MATCHED_INPUT_SCOPE_COMPARISON" if comparable else "DESCRIPTIVE_ONLY_INPUT_OR_SCOPE_UNVERIFIED",previous_scope=old_scope)
    a={(r["start"],r["end"]):r for r in old.get("periods",[])}
    b={(r["start"],r["end"]):r for r in current.get("periods",[])}
    for k in sorted(set(a)|set(b)):
        x,y=a.get(k,{}),b.get(k,{})
        old_status=x.get("status","NOT_ELIGIBLE_OR_OUT_OF_SCOPE");new_status=y.get("status","NOT_ELIGIBLE_OR_OUT_OF_SCOPE")
        if old_status!=new_status or sorted(x.get("reasons",[]))!=sorted(y.get("reasons",[])):
            result["transitions"].append({"start":k[0],"end":k[1],"previous_status":old_status,"current_status":new_status,
                    "previous_reasons":x.get("reasons",[]),"current_reasons":y.get("reasons",[]),
                    "previous_gap_pct":x.get("max_nav_gap_pct"),"current_gap_pct":y.get("max_nav_gap_pct"),
                    "previous_bridge_pp":x.get("abs_nav_bridge_pp"),"current_bridge_pp":y.get("abs_nav_bridge_pp")})
    result["common_intervals"]=len(set(a)&set(b))
    return result

def benchmark_trade_diagnostics(trading,market,bmarket,governance,nav):
    """Signed security minus asset-class proxy, identical event dates, price-only."""
    # Shared benchmark market contains adjusted closes, not raw closes.
    # Use adjusted asset returns for ETF/stock only when verified, and BTC spot.
    # Thus both sides are distribution-adjusted proxies / spot, not original price-only direction.
    prices,fx=bmarket
    cfg=governance.get("illustrative_policy",{})
    rows=[]
    for e in trading.get("events",[]):
        m=market.get("assets",{}).get(e["ticker"],{})
        for n,h in e.get("horizons",{}).items():
            r={"ticker":e["ticker"],"date":e["date"],"side":e["side"],"days":int(n),"end":h["end"],"status":h["status"]}
            rows.append(r)
            if h["status"]!="RESEARCH_ONLY":continue
            try:
                a,b=pd.Timestamp(e["date"]),pd.Timestamp(h["end"])
                if b>max(nav):raise ValueError("After NAV cutoff")
                if m.get("fund"):raise ValueError("Fund settlement unavailable")
                g=m.get("bucket");cal=m.get("calendar")
                if g not in cfg.get("proxies",{}):raise ValueError("Unsupported proxy bucket")
                if g=="crypto":
                    asset=m.get("price");basis="SPOT"
                else:
                    if m.get("adjusted_status")!="PROVIDER_ADJUSTED_PROXY":raise ValueError("Asset adjusted close unavailable")
                    asset=m.get("adjusted_price");basis="PROVIDER_ADJUSTED_PROXY"
                    if cal is None:raise ValueError("Unknown asset calendar")
                if asset is None or a not in asset.index:raise ValueError("No exact asset start quote")
                start=quote(asset,a,7 if cal else 0,e["ticker"],basis,calendar=cal)
                end=quote(asset,b,7 if cal else 0,e["ticker"],basis,calendar=cal)
                if m.get("foreign"):
                    start*=quote(fx,a,4,"USD/TWD","shared FX","FX")
                    end*=quote(fx,b,4,"USD/TWD","shared FX","FX")
                proxy=prices.get(g);pc=benchmark_calendar(cfg,g)
                if pc is None and g!="crypto":raise ValueError("Unknown proxy calendar")
                p0,p1=(quote(proxy,d,7 if pc else 0,cfg["proxies"][g],"adjusted benchmark","BENCHMARK",pc) for d in (a,b))
                if cfg["currency"][g]=="USD":
                    p0*=quote(fx,a,4,"USD/TWD","shared FX","FX")
                    p1*=quote(fx,b,4,"USD/TWD","shared FX","FX")
                ar=(end/start-1)*100;br=(p1/p0-1)*100
                if not all(math.isfinite(v) for v in (ar,br)):raise ValueError("Nonfinite return")
                r.update(status="RESEARCH_ONLY",bucket=g,proxy=cfg["proxies"][g],asset_return_pct=ar,proxy_return_pct=br,
                         directional_excess_pp=(1 if e["side"]=="buy" else -1)*(ar-br),basis=basis)
            except Exception as exc:r.update(status="UNAVAILABLE",reason=str(exc)[:180])
    stats=[]
    for n in (7,28):
        for side in ("all","buy","sell"):
            rr=[r for r in rows if r["days"]==n and (side=="all" or r["side"]==side)]
            vals=[r["directional_excess_pp"] for r in rr if "directional_excess_pp" in r]
            stats.append({"days":n,"side":side,"events":len(rr),"matured":sum(r["status"]!="NOT_MATURED" for r in rr),
                          "valid":len(vals),"median_excess_pp":float(np.median(vals)) if vals else None,
                          "positive_pct":100*sum(v>0 for v in vals)/len(vals) if vals else None})
    return {"version":"v4.8.4","status":"RESEARCH_ONLY" if any(r["valid"] for r in stats) else "UNAVAILABLE",
            "stats":stats,"events":rows,"notes":["Asset-class illustrative proxy, not approved portfolio benchmark. Adjusted ETF/equity returns or crypto spot in TWD, not the legacy price-only series. Buy: asset minus proxy; sell: proxy minus asset. Overlap, timing and small sample preclude skill inference. No post-NAV data."]}
