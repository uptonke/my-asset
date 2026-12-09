"""Actual portfolio v4.1.1–4, read-only recorded NAV and ledger diagnostics."""
from collections import defaultdict
import math
import numpy as np
import pandas as pd
from scipy.optimize import brentq

TOL=.02
EXT={"deposit","withdraw"}
EPS=1e-8

def date_str(d):return str(pd.Timestamp(d).date())

def external(tx,a,b):
    return [x for x in tx if a<x["date"]<=b and x["type"] in EXT and x["flow"]!=0]

def dietz(nav,tx,a,b):
    events=external(tx,a,b)
    days=(b-a).days
    flow=math.fsum(x["flow"] for x in events)
    weighted=math.fsum(x["flow"]*(b-x["date"]).days/days for x in events)
    den=nav[a]+weighted
    profit=nav[b]-nav[a]-flow
    r=profit/den if den>0 else None
    if r is not None and (not math.isfinite(r) or r<=-1):r=None
    return {"start":date_str(a),"end":date_str(b),"days":days,"external_flow_count":len(events),
        "external_flow_twd":flow,"weighted_external_flow_twd":weighted,"denominator_twd":den,
        "actual_pnl_twd":profit,"dietz_return_pct":r*100 if r is not None else None,
        "status":"OK" if r is not None else "INVALID_DIETZ"}

def endpoint(nav,tx,categories,market,d,close,*,valuation_date=None):
    # Replicate legacy same-date-or-earlier valuation basis, not stricter
    # completed-session risk marks. Cash is a ledger-implied balance only.
    mark_date=d if valuation_date is None else valuation_date
    if mark_date>d:raise ValueError("Future valuation date")
    cash=math.fsum(x["flow"] for x in tx if x["date"]<=d)
    holdings=[];missing=[]
    for t in sorted(categories):
        q=math.fsum(x["qty"] for x in tx if x["ticker"]==t and x["date"]<=d)
        if abs(q)<EPS:continue
        try:
            m=market["assets"][t]
            if q<0 or t in market.get("quarantined",{}) or m.get("error"):
                raise ValueError("Unverified inventory or source")
            if m.get("splits") is None or any(x>d for x in m["splits"]):
                raise ValueError("Unverified split basis")
            px=m["price"];p=close(px,mark_date);fx=close(market["fx"],mark_date) if m["foreign"] else 1.
            mv=q*p*fx
            if not math.isfinite(mv) or mv<=0:raise ValueError("Invalid valuation")
            holdings.append({"ticker":t,"shares":q,"market_value_twd":mv,"native_price":p,
                "fx_to_twd":fx,"quote_date":date_str(px.loc[:mark_date].index[-1]),
                "fx_quote_date":date_str(market["fx"].loc[:mark_date].index[-1]) if m["foreign"] else None,
                "source":m.get("source")})
        except Exception as exc:missing.append({"ticker":t,"reason":str(exc)[:160]})
    mv=math.fsum(h["market_value_twd"] for h in holdings)
    model=mv+cash
    return {"date":date_str(d),"recorded_nav_twd":nav[d],"known_assets_twd":mv,
        "ledger_implied_cash_twd":cash,"known_model_nav_twd":model,
        "nav_minus_known_model_twd":nav[d]-model,
        "complete_endpoint_gap_twd":nav[d]-model if not missing else None,
        "status":"PARTIAL" if missing else "RECONSTRUCTED","missing":missing,"holdings":holdings}

