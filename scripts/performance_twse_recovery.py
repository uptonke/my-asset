"""Verify TWSE monthly raw closing prices before correcting known closure conflicts."""
import math
import re
import pandas as pd
from performance_calendar import CLOSURE_OVERRIDES,required_session

URL="https://www.twse.com.tw/exchangeReport/STOCK_DAY"
# Only these independently documented emergency closures trigger recovery.
EMERGENCY_DATES=(pd.Timestamp("2026-07-10"),pd.Timestamp("2026-10-23"))

def parse_month(payload,ticker,month):
    month=pd.Timestamp(month)
    title=str(payload.get("title",""))
    if payload.get("stat")!="OK" or not re.search(r"(?<![A-Za-z0-9])"+re.escape(ticker)+r"(?![A-Za-z0-9])",title):
        raise ValueError("TWSE identity/status mismatch")
    fields=payload["fields"]
    date_i=fields.index("日期");close_i=fields.index("收盤價")
    rows={}
    for row in payload["data"]:
        y,m,d=map(int,row[date_i].split("/"))
        day=pd.Timestamp(y+1911,m,d)
        if (day.year,day.month)!=(month.year,month.month):raise ValueError("TWSE month mismatch")
        v=float(str(row[close_i]).replace(",",""))
        if day in rows or not math.isfinite(v) or v<=0:raise ValueError("Invalid TWSE close")
        rows[day]=v
    if not rows:raise ValueError("Empty TWSE month")
    return pd.Series(rows,dtype=float).sort_index()

def fetch_month(ticker,month):
    import requests
    r=requests.get(URL,params={"response":"json","date":pd.Timestamp(month).strftime("%Y%m01"),"stockNo":ticker},timeout=20,
                   headers={"User-Agent":"Mozilla/5.0"})
    r.raise_for_status()
    return parse_month(r.json(),ticker,month)

def reconcile_closure(px,official,closure):
    """Require same raw/split-normalized basis through >=5 matching open dates.
    Restore exact prior session only; remove an erroneous closed-day row only
    if official records confirm absence. Preserve all other observations.
    """
    expected=required_session("XTAI",closure)
    if expected not in official.index or closure in official.index:
        raise ValueError("TWSE closure evidence incomplete or conflicting")
    overlap=px.index.intersection(official.index)
    if len(overlap)<5 or ((px.loc[overlap]/official.loc[overlap]-1).abs()>.005).any():
        raise ValueError("TWSE overlap/basis verification failed")
    result=px.copy()
    added=expected not in result.index
    removed=closure in result.index
    if added:result.loc[expected]=float(official.loc[expected])
    if removed:result=result.drop(closure)
    return result.sort_index(),{"status":"VERIFIED","expected_session":str(expected.date()),
                              "overlap":len(overlap),"restored_exact_session":added,"removed_closed_row":removed}

def recover_closures(ticker,px,adjusted,earliest,*,fetch=fetch_month):
    audit=[]
    for d in EMERGENCY_DATES:
        if d<earliest or px.empty or not px.index[0]<=d<=px.index[-1]:continue
        expected=required_session("XTAI",d)
        if expected in px.index and d not in px.index:continue
        row={"date":str(d.date()),"expected_session":str(expected.date()),
             "provider_expected_present":expected in px.index,"provider_closed_row_present":d in px.index}
        try:
            official=fetch(ticker,d)
            px,detail=reconcile_closure(px,official,d)
            row.update(detail)
            # Never manufacture adjusted marks from raw closes. If a verified
            # non-session row was removed, remove it from the adjusted series too.
            if adjusted is not None and d in adjusted.index:adjusted=adjusted.drop(d)
        except Exception as exc:row.update(status="REJECTED",reason=str(exc)[:180])
        audit.append(row)
    return px,adjusted,audit
