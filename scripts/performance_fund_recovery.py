"""v3.9.7 public fund NAV recovery; never fabricate historical observations."""
import io
import math
import pandas as pd
from performance_market_data import FUND_CODES,FUND_YAHOO_IDS,merge_verified_fund_history,yahoo_chart

SITCA_URL="https://www.sitca.org.tw/MemberK0000/F/03/nav.csv"

def parse_sitca_nav(content,ticker):
    # Government dataset 11109. Exact fund name and TWD, no fuzzy share-class match.
    df=None
    for enc in ("utf-8-sig","cp950"):
        try:df=pd.read_csv(io.BytesIO(content),dtype=str,encoding=enc);break
        except UnicodeError:continue
    if df is None:raise ValueError("SITCA CSV encoding")
    df.columns=df.columns.str.strip()
    required={"日期","基金名稱","基金淨值","幣別","基金統編","基金代號"}
    if not required.issubset(df.columns):raise ValueError("SITCA CSV schema mismatch")
    df=df[df["基金名稱"].str.strip()==FUND_CODES[ticker][1]].copy()
    if df.empty:raise ValueError("SITCA exact fund name absent")
    if not df["幣別"].str.strip().isin(["TWD","NTD","台幣","新台幣","新臺幣"]).all():
        raise ValueError("SITCA currency mismatch")
    for k in ("基金統編","基金代號"):
        if df[k].isna().any() or df[k].str.strip().eq("").any() or df[k].str.strip().nunique()!=1:
            raise ValueError("SITCA conflicting fund identity")
    def date(v):
        v=str(v).strip()
        if v.isdigit() and len(v)==8:return pd.to_datetime(v,format="%Y%m%d")
        if v.isdigit() and len(v)==7:return pd.Timestamp(int(v[:3])+1911,int(v[3:5]),int(v[5:]))
        parts=v.replace("-","/").split("/")
        if len(parts)==3 and len(parts[0])==3:return pd.Timestamp(int(parts[0])+1911,int(parts[1]),int(parts[2]))
        return pd.Timestamp(v).normalize()
    df["d"]=df["日期"].map(date)
    df["v"]=pd.to_numeric(df["基金淨值"].str.replace(",","",regex=False),errors="raise")
    if not df["v"].map(lambda x:math.isfinite(x) and x>0).all() or df.groupby("d")["v"].nunique().gt(1).any():
        raise ValueError("Invalid/conflicting SITCA NAV")
    return df.drop_duplicates("d").set_index("d")["v"].sort_index()

def fetch_sitca():
    import requests
    r=requests.get(SITCA_URL,timeout=20,headers={"User-Agent":"Mozilla/5.0"})
    r.raise_for_status()
    if len(r.content)>20_000_000:raise ValueError("SITCA response size")
    return r.content

def recover(ticker,reference,earliest,*,sitca_content=None,chart=yahoo_chart,provenance=None):
    """Each candidate must match the independent current reference on five dates.
    Never validate a second source only against another unverified candidate.
    """
    ref=reference.copy()
    combined=ref.copy();audit=[]
    if ref.empty:
        return combined,[{"source":"MoneyDJ","status":"NO_INDEPENDENT_REFERENCE"}]
    candidates=[]
    if sitca_content is not None:
        try:candidates.append((SITCA_URL,parse_sitca_nav(sitca_content,ticker),{}, "TWD"))
        except Exception as exc:audit.append({"source":SITCA_URL,"status":"REJECTED","reason":str(exc)[:150]})
    # Try chart candidates only if coverage remains short. Exact symbol checked
    # by yahoo_chart; aliases are candidates, not asserted available sources.
    base=FUND_YAHOO_IDS[ticker]
    def accept(source,px,splits,currency):
        nonlocal combined
        overlap=ref.index.intersection(px.index)
        row={"source":source,"observations":len(px),"overlap":len(overlap),
             "first":str(px.index[0].date()) if len(px) else None,
             "last":str(px.index[-1].date()) if len(px) else None}
        try:
            merge_verified_fund_history(ref,px,currency,splits)
            cross=combined.index.intersection(px.index)
            if len(cross) and ((combined.loc[cross]/px.loc[cross]-1).abs()>.005).any():
                raise ValueError("Candidate conflicts with accepted history")
            new=px.index.difference(combined.index)
            combined=combined.combine_first(px).sort_index()
            if provenance is not None:
                for d in new:provenance[d]=source
            row.update(status="VERIFIED",added=len(new))
        except Exception as exc:row.update(status="REJECTED",reason=str(exc)[:150])
        audit.append(row)
    for args in candidates:accept(*args)
    for symbol in (base+":FO",base+".FO",base):
        if combined.index[0]<=earliest:break
        try:
            px,splits,currency=chart(symbol,earliest)
            accept("Yahoo chart "+symbol,px,splits,currency)
        except Exception as exc:audit.append({"source":"Yahoo chart "+symbol,"status":"UNAVAILABLE","reason":str(exc)[:150]})
    return combined,audit

def recovery_report(market):
    rows=[]
    for t in FUND_CODES:
        m=market["assets"].get(t)
        if m is None:continue
        px=m.get("price")
        rows.append({"ticker":t,"observations":len(px) if px is not None else 0,
                     "first":str(px.index[0].date()) if px is not None and len(px) else None,
                     "last":str(px.index[-1].date()) if px is not None and len(px) else None,
                     "source":m.get("source"),"status":m.get("historical_recovery_status","UNAVAILABLE"),
                     "attempts":m.get("fund_recovery_attempts",[])})
    return {"version":"v3.9.7","status":"RESEARCH_ONLY" if rows else "UNAVAILABLE","execution_permission":False,"funds":rows,
            "notes":["Archive and new source candidates are independently overlap-checked against current MoneyDJ NAV. Government CSV may contain only latest NAV, insufficient for historical backfill. No invented or carried-forward NAV."]}