def residual_report(nav,tx,categories,market,pnl,window_pnl,close,captured):
    dates=sorted(nav)
    ep={date_str(d):endpoint(nav,tx,categories,market,d,close) for d in dates}
    # Compare original capture marks only where share count/holding set agrees.
    # A prior-day capture can differ from a same-date reconstruction without
    # either being wrong. Do not rewrite either valuation.
    for key,e in ep.items():
        c=captured.get(key)
        if c:
            hs={h["ticker"]:h for h in e["holdings"]}
            ch=c["holdings"]
            if not e["missing"] and set(hs)==set(ch) and all(abs(hs[t]["shares"]-float(ch[t]["shares"]))<=1e-5 for t in hs):
                e["captured_comparison"]={"capture_mode":c.get("capture_mode"),"capture_cutoff":c.get("cutoff_date"),
                    "captured_nav_twd":c["nav"],"reconstruction_minus_capture_twd":e["known_model_nav_twd"]-c["nav"],
                    "holdings_differences":[{"ticker":t,"reconstruction_minus_capture_twd":hs[t]["market_value_twd"]-float(ch[t]["market_value_twd"]),
                        "reconstructed_quote_date":hs[t]["quote_date"],"captured_quote_date":ch[t].get("quote_as_of")} for t in sorted(hs)],
                    "cash_difference_twd":e["ledger_implied_cash_twd"]-c["cash_twd"]}
            else:e["captured_comparison"]={"status":"INCOMPARABLE_HOLDING_BASIS"}
    rows=[];segments=[];current=[]
    def flush():
        if current:
            segments.append({"start":current[0]["start"],"end":current[-1]["end"],"intervals":len(current),
                "residual_twd":math.fsum(r["residual_twd"] for r in current)})
            current.clear()
    for a,b in zip(dates[:-1],dates[1:]):
        s,e=date_str(a),date_str(b)
        try:
            w=window_pnl(nav,tx,categories,market,a,b)
            gap0,gap1=ep[s]["complete_endpoint_gap_twd"],ep[e]["complete_endpoint_gap_twd"]
            full=not w["missing"] and gap0 is not None and gap1 is not None
            res=w["unexplained_twd"]
            err=res-(gap1-gap0) if full else None
            status="PARTIAL" if not full else "IDENTITY_FAIL" if abs(err)>TOL else "REVIEW_REQUIRED" if abs(res)>max(10,nav[a]*.001) else "RECONSTRUCTED"
            r={"start":s,"end":e,"status":status,"actual_pnl_twd":w["actual_pnl_twd"],
                "asset_pnl_twd":w["asset_pnl_twd"],"other_cashflow_twd":w["explicit_other_cashflow_twd"],
                "residual_twd":res,"abs_residual_pct_opening_nav":abs(res)/nav[a]*100,
                "opening_gap_twd":gap0,"closing_gap_twd":gap1,"endpoint_bridge_error_twd":err,
                "missing":w["missing"],"endpoint_only_tickers":w["partial_decomposition"]}
            if full and abs(err)<=TOL:
                current.append(r);r["segment_cumulative_residual_twd"]=math.fsum(x["residual_twd"] for x in current)
            else:flush()
        except Exception as exc:
            flush();r={"start":s,"end":e,"status":"UNAVAILABLE","reason":str(exc)[:160]}
        rows.append(r)
    flush()
    windows={}
    for k,w in pnl.items():
        s,e=w["start"],w["end"]
        rr=[r for r in rows if s<=r["start"] and r["end"]<=e]
        valid=bool(rr) and rr[0]["start"]==s and rr[-1]["end"]==e and all(r["status"] in ("RECONSTRUCTED","REVIEW_REQUIRED") for r in rr) and not w["missing"]
        residual_sum=math.fsum(r["residual_twd"] for r in rr) if valid else None
        err=w["unexplained_twd"]-residual_sum if valid else None
        windows[k]={"start":s,"end":e,"status":"INCOMPLETE" if not valid else "NONADDITIVE_RECONSTRUCTION" if abs(err)>TOL else "RECONCILED",
            "direct_residual_twd":w["unexplained_twd"],"adjacent_residual_twd":residual_sum,"difference_twd":err,
            "interval_count":len(rr),"complete_intervals":sum(r["status"] in ("RECONSTRUCTED","REVIEW_REQUIRED") for r in rr)}
    # Specifically localize the historical 12M vs YTD discrepancy without
    # assuming subtraction of independently reconstructed windows is additive.
    contrast=None
    if "12M" in pnl and "YTD" in pnl:
        x,y=pnl["12M"],pnl["YTD"]
        if x["end"]==y["end"] and x["start"]<y["start"]:
            a,b=pd.Timestamp(x["start"]),pd.Timestamp(y["start"])
            w=window_pnl(nav,tx,categories,market,a,b)
            difference=x["unexplained_twd"]-y["unexplained_twd"]
            comparable=not (x["missing"] or y["missing"] or w["missing"])
            contrast={"start":x["start"],"end":y["start"],"window_residual_difference_twd":difference,
                "direct_subperiod_residual_twd":w["unexplained_twd"],"nonadditivity_twd":difference-w["unexplained_twd"] if comparable else None,
                "status":"COMPLETE_RECONSTRUCTION" if comparable else "PARTIAL","missing":w["missing"]}
    ranked=sorted([r for r in rows if r.get("residual_twd") is not None],key=lambda r:abs(r["residual_twd"]),reverse=True)
    return {"status":"REVIEW_REQUIRED","intervals":len(rows),"complete_intervals":sum(r["status"] in ("RECONSTRUCTED","REVIEW_REQUIRED") for r in rows),
        "endpoints":list(ep.values()),"periods":rows,"segments":segments,"windows":windows,"largest_residuals":ranked[:15],
        "twelve_month_vs_ytd":contrast,
        "notes":["Legacy P&L same-date-or-earlier closes; not synchronized or independent broker marks. Endpoint gap uses recorded NAV minus known marked holdings and ledger-implied cash. Missing holdings make complete gap unavailable.",
                 "Residual is neither alpha nor a proven missing cash flow. Incomplete intervals break cumulative residual segments. Direct-versus-adjacent reconstruction differences remain explicit."]}

