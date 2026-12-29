"""Private actual performance attribution. No public portfolio artifacts."""
from __future__ import annotations
import io
import json
import math
import os
import zipfile
import uuid
import hashlib
import time
import re
import subprocess
import traceback
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import numpy as np
import pandas as pd

FACTORS = ["Mkt-RF","SMB","HML","RMW","CMA","Mom","TW_Mkt_RF","Crypto_RF"]
WINDOWS = {"1W":7,"1M":30,"3M":91,"YTD":None,"12M":365,"SI":None}
EPS=1e-8
ENGINE_VERSION='econometrics-1.6.8-10-shadow-lifecycle-perf6-hybrid-shrink-score-overlap-1.3.7.6-7-1.4.8-9-v1-history-audits-covbeta-audit-v1-joint-prospective-perf41-perf5-storage-v133-audt47-price-closure-cash-scenario-audt4918-nav-change-v4714-nav-custom-v476'


def number(x):
    if isinstance(x,bool):
        raise ValueError("Boolean numeric value")
    v=float(x)
    if not math.isfinite(v):
        raise ValueError("Nonfinite value")
    return v


def day(x):
    if isinstance(x,bool) or not isinstance(x,(str,date,datetime,pd.Timestamp)):
        raise ValueError("Invalid date")
    if isinstance(x,str) and not x.strip():
        raise ValueError("Invalid date")
    t=pd.Timestamp(x)
    if pd.isna(t):
        raise ValueError("Invalid date")
    if t.tzinfo is not None:
        return t.tz_convert("Asia/Taipei").tz_localize(None).normalize()
    if t!=t.normalize():
        raise ValueError("Ambiguous naive timestamp without timezone")
    return t.normalize()


def parse_inputs(row):
    nav={}
    for h in row.get("history_data") or []:
        d=day(h["date"]); v=number(h["assets"])
        if v<=0 or d in nav:
            raise ValueError("Nonpositive NAV or duplicate snapshot date")
        nav[d]=v
    if len(nav)<2:
        raise ValueError("Need two valid NAV snapshots")
    tx=[]
    categories={}
    for x in row.get("ledger_data") or []:
        t=str(x["type"]).strip().lower()
        d=day(x["date"])
        flow=number(x["totalCashFlow"])
        ticker=str(x.get("ticker") or "").strip().upper()
        q=0.
        if t in ("buy","sell"):
            q=number(x["shares"])
            if not ticker or q<=0 or (t=="buy" and flow>=0) or (t=="sell" and flow<=0):
                raise ValueError("Invalid trade quantity or cash-flow sign")
            q=q if t=="buy" else -q
            cat=str(x.get("category") or "")
            if ticker in categories and categories[ticker]!=cat:
                categories[ticker]="__AMBIGUOUS__"
            else:
                categories[ticker]=cat
        elif t in ("deposit","withdraw"):
            if (t=="deposit" and flow<0) or (t=="withdraw" and flow>0):
                raise ValueError("Invalid external flow sign")
        tx.append({"date":d,"type":t,"ticker":ticker,"qty":q,"flow":flow,"category":str(x.get("category") or ""),**({"subscription":x["subscription"]} if "subscription" in x else {}),**({"cashflow_detail":x["cashflow_detail"]} if "cashflow_detail" in x else {})})
    return dict(sorted(nav.items())),sorted(tx,key=lambda x:x["date"]),categories


def close(series,d,max_age=7):
    if series is None or series.empty:
        raise ValueError("Missing price or FX series")
    x=series.loc[:d]
    if x.empty or (d-x.index[-1]).days>max_age:
        raise ValueError("Missing or stale valuation")
    v=number(x.iloc[-1])
    if v<=0: raise ValueError("Nonpositive valuation")
    return v


def split_leg(q,p0,f0,p1,f1):
    # Exact algebra for each signed holding / trade leg.
    return np.array([q*(p1-p0)*f0,q*p0*(f1-f0),q*(p1-p0)*(f1-f0)],dtype=float)


def asset_pnl(ticker,transactions,start,end,price,fx,foreign,splits,*,endpoint_quotes=None):
    if end<=start:
        raise ValueError("Invalid interval: end must be after start")
    relevant=[x for x in transactions if x["ticker"]==ticker and x["qty"]!=0 and x["date"]<=end]
    opening=sum(x["qty"] for x in relevant if x["date"]<=start)
    trades=[x for x in relevant if start<x["date"]<=end]
    closing=opening+sum(x["qty"] for x in trades)
    if abs(opening)<EPS and not trades: return None
    if opening < -EPS or closing < -EPS:
        raise ValueError("Negative reconstructed holding")
    trades=[{"date":d,"qty":math.fsum(x["qty"] for x in trades if x["date"]==d),
             "flow":math.fsum(x["flow"] for x in trades if x["date"]==d)} for d in sorted({x["date"] for x in trades})]
    running=opening
    for x in trades:
        running+=x["qty"]
        if running < -EPS: raise ValueError("Negative reconstructed holding during period")
    # Yahoo historical Close is split-normalized. Without ledger split basis
    # metadata, decline any valuation before a subsequent split.
    if splits is None:
        raise ValueError("Corporate-action history unavailable")
    if any(d>start for d in splits):
        raise ValueError("Split-adjusted quantity basis unverified")
    def rate(d): return close(fx,d) if foreign else 1.
    endpoint_quotes=endpoint_quotes or {}
    def endpoint_mark(d):
        return endpoint_quotes[d] if d in endpoint_quotes else (close(price,d),rate(d))
    p0,f0=endpoint_mark(start) if abs(opening)>=EPS else (None,1.)
    # Fully sold assets still need no closing quote: each held segment ends
    # at its trade-date mark. Use mark-to-market between consecutive trades.
    q=opening; mark_date=start; mark=p0; fmark=f0
    parts=np.zeros(3); execution=0.
    for x in trades:
        d=x["date"]; p=close(price,d); f=rate(d)
        if abs(q)>=EPS:
            parts+=split_leg(q,mark,fmark,p,f)
        # Actual TWD cash flow minus change in marked asset value.
        execution+=x["flow"]+x["qty"]*p*f
        q+=x["qty"]; mark_date=d; mark=p; fmark=f
    if abs(q)>=EPS:
        p1,f1=endpoint_mark(end)
        parts+=split_leg(q,mark,fmark,p1,f1)
    else:
        p1=0.; f1=1.
    start_mv=opening*(p0 or 0.)*f0
    end_mv=q*p1*f1
    exact=end_mv-start_mv+sum(x["flow"] for x in trades)
    error=float(parts.sum()+execution-exact)
    if abs(error)>max(1e-5,abs(exact)*1e-10):
        raise ValueError("Asset P&L identity failed")
    return {"ticker":ticker,"opening_mv_twd":start_mv,"closing_mv_twd":end_mv,
            "opening_shares":opening,"closing_shares":q,"price_twd":float(parts[0]),
            "fx_twd":float(parts[1]),"interaction_twd":float(parts[2]),
            "execution_vs_close_twd":execution,"pnl_twd":exact,"identity_error_twd":error}


def window_pnl(nav,tx,categories,market,start,end,*,endpoint_quotes=None):
    if end<=start:
        raise ValueError("Invalid interval: end must be after start")
    flows=[x for x in tx if start<x["date"]<=end]
    external=sum(x["flow"] for x in flows if x["type"] in ("deposit","withdraw"))
    total=nav[end]-nav[start]-external
    rows=[]; missing=[]; historical_issues=[]
    for t,cat in sorted(categories.items()):
        rel=[x for x in tx if x["ticker"]==t and x["qty"]!=0 and x["date"]<=end]
        opening=sum(x["qty"] for x in rel if x["date"]<=start)
        if t in market.get("quarantined",{}):
            active=any(x["date"]>start for x in rel)
            if abs(opening)>=EPS or active:
                missing.append({"ticker":t,"reason":market["quarantined"][t],"historical_only_no_window_trades":not active})
                if not active: historical_issues.append(t)
            continue
        if abs(opening)<EPS and not any(x["date"]>start for x in rel): continue
        try:
            m=market["assets"][t]
            if m.get("error"): raise ValueError(m["error"])
            try:
                r=asset_pnl(t,tx,start,end,m["price"],market["fx"],m["foreign"],m["splits"],endpoint_quotes=(endpoint_quotes or {}).get(t))
            except ValueError as exc:
                if "Missing" not in str(exc) and "stale" not in str(exc):raise
                # Endpoint-only total P&L remains mathematically identifiable
                # even when intra-period marks are missing (e.g. fund NAV).
                if m["splits"] is None or any(d>start for d in m["splits"]):raise
                trades=[x for x in rel if x["date"]>start]
                closing=opening+sum(x["qty"] for x in trades)
                if min(opening,closing)<-EPS:raise
                def mv(q,d):
                    if abs(q)<EPS:return 0.
                    marks=(endpoint_quotes or {}).get(t,{})
                    if d in marks:
                        p,f=marks[d];return q*p*f
                    return q*close(m["price"],d)*(close(market["fx"],d) if m["foreign"] else 1.)
                v0,v1=mv(opening,start),mv(closing,end)
                exact=v1-v0+math.fsum(x["flow"] for x in trades)
                r={"ticker":t,"opening_mv_twd":v0,"closing_mv_twd":v1,"opening_shares":opening,"closing_shares":closing,
                   "pnl_twd":exact,"price_twd":None,"fx_twd":None,"interaction_twd":None,"execution_vs_close_twd":None,
                   "unallocated_pnl_twd":exact,"identity_error_twd":0.,"decomposition_status":"ENDPOINT_ONLY","reason":str(exc)}
            if r is not None:
                r["bucket"]=m["bucket"];r["source"]=m["source"];rows.append(r)
        except Exception as exc:
            missing.append({"ticker":t,"reason":str(exc)[:180]})
    # Explicit non-trade, non-external ledger flows only. Do not infer
    # dividends or fees from unexplained NAV changes.
    explicit=sum(x["flow"] for x in flows if x["type"] not in ("deposit","withdraw","buy","sell"))
    asset_total=math.fsum(r["pnl_twd"] for r in rows)
    residual=total-asset_total-explicit
    denom=nav[start]+sum(x["flow"]*(end-x["date"]).days/(end-start).days for x in flows if x["type"] in ("deposit","withdraw"))
    groups={}
    for r in rows: groups[r["bucket"]]=groups.get(r["bucket"],0.)+r["pnl_twd"]
    partial_decomposition=[r["ticker"] for r in rows if r.get("decomposition_status")=="ENDPOINT_ONLY"]
    return {"status":"PARTIAL" if missing or abs(residual)>max(10.,abs(nav[start])*.001) else "RECONCILED_WITH_RESIDUAL",
        "historical_issues_no_window_trades":historical_issues,"partial_decomposition":partial_decomposition,
        "unallocated_pnl_twd":math.fsum(r.get("unallocated_pnl_twd",0.) for r in rows),
        "start":str(start.date()),"end":str(end.date()),"start_nav_twd":nav[start],"end_nav_twd":nav[end],
        "external_flow_twd":external,"actual_pnl_twd":total,"asset_pnl_twd":asset_total,
        "explicit_other_cashflow_twd":explicit,"unexplained_twd":residual,
        "dietz_return_pct":total/denom*100 if denom>0 else None,
        "price_twd":math.fsum(r["price_twd"] for r in rows if r["price_twd"] is not None),
        "fx_twd":math.fsum(r["fx_twd"] for r in rows if r["fx_twd"] is not None),
        "interaction_twd":math.fsum(r["interaction_twd"] for r in rows if r["interaction_twd"] is not None),
        "execution_vs_close_twd":math.fsum(r["execution_vs_close_twd"] for r in rows if r["execution_vs_close_twd"] is not None),
        "bucket_pnl_twd":groups,"rows":sorted(rows,key=lambda x:x["pnl_twd"]),
        "missing":missing,"reconciliation_error_twd":total-asset_total-explicit-residual}


