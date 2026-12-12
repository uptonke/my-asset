"""NAV-only exact completed-session recovery. No fill-forward or adjusted-price substitution."""
import math
import pandas as pd
from performance_calendar import required_session
from performance_market_data import yahoo_chart
from performance_twse_recovery import fetch_month
from nav_crypto_recovery_v2410 import recover_crypto

HOSTS=("query1.finance.yahoo.com","query2.finance.yahoo.com")
MIN_OVERLAP=5
OVERLAP_RTOL=1e-6

def valid_series(p):
    return (isinstance(p,pd.Series) and not p.empty and isinstance(p.index,pd.DatetimeIndex)
            and p.index.tz is None and p.index.is_unique and p.index.is_monotonic_increasing
            and not p.index.hasnans and (p.index==p.index.normalize()).all()
            and all(math.isfinite(float(x)) and float(x)>0 for x in p))

def split_basis(events):
    if not isinstance(events,dict):raise ValueError("SPLIT_BASIS_UNAVAILABLE")
    out={}
    for d,r in events.items():
        d=pd.Timestamp(d)
        if d.tzinfo is not None or d!=d.normalize() or not math.isfinite(float(r)) or float(r)<=0:raise ValueError("SPLIT_BASIS_UNAVAILABLE")
        out[d]=float(r)
    return out

def agree(primary,candidate,expected):
    if not valid_series(candidate):raise ValueError("INVALID_CANDIDATE")
    if expected not in candidate.index:raise ValueError("EXACT_SESSION_MISSING")
    overlap=primary.index.intersection(candidate.index)
    overlap=overlap[(overlap<expected)&(overlap>=expected-pd.Timedelta(days=35))]
    if len(overlap)<MIN_OVERLAP:raise ValueError("OVERLAP_INSUFFICIENT")
    if not ((primary.loc[overlap]/candidate.loc[overlap]-1).abs()<=OVERLAP_RTOL).all():
        raise ValueError("OVERLAP_CONFLICT")
    return len(overlap)

def recover_exact(ticker,category,meta,expected,earliest,*,chart=None,official=None,coinbase=None,kraken=None,clock=None):
    chart=chart or yahoo_chart;official=official or fetch_month
    primary=meta.get("price")
    audit={"ticker":ticker,"category":category,"instrument_id":meta.get("instrument_id"),
           "expected_session":str(expected.date()),"last_on_or_before":None,"attempts":[],"status":"UNRECOVERED"}
    if not valid_series(primary):
        audit["attempts"].append({"source":"PRIMARY","reason":"INVALID_PRIMARY"});return meta,audit
    past=primary.loc[:expected]
    if len(past):audit["last_on_or_before"]=str(past.index[-1].date())
    if expected in primary.index:
        audit["status"]="PRESENT";return meta,audit
    sym=meta.get("instrument_id")
    currency={"台股":"TWD","美股":"USD","加密貨幣":"USD"}.get(category)
    if not currency or not isinstance(sym,str) or not sym or meta.get("currency")!=currency:
        audit["attempts"].append({"source":"PRIMARY","reason":"UNSUPPORTED_OR_UNVERIFIED_IDENTITY"});return meta,audit
    try:
        basis=split_basis(meta.get("split_ratios"))
        if meta.get("splits") is None or {pd.Timestamp(x) for x in meta["splits"]}!=set(basis) or any(d>expected for d in basis):
            raise ValueError("SPLIT_BASIS_UNAVAILABLE")
    except Exception:
        audit["attempts"].append({"source":"PRIMARY","reason":"SPLIT_BASIS_UNAVAILABLE"});return meta,audit
    timezone={"台股":"Asia/Taipei","美股":"America/New_York","加密貨幣":"UTC"}[category]
    hard_conflict=False
    def accept(p,source,overlap):
        merged=primary.copy();merged.loc[expected]=float(p.loc[expected])
        audit.update(status="RECOVERED",source=source,overlap_count=overlap)
        receipt={"version":"2.4.8","source":source,"expected_session":str(expected.date()),"overlap_count":overlap,
                 "basis":"unadjusted_close_no_dividend_adjustment","currency":currency,"instrument_id":sym}
        return {**meta,"price":merged.sort_index(),"source":meta["source"]+" + "+source+" exact completed-session close","nav_quote_recovery":receipt},audit
    for host in HOSTS:
        reason="FETCH_FAILED"
        try:
            px,events,ccy=chart(sym,earliest,host=host,expected_timezone=timezone)
            if ccy!=currency:
                reason="CURRENCY_CONFLICT";hard_conflict=True;raise ValueError(reason)
            if split_basis(events)!=basis:
                reason="SPLIT_CONFLICT";hard_conflict=True;raise ValueError(reason)
            try:n=agree(primary,px,expected)
            except ValueError as exc:
                reason=str(exc)
                if reason=="OVERLAP_CONFLICT":hard_conflict=True
                raise
            if hard_conflict:
                reason="PRIOR_CANDIDATE_CONFLICT";raise ValueError(reason)
            return accept(px,"Yahoo chart "+host,n)
        except Exception:
            audit["attempts"].append({"source":host,"reason":reason})
    # Independent USD spot closes are a separate, explicit crypto policy.
    # Never use them to override currency/split/overlap conflicts.
    if category=="加密貨幣" and not basis and not hard_conflict and sym==ticker:
        proof,attempt=recover_crypto(sym,primary,expected,coinbase=coinbase,kraken=kraken,clock=clock)
        audit["attempts"].append(attempt)
        if proof is not None:
            merged=primary.copy();merged.loc[expected]=proof["coinbase_close"]
            audit.update(status="RECOVERED",source=proof["source"],overlap_count=proof["overlap_count"])
            return {**meta,"price":merged.sort_index(),"source":meta["source"]+" + Coinbase Exchange spot USD (Kraken cross-verified UTC close)","nav_quote_recovery":proof},audit
    # Official raw TWSE close is independent; never mix it with split-normalized
    # history or override a detected price/split/currency conflict.
    if category=="台股" and sym.endswith(".TW") and not basis and not hard_conflict:
        reason="FETCH_FAILED"
        try:
            if required_session("XTAI",expected)!=expected:
                reason="NOT_OPEN_SESSION";raise ValueError(reason)
            px=official(sym[:-3],expected)
            try:n=agree(primary,px,expected)
            except ValueError as exc:reason=str(exc);raise
            return accept(px,"TWSE STOCK_DAY",n)
        except Exception:
            audit["attempts"].append({"source":"TWSE STOCK_DAY","reason":reason})
    return meta,audit

def recover_capture_market(parsed,market,price_kind,*,chart=None,official=None,coinbase=None,kraken=None,clock=None):
    _,cutoff,tx,active,_,_=parsed
    result={**market,"assets":dict(market["assets"])}
    audit=[]
    for ticker,category in sorted(active.items()):
        meta=result["assets"][ticker]
        calendar,_=price_kind(ticker,category,meta)
        expected=required_session(calendar,cutoff) if calendar else cutoff
        earliest=min([x["date"] for x in tx if x["ticker"]==ticker]+[cutoff])
        result["assets"][ticker],receipt=recover_exact(ticker,category,meta,expected,earliest,chart=chart,official=official,coinbase=coinbase,kraken=kraken,clock=clock)
        if receipt["status"]!="PRESENT":audit.append(receipt)
    return result,audit
