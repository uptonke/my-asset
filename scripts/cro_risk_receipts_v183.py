"""CRO risk receipts. No credentials, raw price series or database writes here.
Hashes bind observed inputs/outputs; not vendor PIT certification or signatures.
"""
import hashlib
import json
import math
from datetime import datetime, date, timedelta, timezone

VERSION="CRO_RISK_RECEIPT_V1"
XRAY_KEYS=("mrc_table","pca","fx","basis","cro_valuation_inputs","cro_market_inputs")
TAIL_KEYS=("benchmark","sample_weeks","conditional_correlation","crisis_window_correlation","downside_beta","joint_downside_hit_rate","co_drawdown_frequency","rolling_cvar_26w","rolling_cvar_52w","stressed_cvar","tail_dependence_lite","crisis_window_label","tail_sample_count","crisis_sample_count","downside_sample_count","co_drawdown_threshold","tail_threshold_quantile","historical_var95_1w","historical_es95_1w","historical_sample_count_1w","historical_var95_horizon","historical_es95_horizon","historical_horizon_weeks","historical_horizon_sample_count","historical_horizon_method","tail_inference","empirical_refresh")
def canonical(x):
    if isinstance(x,dict):return {k:canonical(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [canonical(v) for v in x]
    if isinstance(x,float):
        if not math.isfinite(x):raise ValueError("NONFINITE_SOURCE")
        if x.is_integer():return int(x)
    return x
def digest(x):
    return hashlib.sha256(json.dumps(canonical(x),sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def xray_core(x):return {k:x[k] for k in XRAY_KEYS if k in x}
def tail_core(t):return {k:t[k] for k in TAIL_KEYS if k in t}
def without_receipt(p):return {k:v for k,v in p.items() if k!="cro_receipt"}
def portfolio_source(row):
    return digest({k:row.get(k) for k in ("ledger_data","stock_meta","settings")})
def market_inputs(series):
    out={}
    for symbol,s in sorted(series.items()):
        points=[[i.isoformat(),float(v)] for i,v in s.items()]
        if not points:continue
        out[str(symbol)]={"first":points[0][0],"last":points[-1][0],"n":len(points),"sha256":digest(points)}
    return out
def make_receipt(kind,payload,**meta):
    return {"version":VERSION,"kind":kind,"observed_at":datetime.now(timezone.utc).isoformat(),"payload_sha256":digest(payload),**meta}
def _num(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def _date(x):return date.fromisoformat(str(x)[:10])
def _time(x):
    t=datetime.fromisoformat(str(x).replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("NAIVE_TIMESTAMP")
    return t.astimezone(timezone.utc)
def _valid_receipt(r,kind,p,now):
    return isinstance(r,dict) and r.get("version")==VERSION and r.get("kind")==kind and r.get("payload_sha256")==digest(p) and timedelta(0)<=now-_time(r.get("observed_at"))<=timedelta(days=7)
def _market_ok(meta,asof):
    return isinstance(meta,dict) and bool(meta) and all(isinstance(v,dict) and isinstance(v.get("n"),int) and v["n"]>=40 and isinstance(v.get("sha256"),str) and len(v["sha256"])==64 and _date(v["first"])<=_date(v["last"]) and timedelta(0)<=asof-_date(v["last"])<=timedelta(days=7) for v in meta.values())
def _same(a,b,tol):
    return _num(a) and _num(b) and abs(a-b)<=tol
def _weights_bound(x,anchor):
    if anchor.get("status")!="RECORDED_AUTOMATED_RECONCILED":return False
    rows=x.get("cro_valuation_inputs")
    if not isinstance(rows,dict):return False
    held={a["id"]:a for a in anchor["holdings"] if a["value"]>0}
    if set(rows)!=set(held):return False
    for t,a in held.items():
        v=rows[t]
        if not (_same(v.get("value_twd"),a["value"],.02) and _same(v.get("native_price"),a["native_price"],1e-8*max(1,abs(a["native_price"]))) and _same(v.get("fx_rate"),a["fx_rate"],1e-8*max(1,abs(a["fx_rate"]))) and v.get("currency")==a["currency"] and v.get("symbol")==a["provider_symbol"]):return False
    basis=x.get("basis") or {}
    material=basis.get("material_position_values_twd") or {}
    if not material or not set(material)<=set(held):return False
    if any(not _same(v,held[t]["value"],.02) for t,v in material.items()):return False
    if not _same(basis.get("total_holding_value_twd"),sum(material.values()),.02):return False
    if not _same(basis.get("model_total_value_twd"),basis.get("total_holding_value_twd"),.02):return False
    table=x.get("mrc_table") or []
    if not isinstance(table,list) or len(table)!=len(material) or {r.get("ticker") for r in table}!=set(material):return False
    if len({r.get("yf_ticker") for r in table})!=len(table):return False
    total=sum(material.values())
    if total<=0:return False
    if any(not _same(r.get("weight_pct"),100*material[r["ticker"]]/total,.0051) or r.get("yf_ticker")!=rows[r["ticker"]]["symbol"] for r in table):return False
    usd=sum(v for t,v in material.items() if held[t]["currency"]=="USD")
    return _same((x.get("fx") or {}).get("net_fx_exposure_pct"),100*usd/total,.0051)
def _full_weight(meta,expected):
    return isinstance(meta,dict) and set(meta.get("cro_market_inputs") or {})==expected and not meta.get("missing_price_tickers") and not meta.get("price_errors") and _same(meta.get("requested_weight_pct"),meta.get("available_weight_pct"),.0001)
def _check(codes,code,fn):
    try:
        if not fn():codes.append(code)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        codes.append(code)

def _receipt_checks(r,kind,p,now):
    errors=[]
    if not isinstance(r,dict):return ["RECEIPT_MISSING"]
    _check(errors,"RECEIPT_VERSION_OR_KIND",lambda:r.get("version")==VERSION and r.get("kind")==kind)
    _check(errors,"PAYLOAD_HASH_MISMATCH",lambda:r.get("payload_sha256")==digest(p))
    _check(errors,"RECEIPT_TIME_INVALID_OR_STALE",lambda:timedelta(0)<=now-_time(r.get("observed_at"))<=timedelta(days=7))
    return errors

def _market_checks(meta,asof):
    errors=[]
    _check(errors,"MARKET_AFTER_NAV",lambda:not any(_date(v["last"])>asof for v in (meta or {}).values()))
    _check(errors,"MARKET_COVERAGE_OR_STALENESS",lambda:_market_ok(meta,asof))
    return errors

def select_bound_risk(row,anchor,nav_date,now):
    """Same fail-closed eligibility, plus independent bounded diagnostic codes.
    No raw payloads or asset identifiers in diagnostics. No retroactive receipts.
    """
    keys=("XRAY","ETF_LOOKTHROUGH","CRISIS","TAIL","EVT","JUMP_STRESS","REBALANCE")
    out={"modules":{},"coverage":{k:"UNAVAILABLE_UNBOUND_SOURCE" for k in keys},"receipts":{},"diagnostics":{k:[] for k in keys}}
    d=out["diagnostics"]
    d["REBALANCE"]=["APPROVED_POLICY_BINDING_NOT_IMPLEMENTED"]
    d["JUMP_STRESS"]=["CRO_STRESS_BINDING_NOT_IMPLEMENTED"]
    c=row.get("chaos_meta") or {};x=c.get("xray_meta") or {};t=c.get("tail_meta") or {};e=c.get("evt_robustness") or {}
    asof=_date(nav_date)
    try:
        xr=x.get("cro_receipt");core=xray_core(x);xh=digest(core)
        errors=_receipt_checks(xr,"XRAY",core,now)
        _check(errors,"PORTFOLIO_SOURCE_HASH_MISMATCH",lambda:isinstance(xr,dict) and xr.get("portfolio_source_sha256")==portfolio_source(row))
        _check(errors,"ANCHOR_VALUATION_OR_WEIGHT_MISMATCH",lambda:_weights_bound(x,anchor))
        errors+=_market_checks(x.get("cro_market_inputs"),asof)
        _check(errors,"MARKET_SYMBOL_SET_MISMATCH",lambda:{r["yf_ticker"] for r in x["mrc_table"]}<=set(x["cro_market_inputs"]))
        _check(errors,"XRAY_METRICS_MISSING",lambda:"pca" in x and "fx" in x)
        d["XRAY"]=errors
        if errors:
            for k in ("ETF_LOOKTHROUGH","CRISIS","TAIL","EVT"):d[k]=["UPSTREAM_XRAY_BLOCKED"]
            return out
        expected={r["yf_ticker"] for r in x["mrc_table"]}
        out["modules"]["xray"]={k:x[k] for k in ("pca","fx")}
        out["coverage"]["XRAY"]="RECEIPTED_HOLDINGS_EX_CASH";out["receipts"]["XRAY"]=xr
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        d["XRAY"]=["MALFORMED_SOURCE"]
        for k in ("ETF_LOOKTHROUGH","CRISIS","TAIL","EVT"):d[k]=["UPSTREAM_XRAY_BLOCKED"]
        return out
    try:
        l=x.get("lookthrough_overlap") or {};r=l.get("cro_receipt")
        covered=l.get("loaded_funds") or [];fc=l.get("fund_coverage") or {}
        errors=_receipt_checks(r,"ETF_LOOKTHROUGH",without_receipt(l),now)
        _check(errors,"XRAY_HASH_MISMATCH",lambda:isinstance(r,dict) and r.get("xray_sha256")==xh)
        _check(errors,"ETF_SOURCE_OR_COVERAGE_INCOMPLETE",lambda:l.get("status") in ("available_official","available_mixed_sources") and covered and not l.get("missing_funds") and not l.get("stale_funds"))
        _check(errors,"ETF_SNAPSHOT_HASH_MISMATCH",lambda:set(covered)==set(r.get("snapshot_sha256") or {}) and all(isinstance(r["snapshot_sha256"][f],str) and len(r["snapshot_sha256"][f])==64 for f in covered))
        _check(errors,"ETF_SNAPSHOT_AFTER_NAV_OR_INVALID",lambda:all(_date(fc[f]["as_of"])<=asof for f in covered))
        d["ETF_LOOKTHROUGH"]=errors
        if not errors:
            out["modules"]["lookthrough"]=without_receipt(l);out["coverage"]["ETF_LOOKTHROUGH"]="RECEIPTED_HOLDINGS_EX_CASH";out["receipts"]["ETF_LOOKTHROUGH"]=r
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):d["ETF_LOOKTHROUGH"]=["MALFORMED_SOURCE"]
    try:
        r=t.get("cro_empirical_receipt");tc=tail_core(t);m=t.get("empirical_refresh") or {}
        errors=_receipt_checks(r,"EMPIRICAL_TAIL",tc,now)
        _check(errors,"XRAY_HASH_MISMATCH",lambda:isinstance(r,dict) and r.get("xray_sha256")==xh)
        errors+=_market_checks(m.get("cro_market_inputs"),asof)
        _check(errors,"MARKET_SYMBOL_OR_WEIGHT_COVERAGE",lambda:_full_weight(m,expected|{t["benchmark"]}))
        _check(errors,"SAMPLE_AFTER_NAV_OR_INVALID",lambda:_date(m["sample_end"])<=asof)
        _check(errors,"TAIL_HORIZON_OR_LOSS_IDENTITY",lambda:t.get("historical_horizon_weeks")==13 and _num(t.get("historical_var95_horizon")) and _num(t.get("historical_es95_horizon")) and t["historical_es95_horizon"]<=t["historical_var95_horizon"])
        d["CRISIS"]=list(errors);d["TAIL"]=list(errors)
        if not errors:
            out["modules"]["tail"]=tc;out["coverage"]["CRISIS"]="RECEIPTED_CURRENT_WEIGHT_PROXY";out["coverage"]["TAIL"]="RECEIPTED_HISTORICAL_PROXY_ONLY";out["receipts"]["EMPIRICAL_TAIL"]=r
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):d["CRISIS"]=d["TAIL"]=["MALFORMED_SOURCE"]
    try:
        r=e.get("cro_receipt")
        errors=_receipt_checks(r,"EVT",without_receipt(e),now)
        _check(errors,"XRAY_HASH_MISMATCH",lambda:isinstance(r,dict) and r.get("xray_sha256")==xh)
        errors+=_market_checks(e.get("cro_market_inputs"),asof)
        _check(errors,"MARKET_SYMBOL_OR_WEIGHT_COVERAGE",lambda:set(e["cro_market_inputs"])==expected and not e.get("failed_tickers") and _same(e.get("available_weight_pct"),sum(z["weight_pct"] for z in x["mrc_table"]),.0001))
        _check(errors,"SAMPLE_AFTER_NAV_OR_INVALID",lambda:_date(e["sample_end"])<=asof)
        _check(errors,"EVT_HORIZON_OR_LOSS_IDENTITY",lambda:e.get("status") in ("available","partial") and e.get("return_frequency")=="daily" and e.get("horizon_days")==1 and _num(e.get("var95_pct")) and _num(e.get("es95_pct")) and e["es95_pct"]<=e["var95_pct"])
        d["EVT"]=errors
        if not errors:
            out["modules"]["evt"]=without_receipt(e);out["coverage"]["EVT"]="RECEIPTED_CURRENT_WEIGHT_PROXY";out["receipts"]["EVT"]=r
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):d["EVT"]=["MALFORMED_SOURCE"]
    return out
