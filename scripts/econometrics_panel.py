"""Econometrics 1.0: weekly private panel, explicit vintage/availability contract.

Reuse the already loaded canonical performance market; no downloads or writes here.
A current-vintage quote with an old session date is NOT a historical PIT observation.
"""
from collections import Counter
from datetime import datetime, timezone
import math
import numpy as np
import pandas as pd
from performance_coverage import quote
from performance_calendar import benchmark_calendar,required_session
from performance_portfolio_risk import mark
from performance_oos_extensions import ledger_universe
from performance_oos_coverage import listing_date
from performance_actual_reconciliation import dietz

VERSION="1.0"
WEEKS=208
MAX_WEEKS=520
MOMENTUM={"momentum_1m":4,"momentum_3m":13,"momentum_6m":26,"momentum_12m":52}
COLUMNS=["asset_id","timestamp","decision_at","raw_price","adjusted_price","fx_rate","local_price_return",
         "local_log_return","twd_price_return","twd_log_return","fx_return","local_total_return_proxy",
         "twd_total_return_proxy","twd_total_log_return_proxy",*MOMENTUM,"realized_vol_annual_26w",
         "max_drawdown_52w","market_beta_52w","historical_weight","weight_available_at","ledger_held_before_signal",
         "historical_universe_eligible","market_available_at","quality","price_date","fx_date","reason",
         "valuation_metrics","factor_exposures","captured_native_price","captured_fx_rate","captured_price_date","captured_price_available_at","captured_price_provider"]
NUMERIC=set(COLUMNS[3:22])
FEATURES=list(MOMENTUM)+["realized_vol_annual_26w","max_drawdown_52w","market_beta_52w"]
MARKET_FIELDS=set(COLUMNS[3:21])

def ds(x):return str(pd.Timestamp(x).date())
def decision(d):return pd.Timestamp(d).tz_localize("Asia/Taipei")+pd.Timedelta(hours=23,minutes=59,seconds=59)
def scalar(v):
    return float(v) if v is not None and math.isfinite(float(v)) else None

def valid_series(s):
    if s is None or not isinstance(s,pd.Series) or s.empty:raise ValueError("MISSING_SERIES")
    if not isinstance(s.index,pd.DatetimeIndex) or s.index.tz is not None or not s.index.is_unique or not s.index.is_monotonic_increasing or not (s.index==s.index.normalize()).all():
        raise ValueError("INVALID_OR_DUPLICATE_QUOTE_TIMESTAMPS")
    return s

def source_mark(s,d,t,source,cal=None,age=0):
    s=valid_series(s)
    v=quote(s,d,age,t,source,calendar=cal)
    return float(v),ds(s.loc[:d].index[-1])

def ratio(x,y):
    return x/y-1 if x is not None and y is not None and x>0 and y>0 else None

def contiguous_values(rows,field,n):
    if len(rows)<n:return None
    vals=[r[field] for r in rows[-n:]]
    if any(v is None for v in vals):return None
    return np.asarray(vals,dtype=float)

