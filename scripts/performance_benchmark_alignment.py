"""v4.3.1 shared adjusted benchmark vintage and verified closure diagnostics."""
import hashlib
import pandas as pd
from performance_total_return import adjusted_benchmark_prices,policy_config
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

def shared_adjusted_market(earliest):
    cfg=policy_config({})
    prices,fx=adjusted_benchmark_prices(cfg,earliest)
    closure=[]
    for g,symbol in cfg["proxies"].items():
        if not symbol.endswith(".TW"):continue
        def raw():
            p,_,currency=yahoo_chart(symbol,earliest,adjusted=False)
            if currency!="TWD":raise ValueError("Raw benchmark currency mismatch")
            return p
        prices[g],audit=clean_adjusted_closures(symbol[:-3],prices[g],earliest,raw_loader=raw,official_loader=fetch_month)
        closure.extend({"bucket":g,"ticker":symbol,**r} for r in audit)
    digest=hashlib.sha256()
    for k,s in sorted({**prices,"USD/TWD":fx}.items()):
        digest.update(k.encode())
        digest.update(s.to_csv(date_format="%Y-%m-%d",float_format="%.17g").encode())
    return (prices,fx),{"status":"SHARED_SOURCE","source_fingerprint":digest.hexdigest(),
                        "closure_audit":closure,"notes":["One adjusted market dataset shared by legacy v2.5 and v4.2/BF. Raw TWSE marks only validate closure; no synthetic adjusted prices."]}
