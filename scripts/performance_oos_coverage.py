"""v3.9.4/6: dated eligibility and extended, matched adjusted-proxy research.

No imputed pre-listing or missing marks. Existing strict reports retained.
"""
from collections import Counter
import math
import numpy as np
import pandas as pd
from performance_coverage import CoverageIssue
from performance_calendar import required_session
from performance_portfolio_risk import mark,weekly_marks,CASH
from performance_oos_extensions import ledger_universe
from performance_oos_risk_budget import validate_oos,METHODS

# Verified TWSE listing dates, not inferred from a data provider's first quote.
# https://www.twse.com.tw/zh/ETFortune/hotetf/8a8216d697fc438f0198cfce647b0359
# https://www.twse.com.tw/market_insights/zh/detail/8a8216d697fc438f0198c55cfd800334
LISTINGS={"00980A":"2025-05-05","00981A":"2025-05-27",
          "00984A":"2025-07-14","00985A":"2025-07-21"}

def listing_date(h,market):
    t=h["ticker"];m=market["assets"].get(t,{})
    # Verify the symbol/currency matches the exchange evidence.
    return pd.Timestamp(LISTINGS[t]) if t in LISTINGS and m.get("instrument_id")==t+".TW" and m.get("currency")=="TWD" else None

def eligible_cohort(hs,market,train_dates):
    included=[];excluded=[]
    for h in hs:
        t=h["ticker"]
        listing=listing_date(h,market)
        if listing is not None and listing>train_dates[0]:
            excluded.append({"ticker":t,"reason":"VERIFIED_LISTING_AFTER_TRAIN_START",
                             "listing_date":str(listing.date()),"required_start":str(train_dates[0].date())})
        else:included.append(h)
    return included,excluded

def inspect_marks(hs,market,dates):
    rows=[];issues=[];closed=0
    for d in dates:
        row={}
        for h in hs:
            t=h["ticker"]
            if t==CASH:row[t]=1.;continue
            m=market["assets"].get(t,{})
            try:
                row[t]=mark(t,m,market["fx"],d)
                cal="XTAI" if m.get("fund") else m.get("calendar")
                if cal and required_session(cal,d)<d:closed+=1
            except Exception as e:
                detail=dict(e.detail) if isinstance(e,CoverageIssue) else {"code":"MARK_VALIDATION_FAILED","reason":str(e)[:180]}
                listing=listing_date(h,market)
                if listing is not None and d<listing:detail["code"]="VERIFIED_PRE_LISTING"
                elif m.get("fund") and detail.get("code") in ("BEFORE_FIRST_QUOTE","MISSING_SESSION_PRICE","MISSING_PRICE"):
                    detail["code"]="FUND_NAV_"+detail["code"]
                detail.update(ticker=t,date=str(d.date()))
                issues.append(detail)
                row[t]=np.nan
        rows.append(row)
    frame=pd.DataFrame(rows,index=dates,columns=[h["ticker"] for h in hs],dtype=float)
    return frame,issues,closed

