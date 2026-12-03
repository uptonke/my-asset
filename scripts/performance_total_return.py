"""Research benchmark calibration and dividend-adjusted proxy comparison.

Recorded portfolio NAV is not reconstructed using adjusted stock prices:
that would double-count dividends already present in ledger cash.
"""
from datetime import datetime, timezone
import json
import math
import pandas as pd
from performance_brinson import CONFIG
from performance_brinson_historical import build_historical
from performance_market_data import yahoo_chart
from performance_calendar import benchmark_calendar
from performance_coverage import quote

# These proxies are retained for comparability, not optimized to past returns.
# BOXX is USD cash-like exposure, not a TWD risk-free rate.
def policy_config(settings, now=None):
    config=json.loads(CONFIG.read_text())
    config.update(description="Research benchmark, provider distribution-adjusted proxy returns in TWD",
                  return_basis="provider_distribution_adjusted_proxy",rebalance="observed_NAV_boundaries",
                  approved=False,policy_source="illustrative",effective_date=None)
    p=(settings or {}).get("attributionBenchmarkPolicy")
    if p is None:return config
    if not isinstance(p,dict) or p.get("approved") is not True:raise ValueError("Explicit benchmark approval required")
    w=p.get("weights")
    if not isinstance(w,dict) or set(w)!=set(config["weights"]):raise ValueError("Policy bucket mismatch")
    if any(isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or not 0<=v<=1 for v in w.values()):
        raise ValueError("Invalid benchmark weight")
    if abs(math.fsum(w.values())-1)>1e-9:raise ValueError("Benchmark weights must sum to one")
    stamp=datetime.fromisoformat(p["approved_at"].replace("Z","+00:00"))
    now=now or datetime.now(timezone.utc)
    if stamp.tzinfo is None or stamp>now:raise ValueError("Invalid approval timestamp")
    local=pd.Timestamp(stamp).tz_convert("Asia/Taipei").date()
    effective=pd.Timestamp(p["effective_date"])
    if effective.tzinfo is not None or effective!=effective.normalize() or effective.date()<local:
        raise ValueError("Policy cannot precede approval")
    config.update(weights={g:float(w[g]) for g in config["weights"]},approved=True,
                  policy_source="user_private_settings",effective_date=str(effective.date()),approved_at=stamp.isoformat())
    return config

def benchmark_series_error(exc):
    # Do not include provider response bodies, URLs, or arbitrary exception text.
    import requests
    if isinstance(exc,requests.HTTPError):
        code=getattr(exc.response,"status_code",None)
        return "HTTP_"+str(code) if isinstance(code,int) and 100<=code<=599 else "HTTP_ERROR"
    if isinstance(exc,requests.Timeout):return "TIMEOUT"
    if isinstance(exc,requests.RequestException):return "TRANSPORT_ERROR"
    if isinstance(exc,ValueError):
        safe={"Benchmark currency mismatch":"CURRENCY_MISMATCH","Quote symbol mismatch":"SYMBOL_MISMATCH",
              "Missing quote timezone":"MISSING_TIMEZONE","Invalid quote series":"INVALID_SERIES",
              "No historical close":"EMPTY_SERIES","Invalid split":"INVALID_SPLIT",
              "Invalid benchmark series":"INVALID_SERIES"}
        return safe.get(str(exc),"VALUE_ERROR")
    if isinstance(exc,(KeyError,IndexError,TypeError)):return "PROVIDER_CONTRACT_ERROR"
    return "SOURCE_ERROR"

def checked_benchmark_series(px):
    if (not isinstance(px,pd.Series) or px.empty or not isinstance(px.index,pd.DatetimeIndex)
        or px.index.tz is not None or not px.index.is_unique or not px.index.is_monotonic_increasing
        or not (px.index==px.index.normalize()).all() or not px.map(lambda v:math.isfinite(float(v)) and v>0).all()):
        raise ValueError("Invalid benchmark series")
    return px

def load_adjusted_benchmark_market(config,earliest,*,short_earliest=None):
    """Independent, bounded source recovery; whole exact-symbol series only."""
    data={};audit=[]
    specs=[(g,symbol,config["currency"][g],g!="crypto") for g,symbol in config["proxies"].items()]
    specs.append(("fx","TWD=X","TWD",False))
    fx=pd.Series(dtype=float)
    for g,symbol,expected,adjusted in specs:
        attempts=[];px=None;chosen=None
        plans=[("YAHOO_QUERY1",earliest),("YAHOO_QUERY2",earliest)]
        if short_earliest is not None and short_earliest>earliest:
            plans.extend([("YAHOO_QUERY1",short_earliest),("YAHOO_QUERY2",short_earliest)])
        for source,begin in plans:
            attempt={"source":source,"requested_start":str(pd.Timestamp(begin).date())}
            try:
                kwargs={"host":"query2.finance.yahoo.com"} if source=="YAHOO_QUERY2" else {}
                candidate,_,currency=yahoo_chart(symbol,begin,adjusted=adjusted,**kwargs)
                if currency!=expected:raise ValueError("Benchmark currency mismatch")
                px=checked_benchmark_series(candidate);chosen=source
                attempt["status"]="SUCCESS";attempts.append(attempt)
                break
            except Exception as exc:
                attempt.update(status="FAILED",reason=benchmark_series_error(exc));attempts.append(attempt)
        if px is not None:
            if g=="fx":fx=px
            else:data[g]=px
        audit.append({"bucket":g,"symbol":symbol,"currency":expected,"basis":"ADJUSTED_CLOSE" if adjusted else "SPOT_CLOSE",
                      "status":"AVAILABLE" if px is not None else "UNAVAILABLE","source":chosen,"attempts":attempts,
                      "quotes":len(px) if px is not None else 0,
                      "first_quote":str(px.index[0].date()) if px is not None else None,
                      "last_quote":str(px.index[-1].date()) if px is not None else None})
    return (data,fx),audit

