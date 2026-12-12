"""Historical quote providers; do not mix dividend-adjusted and actual marks."""
import io
import os
import math
import re
import pandas as pd

FUND_CODES={
    "安聯台灣科技":("ACDD04-NTDEQ0004","安聯台灣科技基金"),
    "統一奔騰":("ACPS10-NTDEQ0030","統一奔騰基金"),
    "統一黑馬":("ACPS02-NTDEQ0040","統一黑馬基金"),
}


def series(s):
    s=pd.to_numeric(s,errors="coerce").dropna()
    s.index=pd.to_datetime(s.index).tz_localize(None).normalize()
    return s[~s.index.duplicated(keep="last")].sort_index()


def parse_fund_nav(html,name):
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(html,"html.parser")
    if name not in soup.get_text():
        raise ValueError("Fund identity mismatch")
    rows={}
    for tr in soup.find_all("tr"):
        cols=[td.get_text(strip=True) for td in tr.find_all("td")]
        if len(cols)<2 or not re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}",cols[0]):
            continue
        d=pd.Timestamp(cols[0]);v=float(cols[1].replace(",",""))
        if not math.isfinite(v) or v<=0 or (d in rows and rows[d]!=v):
            raise ValueError("Invalid or conflicting fund NAV")
        rows[d]=v
    if not rows:raise ValueError("No dated fund NAV rows")
    return pd.Series(rows,dtype=float).sort_index()


def merge_fund_archive(ticker, recent, path=None):
    from pathlib import Path
    path=Path(path) if path is not None else Path(__file__).resolve().parents[1]/"data/attribution/fund_nav_history.csv"
    if not path.exists():return recent
    df=pd.read_csv(path,dtype={"ticker":str,"fund_id":str,"currency":str,"source":str})
    required={"ticker","fund_id","currency","date","nav","source"}
    if not required.issubset(df.columns):raise ValueError("Fund archive schema mismatch")
    df=df[df["ticker"]==ticker].copy()
    if df.empty:return recent
    if not (df["fund_id"]==FUND_CODES[ticker][0]).all() or not (df["currency"]=="TWD").all() or df["source"].fillna("").str.strip().eq("").any():
        raise ValueError("Fund archive identity/currency/source mismatch")
    df["date"]=pd.to_datetime(df["date"],format="%Y-%m-%d",errors="raise")
    df["nav"]=pd.to_numeric(df["nav"],errors="raise")
    if df["date"].duplicated().any() or not df["nav"].map(lambda v:math.isfinite(v) and v>0).all():
        raise ValueError("Invalid archive NAV")
    archive=pd.Series(df["nav"].to_numpy(),index=df["date"]).sort_index()
    overlap=recent.index.intersection(archive.index)
    if len(overlap) and ((recent.loc[overlap]/archive.loc[overlap]-1).abs()>.005).any():
        raise ValueError("Fund archive conflicts with recent source")
    return recent.combine_first(archive).sort_index()


def fund_nav(ticker):
    import requests
    code,name=FUND_CODES[ticker]
    url="https://fglife.moneydj.com/w/wr/wr02.djhtm"
    r=requests.get(url,params={"a":code},timeout=20,headers={"User-Agent":"Mozilla/5.0"})
    r.raise_for_status()
    # Requests may assume ISO-8859-1 for Big5/UTF8 HTML without charset.
    from bs4 import BeautifulSoup
    html=BeautifulSoup(r.content,"html.parser").decode()
    return parse_fund_nav(html,name)