def investor_flows(nav,tx,a,b):
    cf=defaultdict(float);cf[a]-=nav[a];cf[b]+=nav[b]
    for x in external(tx,a,b):cf[x["date"]]-=x["flow"]
    return [(d,v) for d,v in sorted(cf.items()) if v!=0]

def xirr(nav,tx,a,b):
    cf=investor_flows(nav,tx,a,b)
    vals=np.array([v for _,v in cf],dtype=float)
    times=np.array([(d-a).days/365 for d,_ in cf],dtype=float)
    signs=np.sign(vals);changes=int(np.count_nonzero(signs[1:]!=signs[:-1]))
    out={"status":"UNAVAILABLE","annualized_pct":None,"period_equivalent_pct":None,"xnpv_residual_twd":None,
         "cashflow_dates":len(cf),"sign_changes":changes,"day_count":"ACT/365","shorter_than_year":(b-a).days<365,
         "search_log_rate_bounds":[-math.log(1e6),math.log(1e6)]}
    if changes==0:out["status"]="NO_SIGN_CHANGE";return out
    scale=max(abs(vals))
    def stable(log_rate):
        z=-times*log_rate
        return float(np.sum((vals/scale)*np.exp(z-z.max())))
    lo,hi=out["search_log_rate_bounds"]
    # One sign variation implies at most one positive discount-factor root.
    # Multiple sign variations may have several or tangent roots: do not
    # present any scanned candidate as a unique certified MWR.
    if changes==1:
        grid=[lo,hi]
    else:grid=np.linspace(lo,hi,1025)
    roots=[]
    for l,h in zip(grid[:-1],grid[1:]):
        fl,fh=stable(l),stable(h)
        if fl==0:roots.append(float(l))
        if fl*fh<0:roots.append(float(brentq(stable,l,h,xtol=1e-13)))
        if fh==0:roots.append(float(h))
    roots=sorted(roots)
    roots=[r for i,r in enumerate(roots) if i==0 or abs(r-roots[i-1])>1e-9]
    out["candidate_annualized_pct"]=[math.expm1(r)*100 for r in roots]
    if changes!=1:
        out["status"]="AMBIGUOUS_SIGN_PATTERN";return out
    if len(roots)!=1:
        out["status"]="NO_ROOT_IN_SEARCH_RANGE";return out
    r=roots[0]
    try:res=math.fsum(float(v)*math.exp(-float(t)*r) for v,t in zip(vals,times))
    except OverflowError:out["status"]="NUMERICALLY_UNSTABLE";return out
    if not math.isfinite(res) or abs(res)>TOL:
        out["status"]="XNPV_RESIDUAL_TOO_LARGE";return out
    out.update(status="UNIQUE_ROOT_ON_RECORDED_CASHFLOWS",annualized_pct=math.expm1(r)*100,
               period_equivalent_pct=math.expm1(r*(b-a).days/365)*100,xnpv_residual_twd=res)
    return out

def return_report(nav,tx,pnl):
    dates=sorted(nav)
    periods=[dietz(nav,tx,a,b) for a,b in zip(dates[:-1],dates[1:])]
    windows={}
    for k,w in pnl.items():
        a,b=pd.Timestamp(w["start"]),pd.Timestamp(w["end"])
        rr=[r for r in periods if w["start"]<=r["start"] and r["end"]<=w["end"]]
        valid=bool(rr) and rr[0]["start"]==w["start"] and rr[-1]["end"]==w["end"] and all(r["status"]=="OK" for r in rr)
        linked=math.expm1(math.fsum(math.log1p(r["dietz_return_pct"]/100) for r in rr))*100 if valid else None
        flow_count=len(external(tx,a,b))
        # Date-only ledger + NAV cannot prove valuation immediately before
        # each flow; even a same-calendar-date NAV does not prove timing.
        twr={"status":"FLOW_FREE_RECORDED_NAV_RETURN" if not flow_count else "FLOW_TIMING_UNVERIFIED",
             "return_pct":(nav[b]/nav[a]-1)*100 if not flow_count else None,
             "external_flow_count":flow_count,"broker_certified":False}
        single=dietz(nav,tx,a,b)["dietz_return_pct"]
        orig=w.get("dietz_return_pct")
        windows[k]={"start":w["start"],"end":w["end"],"days":(b-a).days,
            "status":"OK_RECORDED_NAV" if valid else "INCOMPLETE_DIETZ","intervals":len(rr),
            "valid_intervals":sum(r["status"]=="OK" for r in rr),"max_interval_days":max((r["days"] for r in rr),default=None),
            "single_dietz_pct":single,"legacy_dietz_difference_pp":single-orig if single is not None and orig is not None else None,
            "linked_dietz_pct":linked,"linked_minus_single_pp":linked-single if linked is not None and single is not None else None,
            "flow_free_twr":twr,"mwr":xirr(nav,tx,a,b)}
    return {"status":"RECORDED_NAV_ONLY","periods":periods,"windows":windows,
        "notes":["Geometrically linked adjacent Modified Dietz approximates TWR, not exact TWR for flow-bearing intervals. No gap imputation or dropping invalid intervals; irregular NAV spacing disclosed.",
                 "No external flow gives exact arithmetic return on recorded endpoint NAV only. Exact flow-adjusted TWR requires verified valuations around flow times; current schema cannot establish this.",
                 "XIRR uses investor signs: initial NAV negative, external deposits negative, withdrawals positive, terminal NAV positive. Start-date flows excluded; end-date flows included. Same dates netted. ACT/365, not broker-certified.",
                 "Multiple sign changes do not prove multiple roots, but uniqueness is not certified; grid candidates may miss tangent roots or roots outside search range. Annualization under one year is mechanically extrapolated, not a forecast."]}