def historical_eligibility(ex,tx,market,*,raw_ledger=None,weeks=208):
    out={"version":"v3.9.4","status":"INSUFFICIENT_SAMPLE","execution_permission":False,
         "lookback_weeks":weeks,"training_weeks":52,"folds":[],
         "notes":["Separate eligible-cohort research, not a replacement for strict v3.9.1. Exclude only explicitly verified listing dates after the first required training mark. Unknown listing dates or missing training quotes block the fold.",
                  "Reconstructed split-normalized ledger and current provider metadata are retrospective; not certified historical membership or opportunity set. Raw versus normalized membership differences are disclosed.",
                  "Membership fixed using signal-date ledger and listing evidence before quote inspection. Missing execution/test marks invalidate the fold, never trigger an asset exclusion.",
                  "Independent folds, same feasible initial weights across methods, price-only TWD. Current constraints and execution projection retained. No linked return."]}
    cutoff=pd.Timestamp(ex["cutoff"])
    dates=pd.date_range(cutoff-pd.Timedelta(weeks=weeks),cutoff,freq="7D")
    first_event=min((pd.Timestamp(x["date"]) for x in tx if x.get("type") in ("buy","sell")),default=cutoff)
    # Anchor to the cutoff and step back in complete five-week blocks.
    # Restrict signal dates to the recorded ledger era; do not count pre-ledger
    # cash-only history as failed research.
    signals=list(range(len(dates)-6,51,-5))[::-1]
    for k in signals:
        signal=dates[k]
        if signal<=first_event:continue
        train=dates[k-52:k+1]
        fold={"signal_date":str(signal.date()),"test_end":str(dates[k+5].date()),
              "status":"UNAVAILABLE","tickers":[],"excluded":[],"issues":[]}
        try:
            hs=ledger_universe(tx,signal,market)
            fold["historical_tickers"]=[h["ticker"] for h in hs]
            if raw_ledger is not None:
                try:
                    raw=ledger_universe(raw_ledger,signal,market)
                    fold["raw_membership_difference"]=sorted(set(fold["historical_tickers"])^set(h["ticker"] for h in raw))
                except Exception as exc:fold["raw_inventory_warning"]=str(exc)[:180]
            hs,excluded=eligible_cohort(hs,market,train)
            fold["tickers"]=[h["ticker"] for h in hs];fold["excluded"]=excluded
            if len(hs)<2:raise ValueError("NO_ELIGIBLE_RISK_ASSETS")
            frame,issues,closed=inspect_marks(hs,market,dates[k-52:k+6])
            fold["issue_counts"]=dict(Counter(e["code"] for e in issues))
            fold["issues"]=issues[:30];fold["missing_mark_count"]=len(issues)
            fold["closed_session_marks"]=closed
            if issues:raise ValueError("REQUIRED_MARKS_MISSING")
            r=validate_oos({"holdings":hs},frame.pct_change(fill_method=None).iloc[1:],execution_mode="project")
            if r["status"]!="RESEARCH_ONLY":raise ValueError(r["status"])
            fold.update(status="RESEARCH_ONLY",methods=r["aggregates"])
        except Exception as exc:fold["reason"]=str(exc)[:180]
        out["folds"].append(fold)
    valid=[f for f in out["folds"] if f["status"]=="RESEARCH_ONLY"]
    out.update(candidate_folds=len(out["folds"]),valid_folds=len(valid),
               failed_folds=len(out["folds"])-len(valid),
               excluded_asset_occurrences=sum(len(f["excluded"]) for f in out["folds"]))
    counts=Counter()
    for f in out["folds"]:counts.update(f.get("issue_counts",{}))
    out["issue_counts"]=dict(counts)
    if valid:
        out["status"]="RESEARCH_ONLY" if len(valid)==len(out["folds"]) else "PARTIAL_RESEARCH_ONLY"
        out["comparison"]={m:{"median_fold_return_pct":float(np.median([f["methods"][m]["net_return_pct"] for f in valid])),
                              "median_excess_vs_buy_hold_pp":float(np.median([f["methods"][m]["net_return_pct"]-f["methods"]["buy_hold"]["net_return_pct"] for f in valid]))}
                           for m in METHODS}
    return out

def latest_contiguous(frame):
    r=frame.pct_change(fill_method=None).iloc[1:]
    start=len(r)
    while start>0 and np.isfinite(r.iloc[start-1].to_numpy()).all() and (r.iloc[start-1]>-1).all():start-=1
    return r.iloc[start:]

def window_results(ex,returns):
    out=[]
    for n in (26,52,104):
        row={"training_weeks":n,"available":len(returns),"required":n+5,"rmse_required":n+20}
        try:
            r=validate_oos(ex,returns,training_weeks=n,execution_mode="project")
            row.update(status=r["status"])
            if r["status"]=="RESEARCH_ONLY":
                row.update(start=r["start"],end=r["end"],evaluation_weeks=r["evaluation_weeks"],
                           aggregates=r["aggregates"])
        except Exception as exc:row.update(status="UNAVAILABLE",reason=str(exc)[:180])
        out.append(row)
    return out

