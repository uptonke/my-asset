"""v4.5.1–3: read-only accounting bridges, external flows and trade diagnostics."""
import math
from collections import defaultdict
import numpy as np
import pandas as pd
from performance_actual_reconciliation import dietz
from performance_brinson_historical import active_link
from performance_active_risk import risk_stats
from performance_cashflow import classify
from performance_coverage import quote
from performance_calendar import required_session

TOL=.02
PP_TOL=1e-6
BRIDGE_KEYS=("bridge_endpoint_gap","bridge_denominator","bridge_linking_method")

def ds(d):return str(pd.Timestamp(d).date())

def bridge_detail(bf,nav,tx):
    a,b=pd.Timestamp(bf["start"]),pd.Timestamp(bf["end"])
    r=dietz(nav,tx,a,b)
    D=r["denominator_twd"];E=r["external_flow_twd"]
    g0=float(bf["start_nav_gap_twd"]);g1=float(bf["end_nav_gap_twd"])
    m0=nav[a]-g0;m1=nav[b]-g1
    M=D-g0
    if min(D,M,m0,m1)<=0 or not all(math.isfinite(v) for v in (D,M,g0,g1,m0,m1)):
        raise ValueError("Invalid reconstructed or actual capital base")
    pnl=m1-m0-E
    mr=pnl/M
    linked=float(bf["reconstructed_return_pct"])/100
    actual=r["dietz_return_pct"]/100
    effects=dict(zip(BRIDGE_KEYS,[(g1-g0)/D*100,pnl*(1/D-1/M)*100,(mr-linked)*100]))
    expected=float(bf["effects_pp"]["nav_bridge"])
    error=math.fsum(effects.values())-expected
    if abs(actual*100-float(bf["portfolio_return_pct"]))>PP_TOL or abs(error)>PP_TOL:
        raise ValueError("Bridge identity mismatch")
    return {"status":"RECONCILED_RESEARCH_ONLY","start_gap_twd":g0,"end_gap_twd":g1,
            "gap_change_twd":g1-g0,"actual_denominator_twd":D,"model_denominator_twd":M,
            "model_pnl_twd":pnl,"model_dietz_pct":mr*100,"reconstructed_linked_pct":linked*100,
            "actual_dietz_pct":actual*100,"nav_bridge_pp":expected,"components_pp":effects,"identity_error_pp":error}