def capture_continuity(nav,pit):
    rows=pit.get("snapshots",[]);by={r["date"]:r for r in rows}
    valid=[r["date"] for r in rows if r.get("status")=="CAPTURED" and r.get("capture_mode")=="automated_completed_daily_marks" and r.get("quote_dates_verified") is True and not r.get("fallback_count")]
    valid=sorted(valid);vs=set(valid);pairs={(r["start"],r["end"]):r for r in pit.get("adjacent_pairs",[])}
    dates=[date_str(d) for d in sorted(nav)]
    expected=[];segments=[];run=[]
    def flush():
        if run:segments.append({"start":run[0],"end":run[-1],"snapshots":len(run),"pairs":len(run)-1});run.clear()
    if valid:
        # Existing scheduled capture is weekly Saturday Taipei. Audit only
        # from first valid capture through recorded NAV horizon, not backfill.
        for d in pd.date_range(valid[0],dates[-1],freq="W-SAT"):
            key=date_str(d);r=by.get(key)
            expected.append({"date":key,"status":"VALID_AUTOMATED" if key in vs else r.get("status","UNKNOWN") if r else "NO_RECORDED_NAV",
                             "reason":r.get("reason") if r else None})
    for d in dates:
        if d not in vs:flush();continue
        if run and ((pd.Timestamp(d)-pd.Timestamp(run[-1])).days>7 or pairs.get((run[-1],d),{}).get("status")!="OK"):flush()
        run.append(d)
    flush()
    return {"status":"CONTIGUOUS_CAPTURE_AVAILABLE" if any(s["pairs"] for s in segments) else "WAITING_ADJACENT_CAPTURE",
        "valid_automated_count":len(valid),"first_valid":valid[0] if valid else None,"latest_valid":valid[-1] if valid else None,
        "latest_recorded_nav":dates[-1],"expected_saturdays":expected,"missing_or_invalid_scheduled_count":sum(r["status"]!="VALID_AUTOMATED" for r in expected),
        "segments":segments,"latest_segment":segments[-1] if segments else None,
        "invalid_snapshots":[r for r in rows if r.get("status")=="INVALID"],
        "snapshot_status_counts":{k:sum(r.get("status")==k for r in rows) for k in ("CAPTURED","INVALID","LEGACY")},
        "adjacent_pair_diagnostics":[{k:r.get(k) for k in ("start","end","status","cash_bridge_twd","rounding_bridge_twd","identity_error_twd")} for r in pit.get("adjacent_pairs",[])],
        "notes":["Only observed valid automated captures, no historical backfill. Segments require adjacent recorded snapshots, pair OK and gap <=7 calendar days. Weekly Saturday schedule counted only from first valid capture through latest recorded NAV.",
                 "Automated capture checks recorded ledger and completed date marks, not independent bank cash or exact quote timestamps."]}

def build_reconciliation(nav,tx,adjusted,categories,market,pnl,pit,captured,window_pnl,close):
    out={"version":"v4.1.4","status":"REVIEW_REQUIRED","execution_permission":False,"formal_attribution_permission":False,
         "nav_as_of":date_str(max(nav))}
    # Share normalization must not alter cash flow or dates. Returns always
    # use raw ledger; asset residual uses the reconciled share basis.
    for key,fn in (("residual_localization",lambda:residual_report(nav,adjusted,categories,market,pnl,window_pnl,close,captured)),
                   ("returns",lambda:return_report(nav,tx,pnl)),("capture_continuity",lambda:capture_continuity(nav,pit))):
        try:out[key]=fn()
        except Exception as exc:out[key]={"status":"UNAVAILABLE","reason":str(exc)[:200]}
    return out