def windows_for(dates):
    end=dates[-1]
    for label,n in WINDOWS.items():
        target=(pd.Timestamp(end.year,1,1) if label=="YTD" else
                dates[0] if label=="SI" else end-pd.Timedelta(days=n))
        candidates=[d for d in dates[:-1] if d<=target]
        if candidates:
            yield label,candidates[-1],end


def load_market(categories,earliest):
    import update_stock_meta as q
    from jensen_alpha import fetch_yahoo_chart_close
    from performance_market_data import series,load_asset,yahoo_chart
    days=max(60,(pd.Timestamp.now().normalize()-earliest).days+15)
    try: fx=series(fetch_yahoo_chart_close("TWD=X",days=days))
    except Exception:
        try:
            fx,_,currency=yahoo_chart("TWD=X",earliest)
            if currency!="TWD":raise ValueError("FX currency mismatch")
        except Exception:fx=pd.Series(dtype=float)
    from performance_market_data import FUND_CODES
    sitca=None
    if any(t in FUND_CODES for t in categories):
        try:
            from performance_fund_recovery import fetch_sitca
            sitca=fetch_sitca()
        except Exception:pass
    out={}
    for t,cat in categories.items():
        try:out[t]=load_asset(t,cat,earliest,q,sitca_content=sitca)
        except Exception as exc:out[t]={"error":str(exc)[:180]}
    return {"assets":out,"fx":fx}


def french_csv(content):
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        lines=z.read(z.namelist()[0]).decode("utf-8",errors="replace").splitlines()
    first=next(i for i,l in enumerate(lines) if l.split(",")[0].strip().isdigit() and len(l.split(",")[0].strip())==8)
    header=lines[first-1].strip()
    data=[]
    for l in lines[first:]:
        if not l.split(",")[0].strip().isdigit() or len(l.split(",")[0].strip())!=8: break
        data.append(l)
    df=pd.read_csv(io.StringIO("\n".join([header]+data)),index_col=0)
    df.index=pd.to_datetime(df.index.astype(str).str.strip(),format="%Y%m%d")
    df.columns=df.columns.str.strip()
    df=df.apply(pd.to_numeric,errors="coerce").replace([-99.99,-999.,-999.99],np.nan)/100.
    return df.sort_index()


def load_factors(earliest):
    import requests
    from jensen_alpha import fetch_yahoo_chart_close
    base="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
    def fetch(name):
        r=requests.get(base+name,timeout=40,headers={"User-Agent":"Mozilla/5.0"})
        r.raise_for_status();return french_csv(r.content)
    ff=fetch("F-F_Research_Data_5_Factors_2x3_daily_CSV.zip")
    mom=fetch("F-F_Momentum_Factor_daily_CSV.zip")
    factors=ff.join(mom[["Mom"]],how="inner").dropna()
    days=max(60,(pd.Timestamp.now().normalize()-earliest).days+15)
    def px(symbol):
        s=fetch_yahoo_chart_close(symbol,days=days)
        s.index=s.index.normalize()
        return s[~s.index.duplicated(keep="last")].sort_index()
    return factors,px("^TWII"),px("BTC-USD")


def factor_periods(nav,tx,fx,ff,tw,btc):
    rows=[]; skipped=[]
    for start,end in zip(list(nav)[:-1],list(nav)[1:]):
        try:
            days=(end-start).days
            if not 1<=days<=31: raise ValueError("NAV interval outside 1–31 day model limit")
            # Do not fill unpublished French observations with zero. Weekly
            # source must cover end, allowing weekend/holiday lag only.
            if end>ff.index[-1]+pd.Timedelta(days=3) or start<ff.index[0]:
                raise ValueError("French factors not published for full interval")
            f=ff.loc[(ff.index>start)&(ff.index<=end)]
            weekdays=len(pd.bdate_range(start+pd.Timedelta(days=1),end))
            # Holiday-aware proxy: published observations must span the interval.
            # No zero imputation; exclude weekend-only / insufficient coverage.
            if f.empty or len(f)<max(1,math.ceil(.60*weekdays)) or (end-f.index[-1]).days>3 or (f.index[0]-start).days>4:
                raise ValueError("Factor interval incomplete")
            if len(f)>1 and f.index.to_series().diff().dropna().dt.days.max()>4:
                raise ValueError("Internal factor date gap")
            vals=(1+f).prod()-1
            x0=close(fx,start,4);x1=close(fx,end,4);fxr=x1/x0-1
            twr=(close(tw,end,5)/x1)/(close(tw,start,5)/x0)-1
            br=close(btc,end,2)/close(btc,start,2)-1
            ext=[x for x in tx if x["type"] in ("deposit","withdraw") and start<x["date"]<=end]
            weights=[(end-x["date"]).days/days for x in ext]
            usd=[x["flow"]/close(fx,x["date"],4) for x in ext]
            td=nav[start]+sum(x["flow"]*w for x,w in zip(ext,weights))
            ud=nav[start]/x0+sum(v*w for v,w in zip(usd,weights))
            if td<=0 or ud<=0: raise ValueError("Invalid Dietz denominator")
            rt=(nav[end]-nav[start]-sum(x["flow"] for x in ext))/td
            ru=(nav[end]/x1-nav[start]/x0-sum(usd))/ud
            if min(rt,ru)<=-1: raise ValueError("Return <= -100%")
            row={"start":start,"end":end,"duration_weeks":days/7.,"twd":rt,"usd":ru,"fx":fxr,"RF":float(vals["RF"]),
                 **{k:float(vals[k]) for k in FACTORS[:6]},
                 "TW_Mkt_RF":twr-float(vals["RF"]),"Crypto_RF":br-float(vals["RF"])}
            if not all(math.isfinite(v) for k,v in row.items() if k not in ("start","end")):
                raise ValueError("Nonfinite factor")
            rows.append(row)
        except Exception as exc:
            skipped.append({"start":str(start.date()),"end":str(end.date()),"reason":str(exc)[:180]})
    return pd.DataFrame(rows),skipped


def carino(returns,contributions):
    r=np.asarray(returns,dtype=float); c=np.asarray(contributions,dtype=float)
    if r.ndim!=1 or c.ndim!=2 or len(r)!=len(c) or not len(r) or np.any(r<=-1) or not np.isfinite(r).all() or not np.isfinite(c).all():
        raise ValueError("Invalid linking inputs")
    if not np.allclose(c.sum(axis=1),r,rtol=1e-9,atol=1e-10):
        raise ValueError("Period contributions do not reconcile")
    log=np.log1p(r); total=float(np.expm1(log.sum()))
    k=np.divide(log,r,out=np.ones_like(r),where=np.abs(r)>1e-12)
    K=float(np.log1p(total)/total) if abs(total)>1e-12 else 1.
    linked=(c*k[:,None]).sum(axis=0)/K
    if not np.isclose(linked.sum(),total,rtol=1e-9,atol=1e-10):
        raise ValueError("Carino reconciliation failed")
    return total,linked


def factor_report(periods,skipped,nav):
    import statsmodels.api as sm
    out={"status":"INSUFFICIENT_SAMPLE","sample_count":len(periods),"skipped":skipped,
         "model":"FF5 + Momentum + TW USD excess + Crypto USD excess","method":"actual_NAV_Modified_Dietz_USD_in_sample_HAC",
         "windows":{},"coverage":{"expected_intervals":len(nav)-1,"available_intervals":len(periods),
             "coverage_pct":len(periods)/max(1,len(nav)-1)*100,
             "nav_latest":str(max(nav).date()),"latest_factor_interval":str(periods["end"].max().date()) if len(periods) else None,
             "lag_days":int((max(nav)-periods["end"].max()).days) if len(periods) else None,
             "irregular_intervals":int(((periods["end"]-periods["start"]).dt.days!=7).sum()) if len(periods) else 0}}
    # 8 factors plus intercept: minimum 52 intervals, full rank required.
    if len(periods)<52:return out
    p=periods.sort_values("end").reset_index(drop=True)
    p["duration_weeks"]=(p["end"]-p["start"]).dt.days/7.
    X=p[["duration_weeks"]+FACTORS]
    if np.linalg.matrix_rank(X.to_numpy())<len(FACTORS)+1:
        out["status"]="RANK_DEFICIENT";return out
    fit=sm.OLS(p["usd"]-p["RF"],X).fit(cov_type="HAC",cov_kwds={"maxlags":4,"use_correction":True})
    names=["RF","Alpha"]+FACTORS+["Residual","FX","Dietz_currency_bridge"]
    # Translate each USD contribution to TWD including FX interaction.
    usd=np.column_stack([p["RF"],p["duration_weeks"].to_numpy()*fit.params["duration_weeks"],
                         p[FACTORS].to_numpy()*fit.params[FACTORS].to_numpy(),fit.resid])
    fx=p["fx"].to_numpy();ru=p["usd"].to_numpy();rt=p["twd"].to_numpy()
    c=np.column_stack([usd*(1+fx[:,None]),fx,rt-((1+ru)*(1+fx)-1)])
    # Use only latest contiguous covered periods; never bridge skipped weeks.
    j=len(p)-1
    while j>0 and p.loc[j,"start"]==p.loc[j-1,"end"]:j-=1
    suffix=p.iloc[j:]
    dates=[suffix.iloc[0]["start"]]+list(suffix["end"])
    for label,start,end in windows_for(dates):
        if label=="SI" and start!=next(iter(nav)):continue
        ids=np.flatnonzero((p["start"]>=start)&(p["end"]<=end))
        total,linked=carino(rt[ids],c[ids])
        out["windows"][label]={"start":str(start.date()),"end":str(end.date()),"period_count":len(ids),
            "total_return_pct":total*100,"contributions_pp":dict(zip(names,(linked*100).tolist())),
            "reconciliation_error_pp":float((linked.sum()-total)*100)}
    out.update(status="OK",start=str(p.iloc[0]["start"].date()),end=str(p.iloc[-1]["end"].date()),
               nav_latest=str(list(nav)[-1].date()),r_squared=float(fit.rsquared),
               alpha_weekly_pct=float(fit.params["duration_weeks"]*100),alpha_hac_pvalue=float(fit.pvalues["duration_weeks"]),
               beta={k:float(fit.params[k]) for k in FACTORS},
               notes=["Retrospective in-sample fit; not an investable or out-of-sample alpha estimate.",
                      "Daily French factor spreads compounded to actual NAV intervals (approximation); intercept scaled by duration in weeks; HAC lags are observation-based.",
                      "USD Dietz converts external flows on their own dates; FX interaction allocated proportionately to USD components.",
                      "Dietz currency bridge retained explicitly; latest factor period may lag latest NAV.",
                      "Carino links only contiguous covered periods."])
    return out