def panel_mark(spec,market,bmarket,d):
    """Friday cutoff for Saturday decision; never pull later date marks."""
    cutoff=d-pd.Timedelta(days=1);t=spec["ticker"];kind=spec["kind"]
    raw=adj=rate=pdate=fdate=None;reason=None;quality="MISSING"
    try:
        if kind=="asset":
            m=market["assets"][t]
            if spec["identity_status"]!="VERIFIED_PROVIDER_ID":raise ValueError(spec["identity_status"])
            if t in market.get("quarantined",{}):raise ValueError("QUARANTINED_ASSET")
            listed=listing_date({"ticker":t},market)
            if listed is not None and cutoff<listed:raise ValueError("VERIFIED_PRE_LISTING")
            # Reuse existing strict mark rules, including currency and calendar.
            valid_series(m.get("price"))
            if m.get("foreign"):valid_series(market.get("fx"))
            mark(t,m,market["fx"],cutoff)
            cal="XTAI" if m.get("fund") else m.get("calendar")
            raw,pdate=source_mark(m.get("price"),cutoff,t,m.get("source","canonical"),cal,7 if cal else 0)
            rate,fdate=source_mark(market.get("fx"),cutoff,"USD/TWD","canonical FX",age=4) if m.get("foreign") else (1.,None)
            if m.get("bucket")=="crypto":adj=raw
            elif not m.get("fund") and m.get("adjusted_status")=="PROVIDER_ADJUSTED_PROXY":
                try:
                    adj,adate=source_mark(m.get("adjusted_price"),cutoff,t,"provider adjusted",cal,7 if cal else 0)
                    if adate!=pdate:raise ValueError("ADJUSTED_RAW_SESSION_MISMATCH")
                except Exception as e:adj=None;reason=str(e)[:140]
            quality="RETROSPECTIVE_ADJUSTED_PROXY" if adj is not None else "RETROSPECTIVE_PRICE_ONLY"
        elif kind=="benchmark":
            prices,fx=bmarket;cfg=spec["config"];g=spec["bucket"]
            cal=benchmark_calendar(cfg,g)
            if cal is None and g!="crypto":raise ValueError("UNKNOWN_BENCHMARK_CALENDAR")
            adj,pdate=source_mark(prices.get(g),cutoff,t,"shared adjusted benchmark",cal,7 if cal else 0)
            if g=="crypto":raw=adj
            rate,fdate=source_mark(market.get("fx"),cutoff,"USD/TWD","canonical FX",age=4) if spec["currency"]=="USD" else (1.,None)
            quality="RETROSPECTIVE_ADJUSTED_PROXY"
        elif kind=="fx":
            raw,pdate=source_mark(market.get("fx"),cutoff,t,"canonical FX",age=4)
            quality="RETROSPECTIVE_PRICE_ONLY"
        else:raise ValueError("Unsupported mark kind")
    except Exception as e:
        raw=adj=rate=pdate=fdate=None;reason=str(e)[:140]
    return {"raw_price":raw,"adjusted_price":adj,"fx_rate":rate,"price_date":pdate,"fx_date":fdate,
            "quality":quality,"reason":reason}

def captured_weight(captured,t,d):
    # Only dated original, validated automated marks; no current-weight carry.
    c=captured.get(ds(d))
    if not c or c.get("capture_mode")!="automated_completed_daily_marks" or c.get("quote_dates_verified") is not True:return None,None
    try:
        stamp=pd.Timestamp(c["captured_at"])
        if stamp.tzinfo is None or stamp>decision(d) or stamp.tz_convert("Asia/Taipei").date()!=d.date():return None,None
        if c.get("cutoff_date")!=ds(d-pd.Timedelta(days=1)) or c["nav"]<=0:return None,None
        v=c["holdings"].get(t,{}).get("market_value_twd",0.)
        w=float(v/c["nav"])
        return (w,stamp.isoformat()) if 0<=w<=1+1e-8 else (None,None)
    except (KeyError,TypeError,ValueError):return None,None

def captured_market_observation(captured,spec,d):
    """Archived as-observed marks, separate from current-vintage adjusted data.
    Do not infer corporate-action-adjusted return from captured raw prices.
    """
    c=captured.get(ds(d))
    weight,stamp=captured_weight(captured,spec["ticker"],d)
    if stamp is None or spec["identity_status"]!="VERIFIED_PROVIDER_ID":return {}
    h=c["holdings"].get(spec["ticker"])
    if not h or h.get("instrument_id")!=spec.get("provider_symbol") or h.get("currency")!=spec.get("currency"):return {}
    try:
        p=float(h["native_price"]);fx=float(h["fx_to_twd"])
        qdate=ds(h["quote_as_of"]);provider=h["price_provider"]
        if not all(math.isfinite(x) and x>0 for x in (p,fx)) or not provider or qdate>ds(d-pd.Timedelta(days=1)):return {}
        return {"captured_native_price":p,"captured_fx_rate":fx,"captured_price_date":qdate,
                "captured_price_available_at":stamp,"captured_price_provider":provider}
    except (KeyError,ValueError,TypeError):return {}

