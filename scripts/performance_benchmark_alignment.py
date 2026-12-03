"""v4.3.1 shared adjusted benchmark vintage and verified closure diagnostics."""
import hashlib
import pandas as pd
from performance_total_return import load_adjusted_benchmark_market,policy_config,benchmark_series_error
from performance_calendar import CLOSURE_OVERRIDES,required_session
from performance_market_data import yahoo_chart
from performance_twse_recovery import fetch_month,reconcile_closure

def clean_adjusted_closures(ticker,adjusted,earliest,*,raw_loader,official_loader):
    # Never derive adjusted marks from raw prices, even if raw gap is repaired.
    result=adjusted.copy()
    audit=[]
    raw=None
    for d in sorted(CLOSURE_OVERRIDES["XTAI"]):
        if d<earliest or result.empty or not result.index[0]<=d<=result.index[-1]:continue
        expected=required_session("XTAI",d)
        if expected in result.index and d not in result.index:continue
        row={"closure_date":str(d.date()),"expected_session":str(expected.date()),
             "provider_closed_row_present":bool(d in result.index),"provider_expected_present":bool(expected in result.index)}
        try:
            if raw is None:raw=raw_loader()
            official=official_loader(ticker,d)
            _,proof=reconcile_closure(raw,official,d)
            # Closure is verified by matching raw basis and official absence.
            # Drop only confirmed non-session observation; retain missing marks.
            if d in result.index:result=result.drop(d)
            row.update(status="VERIFIED_REMOVED_CLOSED_ROW" if row["provider_closed_row_present"] else "VERIFIED_MISSING_ADJUSTED_MARK",
                       raw_overlap=proof["overlap"],adjusted_expected_present=bool(expected in result.index))
        except Exception as exc:row.update(status="REJECTED",reason=str(exc)[:180])
        audit.append(row)
    return result,audit

def shared_adjusted_market(earliest,*,short_earliest=None):
    cfg=policy_config({})
    (prices,fx),sources=load_adjusted_benchmark_market(cfg,earliest,short_earliest=short_earliest)
    closure=[]
    for g,symbol in cfg["proxies"].items():
        if not symbol.endswith(".TW") or g not in prices:continue
        def raw():
            p,_,currency=yahoo_chart(symbol,earliest,adjusted=False)
            if currency!="TWD":raise ValueError("Raw benchmark currency mismatch")
            return p
        try:
            prices[g],audit=clean_adjusted_closures(symbol[:-3],prices[g],earliest,raw_loader=raw,official_loader=fetch_month)
            if prices[g].empty:raise ValueError("Invalid benchmark series")
            closure.extend({"bucket":g,"ticker":symbol,**r} for r in audit)
        except Exception as exc:
            prices.pop(g,None)
            closure.append({"bucket":g,"ticker":symbol,"status":"REJECTED","reason":benchmark_series_error(exc)})
            row=next(r for r in sources if r["bucket"]==g)
            row.update(status="UNAVAILABLE",source=None,quotes=0,first_quote=None,last_quote=None,postprocess_reason=benchmark_series_error(exc))
    available=sum(r["status"]=="AVAILABLE" for r in sources)
    for row in sources:
        if row["bucket"] in prices:
            px=prices[row["bucket"]];row.update(quotes=len(px),first_quote=str(px.index[0].date()) if len(px) else None,last_quote=str(px.index[-1].date()) if len(px) else None)
    digest=hashlib.sha256()
    for k,s in sorted({**prices,"USD/TWD":fx}.items()):
        digest.update(k.encode())
        digest.update(s.to_csv(date_format="%Y-%m-%d",float_format="%.17g").encode())
    return (prices,fx),{"status":"SHARED_SOURCE" if available==len(sources) else "PARTIAL_SOURCE" if available else "SOURCE_UNAVAILABLE","source_fingerprint":digest.hexdigest(),
                        "source_audit":sources,"requested_start":str(pd.Timestamp(earliest).date()),"available_series":available,"expected_series":len(sources),
                        "closure_audit":closure,"notes":["One adjusted market dataset shared by legacy v2.5 and v4.2/BF. Raw TWSE marks only validate closure; no synthetic adjusted prices."]}