def clean_json(x):
    if isinstance(x,dict): return {k:clean_json(v) for k,v in x.items()}
    if isinstance(x,list): return [clean_json(v) for v in x]
    if isinstance(x,(np.floating,float)):return float(x) if math.isfinite(float(x)) else None
    if isinstance(x,np.integer):return int(x)
    return x


def build(row,market=None,factor_data=None,research_prices=None):
    nav,tx,categories=parse_inputs(row)
    from performance_data_quality import reconcile_transactions,cash_reconciliation
    earliest=min(nav)
    earliest_trade=min([x["date"] for x in tx]+[earliest])
    # Request four years of history for research without changing existing
    # NAV dates, ledger records or legacy 104-week reporting horizon.
    research_earliest=max(nav)-pd.Timedelta(weeks=208,days=8)
    live_market=market is None
    market=load_market(categories,min(earliest_trade,research_earliest)) if live_market else market
    # Copy metadata only; no mutation of raw ledger, NAV or source prices.
    market={**market,"assets":{t:dict(m) for t,m in market["assets"].items()}}
    adjusted,diagnostics,quarantined=reconcile_transactions(tx,categories,market,close)
    market["quarantined"]=quarantined
    pnl={label:window_pnl(nav,adjusted,categories,market,start,end) for label,start,end in windows_for(list(nav))}
    from performance_pit_nav import build_pit
    pit, captured=build_pit(row.get("history_data") or [],tx,nav,pnl)
    from performance_brinson import build_brinson
    try:brinson=build_brinson(captured,tx,nav)
    except Exception as exc:brinson={"status":"UNAVAILABLE","reason":str(exc)[:180],"periods":[]}
    from performance_brinson_historical import build_historical
    cash_scenario=(pd.Timestamp("2026-04-18"),pd.Timestamp("2026-05-09"),8500.)
    try:historical_brinson=build_historical(nav,adjusted,categories,market,cash_scenario=cash_scenario)
    except Exception as exc:historical_brinson={"status":"UNAVAILABLE","reason":str(exc)[:180],"periods":[]}
    cash_sensitivity=historical_brinson.pop("cash_opening_sensitivity",None)
    from performance_total_return import build_total_return
    from performance_benchmark_alignment import shared_adjusted_market
    try:shared_bmarket,alignment=shared_adjusted_market(min(min(nav),research_earliest),short_earliest=min(nav))
    except Exception as exc:
        shared_bmarket=({},pd.Series(dtype=float))
        alignment={"status":"SOURCE_UNAVAILABLE","reason":str(exc)[:180],"closure_audit":[]}
    total_return=build_total_return(nav,adjusted,categories,market,{"attributionBenchmarkPolicy":row.get("attribution_benchmark_policy")},historical_brinson,bmarket=shared_bmarket)
    quality={"version":"v1.1","inventory":diagnostics,"quarantined_count":len(quarantined),
             "cash_reconciliation":cash_reconciliation(nav,tx,pnl),
             "notes":["Unknown opening cash balance; cumulative ledger flows are not an independently observed bank balance.",
                      "Split normalization is an inferred diagnostic, never a ledger edit. Ambiguous cases remain quarantined.",
                      "Negative historical inventory with no current-period trades is flagged separately, not silently assigned zero exposure."]}
    periods=None
    try:
        ff,tw,btc=load_factors(earliest) if factor_data is None else factor_data
        periods,skipped=factor_periods(nav,tx,market["fx"],ff,tw,btc)
        factor=factor_report(periods,skipped,nav)
        factor["coverage"]["french_latest"]=str(ff.index.max().date())
        factor["coverage"]["lag_warning"]=factor["coverage"]["lag_days"] is None or factor["coverage"]["lag_days"]>7
        from performance_rolling_factor import rolling_report
        try:rolling=rolling_report(periods,nav,FACTORS,carino,windows_for)
        except Exception as exc:rolling={"status":"UNAVAILABLE","reason":str(exc)[:200],"rows":[],"windows":{}}
    except Exception as exc:
        factor={"status":"UNAVAILABLE","reason":str(exc)[:200],"windows":{}}
        rolling={"status":"UNAVAILABLE","reason":str(exc)[:200],"rows":[],"windows":{}}
    from performance_quality_gate import quality_gate
    gate=quality_gate(nav,historical_brinson,total_return,pit,quarantined)
    from performance_quality_diagnostics import diagnostics as quality_diagnostics
    from performance_cashflow import cashflow_report
    try:qdiag=quality_diagnostics(nav,tx,historical_brinson,total_return,gate)
    except Exception:qdiag={"status":"UNAVAILABLE","reason":"Quality diagnostic calculation failed","windows":{},"reason_counts":{},"priority":[],"quality_segments":[],"cohorts":[]}
    cashflow=cashflow_report(nav,tx,categories,pnl)
    from performance_risk_research import actual_factor_budget,run_research
    try:risk_budget=actual_factor_budget(periods,FACTORS)
    except Exception:risk_budget={"status":"UNAVAILABLE","execution_permission":False}
    risk_research=run_research(prices=research_prices)
    from performance_portfolio_risk import build_portfolio_risk
    proxy_market=None
    if live_market:
        try:
            from performance_matched_research import research_market
            proxy_market=research_market(market,research_earliest)
        except Exception:pass
    try:portfolio_risk=build_portfolio_risk(nav,adjusted,categories,market,captured,raw_ledger=tx,proxy_market=proxy_market)
    except Exception:portfolio_risk={"status":"UNAVAILABLE","execution_permission":False,"reason":"Portfolio risk calculation failed"}
    from performance_currency_rebalance import historical_fx
    fx_pnl=historical_fx(pnl)
    from performance_actual_audit import build_audit
    try:actual_audit=build_audit(nav,tx,pnl,quality,pit,historical_brinson,total_return,gate,cashflow,fx_pnl,factor,portfolio_risk)
    except Exception as exc:actual_audit={"version":"v4.0","status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False,"formal_attribution_permission":False}
    if cash_sensitivity is not None:actual_audit["cash_opening_sensitivity"]=cash_sensitivity
    from performance_actual_reconciliation import build_reconciliation
    try:actual_reconciliation=build_reconciliation(nav,tx,adjusted,categories,market,pnl,pit,captured,window_pnl,close)
    except Exception as exc:actual_reconciliation={"version":"v4.1.4","status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False,"formal_attribution_permission":False}
    from performance_valuation_reconciliation import build_valuation_reconciliation
    try:
        actual_audit["valuation_reconciliation"] = build_valuation_reconciliation(
            actual_reconciliation, pit, captured, market, nav)
    except Exception as exc:
        safe_failure("VALUATION_RECONCILIATION_BUILD", exc)
        actual_audit["valuation_reconciliation"] = {"version":"v4.9.4","status":"UNAVAILABLE",
            "research_only":True,"execution_permission":False,"formal_attribution_permission":False}
    from performance_benchmark_governance import build_governance
    from performance_active_risk import build_active_risk
    try:benchmark_governance=build_governance(nav,tx,adjusted,categories,market,row.get("attribution_benchmark_policy"),total_return,bmarket=shared_bmarket)
    except Exception as exc:benchmark_governance={"version":"v4.2","status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False,"formal_attribution_permission":False}
    try:active_risk=build_active_risk(nav,benchmark_governance)
    except Exception as exc:active_risk={"version":"v4.3","status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False,"formal_attribution_permission":False}
    benchmark_governance["alignment"]=alignment
    from performance_audit_remediation import VERSION as AUDT_VERSION, build_remediation
    try:
        actual_audit["remediation"] = build_remediation(
            nav, actual_audit, actual_reconciliation, pit, historical_brinson, total_return, alignment, gate
        )
    except Exception as exc:
        safe_failure("AUDIT_REMEDIATION_BUILD", exc)
        actual_audit["remediation"] = {"version": AUDT_VERSION, "status": "UNAVAILABLE",
                                       "execution_permission": False, "formal_attribution_permission": False}
    from performance_policy_monitoring import build_policy_monitoring
    try:policy_monitoring=build_policy_monitoring(nav,portfolio_risk,row.get("attribution_benchmark_policy"),benchmark_governance)
    except Exception as exc:policy_monitoring={"version":"v4.4","status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False}
    from performance_decision_attribution import bridge_report,cashflow_report as decision_cashflow_report,trade_report
    decision={}
    for key,fn in (("nav_bridge",lambda:bridge_report(benchmark_governance,active_risk)),
                   ("cash_flow",lambda:decision_cashflow_report(nav,tx,categories,pnl,actual_reconciliation)),
                   ("trading",lambda:trade_report(nav,adjusted,market,pnl,close))):
        try:decision[key]=fn()
        except Exception as exc:decision[key]={"status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False}
    from performance_production_diagnostics import endpoint_diagnostics,fund_diagnostics,fund_execution_gate,quality_comparison,benchmark_trade_diagnostics,trading_outcome_diagnostics,nav_quality_cohorts
    import hashlib
    # Fingerprint the exact stored sources, not prices. No raw private inputs in the comparison.
    fingerprint=hashlib.sha256(json.dumps({k:row.get(k) for k in ("ledger_data","history_data","attribution_benchmark_policy")},sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    previous=row.get("performance_attribution") or {}
    previous_fp=(previous.get("production_diagnostics") or {}).get("source_fingerprint")
    scope={"benchmark":(total_return if gate.get("basis")=="distribution_adjusted_comparison" else historical_brinson).get("benchmark"),"basis":gate.get("basis")}
    production={"source_fingerprint":fingerprint,"open_gap_recovery":{"canonical":{t:m["open_gap_recovery"] for t,m in market["assets"].items() if m.get("open_gap_recovery")},"extended":{}}}
    from performance_cutoff_audit import cutoff_audit
    from performance_cutoff_governance import cutoff_attribution, persistent_source_guard, legacy_residual_diagnostics
    try:
        actual_audit["cutoff_audit"]=cutoff_audit(nav,adjusted,categories,market,pit,actual_reconciliation,actual_audit.get("valuation_reconciliation",{}),window_pnl,close)
    except Exception as exc:
        safe_failure("CUTOFF_AUDIT_BUILD",exc)
        actual_audit["cutoff_audit"]={"version":"v4.9.5–6","status":"UNAVAILABLE","execution_permission":False,"formal_attribution_permission":False}
    try:
        actual_audit["source_quality_guard"]=persistent_source_guard(previous,fingerprint,nav,actual_audit,actual_reconciliation,gate,historical_brinson,market,portfolio_risk)
    except Exception as exc:
        safe_failure("SOURCE_GUARD_BUILD",exc)
        actual_audit["source_quality_guard"]={"version":"v4.9.12","status":"UNAVAILABLE","execution_permission":False,"formal_attribution_permission":False}
    try:
        aligned=cutoff_attribution(nav,tx,captured,brinson,historical_brinson,total_return,shared_bmarket,actual_audit.get("valuation_reconciliation",{}),actual_audit["cutoff_audit"],gate.get("limits") or __import__("performance_quality_gate").LIMITS)
        actual_audit["cutoff_attribution"]=aligned
        gate["cutoff_aligned"]={k:{z:aligned[k][z] for z in ("status","eligible_intervals","screen_pass_intervals")} for k in ("price","adjusted")}
    except Exception as exc:
        safe_failure("CUTOFF_ATTRIBUTION_BUILD",exc)
        actual_audit["cutoff_attribution"]={"version":"v4.9.11","status":"UNAVAILABLE","execution_permission":False,"formal_attribution_permission":False}
    try:
        actual_audit["legacy_residual_diagnostics"]=legacy_residual_diagnostics(nav,adjusted,categories,market,actual_reconciliation,actual_audit["cutoff_audit"],close)
    except Exception as exc:
        safe_failure("LEGACY_RESIDUAL_DIAGNOSTICS_BUILD",exc)
        actual_audit["legacy_residual_diagnostics"]={"version":"v4.9.13","status":"UNAVAILABLE","execution_permission":False,"formal_attribution_permission":False}
    from performance_audt_closeout import strict_snapshot_report, cash_settlement_report, historical_anomalies, capture_fingerprint_report, integrate_remediation
    for key,fn in (("strict_pit_snapshot",lambda:strict_snapshot_report(nav,captured,portfolio_risk)),
                   ("cash_settlement_reconciliation",lambda:cash_settlement_report(nav,tx,actual_reconciliation)),
                   ("historical_nav_anomalies",lambda:historical_anomalies(nav,actual_reconciliation,pit)),
                   ("capture_fingerprint_diagnostics",lambda:capture_fingerprint_report(row.get("history_data") or [],tx,pit))):
        try:actual_audit[key]=fn()
        except Exception as exc:
            safe_failure("AUDT_CLOSEOUT_"+key.upper(),exc)
            actual_audit[key]={"status":"UNAVAILABLE","research_only":True,"execution_permission":False,"formal_attribution_permission":False}
    try:actual_audit["remediation"]=integrate_remediation(actual_audit)
    except Exception as exc:safe_failure("AUDT_REMEDIATION_INTEGRATION",exc)
    for key,fn in (("nav_gap",lambda:endpoint_diagnostics(nav,adjusted,market,captured,decision.get("nav_bridge",{}))),
                   ("fund_execution",lambda:fund_diagnostics(decision.get("trading",{}),market)),
                   ("fund_execution_gate",lambda:fund_execution_gate(decision.get("trading",{}),market,categories,tx,max(nav))),
                   ("quality_regression",lambda:quality_comparison(previous,gate,nav,None if not previous_fp else previous_fp==fingerprint,scope)),
                   ("relative_trading",lambda:benchmark_trade_diagnostics(decision.get("trading",{}),market,shared_bmarket,benchmark_governance,nav))):
        try:production[key]=fn()
        except Exception as exc:production[key]={"status":"UNAVAILABLE","reason":str(exc)[:180]}
    for key,fn in (("trading_outcomes",lambda:trading_outcome_diagnostics(production.get("relative_trading",{}),market,benchmark_governance)),
                   ("nav_quality_cohorts",lambda:nav_quality_cohorts(active_risk,benchmark_governance))):
        try:production[key]=fn()
        except Exception as exc:production[key]={"status":"UNAVAILABLE","reason":str(exc)[:180],"execution_permission":False}
    try:
        from econometrics_report import build_report as econometrics_report
        extended_inputs=None
        if live_market:
            try:
                from econometrics_historical_research import EXTENDED_WEEKS
                extended_earliest=min(earliest_trade,max(nav)-pd.Timedelta(weeks=EXTENDED_WEEKS,days=8))
                extended_market=load_market(categories,extended_earliest)
                production["open_gap_recovery"]["extended"]={t:m["open_gap_recovery"] for t,m in extended_market["assets"].items() if m.get("open_gap_recovery")}
                extended_adjusted,_,extended_quarantine=reconcile_transactions(tx,categories,extended_market,close)
                extended_market["quarantined"]=extended_quarantine
                extended_bmarket,_=shared_adjusted_market(extended_earliest,short_earliest=research_earliest)
                extended_inputs=(extended_market,extended_bmarket,extended_adjusted)
            except Exception:
                extended_inputs=False
                print("ECON_EXTENDED_HISTORY_SOURCE_UNAVAILABLE",flush=True)
        econometrics=econometrics_report(nav,tx,adjusted,market,shared_bmarket,benchmark_governance,captured,extended_inputs=extended_inputs,load_research_artifacts=live_market)
    except Exception as exc:
        safe_failure("ECONOMETRICS_BUILD",exc)
        econometrics={"version":"1.5.20","status":"DIAGNOSTIC_FAILED","reason":str(exc)[:180],"research_only":True,"execution_permission":False,"trade_signal_enabled":False,"production_optimizer_enabled":False,"official_expected_returns_enabled":False,"model_promotion_enabled":False}
    from performance_nav_change import build_nav_change
    try:nav_change=build_nav_change(nav,tx,adjusted,categories,market,pnl,window_pnl)
    except Exception:nav_change={"version":"v4.7.6","status":"UNAVAILABLE","execution_permission":False,"formal_attribution_permission":False}
    return clean_json({"version":"v1.0","engine_version":ENGINE_VERSION,"nav_change_attribution":nav_change,"financial_econometrics":econometrics,"production_diagnostics":production,"decision_attribution":decision,"portfolio_policy_monitoring":policy_monitoring,"benchmark_governance":benchmark_governance,"active_risk_attribution":active_risk,"actual_portfolio_reconciliation":actual_reconciliation,"actual_portfolio_audit":actual_audit,"quality":quality,"point_in_time":pit,"brinson":brinson,"historical_brinson":historical_brinson,"total_return_attribution":total_return,"attribution_quality_gate":gate,"quality_diagnostics":qdiag,"cashflow_attribution":cashflow,"factor_risk_budget":risk_budget,"regime_factor_research":risk_research,"portfolio_risk":portfolio_risk,"currency_pnl_attribution":fx_pnl,"generated_at":datetime.now(timezone.utc).isoformat(),
        "nav_as_of":str(list(nav)[-1].date()),"ledger_count":len(tx),"history_count":len(nav),
        "pnl":pnl,"factor":factor,"rolling_factor":rolling,"execution_permission":False,
        "notes":["NAV and external flows are recorded data; per-asset P&L is reconstructed, not broker-certified.",
                 "Date-only ledger uses end-of-date marks and (start,end] trade convention. Local closing dates may not match NAV timestamp.",
                 "Prices exclude dividend adjustment; unrecorded dividends, fees, split basis, valuation and data gaps remain unexplained.",
                 "Execution vs close includes intraday movement, fees and FX execution differences; not a pure fee estimate.",
                 "Deposits and withdrawals follow the recorded classification. No inferred dividend or spending reclassification."]})


def refresh_reason(row, now=None):
    """Skip intact fresh reports; trigger clears them on any source edit."""
    now = now or datetime.now(timezone.utc)
    report = row.get("performance_attribution")
    if not isinstance(report, dict) or report.get("version") != "v1.0" or report.get("engine_version") != ENGINE_VERSION:
        return "missing_or_invalidated"
    try:
        nav, tx, _ = parse_inputs(row)
        if (report.get("nav_as_of") != str(max(nav).date())
                or report.get("ledger_count") != len(tx)
                or report.get("history_count") != len(nav)
                or not isinstance(report.get("pnl"), dict) or not report["pnl"]):
            return "source_mismatch"
        from performance_ops_v108 import base_stamp
        stamp = datetime.fromisoformat(str(base_stamp(report)).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return "invalid_report_timestamp"
        age = (now - stamp).total_seconds()
        if age < 0:
            return "invalid_report_timestamp"
        # A weekly refresh catches delayed/revised factors and prices even
        # without a new NAV. Failed factor downloads retry on the next check.
        factor = report.get("factor")
        if not isinstance(factor, dict) or factor.get("status") == "UNAVAILABLE":
            if age >= 86400:
                return "retry_factor_source"
        if age >= 7 * 86400:
            return "weekly_source_refresh"
        return None
    except (KeyError, TypeError, ValueError, OverflowError):
        return "invalid_report_metadata"


# Log only fixed stages, exception class, recognized API error codes and
# project source line numbers. Never log exception messages or payloads.
def safe_failure(stage, exc):
    error_type=type(exc).__name__
    code=getattr(exc,"code",None)
    safe_code=code if isinstance(code,str) and re.fullmatch(r"(?:[45][0-9]{2}|[0-9A-Z]{5}|PGRST[0-9]{3})",code) else "-"
    # Map exact known cancellation messages to fixed labels; never print message text.
    category=("GATEWAY_OR_TRANSPORT" if transient_publish_error(exc) or safe_code=="525" else
              "DATABASE_REJECTED" if safe_code!="-" else "UNCLASSIFIED")
    cancellation="-"
    if safe_code=="57014":
        message=getattr(exc,"message",None)
        cancellation={"canceling statement due to statement timeout":"STATEMENT_TIMEOUT",
                      "canceling statement due to user request":"USER_CANCEL"}.get(message,"QUERY_CANCELED") if isinstance(message,str) else "QUERY_CANCELED"
    frames=[f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(exc.__traceback__)
            if Path(f.filename).resolve().parent==Path(__file__).resolve().parent]
    print("PERFORMANCE_ATTRIBUTION_FAILURE",f"stage={stage}",f"type={error_type}",
          f"code={safe_code}",f"category={category}",f"cancellation={cancellation}",f"location={','.join(frames[-4:]) or '-'}",flush=True)

@contextmanager
def publish_stage(name):
    print("PERFORMANCE_ATTRIBUTION_STAGE",name,flush=True)
    started=time.monotonic()
    try:
        yield
    except Exception as exc:
        safe_failure(name,exc)
        raise
    print("PERFORMANCE_ATTRIBUTION_STAGE_OK",name,flush=True)
    print("PERFORMANCE_ATTRIBUTION_STAGE_SECONDS",name,round(time.monotonic()-started,3),flush=True)

def _exact_json_loads(text):
    """Decode JSON number tokens as exact decimals, not binary floats."""
    def reject_constant(_):
        raise ValueError("Nonfinite JSON number")
    def unique_object(pairs):
        result={}
        for k,v in pairs:
            if k in result:
                raise ValueError("Duplicate JSON key")
            result[k]=v
        return result
    return json.loads(text,parse_int=Decimal,parse_float=Decimal,
                      parse_constant=reject_constant,object_pairs_hook=unique_object)

def _json_difference(expected,actual):
    # Object key order is immaterial. Numeric values compare exactly as
    # decimals; booleans are not numbers. All other values remain strict.
    if type(expected) is not type(actual):
        return "TYPE"
    if isinstance(expected,dict):
        if expected.keys()!=actual.keys():
            return "OBJECT_KEYS"
        for k in expected:
            reason=_json_difference(expected[k],actual[k])
            if reason:
                return reason
        return None
    if isinstance(expected,list):
        if len(expected)!=len(actual):
            return "ARRAY_LENGTH"
        for a,b in zip(expected,actual):
            reason=_json_difference(a,b)
            if reason:
                return reason
        return None
    if expected!=actual:
        return "NUMBER" if isinstance(expected,Decimal) else "VALUE"
    return None

# Only fixed schema names may appear in failure logs, never dynamic
# asset keys, values, report contents or JSON parsing exception messages.
_READBACK_SECTIONS=frozenset(("aos_weekly_brief","version","engine_version","financial_econometrics","agent_mc_reference_v18610","monte_carlo_research","monte_carlo_prospective","monte_carlo_dcc_prospective","mc_optimizer_research","mc_optimizer_prospective",
    "production_diagnostics","decision_attribution","portfolio_policy_monitoring",
    "benchmark_governance","active_risk_attribution","actual_portfolio_reconciliation",
    "actual_portfolio_audit","quality","point_in_time","brinson","historical_brinson",
    "total_return_attribution","attribution_quality_gate","quality_diagnostics",
    "cashflow_attribution","factor_risk_budget","regime_factor_research","nav_change_attribution",
    "portfolio_risk","currency_pnl_attribution","generated_at","nav_as_of",
    "ledger_count","history_count","pnl","factor","rolling_factor","execution_permission","notes"))

def verify_report_readback(expected, actual_text):
    """Verify every stored JSON value from textual JSONB output.
    Scientific and expanded notation are equivalent only at exact equality.
    No rounding or tolerance.
    """
    if not isinstance(actual_text,str):
        print("PERFORMANCE_ATTRIBUTION_READBACK_MISMATCH section=ROOT kind=MISSING_TEXT",flush=True)
        raise RuntimeError("Missing textual report read-back")
    left=_exact_json_loads(json.dumps(expected,allow_nan=False,ensure_ascii=False,separators=(",",":")))
    try:
        right=_exact_json_loads(actual_text)
    except (ValueError,TypeError,ArithmeticError):
        print("PERFORMANCE_ATTRIBUTION_READBACK_MISMATCH section=ROOT kind=INVALID_JSON",flush=True)
        raise RuntimeError("Invalid textual report read-back") from None
    section="ROOT"
    if not isinstance(left,dict) or not isinstance(right,dict):
        reason="TYPE"
    elif left.keys()!=right.keys():
        reason="OBJECT_KEYS"
    else:
        reason=None
        priority=("generated_at","engine_version","nav_as_of","ledger_count","history_count")
        for k in [k for k in priority if k in left]+[k for k in left if k not in priority]:
            reason=_json_difference(left[k],right[k])
            if reason:
                section=k if k in _READBACK_SECTIONS else "OTHER"
                break
    if reason:
        print("PERFORMANCE_ATTRIBUTION_READBACK_MISMATCH",f"section={section}",f"kind={reason}",flush=True)
        raise RuntimeError("Read-back differs from published report")

def split_private_report(report,report_id):
    """Keep every detailed research value, replacing only its parent entry."""
    detail=report["financial_econometrics"]
    if not isinstance(detail,dict) or detail.get("research_only") is not True or detail.get("execution_permission") is not False:
        raise ValueError("Invalid research detail")
    manifest={"storage":"SPLIT_V1","report_id":str(uuid.UUID(str(report_id))),
              "version":detail["version"],"status":detail["status"],
              "research_only":True,"execution_permission":False}
    return {**report,"financial_econometrics":manifest},detail

CHUNK_BYTES=1_000_000
MAX_DETAIL_BYTES=64_000_000
MAX_CHUNKS=128

def prepare_chunked_report(report,report_id):
    summary,detail=split_private_report(report,report_id)
    data=json.dumps(detail,allow_nan=False,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    if not 0<len(data)<=MAX_DETAIL_BYTES:raise ValueError("Invalid detail size")
    parts=[];start=0
    while start<len(data):
        end=min(start+CHUNK_BYTES,len(data))
        # UTF-8 continuation bytes must remain with their leading byte.
        while end<len(data) and data[end]&0xc0==0x80:end-=1
        if end<=start:raise ValueError("Invalid chunk boundary")
        parts.append(data[start:end].decode("utf-8"))
        start=end
    if len(parts)>MAX_CHUNKS:raise ValueError("Too many detail chunks")
    summary["financial_econometrics"].update(detail_format="CHUNKED_JSON_V1",
        part_count=len(parts),detail_bytes=len(data),detail_sha256=hashlib.sha256(data).hexdigest())
    return summary,detail,parts

def stage_detail_chunks(client,row_id,report_id,parts):
    for i,body in enumerate(parts):
        args={"p_row_id":row_id,"p_report_id":report_id,"p_part_no":i,"p_body":body,
              "p_sha256":hashlib.sha256(body.encode("utf-8")).hexdigest()}
        try:
            result=client.rpc("stage_econometrics_chunk_v133",args).execute().data
        except Exception as exc:
            # The exact same UUID/index/content is safe to retry once.
            safe_failure("CHUNK_STAGE_RETRY",exc)
            time.sleep(1)
            result=client.rpc("stage_econometrics_chunk_v133",args).execute().data
        if result is not True:raise RuntimeError("Chunk refused")
        print("PERFORMANCE_ATTRIBUTION_CHUNK_STAGED",i+1,len(parts),flush=True)

def fetch_parent_text(client,table,row_id):
    return client.table(table).select("report_text:performance_attribution::text").eq("id",row_id).single().execute().data.get("report_text")

def finalize_chunked_report(client,table,row_id,row,summary):
    previous=row.get("performance_attribution")
    previous_stamp=previous.get("generated_at") if isinstance(previous,dict) else None
    args={"p_row_id":row_id,"p_ledger":row["ledger_data"],"p_history":row["history_data"],
          "p_policy":row.get("attribution_benchmark_policy"),"p_previous_generated_at":previous_stamp,"p_report":summary}
    try:
        result=client.rpc("finalize_econometrics_report_v133",args).execute().data
    except Exception as exc:
        # A gateway may lose a successful commit's response. Never blindly
        # repeat finalize or overwrite a newer manifest; prove exact identity.
        safe_failure("FINALIZE_AMBIGUOUS",exc)
        try:
            verify_report_readback(summary,fetch_parent_text(client,table,row_id))
        except Exception:
            raise exc from None
        print("PERFORMANCE_ATTRIBUTION_FINALIZE_RECOVERED",flush=True)
        return
    if result is not True:
        print("PERFORMANCE_ATTRIBUTION_CAS_REFUSED",flush=True)
        raise RuntimeError("Publish refused: source or previous report changed")

def transient_publish_error(exc):
    """Known gateway/transport errors only; do not log response body or data."""
    code=str(getattr(exc,"code","") or "")
    if code in ("408","429","500","502","503","504","520","522","524","57014","PGRST000","PGRST001","PGRST002","PGRST003"):
        return True
    return type(exc).__name__ in ("ReadTimeout","ConnectTimeout","ConnectError","ReadError","RemoteProtocolError") or (
        type(exc).__name__=="APIError" and code in ("","None","-"))


def seal_chunked_report(client,row_id,summary):
    """Recover ambiguous responses only by the existing idempotent exact-manifest RPC.
    This is in-process recovery, not a durable cross-run checkpoint.
    """
    args={"p_row_id":row_id,"p_manifest":summary["financial_econometrics"]}
    for attempt in range(3):
        try:
            result=client.rpc("seal_econometrics_report_v135",args).execute().data
        except Exception as exc:
            safe_failure("SEAL_AMBIGUOUS",exc)
            if attempt==2 or not transient_publish_error(exc):raise
            print("PUB_V136_SEAL_RETRY_SAME_MANIFEST",attempt+1,flush=True)
            time.sleep(2*(attempt+1))
            continue
        if result is not True:raise RuntimeError("Seal refused")
        if attempt:print("PUB_V136_SEAL_IDENTITY_CONFIRMED",flush=True)
        return

class PublishCASConflict(RuntimeError):
    def __init__(self,fields=(),rebuild=False):
        super().__init__("Publish refused: source or previous report changed")
        self.fields=tuple(fields)
        self.rebuild=rebuild

def cas_conflict(client,table,row_id,original):
    """Read only the CAS inputs; emit fixed field names, never their values.
    A post-refusal read is diagnostic, not an atomic proof of the conflict.
    """
    try:
        actual=client.table(table).select("ledger_data,history_data,attribution_benchmark_policy,performance_attribution").eq("id",row_id).single().execute().data
        if not isinstance(actual,dict) or not all(k in actual for k in ("ledger_data","history_data","attribution_benchmark_policy","performance_attribution")):
            raise ValueError("CAS_READBACK_UNAVAILABLE")
        def equal(a,b):
            return _json_difference(_exact_json_loads(json.dumps(a,allow_nan=False)),_exact_json_loads(json.dumps(b,allow_nan=False))) is None
        fields=[k for k in ("ledger_data","history_data","attribution_benchmark_policy") if not equal(original.get(k),actual[k])]
        def identity(p):
            if p is None:return None
            if not isinstance(p,dict) or not isinstance(p.get("generated_at"),str):
                raise ValueError("CAS_PARENT_IDENTITY_UNAVAILABLE")
            return (p["generated_at"],p.get("report_id"),(p.get("financial_econometrics") or {}).get("report_id"))
        before=identity(original.get("performance_attribution"))
        after=identity(actual["performance_attribution"])
        changed=before!=after
        # Never automatically displace another publisher's new report. A source
        # change with an unchanged or invalidated (null) parent permits a fresh build.
        rebuild=bool(fields) and (not changed or after is None)
        if changed:fields.append("performance_attribution")
        print("PUB_V136_CAS_DIAGNOSTIC",",".join(fields) or "UNCONFIRMED",flush=True)
        return PublishCASConflict(fields,rebuild)
    except Exception as exc:
        safe_failure("CAS_DIAGNOSTIC_UNAVAILABLE",exc)
        return PublishCASConflict()

def run_with_cas_rebuild(run,session_factory,mode,*,clock=time.monotonic):
    """At most one full rebuild with a fresh runtime, never a stale CAS retry."""
    started=clock()
    for attempt in range(2):
        try:
            with session_factory():return run()
        except PublishCASConflict as exc:
            if attempt or not exc.rebuild or mode not in ("BASE","ECON","ALL","LEGACY") or clock()-started>20*60:
                raise
            print("PUB_V136_REBUILD_FRESH_SOURCE",flush=True)
            time.sleep(2)


def finalize_sealed_report(client,table,row_id,row,summary):
    """Single bounded retry of the same UUID under DB CAS; no stale overwrite."""
    previous=row.get("performance_attribution")
    stamp=previous.get("generated_at") if isinstance(previous,dict) else None
    prev_id=(previous.get("financial_econometrics") or {}).get("report_id") if isinstance(previous,dict) else None
    args={"p_row_id":row_id,"p_ledger":row["ledger_data"],"p_history":row["history_data"],
          "p_policy":row.get("attribution_benchmark_policy"),"p_previous_generated_at":stamp,"p_report":summary}
    for attempt in range(2):
        try:
            result=client.rpc("finalize_econometrics_report_v135",args).execute().data
        except Exception as exc:
            safe_failure("FINALIZE_V135_AMBIGUOUS",exc)
            try:
                raw=fetch_parent_text(client,table,row_id)
                actual=_exact_json_loads(raw) if isinstance(raw,str) else None
                if actual is not None and _json_difference(_exact_json_loads(json.dumps(summary,allow_nan=False)),actual) is None:
                    print("PERFORMANCE_ATTRIBUTION_FINALIZE_RECOVERED",flush=True)
                    return
                unchanged=(actual is None and previous is None) or (
                    isinstance(actual,dict) and actual.get("generated_at")==stamp and
                    (actual.get("financial_econometrics") or {}).get("report_id")==prev_id)
            except Exception:
                raise exc from None
            if attempt or not unchanged or not transient_publish_error(exc):raise
            print("PERFORMANCE_ATTRIBUTION_FINALIZE_RETRY_SAME_CAS",flush=True)
            time.sleep(2)
            continue
        if result is not True:
            print("PERFORMANCE_ATTRIBUTION_CAS_REFUSED",flush=True)
            raise cas_conflict(client,table,row_id,row)
        return


# PUB 1.3.7: retries are confined to idempotent reads; never retry a
# successful-but-invalid response, republish, or disable TLS verification.
def transient_readback_error(exc):
    code=str(getattr(exc,"code","") or "")
    if code in ("408","429","500","502","503","504","520","522","524","525","PGRST000","PGRST001","PGRST002","PGRST003"):
        return True
    if code=="57014":
        return getattr(exc,"message",None)=="canceling statement due to statement timeout"
    return type(exc).__name__ in ("ReadTimeout","ConnectTimeout","ConnectError","ReadError","RemoteProtocolError") and code in ("","None","-")

class ReadbackRetryBudget:
    """Two retries per call and eight extra requests across one verification."""
    def __init__(self):
        self.remaining=8

    def read(self,operation,stage):
        for attempt in range(3):
            try:
                return operation()
            except Exception as exc:
                if not transient_readback_error(exc) or attempt==2 or self.remaining<=0:
                    raise
                self.remaining-=1
                safe_failure(stage,exc)
                print("PUB_V137_READ_RETRY",stage,"attempt="+str(attempt+1),
                      "remaining="+str(self.remaining),flush=True)
                time.sleep(2**attempt)

def read_chunk(client,row_id,report_id,i,budget):
    return budget.read(lambda:client.rpc("verify_econometrics_chunk_v133",
        {"p_row_id":row_id,"p_report_id":report_id,"p_part_no":i}).execute().data,"CHUNK_READ_RETRY")

def read_parent_retry(client,table,row_id,budget):
    return budget.read(lambda:fetch_parent_text(client,table,row_id),"PARENT_READ_RETRY")

def readback_chunks(client,row_id,report_id,parts,detail,*,budget=None):
    budget=budget if budget is not None else ReadbackRetryBudget()
    actual=[]
    for i,expected in enumerate(parts):
        body=read_chunk(client,row_id,report_id,i,budget)
        if not isinstance(body,str) or body!=expected:
            print("PERFORMANCE_ATTRIBUTION_CHUNK_MISMATCH",i+1,flush=True)
            raise RuntimeError("Chunk readback differs")
        actual.append(body)
    verify_report_readback({"financial_econometrics":detail},'{"financial_econometrics":'+''.join(actual)+'}')

def readback_chunk_digests(client,row_id,report_id,parts,detail,*,budget):
    """Verify exact stored bytes by server-computed SHA-256, without downloading bodies."""
    if not 1<=len(parts)<=MAX_CHUNKS:
        raise RuntimeError("Digest readback invalid part count")
    for i,expected in enumerate(parts):
        data=expected.encode("utf-8")
        if not 0<len(data)<=CHUNK_BYTES:
            raise RuntimeError("Digest readback invalid part size")
        result=budget.read(lambda:client.rpc("verify_econometrics_chunk_digest_v133b",
            {"p_row_id":row_id,"p_report_id":report_id,"p_part_no":i}).execute().data,
            "CHUNK_DIGEST_READ_RETRY")
        if (not isinstance(result,dict) or set(result)!={"part_no","bytes","sha256"}
                or type(result["part_no"]) is not int or result["part_no"]!=i
                or type(result["bytes"]) is not int or result["bytes"]!=len(data)
                or result["sha256"]!=hashlib.sha256(data).hexdigest()):
            print("PERFORMANCE_ATTRIBUTION_CHUNK_DIGEST_MISMATCH",i+1,flush=True)
            raise RuntimeError("Chunk digest readback differs")
    verify_report_readback({"financial_econometrics":detail},'{"financial_econometrics":'+''.join(parts)+'}')


def verify_published_readback(client,table,row_id,report_id,summary,parts,detail):
    budget=ReadbackRetryBudget()
    try:
        with publish_stage("READBACK_VERIFY"):
            verify_report_readback(summary,read_parent_retry(client,table,row_id,budget))
        with publish_stage("DETAIL_READBACK_VERIFY"):
            if os.getenv("DB_CHUNK_DIGEST_READBACK_ENABLED","false").lower()=="true":
                readback_chunk_digests(client,row_id,report_id,parts,detail,budget=budget)
                print("DB_CHUNK_DIGEST_READBACK_PASS",flush=True)
            else:
                readback_chunks(client,row_id,report_id,parts,detail,budget=budget)
            verify_report_readback(summary,read_parent_retry(client,table,row_id,budget))
    except Exception as exc:
        print("PUB_V137_PUBLISHED_READBACK_INCOMPLETE",
              "TRANSPORT" if transient_readback_error(exc) else "INTEGRITY_OR_UNAVAILABLE",
              "DO_NOT_AUTOMATICALLY_REPUBLISH",flush=True)
        raise

def read_prior_econometrics(client,row,row_id,*,strict=False):
    """Read only the current authenticated private manifest; never cache in Actions."""
    def unavailable(reason):
        if strict:raise ValueError(reason)
        return None
    try:
        parent=row.get("performance_attribution")
        if not isinstance(parent,dict) or parent.get("engine_version")!=ENGINE_VERSION:return unavailable("OPS_READ_ENGINE_MISMATCH")
        manifest=parent.get("financial_econometrics")
        if not isinstance(manifest,dict) or manifest.get("detail_format")!="CHUNKED_JSON_V1" or manifest.get("research_only") is not True:return unavailable("OPS_READ_MANIFEST_INVALID")
        n=manifest.get("part_count");size=manifest.get("detail_bytes")
        if type(n) is not int or not 1<=n<=MAX_CHUNKS or type(size) is not int or not 1<=size<=MAX_DETAIL_BYTES:return unavailable("OPS_READ_MANIFEST_INVALID")
        rid=str(uuid.UUID(manifest["report_id"]))
        parts=[]
        total=0
        digest=hashlib.sha256()
        budget=ReadbackRetryBudget()
        for i in range(n):
            body=read_chunk(client,row_id,rid,i,budget)
            if not isinstance(body,str):return unavailable("OPS_READ_CHUNK_MISSING")
            data=body.encode("utf-8");total+=len(data)
            if total>size or total>MAX_DETAIL_BYTES:return unavailable("OPS_READ_SIZE_MISMATCH")
            digest.update(data);parts.append(body)
        if total!=size:return unavailable("OPS_READ_SIZE_MISMATCH")
        if digest.hexdigest()!=manifest.get("detail_sha256"):return unavailable("OPS_READ_HASH_MISMATCH")
        detail=json.loads("".join(parts))
        if not isinstance(detail,dict) or detail.get("version")!=manifest.get("version") or detail.get("status")!="RESEARCH_ONLY":return unavailable("OPS_READ_DETAIL_INVALID")
        return detail
    except Exception as exc:
        if strict:
            if type(exc) is ValueError and str(exc) in {"OPS_READ_ENGINE_MISMATCH","OPS_READ_MANIFEST_INVALID","OPS_READ_CHUNK_MISSING","OPS_READ_SIZE_MISMATCH","OPS_READ_HASH_MISMATCH","OPS_READ_DETAIL_INVALID"}:raise
            raise ValueError("OPS_READ_RPC_OR_DECODE_FAILED") from None
        print("ECON_INCREMENTAL_PRIOR_UNAVAILABLE",flush=True)
        return None

def main():
    from perf_control_base_v103 import guard_controller
    guard_controller(os.environ)
    from perf_publisher_coordination_v103 import require_publisher_claim
    require_publisher_claim(os.environ)
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    with publish_stage("CONNECT_AND_FETCH"):
        client=q.connect_supabase()
        row=q.fetch_portfolio_row(client)
    from performance_ops_v108 import MODES, weekly_mc, reuse_report, annotate, base_stamp, optimizer_refresh_requested, carry_verified_optimizer
    mode=os.getenv("OPS_MODE","LEGACY")
    if mode not in MODES:raise ValueError("OPS_MODE_INVALID")
    reuse=mode in ("MC","MC_OPT")
    if reuse and os.getenv("PUB_V135_ENABLED","false").lower()!="true":
        print("OPS_REUSE_REQUIRES_SEALED_PUBLISH",flush=True)
        raise RuntimeError("OPS_REUSE_REQUIRES_SEALED_PUBLISH")
    if not reuse and os.getenv("ATTRIBUTION_IF_STALE", "false").lower() == "true":
        reason = refresh_reason(row)
        if reason is None:
            print("PERFORMANCE_ATTRIBUTION_SKIPPED current report is fresh")
            return "FRESH_SKIP"
        print("PERFORMANCE_ATTRIBUTION_REFRESH", reason)
    from econometrics_runtime import CURRENT,timed,commit_reuse,abandon_current_reuse
    runtime=CURRENT.get()
    if reuse:
        with publish_stage("OPS_REUSE_VERIFIED_ECON"):
            try:
                detail=read_prior_econometrics(client,row,int(q.PORTFOLIO_ROW_ID),strict=True)
                report=reuse_report(row,detail,ENGINE_VERSION,refresh_reason)
                report["generated_at"]=base_stamp(report)
                from econometrics_report import validate_report
                validate_report(detail)
            except Exception as exc:
                from performance_ops_v108 import reuse_failure_code
                reason=reuse_failure_code(exc,runtime)
                print("OPS_REUSE_BLOCKED reason="+reason,flush=True)
                # A rebuild is not a generic remedy for corruption or a
                # runner mismatch. Never weaken validation or auto-publish.
                raise RuntimeError("OPS_REUSE_BLOCKED") from None
    else:
        if runtime is not None and runtime.incremental:
            runtime.prior=timed("private.prior_read",read_prior_econometrics,client,row,int(q.PORTFOLIO_ROW_ID))
        with publish_stage("BUILD_REPORT"):
            report=timed("private.build_report",build,row)
    if mode=="DIAGNOSTICS":
        if report.get("financial_econometrics",{}).get("status")!="RESEARCH_ONLY":
            print("OPS_DIAGNOSTICS_ECON_BLOCKED_NO_PUBLICATION",flush=True)
            raise RuntimeError("OPS_DIAGNOSTICS_ECON_BLOCKED")
        print("OPS_DIAGNOSTICS_COMPLETE_NO_PUBLICATION",flush=True)
        return "DIAGNOSTICS_ONLY"
    updated=set()
    verified_retained=set()
    # Archive is optional; installation of the private service-only RPC
    # explicitly activates it. Failure never blocks the existing report.
    econ=report.get("financial_econometrics",{})
    # A correlated BASE may publish the report, not append optional research vintages.
    allow_archive_write=not bool(os.environ.get("PERF_CONTROL_REQUEST",""))
    if not reuse and econ.get("status")=="RESEARCH_ONLY":
        from econometrics_vintage_archive import archive_status
        from econometrics_pit_audit import read_audit
        from econometrics_report import validate_report
        with publish_stage("ARCHIVE_VINTAGE"):
            econ["vintage_archive"]=archive_status(econ,client,allow_write=allow_archive_write)
            econ["phases"]["1.0.3"]=econ["vintage_archive"]["status"]
            econ["summary_markdown"]+="\n\n- Private vintage archive: "+econ["vintage_archive"]["status"]
        with publish_stage("PIT_EVIDENCE_AUDIT"):
            econ["pit_evidence_audit"]=read_audit(econ["panel"],client)
            econ["summary_markdown"]+="\n- Historical PIT evidence audit: "+econ["pit_evidence_audit"]["audit_status"]+" (certification remains blocked)"
        from econometrics_prospective_controller import capture_status
        with publish_stage("PROSPECTIVE_ARCHIVE"):
            econ["prospective"]=capture_status(econ,client,allow_write=allow_archive_write)
            econ["phases"]["1.5.20"]=econ["prospective"]["status"]
            econ["summary_markdown"]+="\n- Prospective archive: "+econ["prospective"]["status"]
        from econometrics_prospective_economic import collect as collect_prospective_economic
        with publish_stage("PROSPECTIVE_ECONOMIC"):
            econ["prospective_economic"]=collect_prospective_economic(client,econ["prospective"])
            econ["phases"]["1.5.21"]=econ["prospective_economic"]["status"]
            econ["summary_markdown"]+="\n- Prospective economics: "+econ["prospective_economic"]["status"]
        from econometrics_lifecycle import final as final_lifecycle
        with publish_stage("MODEL_LIFECYCLE"):
            econ["model_lifecycle"]=timed("private.lifecycle",final_lifecycle,econ)
            econ["phases"].update(econ["model_lifecycle"]["phases"])
            econ["phases"]["1.6"]=econ["model_lifecycle"]["status"]
            econ["summary_markdown"]+="\n- Model lifecycle: "+econ["model_lifecycle"]["status"]+"; production BLOCKED"
        with publish_stage("VALIDATE_ECONOMETRICS"):
            timed("private.final_validation",validate_report,econ)
    # Optional independent weekly archive, without expensive retrospective reruns.
    if not reuse and (os.getenv("MC_PROSPECTIVE_ENABLED","false").lower()=="true" or os.getenv("MC_PRIVATE_REPORT_ENABLED","false").lower()=="true"):
        from contextlib import redirect_stdout,redirect_stderr
        with publish_stage("MC_PROSPECTIVE_ARCHIVE"):
            try:
                from monte_carlo_prospective import capture_status as mc_capture_status
                with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                    report["monte_carlo_prospective"]=clean_json(mc_capture_status(
                        report,econ,client,enabled=os.getenv("MC_PROSPECTIVE_ENABLED","false").lower()=="true"))
            except Exception:
                report["monte_carlo_prospective"]={"version":"MC 2.6.16","protocol":"MC_STATIC_HS_ROLLING52_V1",
                    "status":"ARCHIVE_FAILED","research_only":True,"execution_permission":False,
                    "archived_weeks":0,"first_origin":None,"last_origin":None,"scores":[]}
    # Independent forward-only DCC archive; the cheap weekly collection does not
    # require opt-in retrospective simulations and never publishes raw archive rows.
    if not reuse and (os.getenv("MC_DCC_PROSPECTIVE_ENABLED","false").lower()=="true" or os.getenv("MC_PRIVATE_REPORT_ENABLED","false").lower()=="true"):
        from contextlib import redirect_stdout,redirect_stderr
        with publish_stage("MC_DCC_PROSPECTIVE_ARCHIVE"):
            try:
                from monte_carlo_dcc_prospective import capture_status as dcc_capture_status
                with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                    report["monte_carlo_dcc_prospective"]=clean_json(dcc_capture_status(
                        report,econ,client,enabled=os.getenv("MC_DCC_PROSPECTIVE_ENABLED","false").lower()=="true"))
            except Exception:
                report["monte_carlo_dcc_prospective"]={"version":"MC 2.7.12","protocol":"MC_DCC_SHRINKAGE_LEAD1_V1",
                    "status":"ARCHIVE_FAILED","research_only":True,"execution_permission":False,
                    "trade_signal_enabled":False,"archived_weeks":0,"forecast_weeks":0,"scores":[]}
    # Research-only Monte Carlo is derived from this exact report before the
    # existing atomic parent/chunk publication; never logs holdings or metrics.
    # A Monte Carlo failure must not block unrelated private attribution.
    scheduled_mc=weekly_mc(mode,os.environ)
    if scheduled_mc or mode in ("MC","ALL") or (mode=="LEGACY" and os.getenv("MC_PRIVATE_REPORT_ENABLED","false").lower()=="true"):
        updated.add("monte_carlo_research")
        from contextlib import redirect_stdout,redirect_stderr
        with publish_stage("MONTE_CARLO_RESEARCH"):
            try:
                from monte_carlo_acceptance import build as build_mc
                with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                    mc_innovation=os.getenv("MC_INNOVATION_DIAGNOSTICS_ENABLED","false").lower()=="true"
                    mc_report=build_mc(report,econ,backtesting=True,origin_budget=int(os.getenv('MC_ORIGIN_BUDGET','104')),innovation_diagnostics=mc_innovation)
                report["monte_carlo_research"]=clean_json(mc_report)
                print("MC_PRIVATE_REPORT_PREPARED",flush=True)
            except Exception:
                report["monte_carlo_research"]={"version":"MC 2.7.11c","status":"BLOCKED",
                    "research_only":True,"execution_permission":False,
                    "trade_signal_enabled":False,"reason":"PRIVATE_RESEARCH_BUILD_FAILED"}
                print("MC_PRIVATE_REPORT_BLOCKED",flush=True)
    # Keep the activated optimizer lane available on every new BASE/ECON/LEGACY
    # parent. Retention requires exact source identity and independent replay;
    # otherwise rebuild under this same publisher lock, not a racing workflow.
    previous=row.get("performance_attribution")
    opt_requested=optimizer_refresh_requested(mode,previous,
        legacy_enabled=(os.getenv("MC_PRIVATE_REPORT_ENABLED","false").lower()=="true" or
                        os.getenv("MC_OPTIMIZER_RESEARCH_ENABLED","false").lower()=="true"),
        prospective_enabled=os.getenv("MC_ALLOC_PROSPECTIVE_ENABLED","false").lower()=="true")
    def verify_optimizer_carry(candidate,detail):
        from mc_optimizer_cro_source_audit import verify_cro,verify_matching
        from mc_optimizer_cro_candidates_v211 import verify
        verify_cro(candidate,detail)
        verify_matching(candidate,detail)
        return verify(candidate,detail,candidate["nav_as_of"]).get("status")=="RESEARCH_ONLY"
    if opt_requested and mode in ("BASE","ECON","LEGACY"):
        with publish_stage("MC_OPTIMIZER_RETENTION_CHECK"):
            if carry_verified_optimizer(report,previous,econ,verify=verify_optimizer_carry):
                verified_retained.add("mc_optimizer_research")
                print("MC_OPTIMIZER_RETAINED_VERIFIED_SOURCE",flush=True)
    if opt_requested and "mc_optimizer_research" not in verified_retained:
        updated.add("mc_optimizer_research")
        with publish_stage("MC_OPTIMIZER_RESEARCH"):
            try:
                from mc_optimizer_research import build as build_optimizer_research
                from contextlib import redirect_stdout,redirect_stderr
                with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                    report["mc_optimizer_research"]=clean_json(build_optimizer_research(report,econ))
            except Exception:
                report["mc_optimizer_research"]={"version":"MC OPT 2.0.9i","status":"BLOCKED",
                    "research_only":True,"execution_permission":False,"trade_signal_enabled":False,
                    "optimizer_permission":False,"reason":"PRIVATE_RESEARCH_BUILD_FAILED"}
    # Independent allocation archive; no need to enable expensive retrospective research.
    if not reuse and (os.getenv("MC_ALLOC_PROSPECTIVE_ENABLED","false").lower()=="true" or "mc_optimizer_research" in report):
        with publish_stage("MC_ALLOC_PROSPECTIVE"):
            try:
                from mc_optimizer_prospective import capture_status
                from mc_optimizer_governance import governance
                from contextlib import redirect_stdout,redirect_stderr
                with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                    report["mc_optimizer_prospective"]=clean_json(capture_status(report,econ,client,
                        enabled=os.getenv("MC_ALLOC_PROSPECTIVE_ENABLED","false").lower()=="true"))
                if "mc_optimizer_research" in report:
                    report["mc_optimizer_research"]["governance"]=governance(report["mc_optimizer_research"],report["mc_optimizer_prospective"])
            except Exception:
                report["mc_optimizer_prospective"]={"version":"MC OPT 2.0.8f","status":"ARCHIVE_FAILED",
                    "research_only":True,"execution_permission":False,"optimizer_permission":False,"trade_signal_enabled":False}
    # Narrow reference for enabled weekly AGENT research, separate from optional full MC report.
    if not reuse and os.getenv("AGENT_MC_REFERENCE_ENABLED","false")=="true":
        with publish_stage("AGENT_MC_REFERENCE"):
            try:
                from cro_governed_evidence_v18610 import build_reference
                report["agent_mc_reference_v18610"]=clean_json(build_reference(report,econ))
            except Exception:
                report["agent_mc_reference_v18610"]={"version":"AGENT_MC_REFERENCE_V18610","status":"BLOCKED","research_only":True,"execution_permission":False}
    if reuse and "mc_optimizer_research" in updated:
        from mc_optimizer_governance import governance
        report["mc_optimizer_research"]["governance"]=governance(report["mc_optimizer_research"],report.get("mc_optimizer_prospective"))
    if not reuse and econ.get("status")=="RESEARCH_ONLY":
        # Only attach to the authenticated detail after core research validation.
        try:
            from offline_econ.workspace import project
            econ["estimator_workspace"]=project(econ["panel"])
        except Exception:
            econ["estimator_workspace"]={"version":1,"status":"UNAVAILABLE","research_only":True,"execution_permission":False}
    # For reuse, the original base time remains separately visible and controls freshness.
    # Never return an old skipped module as if it was calculated on a rebuilt market panel.
    stamp=datetime.now(timezone.utc).isoformat()
    annotate(report,row.get("performance_attribution"),mode,reuse=reuse,updated=updated,now=stamp,verified_retained=verified_retained)
    # A reused base must never inherit the new publication time or revision.
    report.pop("commit_sha",None)
    report["generated_at"]=stamp
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from aos.weekly_brief import build as build_weekly_brief
        report["aos_weekly_brief"] = build_weekly_brief(row, report)
    except Exception:
        report["aos_weekly_brief"] = dict(version="AOS_WEEKLY_BRIEF_V1", nav_as_of=report.get("nav_as_of"),
            status="BLOCKED", research_only=True, execution_permission=False, body="週報產生或稽核失敗，請核對本期來源。")
    finally:
        sys.path.pop(0)
    with publish_stage("SERIALIZE_REPORT"):
        report_id=str(uuid.uuid4())
        report['report_id']=report_id
        # Report the checked-out revision, not a guessed branch tip.
        try:
            commit_sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=Path(__file__).resolve().parent.parent,text=True,timeout=5).strip()
        except (OSError,subprocess.SubprocessError):
            commit_sha=""
        expected_sha=os.environ.get("GITHUB_SHA","").strip()
        if re.fullmatch(r"[0-9a-fA-F]{40}",commit_sha) and (not expected_sha or expected_sha.lower()==commit_sha.lower()):
            report["commit_sha"]=commit_sha.lower()
            meta=report["ops_metadata"]
            old=row.get("performance_attribution") or {}
            meta["base_commit_sha"]=(old.get("ops_metadata") or {}).get("base_commit_sha",old.get("commit_sha")) if reuse else commit_sha.lower()
            for key,entry in meta["modules"].items():
                if entry["state"]=="UPDATED":entry["commit_sha"]=commit_sha.lower()
        from perf_publisher_coordination_v103 import bind_report
        report.pop('perf_publication_v103',None) # Never carry an older publication binding.
        bind_report(os.environ,report)
        summary,detail,parts=prepare_chunked_report(report,report_id)
        for label,obj in (("FULL",report),("SUMMARY",summary),("DETAIL",detail)):
            encoded=json.dumps(obj,allow_nan=False,ensure_ascii=False,separators=(",",":")).encode("utf-8")
            print("PERFORMANCE_ATTRIBUTION_PAYLOAD_BYTES",label,len(encoded),flush=True)
            del encoded
        print("PERFORMANCE_ATTRIBUTION_CHUNKS",len(parts),flush=True)
    row_id=int(q.PORTFOLIO_ROW_ID)
    with publish_stage("STAGE_DETAIL_CHUNKS"):
        stage_detail_chunks(client,row_id,report_id,parts)
    sealed=os.getenv("PUB_V135_ENABLED","false").lower()=="true"
    if sealed:
        with publish_stage("SEAL_DETAIL"):
            seal_chunked_report(client,row_id,summary)
    from perf_publication_iam_v113 import iam_enabled, finalize_v113
    with publish_stage("PUBLISH_RPC"):
        if iam_enabled(os.environ):finalize_v113(os.environ,row_id,row,summary)
        elif sealed:finalize_sealed_report(client,q.SUPABASE_TABLE,row_id,row,summary)
        else:finalize_chunked_report(client,q.SUPABASE_TABLE,row_id,row,summary)
    verify_published_readback(client,q.SUPABASE_TABLE,row_id,report_id,summary,parts,detail)
    from perf_publisher_coordination_v103 import record_verified_publication
    record_verified_publication(os.environ,client,summary)
    # Independent research archive is optional; do not alter the published report.
    if not reuse and os.getenv("ECON_RESEARCH_GOVERNANCE_ENABLED","false").lower()=="true":
        if os.getenv("ECON_RESEARCH_GOVERNANCE_V1745_ENABLED","false").lower()=="true":
            from econometrics_research_governance_v1745 import capture as capture_research_governance
            archive_status_v1745=capture_research_governance(client,detail,report_id,report.get("commit_sha",""),
                extended=os.getenv("ECON_RESEARCH_EXTENDED_ENABLED","false").lower()=="true",
                robustness=os.getenv("ECON_RESEARCH_ROBUSTNESS_V177_ENABLED","false").lower()=="true",
                placebo=os.getenv("ECON_RESEARCH_PLACEBO_V178_ENABLED","false").lower()=="true",
                dsr=os.getenv("ECON_RESEARCH_DSR_V179_ENABLED","false").lower()=="true",
                pbo=os.getenv("ECON_RESEARCH_PBO_V1710_ENABLED","false").lower()=="true",
                calendar_alignment=os.getenv("ECON_RESEARCH_CALENDAR_V1712_ENABLED","false").lower()=="true",
                trial_registry=os.getenv("ECON_RESEARCH_REGISTRY_V1713_ENABLED","false").lower()=="true",
                dashboard=os.getenv("ECON_RESEARCH_DASHBOARD_V1711_ENABLED","false").lower()=="true")
            print("ECON_RESEARCH_GOVERNANCE_V1745",archive_status_v1745,flush=True)
        else:
            from econometrics_research_governance_v174 import capture as capture_research_governance
            archive_status_v174=capture_research_governance(client,detail,report_id,report.get("commit_sha",""))
            print("ECON_RESEARCH_GOVERNANCE_V174",archive_status_v174,flush=True)
    # Cleanup is best-effort, separately serialized with stage/finalize.
    # Never make a verified report fail just because cleanup was unavailable.
    try:
        removed=client.rpc("cleanup_econometrics_chunks_v133",{"p_row_id":row_id}).execute().data
        if type(removed) is int and removed>=0:
            print("PERFORMANCE_ATTRIBUTION_EXPIRED_CHUNKS_REMOVED",removed,flush=True)
    except Exception as exc:
        safe_failure("CHUNK_CLEANUP",exc)
    if sealed:
        try:client.rpc("cleanup_econometrics_seals_v135",{"p_row_id":row_id}).execute()
        except Exception as exc:safe_failure("SEAL_CLEANUP",exc)
    if runtime is not None and not reuse:
        if econ.get("status")=="RESEARCH_ONLY":commit_reuse(runtime)
        else:
            abandon_current_reuse(runtime)
            if runtime.incremental:runtime.incremental_status="NO_RESEARCH_REPORT_PUBLISHED"
    if scheduled_mc:
        status=report["monte_carlo_research"]["status"]
        outcome={"RESEARCH_ONLY":"complete","PARTIAL_RESEARCH":"partial"}.get(status,"blocked")
        with open(os.environ["GITHUB_OUTPUT"],"a") as output:
            print("weekly_mc="+outcome,file=output)
    if iam_enabled(os.environ):
        print("PERFORMANCE_ATTRIBUTION_COMMITTED_UNVERIFIED",flush=True)
    else:
        print("PERFORMANCE_ATTRIBUTION_OK",report["nav_as_of"],len(report["pnl"]),report["factor"]["status"])


if __name__=="__main__":
    try:
        from econometrics_runtime import session_from_env
        from perf_control_base_v103 import guard_controller
        from perf_publisher_coordination_v103 import publisher_claim, mark_clean_exit
        guard_controller(os.environ)
        def connect_for_claim():
            if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
                os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
            import update_stock_meta as q
            return q.connect_supabase()
        def checked_head():
            return subprocess.check_output(["git","rev-parse","HEAD"],cwd=Path(__file__).resolve().parent.parent,text=True,timeout=5).strip()
        with publisher_claim(os.environ,connect_for_claim,checked_head):
            result=run_with_cas_rebuild(main,session_from_env,os.getenv("OPS_MODE","LEGACY"))
            mark_clean_exit(os.environ,result)
    except Exception:
        print("PERFORMANCE_ATTRIBUTION_BLOCKED: source, validation or database error; check migrations and credentials")
        raise SystemExit(1)