def archived_capture_view(panel,as_of):
    """Actual timestamped stored observations only, not an investable universe."""
    validate_panel(panel)
    cutoff=pd.Timestamp(as_of)
    if cutoff.tzinfo is None:raise ValueError("Timezone-aware as-of required")
    result=[]
    for values in panel["rows"]:
        r=dict(zip(COLUMNS,values));stamp=r["captured_price_available_at"]
        if stamp is not None and pd.Timestamp(stamp)<=cutoff:
            result.append({k:r[k] for k in ("asset_id","timestamp","captured_native_price","captured_fx_rate","captured_price_date",
                           "captured_price_available_at","captured_price_provider","historical_weight","weight_available_at")})
    return result

def portfolio_week(nav,tx,a,b):
    if a not in nav or b not in nav:return None,"MISSING_NAV_BOUNDARY"
    vals=[]
    dates=sorted(d for d in nav if a<=d<=b)
    try:
        for x,y in zip(dates[:-1],dates[1:]):
            r=dietz(nav,tx,x,y)
            if r["status"]!="OK" or r["dietz_return_pct"]<=-100:raise ValueError("INVALID_DIETZ")
            vals.append(r["dietz_return_pct"]/100)
        return math.expm1(math.fsum(math.log1p(v) for v in vals)),None
    except Exception as e:return None,str(e)[:140]

def validate_panel(panel):
    """Versioned structural and semantic schema; enforce PK and temporal bounds."""
    if panel.get("version")!=VERSION or panel.get("columns")!=COLUMNS or panel.get("research_only") is not True or panel.get("execution_permission") is not False:
        raise ValueError("Invalid panel contract")
    observed=pd.Timestamp(panel["observed_at"])
    if observed.tzinfo is None:raise ValueError("Missing vintage timezone")
    anchors=[pd.Timestamp(d) for d in panel["timestamps"]]
    if not anchors or any(x.tzinfo is not None or x.weekday()!=5 or x!=x.normalize() for x in anchors) or any((y-x).days!=7 for x,y in zip(anchors[:-1],anchors[1:])):raise ValueError("Irregular panel grid")
    assets=panel["assets"]
    if len(assets)!=len({a["asset_id"] for a in assets}):raise ValueError("Duplicate asset identity")
    ids={a["asset_id"] for a in assets};dates=set(panel["timestamps"]);seen=set()
    for row in panel["rows"]:
        if len(row)!=len(COLUMNS):raise ValueError("Invalid row length")
        r=dict(zip(COLUMNS,row));key=(r["asset_id"],r["timestamp"])
        if key in seen or key[0] not in ids or key[1] not in dates:raise ValueError("Duplicate or invalid panel key")
        seen.add(key);d=pd.Timestamp(r["timestamp"]);cutoff=ds(d-pd.Timedelta(days=1))
        if pd.Timestamp(r["decision_at"])!=decision(d):raise ValueError("Invalid decision timestamp")
        for k in NUMERIC:
            v=r[k]
            if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v)):raise ValueError("Invalid numeric field: "+k)
        for k in ("price_date","fx_date"):
            if r[k] is not None and r[k]>cutoff:raise ValueError("Future quote")
        # Market vintage is known only now; historical availability is unknown.
        if r["market_available_at"] is not None:raise ValueError("Unverified historical market availability")
        if r["historical_universe_eligible"] is not None:raise ValueError("No certified historical investable universe")
        w,stamp=r["historical_weight"],r["weight_available_at"]
        if (w is None)!=(stamp is None):raise ValueError("Weight provenance mismatch")
        if stamp is not None:
            z=pd.Timestamp(stamp)
            if z.tzinfo is None or z>decision(d) or z>observed or not 0<=w<=1+1e-8:raise ValueError("Future or invalid captured weight")
        if r["valuation_metrics"] is not None or r["factor_exposures"] is not None:raise ValueError("Unverified historical features")
        archived=[r[k] for k in ("captured_native_price","captured_fx_rate","captured_price_date","captured_price_available_at","captured_price_provider")]
        if any(v is not None for v in archived):
            if any(v is None for v in archived):raise ValueError("Incomplete captured price provenance")
            p,f,qdate,stamp,provider=archived
            z=pd.Timestamp(stamp)
            if (not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0 for v in (p,f)) or
                not isinstance(provider,str) or not provider.strip() or qdate>cutoff or z.tzinfo is None or z>decision(d) or z>observed or stamp!=r["weight_available_at"]):
                raise ValueError("Invalid archived price provenance")
    if len(seen)!=len(ids)*len(dates):raise ValueError("Incomplete explicit grid")
    return True