def bridge_report(governance,active):
    out={"version":"v4.5.1","status":"RESEARCH_ONLY","execution_permission":False,
         "notes":["Exact algebraic split of existing BF NAV bridge, not causal source attribution. Endpoint gap includes differences in recorded NAV, marks and implied cash. Model denominator differs by opening gap. Linking-method term includes the original BF event-date reconstruction conventions.",
                  "Use identical BF-matched seven-day weeks and Carino coefficients. If any bridge detail is unavailable, withhold split risk results rather than silently change sample. Signed TE contribution is not proportion of losses."]}
    for name in ("illustrative","approved"):
        lane=governance.get(name);ar=active.get(name)
        if lane is None or ar is None:continue
        rows=[r for r in lane.get("periods",[]) if r.get("bf_status")=="MATCHED_RESEARCH_ONLY"]
        by={(r["start"],r["end"]):r for r in rows}
        weekly=[r for r in ar.get("weekly_rows",[]) if r.get("bf_status")=="MATCHED_RESEARCH_ONLY"]
        section={"status":"INCOMPLETE_SPLIT","matched_periods":len(rows),"complete_periods":sum(r.get("bridge_detail",{}).get("status")=="RECONCILED_RESEARCH_ONLY" for r in rows),
                 "original_bf_weeks":len(weekly),"weekly_rows":[],"periods":[{"start":r["start"],"end":r["end"],**r.get("bridge_detail",{"status":"UNAVAILABLE"})} for r in rows]}
        for w in weekly:
            rr=sorted([r for (a,b),r in by.items() if w["start"]<=a and b<=w["end"]],key=lambda r:r["start"])
            try:
                if not rr or len(rr)!=w["subperiod_count"] or rr[0]["start"]!=w["start"] or rr[-1]["end"]!=w["end"] or any(x["end"]!=y["start"] for x,y in zip(rr[:-1],rr[1:])):
                    raise ValueError("Incomplete weekly source intervals")
                keys=sorted(set(w["bf_effects_pp"])-{"nav_bridge"})+list(BRIDGE_KEYS)
                vectors=[]
                for r in rr:
                    c={**r["bf_effects_pp"],**r["bridge_detail"]["components_pp"]}
                    vectors.append([c[k]/100 for k in keys])
                P,B,linked=active_link([r["portfolio_return_pct"]/100 for r in rr],[r["benchmark_return_pct"]/100 for r in rr],vectors)
                effects=dict(zip(keys,(float(x*100) for x in linked)))
                error=math.fsum(effects[k] for k in BRIDGE_KEYS)-w["bf_effects_pp"]["nav_bridge"]
                if abs(error)>PP_TOL or abs((P-B)*100-w["active_return_pp"])>PP_TOL or any(abs(effects[k]-v)>PP_TOL for k,v in w["bf_effects_pp"].items() if k!="nav_bridge"):
                    raise ValueError("Weekly split does not match original BF")
                section["weekly_rows"].append({**w,"bf_effects_pp":effects,"bridge_split_error_pp":error})
            except Exception as exc:
                section.setdefault("unavailable_weeks",[]).append({"start":w["start"],"end":w["end"],"reason":str(exc)[:160]})
        ww=section["weekly_rows"]
        section["complete_weeks"]=len(ww)
        if len(ww)==len(weekly) and ww:
            stats=risk_stats(ww,True);section["risk"]=stats
            old=ar.get("bf_matched",{})
            if stats.get("status")=="RESEARCH_ONLY" and old.get("status")=="RESEARCH_ONLY":
                previous=next((c["tracking_error_contribution_pp"] for c in old["contributions"] if c["effect"]=="nav_bridge"),None)
                new=math.fsum(c["tracking_error_contribution_pp"] for c in stats["contributions"] if c["effect"] in BRIDGE_KEYS)
                error=new-previous if previous is not None else None
                section["bridge_te_identity_error_pp"]=error
                if error is None or abs(error)>PP_TOL or abs(stats["tracking_error_annual_pct"]-old["tracking_error_annual_pct"])>PP_TOL:
                    section["status"]="IDENTITY_FAIL";section.pop("risk",None)
                else:section["status"]="RESEARCH_ONLY"
            else:section["status"]=stats["status"]
            # Arithmetic means, not compounded returns or causal allocation skill.
            grouped=defaultdict(float)
            for w in ww:
                for k,v in w["bf_effects_pp"].items():
                    grouped[k.split(":",1)[1] if ":" in k else k]+=v/len(ww)
            section["mean_weekly_effects_pp"]=dict(grouped)
        section["largest_bridge_periods"]=sorted([r for r in section["periods"] if r.get("nav_bridge_pp") is not None],key=lambda r:abs(r["nav_bridge_pp"]),reverse=True)[:15]
        out[name]=section
    if not any(k in out for k in ("illustrative","approved")):out["status"]="UNAVAILABLE"
    return out

def cashflow_window(nav,tx,categories,w,returns):
    a,b=pd.Timestamp(w["start"]),pd.Timestamp(w["end"])
    r=dietz(nav,tx,a,b);D=r["denominator_twd"]
    events=[x for x in tx if a<x["date"]<=b]
    opening=math.fsum(x["flow"] for x in tx if x["date"]<=a)
    closing=math.fsum(x["flow"] for x in tx if x["date"]<=b)
    sums=defaultdict(float);counts=defaultdict(int);details=[]
    for x in events:
        k,_,status=classify(x,categories)
        sums[k]+=x["flow"];counts[k]+=1
        if x["type"] in ("deposit","withdraw") or x["type"] not in ("buy","sell"):
            weight=(b-x["date"]).days/(b-a).days if x["type"] in ("deposit","withdraw") else None
            details.append({"date":ds(x["date"]),"kind":k,"status":status,"flow_twd":x["flow"],
                            "external_time_weight":weight,"weighted_external_twd":x["flow"]*weight if weight is not None else None})
    other=math.fsum(v for k,v in sums.items() if k not in ("deposit","withdraw","buy","sell"))
    change_error=closing-opening-math.fsum(sums.values())
    pnl_error=w["actual_pnl_twd"]-w["asset_pnl_twd"]-other-w["unexplained_twd"]
    if max(abs(change_error),abs(pnl_error),abs(other-w["explicit_other_cashflow_twd"]),abs(r["actual_pnl_twd"]-w["actual_pnl_twd"]))>TOL:
        raise ValueError("Cash flow identity failed")
    return {"start":w["start"],"end":w["end"],"status":"LEDGER_IMPLIED_RESEARCH_ONLY",
            "opening_cash_twd":opening,"closing_cash_twd":closing,"cash_change_twd":closing-opening,
            "gross_deposits_twd":sums.get("deposit",0.),"gross_withdrawals_twd":-sums.get("withdraw",0.),
            "net_external_twd":r["external_flow_twd"],"weighted_external_twd":r["weighted_external_flow_twd"],
            "dietz_denominator_twd":D,"actual_pnl_twd":r["actual_pnl_twd"],"asset_pnl_twd":w["asset_pnl_twd"],
            "other_cashflow_twd":other,"unexplained_twd":w["unexplained_twd"],"totals_twd":dict(sums),"counts":dict(counts),
            "single_dietz_pct":r["dietz_return_pct"],"linked_dietz_pct":returns.get("linked_dietz_pct"),
            "linked_minus_single_pp":returns.get("linked_minus_single_pp"),
            "other_dietz_pp":{k:v/D*100 for k,v in sums.items() if k not in ("deposit","withdraw","buy","sell")} if D>0 else {},
            "external_pnl_contribution_twd":0.,"cash_identity_error_twd":change_error,"pnl_identity_error_twd":pnl_error,"events":details}