def matched_proxy(ex,market,dates):
    """Explicit instrument-type subset, never select based on future returns.

    Exclude all domestic mutual funds (unverified distributions) before reading
    prices; block if any remaining required adjusted data are unavailable.
    """
    hs=[];excluded=[];sources=[];assets={}
    for h in ex["holdings"]:
        t=h["ticker"]
        if t==CASH:hs.append(h);continue
        m=market["assets"].get(t,{})
        if m.get("fund"):
            excluded.append({"ticker":t,"reason":"MUTUAL_FUND_DISTRIBUTION_BASIS_UNVERIFIED"})
            continue
        hs.append(h)
        if h["bucket"]=="crypto":
            # Spot price only; no staking yield assumed.
            px=m.get("price");basis="SPOT_PRICE_NO_STAKING"
        else:
            px=m.get("adjusted_price");basis=m.get("adjusted_status","UNAVAILABLE")
            if basis!="PROVIDER_ADJUSTED_PROXY":px=None
        sources.append({"ticker":t,"basis":basis,"available":px is not None and len(px)>0})
        assets[t]={**m,"price":px}
    out={"status":"UNAVAILABLE","execution_permission":False,"excluded":excluded,"sources":sources,
         "tickers":[h["ticker"] for h in hs],"windows":[],
         "notes":["Explicit fund-type exclusion before quote inspection; separate retrospective subset, not actual holdings or full universe.",
                  "Provider adjusted-close proxies, not certified total return. USD translated to TWD; crypto spot excludes staking, TWD cash zero. No investor-specific tax or income treatment.",
                  "No adjusted-price fallback to Close for securities. Price and proxy branches share exact marks, dates, initial weights and execution policy. Each branch trains on its own return basis."]}
    if any(not s["available"] for s in sources):
        out["reason"]="ADJUSTED_SOURCE_UNAVAILABLE";return out
    if len(hs)<2:
        out["reason"]="NO_PROXY_RISK_ASSETS";return out
    price,pi,_=inspect_marks(hs,market,dates)
    adjusted,ai,_=inspect_marks(hs,{**market,"assets":assets},dates)
    out["price_missing_marks"]=len(pi);out["adjusted_missing_marks"]=len(ai)
    out["price_issue_counts"]=dict(Counter(e["code"] for e in pi))
    out["adjusted_issue_counts"]=dict(Counter(e["code"] for e in ai))
    common=price.notna().all(axis=1)&adjusted.notna().all(axis=1)
    # Same date-level mask before computing returns, preserving gaps.
    pr=latest_contiguous(price.where(common,axis=0));ar=latest_contiguous(adjusted.where(common,axis=0))
    if not pr.index.equals(ar.index):raise ValueError("MATCHED_RETURN_DATES_FAILED")
    out["common_weeks"]=len(pr)
    for n in (26,52,104):
        row={"training_weeks":n,"status":"INSUFFICIENT_SAMPLE","available":len(pr),"required":n+5}
        if len(pr)>=n+5:
            try:
                p=validate_oos({"holdings":hs},pr,training_weeks=n,execution_mode="project")
                a=validate_oos({"holdings":hs},ar,training_weeks=n,execution_mode="project")
                if (p["start"],p["end"],p["evaluation_weeks"],p["initial_weights"])!=(a["start"],a["end"],a["evaluation_weeks"],a["initial_weights"]):
                    raise ValueError("MATCHED_EXPERIMENT_FAILED")
                row.update(status="RESEARCH_ONLY",start=p["start"],end=p["end"],evaluation_weeks=p["evaluation_weeks"],
                           price=p["aggregates"],adjusted_proxy=a["aggregates"])
            except Exception as exc:row.update(status="UNAVAILABLE",reason=str(exc)[:180])
        out["windows"].append(row)
    valid=sum(r["status"]=="RESEARCH_ONLY" for r in out["windows"])
    out["status"]="RESEARCH_ONLY" if valid==3 and not excluded else "PARTIAL_RESEARCH_ONLY" if valid else "INSUFFICIENT_SAMPLE"
    return out

def extended_validation(ex,market,weeks=208):
    dates=pd.date_range(pd.Timestamp(ex["cutoff"])-pd.Timedelta(weeks=weeks),pd.Timestamp(ex["cutoff"]),freq="7D")
    frame,_,latest,_=weekly_marks(ex,market,weeks)
    out={"version":"v3.9.6","status":"INSUFFICIENT_SAMPLE","execution_permission":False,
         "requested_weeks":weeks,"common_weeks":len(latest),"missing_by_ticker":frame.attrs.get("missing_by_ticker",{}),
         "price_windows":window_results(ex,latest),
         "notes":["Strict current universe price research; retrospective selection bias. 208-week request is not 208-week coverage. 26/52/104 training windows have different evaluation start dates; do not rank across mismatched dates.",
                  "RMSE minimum remains 20 evaluation weeks; no sample padding. Legacy 104-week reporting retained."]}
    valid=sum(r["status"]=="RESEARCH_ONLY" for r in out["price_windows"])
    out["status"]="RESEARCH_ONLY" if valid==3 else "PARTIAL_RESEARCH_ONLY" if valid else "INSUFFICIENT_SAMPLE"
    try:out["matched_proxy"]=matched_proxy(ex,market,dates)
    except Exception as exc:out["matched_proxy"]={"status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False}
    return out
