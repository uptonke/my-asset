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


# Confirmed open session with missing provider marks in both published panels.
# Scope only the two affected identities; do not change exchange calendars.
KNOWN_OPEN_GAPS={"2317":pd.Timestamp("2025-08-01"),"2382":pd.Timestamp("2025-08-01")}

def recover_open_gap(ticker,px,adjusted,earliest,events,*,fetch=fetch_month,chart=None):
    """Recover an exact daily mark from two independent raw sources and the
    same instrument's adjusted-close series. No inferred adjustment factor.
    Keep the original panel unchanged unless all gates pass.
    """
    d=KNOWN_OPEN_GAPS.get(ticker)
    if d is None or d<earliest or px.empty or not px.index[0]<d<px.index[-1]:
        return px,adjusted,[]
    if d in px.index and adjusted is not None and d in adjusted.index:return px,adjusted,[]
    audit={"date":str(d.date()),"status":"REJECTED","reason":"NOT_VERIFIED"}
    try:
        if required_session("XTAI",d)!=d:raise ValueError("NOT_REQUIRED_OPEN_SESSION")
        if events or adjusted is None or adjusted.empty:raise ValueError("SPLIT_OR_ADJUSTED_BASIS_UNVERIFIED")
        official=fetch(ticker,d)
        if d not in official.index:raise ValueError("OFFICIAL_SESSION_UNAVAILABLE")
        audit["official_raw_close"]=float(official.loc[d])
        overlap=px.index.intersection(official.index)
        if len(overlap)<5 or not ((px.loc[overlap]/official.loc[overlap]-1).abs()<=1e-6).all():
            raise ValueError("OFFICIAL_RAW_OVERLAP_MISMATCH")
        if chart is None:
            from performance_market_data import yahoo_chart
            chart=yahoo_chart
        # Both chart requests must identify the same security/currency and
        # no split. Retrieve only as candidate; never use raw as adjusted.
        for host in ("query1.finance.yahoo.com","query2.finance.yahoo.com"):
            try:
                raw,rs,rc=chart(ticker+".TW",d-pd.Timedelta(days=21),host=host)
                adj,ass,ac=chart(ticker+".TW",d-pd.Timedelta(days=21),adjusted=True,host=host)
                if rc!="TWD" or ac!="TWD" or rs or ass:raise ValueError("CANDIDATE_IDENTITY_OR_SPLIT")
                if d not in raw.index or d not in adj.index:raise ValueError("CANDIDATE_SESSION_MISSING")
                if not math.isclose(float(raw.loc[d]),float(official.loc[d]),rel_tol=1e-6,abs_tol=1e-9):
                    raise ValueError("CANDIDATE_RAW_MISMATCH")
                # Exact agreement in neighbouring adjusted-price observations
                # (not a relaxed return-overlap tolerance). Both sides needed.
                ov=adjusted.index.intersection(adj.index)
                ov=ov[(ov>=d-pd.Timedelta(days=21)) & (ov<=d+pd.Timedelta(days=21))]
                if len(ov)<5 or not any(ov<d) or not any(ov>d):
                    raise ValueError("ADJUSTED_OVERLAP_INSUFFICIENT")
                if not (adjusted.loc[ov]==adj.loc[ov]).all():raise ValueError("ADJUSTED_OVERLAP_CONFLICT")
                rov=px.index.intersection(raw.index).intersection(ov)
                if len(rov)<5 or not (px.loc[rov]==raw.loc[rov]).all():raise ValueError("RAW_OVERLAP_CONFLICT")
                if d in px.index and not math.isclose(float(px.loc[d]),float(official.loc[d]),rel_tol=1e-6,abs_tol=1e-9):
                    raise ValueError("EXISTING_RAW_CONFLICT")
                v=float(adj.loc[d])
                if not math.isfinite(v) or v<=0:raise ValueError("INVALID_ADJUSTED_MARK")
                rp,ap=px.copy(),adjusted.copy()
                if d not in rp.index:rp.loc[d]=float(official.loc[d])
                if d not in ap.index:ap.loc[d]=v
                audit.update(status="VERIFIED",reason="EXACT_OPEN_MARK_RECOVERY",adjusted_close=v,overlap=len(ov),source=host)
                return rp.sort_index(),ap.sort_index(),[audit]
            except Exception as exc:
                reason=str(exc)
                audit["reason"]=reason if reason in {"CANDIDATE_IDENTITY_OR_SPLIT","CANDIDATE_SESSION_MISSING","CANDIDATE_RAW_MISMATCH","ADJUSTED_OVERLAP_INSUFFICIENT","ADJUSTED_OVERLAP_CONFLICT","RAW_OVERLAP_CONFLICT","EXISTING_RAW_CONFLICT","INVALID_ADJUSTED_MARK"} else "CANDIDATE_FETCH_FAILED"
    except Exception as exc:
        reason=str(exc)
        audit["reason"]=reason if reason in {"NOT_REQUIRED_OPEN_SESSION","SPLIT_OR_ADJUSTED_BASIS_UNVERIFIED","OFFICIAL_SESSION_UNAVAILABLE","OFFICIAL_RAW_OVERLAP_MISMATCH"} else "OFFICIAL_VERIFICATION_FAILED"
    return px,adjusted,[audit]