def yahoo_chart(symbol,earliest,adjusted=False,*,host='query1.finance.yahoo.com',expected_timezone=None):
    import requests
    start=int((earliest-pd.Timedelta(days=10)).tz_localize("UTC").timestamp())
    stop=int(pd.Timestamp.now(tz="UTC").timestamp())+86400
    if host not in ("query1.finance.yahoo.com","query2.finance.yahoo.com"):raise ValueError("Unsupported Yahoo chart host")
    r=requests.get("https://"+host+"/v8/finance/chart/"+symbol,
        params={"period1":start,"period2":stop,"interval":"1d","events":"div,splits","includePrePost":"false"},
        timeout=25,headers={"User-Agent":"Mozilla/5.0"})
    r.raise_for_status()
    p=r.json()["chart"]["result"][0];meta=p["meta"]
    actual=str(meta.get("symbol","")).upper()
    if actual!=symbol.upper():raise ValueError("Quote symbol mismatch: requested "+symbol+" returned "+actual[:60])
    tz=meta.get("exchangeTimezoneName")
    if not tz:raise ValueError("Missing quote timezone")
    if expected_timezone is not None and tz!=expected_timezone and not (expected_timezone=="UTC" and tz in ("Etc/UTC","GMT","Etc/GMT")):
        raise ValueError("Quote timezone mismatch")
    def dates(x):return pd.to_datetime(x,unit="s",utc=True).tz_convert(tz).tz_localize(None).normalize()
    values=p["indicators"]["adjclose"][0]["adjclose"] if adjusted else p["indicators"]["quote"][0]["close"]
    px=series(pd.Series(values,index=dates(p["timestamp"])))
    if not px.map(lambda v:math.isfinite(v) and v>0).all():raise ValueError("Invalid quote series")
    if px.empty:raise ValueError("No historical close")
    events={}
    for event in (p.get("events") or {}).get("splits",{}).values():
        ratio=float(event["numerator"])/float(event["denominator"])
        d=dates([event["date"]])[0]
        if ratio<=0 or not math.isfinite(ratio):raise ValueError("Invalid split")
        events[d]=ratio
    return px,events,str(meta.get("currency","")).upper()


# Identifiers confirmed on Yahoo Taiwan's individual fund pages.
# The chart endpoint is a candidate, not a guaranteed source.
FUND_YAHOO_IDS={
    "安聯台灣科技":"F0HKG05X22",
    "統一奔騰":"F0HKG05X2C",
    "統一黑馬":"F0HKG05X0O",
}

def verified_chart(symbol,earliest,*,expected_currency):
    """Retry the identical instrument, never accept an alias or adjusted close."""
    failures=[]
    for host in ("query1.finance.yahoo.com","query2.finance.yahoo.com"):
        try:
            px,events,currency=yahoo_chart(symbol,earliest,host=host)
            if currency!=expected_currency:raise ValueError("Quote currency mismatch")
            if px.empty:raise ValueError("Empty quote series")
            return px,events,currency
        except Exception as exc:
            failures.append(host+": "+str(exc)[:100])
    raise ValueError(symbol+" | "+"; ".join(failures))


def merge_verified_fund_history(reference,candidate,currency,splits):
    if currency!="TWD" or splits or candidate.empty or reference.empty:
        raise ValueError("Unverified fund history currency, split or reference")
    if not candidate.index.is_unique or not candidate.index.is_monotonic_increasing or not candidate.map(lambda v:math.isfinite(v) and v>0).all():
        raise ValueError("Invalid fund history observations")
    overlap=reference.index.intersection(candidate.index)
    if len(overlap)<5 or ((reference.loc[overlap]/candidate.loc[overlap]-1).abs()>.005).any():
        raise ValueError("Fund history requires five agreeing NAV overlap dates")
    return reference.combine_first(candidate).sort_index()

def recover_fund_history(t,reference,earliest):
    if reference.empty or reference.index[0]<=earliest:return reference,None
    base=FUND_YAHOO_IDS[t]
    for symbol in (base+":FO",base+".FO",base):
        try:
            candidate,splits,currency=yahoo_chart(symbol,earliest)
            merged=merge_verified_fund_history(reference,candidate,currency,splits)
            if merged.index[0]<reference.index[0]:
                return merged,symbol
        except Exception:
            continue
    return reference,None

