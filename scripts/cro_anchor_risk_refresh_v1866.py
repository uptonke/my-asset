"""Forward-only, in-memory anchor risk candidate. Never writes portfolio/cache tables.
Current vendor vintage, not historical PIT or production browser parity certification.
"""
from copy import deepcopy
from datetime import datetime,timezone,timedelta,date
from zoneinfo import ZoneInfo

TAIPEI=ZoneInfo("Asia/Taipei")

def refresh_anchor_candidate(row,anchor,nav_date,now):
    from cro_risk_receipts_v183 import select_bound_risk
    asof=date.fromisoformat(nav_date)
    if asof.weekday()!=5 or not 0<=(now.astimezone(TAIPEI).date()-asof).days<=1:
        raise ValueError("FRESH_ANCHOR_REQUIRED")
    if anchor.get("status")!="RECORDED_AUTOMATED_RECONCILED":
        raise ValueError("ANCHOR_UNVERIFIED")
    import pandas as pd
    from fix_xray_twd_weights import compute_xray_twd
    from performance_market_data import verified_chart,yahoo_chart,load_asset,FUND_CODES
    from enrich_xray_lookthrough import enrich_row
    from update_tail_inference import update_tail_meta,_extract_model_weights
    from update_evt_robustness import _build_daily_portfolio_returns,compute_evt_robustness
    from cro_risk_receipts_v183 import make_receipt,digest,xray_core
    from math import isfinite,isclose
    cutoff=asof-timedelta(days=1)
    held={a["provider_symbol"]:a for a in anchor["holdings"] if a["value"]>0}
    if len(held)!=sum(a["value"]>0 for a in anchor["holdings"]):raise ValueError("DUPLICATE_ANCHOR_SYMBOL")
    cached={}
    def load(symbol,adjusted=False):
        key=(symbol,adjusted)
        if key in cached:return cached[key].copy()
        a=held.get(symbol)
        currency=a["currency"] if a else ("TWD" if symbol=="^TWII" else "USD")
        end=min(cutoff,date.fromisoformat(a["price_date"])) if a else cutoff
        earliest=pd.Timestamp(cutoff-timedelta(days=3700))
        if a and a["id"] in FUND_CODES:
            if adjusted:raise ValueError("ADJUSTED_FUND_UNAVAILABLE")
            import update_stock_meta as q
            m=load_asset(a["id"],"基金",earliest,q)
            if m.get("error") or m.get("instrument_id")!=symbol or m.get("currency")!=currency:raise ValueError("FUND_IDENTITY")
            px=m["price"];splits=m.get("split_ratios",{})
        elif adjusted:
            px,splits,actual=yahoo_chart(symbol,earliest,adjusted=True)
            if actual!=currency:raise ValueError("CURRENCY_MISMATCH")
        else:
            px,splits,actual=verified_chart(symbol,earliest,expected_currency=currency)
        if any(pd.Timestamp(d).date()>end for d in splits):raise ValueError("SPLIT_AFTER_MARK")
        px=px.loc[:pd.Timestamp(end)].copy()
        if len(px)<40 or not px.index.is_unique or not px.index.is_monotonic_increasing or not px.map(lambda v:isfinite(v) and v>0).all():raise ValueError("MARKET_HISTORY_UNAVAILABLE")
        if a and (px.index[-1].date()!=end or (not adjusted and not isclose(float(px.iloc[-1]),a["native_price"],rel_tol=1e-8,abs_tol=1e-8))):
            raise ValueError("ANCHOR_MARK_MISMATCH")
        cached[key]=px
        return px.copy()
    candidate=deepcopy(row)
    chaos=candidate.setdefault("chaos_meta",{})
    # Never splice dependent receipts from a different XRAY payload.
    for key in ("xray_meta","tail_meta","evt_robustness"):chaos.pop(key,None)
    chaos["xray_meta"]=compute_xray_twd(candidate,anchor=anchor,price_loader=lambda s:load(s).loc[pd.Timestamp(cutoff-timedelta(days=900)):])
    result=select_bound_risk(candidate,anchor,nav_date,datetime.now(timezone.utc))
    if "xray" not in result["modules"]:raise ValueError("ANCHOR_XRAY_REJECTED")
    failures={}
    try:
        chaos,_=enrich_row(candidate);candidate["chaos_meta"]=chaos
    except Exception:failures["ETF_LOOKTHROUGH"]="ANCHOR_RECOMPUTE_FAILED"
    try:
        chaos=update_tail_meta(candidate,price_loader=lambda s:load(s,True));candidate["chaos_meta"]=chaos
    except Exception:
        failures["CRISIS"]=failures["TAIL"]="ANCHOR_RECOMPUTE_FAILED"
    try:
        weights,_=_extract_model_weights(chaos)
        port,meta=_build_daily_portfolio_returns(weights,price_loader=lambda s:load(s))
        evt=compute_evt_robustness(port,n_boot=500,block_days=5,seed=42)
        evt.update(meta)
        evt["generated_at"]=datetime.now(timezone.utc).isoformat()
        evt["cro_receipt"]=make_receipt("EVT",evt,xray_sha256=digest(xray_core(chaos["xray_meta"])))
        chaos["evt_robustness"]=evt
    except Exception:failures["EVT"]="ANCHOR_RECOMPUTE_FAILED"
    return {k:chaos[k] for k in ("xray_meta","tail_meta","evt_robustness") if k in chaos},failures