def adjusted_benchmark_prices(config,earliest):
    # Standalone legacy callers retain the all-input contract. The shared
    # publisher explicitly passes isolated partial data to coverage-aware lanes.
    (data,fx),audit=load_adjusted_benchmark_market(config,earliest)
    if any(r["status"]!="AVAILABLE" for r in audit):raise ValueError("Adjusted benchmark source unavailable")
    return data,fx

def trim_policy_history(nav,config):
    if not config.get("effective_date"):return nav
    effective=pd.Timestamp(config["effective_date"])
    return {d:v for d,v in nav.items() if d>=effective}

def calibration(config,historical):
    # Benchmark target weights are ex ante; never fit on portfolio performance.
    # Opening exposures are computed in the historical engine, same dates.
    periods=historical.get("periods",[])
    if not periods:return None
    rows=periods[-1].get("opening_weights",{})
    if set(rows)!=set(config["weights"]):return None
    return {"date":periods[-1]["start"],"weights":[
        {"bucket":g,"portfolio_pct":rows[g]*100,"target_pct":w*100,"gap_pp":(rows[g]-w)*100}
        for g,w in config["weights"].items()],
        "one_way_distance_pct":.5*math.fsum(abs(rows[g]-w) for g,w in config["weights"].items())*100}

def matched_price_comparison(tr,price):
    # No comparisons across holes or mismatched calendar ranges. Both
    # branches use the same illustrative policy only.
    from performance_brinson_historical import link_segment
    if tr.get("benchmark",{}).get("weights")!=price.get("benchmark",{}).get("weights"):return []
    p={(r["start"],r["end"]):r for r in price.get("periods",[])}
    result=[]
    for seg in tr.get("segments",[]):
        rows=[r for r in tr["periods"] if seg["start"]<=r["start"] and r["end"]<=seg["end"]]
        if not rows or any((r["start"],r["end"]) not in p for r in rows):continue
        other=link_segment([p[(r["start"],r["end"])] for r in rows],list(tr["benchmark"]["weights"]))
        result.append({"start":seg["start"],"end":seg["end"],"period_count":len(rows),
            "price_benchmark_return_pct":other["benchmark_return_pct"],"adjusted_benchmark_return_pct":seg["benchmark_return_pct"],
            "distribution_adjustment_pp":seg["benchmark_return_pct"]-other["benchmark_return_pct"],
            "price_active_pp":other["active_return_pp"],"adjusted_active_pp":seg["active_return_pp"]})
    return result

def build_total_return(nav,tx,categories,market,settings,price,bmarket=None):
    out={"version":"v2.5","status":"UNAVAILABLE","execution_permission":False,
         "notes":["Provider adjusted-close ETF proxy returns in TWD, before investor-specific taxes and costs; BTC spot return.",
                  "Portfolio uses recorded NAV Modified Dietz. Holdings use unadjusted market marks and actual ledger cash, never adjusted prices for valuation.",
                  "Allocation/selection/interaction compare price-mark exposures against adjusted benchmark. Recorded income stays in execution/other; missing distributions and methodology remain in NAV bridge.",
                  "Not complete security-level dividend attribution or an official index total return. No policy inferred from historical returns.",
                  "Benchmark resets at observed NAV boundaries; no linking across missing intervals. USD BOXX is not TWD cash."]}
    try:
        raw=(settings or {}).get("attributionBenchmarkPolicy")
        if isinstance(raw,dict) and "versions" in raw:
            from performance_benchmark_governance import legacy_policy_for_report
            config=legacy_policy_for_report(raw,nav) or policy_config({})
            out["notes"].append("Legacy v2.5 diagnostic: single active policy version only. For complete version history and prospective transition see v4.2.")
        else:config=policy_config(settings)
        out["benchmark"]=config
        dates=trim_policy_history(nav,config)
        if len(dates)<2:
            out["status"]="WAITING_POLICY_EFFECTIVE_HISTORY";return out
        bmarket=bmarket if bmarket is not None else adjusted_benchmark_prices(config,min(dates))
        h=build_historical(dates,tx,categories,market,config,bmarket)
        out.update(status=h["status"],coverage_pct=h.get("coverage_pct"),eligible_intervals=h.get("eligible_intervals",0),
                   expected_intervals=h.get("expected_intervals",0),segments=h.get("segments",[]),periods=h.get("periods",[]),
                   skipped=h.get("skipped",[]),latest_segment=h.get("latest_segment"),calibration=calibration(config,h))
        out["matched_price_comparison"]=matched_price_comparison(h,price)
        return out
    except Exception:
        out.update(status="UNAVAILABLE",reason="Policy or adjusted benchmark source failed validation; no price fallback")
        return out