def apply_fund_archive(t,reference,path=None):
    """Accept a historical archive only with independent overlapping NAV evidence."""
    try:
        archive=merge_fund_archive(t,pd.Series(dtype=float),path)
        if archive.empty:return reference,"REFERENCE_ONLY",None
        if len(reference.index.intersection(archive.index))<5:
            raise ValueError("Fund archive requires five matching reference dates")
        merged=merge_verified_fund_history(reference,archive,"TWD",{})
        return merged,"ARCHIVE_VERIFIED_OVERLAP",None
    except Exception as e:
        return reference,"ARCHIVE_REJECTED",str(e)[:180]


def load_asset(t,cat,earliest,q,*,sitca_content=None):
    import yfinance as yf
    if t in FUND_CODES:
        if cat!="基金":raise ValueError("Fund category conflict")
        px=pd.Series(dtype=float);err=None
        for _ in range(2):
            try:
                px=fund_nav(t);err=None;break
            except Exception as exc:err=str(exc)[:180]
        reference=px.copy()
        source="MoneyDJ recent NAV observations"
        # Independent SITCA can anchor the existing archive only with the
        # same exact identity, currency and five agreeing overlap dates.
        if reference.empty and sitca_content is not None:
            try:
                from performance_fund_recovery import parse_sitca_nav
                candidate=parse_sitca_nav(sitca_content,t)
                archive=merge_fund_archive(t,pd.Series(dtype=float))
                merge_verified_fund_history(candidate,archive,"TWD",{})
                reference=candidate;px=candidate.copy();source="SITCA NAV reference (archive overlap verified)"
            except Exception:pass
        px,archive_status,archive_error=apply_fund_archive(t,px)
        if archive_status=="ARCHIVE_VERIFIED_OVERLAP":source+=" + supplied Yahoo NAV archive (verified overlap)"
        if archive_error:source+=" | archive rejected: "+archive_error
        from performance_fund_recovery import recover
        # Validate independently against recent MoneyDJ, then cross-check the archive.
        recovered,attempts=recover(t,reference,earliest,sitca_content=sitca_content)
        overlap=px.index.intersection(recovered.index)
        if len(overlap) and ((px.loc[overlap]/recovered.loc[overlap]-1).abs()>.005).any():
            attempts.append({"source":"archive comparison","status":"REJECTED","reason":"Recovered source conflicts with accepted archive"})
        else:
            added=len(recovered.index.difference(px.index))
            px=px.combine_first(recovered).sort_index()
            if added:
                source+=" + independently verified NAV recovery"
                archive_status="VERIFIED_RECOVERY"
        return {"price":px,"splits":[],"split_ratios":{},"foreign":False,"bucket":"taiwan_equity",
                "source":source,"instrument_id":FUND_CODES[t][0],"currency":"TWD",
                "fund_nav_error":err,"fund":True,"historical_recovery_status":archive_status,
                "fund_recovery_attempts":attempts}
    if cat=="__AMBIGUOUS__":raise ValueError("Exchange/currency conflict; confirm TW vs ADR")
    sym=q.yfinance_symbol(t,cat)
    foreign=q.is_foreign_currency_asset(t,cat);expected="USD" if foreign else "TWD"
    # Explicit exchange suffixes must agree with recorded category.
    if (sym.endswith((".TW",".TWO")) and foreign) or (sym=="TSM" and not foreign):
        raise ValueError("Ticker exchange contradicts ledger currency")
    adjusted=None
    try:
        obj=yf.Ticker(sym)
        h=obj.history(start=(earliest-pd.Timedelta(days=10)).strftime("%Y-%m-%d"),
                      auto_adjust=False,actions=True,raise_errors=True)
        if h.empty or "Close" not in h or "Stock Splits" not in h:raise ValueError("Close/actions unavailable")
        px=series(h["Close"]);events=series(h["Stock Splits"])[lambda x:x!=0].to_dict()
        currency=str(obj.fast_info.currency or "").upper()
        if not currency:raise ValueError("Quote currency unavailable")
        source="yfinance Close (no dividend adjustment)"
        if "Adj Close" in h:
            adjusted=series(h["Adj Close"])
    except Exception:
        px,events,currency=verified_chart(sym,earliest,expected_currency=expected)
        source="Yahoo chart Close + split events (identity verified)"
        # No extra provider calls on the valuation fallback path. Missing
        # adjusted data remain unavailable, not silently replaced with Close.
        adjusted=None
    if currency!=expected:raise ValueError("Quote currency does not match ledger classification")
    # FinMind raw marks can fill missing TW dates only on a verified no-split
    # history. Never combine raw and split-normalized prices across a split.
    if not foreign and not events and (px.empty or px.index[0]>earliest+pd.Timedelta(days=7)):
        try:
            raw=q.finmind_request("TaiwanStockPrice",q.finmind_id(t),str(earliest.date()),str(pd.Timestamp.now().date()))
            fm=series(pd.Series(raw["close"].to_numpy(),index=pd.to_datetime(raw["date"])))
            overlap=px.index.intersection(fm.index)
            if len(overlap)>=5 and ((px.loc[overlap]/fm.loc[overlap]-1).abs()<.005).all():
                px=px.combine_first(fm).sort_index();source+=" + FinMind verified raw overlap"
        except Exception: pass
    closure_audit=[]
    open_gap_audit=[]
    if sym.endswith(".TW") and not foreign:
        from performance_twse_recovery import recover_closures,recover_open_gap,recover_independent_open_gap
        px,adjusted,closure_audit=recover_closures(sym[:-3],px,adjusted,earliest)
        if any(a["status"]=="VERIFIED" for a in closure_audit):
            source+=" + TWSE verified emergency-closure reconciliation"
        px,adjusted,open_gap_audit=recover_open_gap(sym[:-3],px,adjusted,earliest,events)
        if open_gap_audit and open_gap_audit[0]["status"]=="REJECTED":
            px,adjusted,receipt=recover_independent_open_gap(sym[:-3],px,adjusted,earliest,events,
                enabled=os.getenv("MC_OPT_INDEPENDENT_ADJUSTED_ENABLED","false").lower()=="true",
                token_available=bool(getattr(q,"FINMIND_TOKEN",None)),request=q.finmind_request)
            if receipt is not None:
                old=open_gap_audit[0]
                if receipt["status"]=="VERIFIED":
                    open_gap_audit=[{**receipt,"prior_yahoo_attempt":old}]
                else:
                    open_gap_audit=[{**old,"reason":old["reason"]+" | "+receipt["reason"],"independent_candidate":receipt}]
        if any(a["status"]=="VERIFIED" for a in open_gap_audit):source+=" + verified exact open-session recovery"
    # Provider adjusted-close proxy kept strictly separate from actual marks.
    # Require positive finite values and exact same-source close dates.
    adjusted_status="UNAVAILABLE"
    if adjusted is not None and not adjusted.empty:
        if (adjusted.index.is_unique and adjusted.index.is_monotonic_increasing
                and adjusted.map(lambda v:math.isfinite(v) and v>0).all()
                and adjusted.index.isin(px.index).all()):
            adjusted_status="PROVIDER_ADJUSTED_PROXY"
        else:adjusted=None
    return {"price":px,"adjusted_price":adjusted,"adjusted_status":adjusted_status,
            "closure_recovery":closure_audit,"open_gap_recovery":open_gap_audit,"splits":list(events),"split_ratios":events,"foreign":foreign,
            "bucket":q.classify_asset_bucket(t,cat),"source":source,"instrument_id":sym,"currency":currency,
            "calendar":"XTAI" if sym.endswith((".TW",".TWO")) else "XNYS" if cat=="美股" and "." not in sym and "-" not in sym else None}