def pit_training_rows(panel,as_of):
    """Strict admission boundary. No certified quote vintage in current source.
    A future archive adapter must validate its own historical availability schema.
    Never infer availability from the mark date or ledger membership.
    """
    validate_panel(panel)
    t=pd.Timestamp(as_of)
    if t.tzinfo is None:raise ValueError("Timezone-aware training cutoff required")
    return [r for r in panel["rows"] if r[COLUMNS.index("market_available_at")] is not None
            and pd.Timestamp(r[COLUMNS.index("market_available_at")])<=min(t,pd.Timestamp(r[2]))
            and r[COLUMNS.index("historical_universe_eligible")] is True]

def build_panel(nav,raw_tx,adjusted,market,bmarket,governance,captured,*,weeks=WEEKS,observed_at=None):
    observed=pd.Timestamp(observed_at or datetime.now(timezone.utc))
    if observed.tzinfo is None:raise ValueError("Timezone-aware vintage required")
    if not 1<=weeks<=MAX_WEEKS:raise ValueError("Invalid panel horizon")
    if max(nav).date()>observed.tz_convert("Asia/Taipei").date():raise ValueError("Future NAV")
    dates=list(pd.date_range(end=min(max(nav),observed.tz_convert("Asia/Taipei").tz_localize(None).normalize()-pd.Timedelta(days=1)),periods=weeks+1,freq="W-SAT"))
    cfg=governance.get("illustrative_policy",{})
    specs=[];counts=Counter()
    for t,m in sorted(market.get("assets",{}).items()):
        instrument=m.get("instrument_id");currency=m.get("currency")
        if instrument and currency in ("USD","TWD") and not m.get("error"):counts[(instrument.upper(),currency)]+=1
    for t,m in sorted(market.get("assets",{}).items()):
        instrument=m.get("instrument_id");currency=m.get("currency")
        verified=bool(instrument and currency in ("USD","TWD") and not m.get("error") and counts[(instrument.upper(),currency)]==1)
        aid="asset:"+instrument.upper()+":"+currency if verified else "asset:unverified:"+t
        specs.append({"asset_id":aid,"ticker":t,"kind":"asset","provider_symbol":instrument,"currency":currency,"bucket":m.get("bucket"),
                      "source":m.get("source"),"fund":m.get("fund") is True,"identity_status":"VERIFIED_PROVIDER_ID" if verified else "IDENTITY_UNVERIFIED_OR_DUPLICATE"})
    for g,t in sorted(cfg.get("proxies",{}).items()):
        specs.append({"asset_id":"benchmark:"+g,"ticker":t,"kind":"benchmark","provider_symbol":t,"currency":cfg["currency"][g],
                      "bucket":g,"source":"shared provider-adjusted proxy","identity_status":"CONFIGURED_PROXY","config":cfg})
    specs.extend([{"asset_id":"fx:USD/TWD","ticker":"USD/TWD","kind":"fx","currency":"TWD","source":"canonical FX","identity_status":"FX_SERIES"},
                  {"asset_id":"portfolio:recorded","ticker":"PORTFOLIO_NAV","kind":"portfolio","currency":"TWD","source":"recorded NAV Modified Dietz","identity_status":"RECORDED_NAV"}])
    membership={}
    first_trade=min((x["date"] for x in raw_tx if x.get("type") in ("buy","sell")),default=None)
    for d in dates:
        try:
            # Current ledger reconstructed strictly before signal, not an as-filed archive.
            membership[ds(d)]={h["ticker"] for h in ledger_universe(adjusted,d,market)} if first_trade is not None and first_trade<d else None
        except Exception:membership[ds(d)]=None
    rows_by={};metadata=[]
    for spec in specs:
        aid=spec["asset_id"];kind=spec["kind"];t=spec["ticker"];rr=[]
        for d in dates:
            r=dict.fromkeys(COLUMNS)
            r.update(asset_id=aid,timestamp=ds(d),decision_at=decision(d).isoformat(),quality="MISSING")
            if kind=="portfolio":
                v,reason=portfolio_week(nav,raw_tx,d-pd.Timedelta(days=7),d)
                r.update(twd_price_return=v,twd_log_return=math.log1p(v) if v is not None else None,
                         quality="RECORDED_NAV_DIETZ_RETROSPECTIVE" if v is not None else "MISSING",reason=reason)
            else:
                r.update(panel_mark(spec,market,bmarket,d))
                if rr:
                    last=rr[-1]
                    for price,out_field,log_field in (("raw_price","local_price_return","local_log_return"),("adjusted_price","local_total_return_proxy",None)):
                        v=ratio(r[price],last[price])
                        r[out_field]=v
                        if log_field:r[log_field]=math.log1p(v) if v is not None else None
                    if kind=="fx":r["fx_return"]=r["local_price_return"]
                    else:
                        fx=ratio(r["fx_rate"],last["fx_rate"]);r["fx_return"]=fx
                        for local,twd,log_field in (("local_price_return","twd_price_return","twd_log_return"),("local_total_return_proxy","twd_total_return_proxy","twd_total_log_return_proxy")):
                            v=(1+r[local])*(1+fx)-1 if r[local] is not None and fx is not None else None
                            r[twd]=v;r[log_field]=math.log1p(v) if v is not None else None
            if kind=="asset":
                r["historical_weight"],r["weight_available_at"]=captured_weight(captured,t,d)
                r.update(captured_market_observation(captured,spec,d))
                mem=membership[ds(d)]
                r["ledger_held_before_signal"]=t in mem if mem is not None else None
            rr.append(r)
            # No gap compression. Price-only assets have no total-return features.
            if kind in ("asset","benchmark"):
                for key,n in MOMENTUM.items():
                    v=contiguous_values(rr,"twd_total_return_proxy",n)
                    if v is not None:r[key]=float(np.prod(1+v)-1)
                v=contiguous_values(rr,"twd_total_return_proxy",26)
                if v is not None:r["realized_vol_annual_26w"]=float(np.std(v,ddof=1)*math.sqrt(52))
                v=contiguous_values(rr,"twd_total_return_proxy",52)
                if v is not None:
                    curve=np.r_[1.,np.cumprod(1+v)];r["max_drawdown_52w"]=float(np.min(curve/np.maximum.accumulate(curve)-1))
        rows_by[aid]=rr
        metadata.append({k:v for k,v in spec.items() if k!="config"})
    # Trailing 52-week beta to fixed global-equity proxy in the same TWD total-return basis.
    benchmark=rows_by.get("benchmark:global_equity")
    if benchmark:
        for a in metadata:
            if a["kind"]!="asset":continue
            rr=rows_by[a["asset_id"]]
            for i in range(51,len(rr)):
                x=contiguous_values(rr[:i+1],"twd_total_return_proxy",52)
                y=contiguous_values(benchmark[:i+1],"twd_total_return_proxy",52)
                if x is not None and y is not None and np.var(y,ddof=1)>1e-14:
                    rr[i]["market_beta_52w"]=float(np.cov(x,y,ddof=1)[0,1]/np.var(y,ddof=1))
    coverage=[]
    for a in metadata:
        rr=rows_by[a["asset_id"]]
        coverage.append({"asset_id":a["asset_id"],"ticker":a["ticker"],"kind":a["kind"],"quality_counts":dict(Counter(r["quality"] for r in rr)),
                         "raw_price_count":sum(r["raw_price"] is not None for r in rr),"adjusted_price_count":sum(r["adjusted_price"] is not None for r in rr),
                         "return_count":sum(r["twd_price_return"] is not None for r in rr),"total_return_count":sum(r["twd_total_return_proxy"] is not None for r in rr),
                         "captured_weight_count":sum(r["historical_weight"] is not None for r in rr),
                         "archived_price_count":sum(r["captured_native_price"] is not None for r in rr),
                         "feature_counts":{k:sum(r[k] is not None for r in rr) for k in FEATURES}})
    asset_ids=[a["asset_id"] for a in metadata if a["kind"]=="asset"]
    balanced=[ds(d) for i,d in enumerate(dates) if asset_ids and all(rows_by[a][i]["twd_total_return_proxy"] is not None for a in asset_ids)]
    panel={"version":VERSION,"status":"PARTIAL" if asset_ids else "INSUFFICIENT_DATA","research_only":True,"execution_permission":False,
           "observed_at":observed.isoformat(),"nav_as_of":ds(max(nav)),"frequency":"W-SAT","columns":COLUMNS,
           "timestamps":[ds(d) for d in dates],"assets":metadata,"rows":[[r[k] for k in COLUMNS] for a in metadata for r in rows_by[a["asset_id"]]],
           "coverage":{"asset_count":len(asset_ids),"series_count":len(metadata),"timestamps":len(dates),
                       "observations":sum(map(len,rows_by.values())),"balanced_total_return_dates":balanced,"balanced_asset_count":len(asset_ids),
                       "historical_pit_training_rows":0,"archived_price_observations":sum(r["captured_native_price"] is not None for rr in rows_by.values() for r in rr),"series":coverage},
           "universe_basis":"RETROSPECTIVE_LEDGER_UNION_NOT_HISTORICAL_INVESTABLE_UNIVERSE",
           "availability_basis":"CURRENT_VINTAGE_SESSION_DATES_NOT_ARCHIVED_RELEASE_TIMESTAMPS",
           "notes":["Weekly Saturday decisions use Friday-or-earlier valid marks; exact publication timestamps and historical vendor vintages unavailable.",
                    "All ledger-ever assets are retrospective; membership uses current ledger strictly before signal, not a certified historical investable universe. No historical eligibility inferred.",
                    "Only validated original automated captures provide weights and a separate as-observed raw-price/FX lane when original instrument identity agrees. Captured raw marks are not adjusted total returns. Valuation/factor features remain null without archived observations.",
                    "Returns are decimal; raw provider closes can be split-normalized, not original as-traded prices. Local price and TWD price separate from provider distribution-adjusted total-return proxies. Crypto uses spot. All USD asset and benchmark panel returns use the same canonical market USD/TWD series; TWD FX identity is 1. Panel benchmark returns may differ from v4.3 due to grid and FX vintage.",
                    "Momentum 4/13/26/52 weeks, 26-week annualized volatility, 52-week peak-to-trough maximum drawdown and 52-week beta to global-equity proxy use contiguous TWD adjusted returns. Not the existing daily feature-score definition.",
                    "Full explicit grid supports unbalanced observations and reports dates with complete asset total returns. Missing cells never zero-filled or compressed. No public artifacts or automatic promotion."]}
    validate_panel(panel)
    return panel