def cashflow_report(nav,tx,categories,pnl,reconciliation):
    out={"version":"v4.5.2","status":"RESEARCH_ONLY","execution_permission":False,"windows":{},
         "notes":["Opening/closing cash = cumulative ledger flows, not independently verified bank balances. Deposits/withdrawals excluded from investment P&L; weighted flows change Dietz denominator, not a gain/loss.",
                  "Separate explicit interest, fees, taxes and unclassified flows using existing taxonomy; embedded costs stay in trade cash. Legacy dividend metadata remains unclassified, no inferred security dividends.",
                  "Linked minus single Dietz is a method sensitivity, not a causal cash timing effect. No synthetic cash return or invented external-flow counterfactual."]}
    ret=reconciliation.get("returns",{}).get("windows",{})
    for k,w in pnl.items():
        try:out["windows"][k]=cashflow_window(nav,tx,categories,w,ret.get(k,{}))
        except Exception as e:out["windows"][k]={"status":"UNAVAILABLE","reason":str(e)[:160]}
    return out

def legacy_trade_mark(t,d,market,close):
    m=market["assets"][t]
    if t in market.get("quarantined",{}) or m.get("error") or m.get("splits") is None or any(s>d for s in m["splits"]):
        raise ValueError("Unverified trade mark or share basis")
    p=close(m["price"],d);fx=close(market["fx"],d) if m["foreign"] else 1.
    return p*fx,ds(m["price"].loc[:d].index[-1]),ds(market["fx"].loc[:d].index[-1]) if m["foreign"] else None

def strict_direction_mark(t,d,market,exact=False):
    m=market["assets"][t]
    if m.get("fund") or m.get("calendar") is None and m.get("bucket")!="crypto":
        raise ValueError("Fund NAV or instrument timing unverified")
    cal=m.get("calendar")
    px=m["price"]
    if exact and (d not in px.index or cal and required_session(cal,d)!=d):
        raise ValueError("No exact trade-session price")
    p=quote(px,d,7 if cal else 0,t,m.get("source","unknown"),calendar=cal)
    fx=quote(market["fx"],d,4,"USD/TWD","portfolio FX","FX") if m["foreign"] else 1.
    return p*fx,ds(px.loc[:d].index[-1]),ds(market["fx"].loc[:d].index[-1]) if m["foreign"] else None

def trade_report(nav,tx,market,pnl,close):
    start,end=min(nav),max(nav)
    out={"version":"v4.5.3","status":"RESEARCH_ONLY","execution_permission":False,"events":[],"windows":{},
         "notes":["Execution vs close uses same legacy marks and normalized share basis as Actual P&L: signed trade cash plus signed quantity times TWD close. Includes intraday move, fees, taxes, FX and fund pricing/settlement differences; not pure slippage.",
                  "7/28 calendar-day directional diagnostic: signed return from exact trade-session close to calendar-valid endpoint, price-only in TWD; no post-NAV marks, no fund/subscription or unknown-session trade scores. Buy positive if price rises; sell positive if price falls. Not realized profit, cash alternative, alpha, or causal timing skill.",
                  "Events may overlap and later trades may reverse exposure. Do not sum forward hypothetical gains or combine with actual P&L. Report coverage, medians and positive fraction only; no statistical skill claim."]}
    for i,x in enumerate(tx):
        d=x["date"];t=x["ticker"]
        if x["type"] not in ("buy","sell") or not start<d<=end:continue
        row={"event_index":i,"date":ds(d),"ticker":t,"side":x["type"],"shares":x["qty"],"cashflow_twd":x["flow"],"horizons":{}}
        try:
            v,pdate,fdate=legacy_trade_mark(t,d,market,close)
            row.update(status="MARKED_LEGACY_BASIS",marked_notional_twd=abs(x["qty"])*v,
                       execution_vs_close_twd=x["flow"]+x["qty"]*v,quote_date=pdate,fx_quote_date=fdate)
        except Exception as exc:row.update(status="UNAVAILABLE",reason=str(exc)[:160])
        for n in (7,28):
            b=d+pd.Timedelta(days=n);h={"end":ds(b),"status":"UNAVAILABLE"}
            if b>end:h["status"]="NOT_MATURED"
            else:
                try:
                    if row["status"]!="MARKED_LEGACY_BASIS" or x.get("subscription"):raise ValueError("Trade basis or subscription timing unverified")
                    v0,_,_=strict_direction_mark(t,d,market,True);v1,mark,fx= strict_direction_mark(t,b,market)
                    direction=1 if x["type"]=="buy" else -1
                    h.update(status="RESEARCH_ONLY",directional_return_pct=direction*(v1/v0-1)*100,quote_date=mark,fx_quote_date=fx)
                except Exception as exc:h["reason"]=str(exc)[:160]
            row["horizons"][str(n)]=h
        out["events"].append(row)
    for k,w in pnl.items():
        rr=[r for r in out["events"] if w["start"]<r["date"]<=w["end"]]
        marked=[r for r in rr if r["status"]=="MARKED_LEGACY_BASIS"]
        by=defaultdict(float)
        for r in marked:by[r["ticker"]]+=r["execution_vs_close_twd"]
        reference={r["ticker"]:r["execution_vs_close_twd"] for r in w["rows"] if r.get("execution_vs_close_twd") is not None}
        complete_tickers={t for t in reference if all(r["status"]=="MARKED_LEGACY_BASIS" for r in rr if r["ticker"]==t)}
        errors={t:by.get(t,0.)-reference[t] for t in sorted(complete_tickers)}
        excluded=[r for r in rr if r["ticker"] not in complete_tickers]
        stats={"start":w["start"],"end":w["end"],"status":"RECONCILED_RESEARCH_ONLY" if not excluded else "PARTIAL_RESEARCH_ONLY",
               "trade_count":len(rr),"marked_count":len(marked),"reconciled_trade_count":len(rr)-len(excluded),
               "gross_trade_cash_twd":math.fsum(abs(r["cashflow_twd"]) for r in rr),
               "marked_execution_twd":math.fsum(r["execution_vs_close_twd"] for r in marked),
               "comparable_execution_twd":math.fsum(by.get(t,0.) for t in complete_tickers),
               "reported_comparable_execution_twd":math.fsum(reference[t] for t in complete_tickers),
               "reported_total_execution_twd":w["execution_vs_close_twd"],"ticker_errors_twd":errors,
               "max_abs_identity_error_twd":max((abs(e) for e in errors.values()),default=0.),
               "excluded_trade_count":len(excluded),"horizons":{}}
        if stats["max_abs_identity_error_twd"]>TOL:stats["status"]="IDENTITY_FAIL"
        for n in ("7","28"):
            for side in ("buy","sell","all"):
                eligible=[r for r in rr if side=="all" or r["side"]==side]
                # Keep each forward window wholly inside the reported period.
                valid=[r["horizons"][n]["directional_return_pct"] for r in eligible if r["horizons"][n]["end"]<=w["end"] and r["horizons"][n]["status"]=="RESEARCH_ONLY"]
                matured=sum(r["horizons"][n]["end"]<=w["end"] for r in eligible)
                stats["horizons"][n+":"+side]={"events":len(eligible),"matured_in_window":matured,"valid":len(valid),
                    "median_directional_pct":float(np.median(valid)) if valid else None,
                    "positive_pct":sum(v>0 for v in valid)/len(valid)*100 if valid else None}
        out["windows"][k]=stats
    out["largest_marked_execution"]=sorted([r for r in out["events"] if r.get("execution_vs_close_twd") is not None],key=lambda r:abs(r["execution_vs_close_twd"]),reverse=True)[:15]
    return out
