"""Actual Portfolio Management v4.0: read-only cross-module audit.

Arithmetic checks are not independent broker validation. No official benchmark
approval, policy change, historical repair, model change or execution permission.
"""
import math
from collections import Counter
import pandas as pd
from performance_quality_gate import LIMITS, interval_quality

MONEY_TOL=.02
PP_TOL=1e-6
KNOWN_TYPES={"buy","sell","deposit","withdraw","income","expense"}

def finite(x):
    if isinstance(x,bool):raise ValueError("Boolean numeric")
    v=float(x)
    if not math.isfinite(v):raise ValueError("Nonfinite numeric")
    return v

def delta(actual,expected,tol):
    try:
        e=finite(actual)-finite(expected)
        return {"status":"PASS" if abs(e)<=tol else "FAIL","error":e}
    except (TypeError,ValueError,OverflowError):
        return {"status":"UNAVAILABLE","error":None}

def window_check(nav,tx,w,cash,fx):
    a,b=pd.Timestamp(w["start"]),pd.Timestamp(w["end"])
    if a not in nav or b not in nav or a>=b:raise ValueError("Invalid window")
    events=[x for x in tx if a<x["date"]<=b]
    external=math.fsum(x["flow"] for x in events if x["type"] in ("deposit","withdraw"))
    other=math.fsum(x["flow"] for x in events if x["type"] not in ("deposit","withdraw","buy","sell"))
    actual=nav[b]-nav[a]-external
    weighted=math.fsum(x["flow"]*(b-x["date"]).days/(b-a).days for x in events if x["type"] in ("deposit","withdraw"))
    den=nav[a]+weighted
    asset=math.fsum(finite(r["pnl_twd"]) for r in w["rows"])
    checks={"external_flow":delta(w.get("external_flow_twd"),external,MONEY_TOL),
            "actual_pnl":delta(w.get("actual_pnl_twd"),actual,MONEY_TOL),
            "asset_sum":delta(w.get("asset_pnl_twd"),asset,MONEY_TOL),
            "other_flow":delta(w.get("explicit_other_cashflow_twd"),other,MONEY_TOL),
            "pnl_identity":delta(actual,asset+other+finite(w["unexplained_twd"]),MONEY_TOL),
            "dietz":delta(w.get("dietz_return_pct"),actual/den*100 if den>0 else None,PP_TOL)}
    if cash and "identity_error_twd" in cash:
        checks["cashflow_identity"]=delta(cash["identity_error_twd"],0,MONEY_TOL)
        checks["cashflow_other"]=delta(cash.get("explicit_other_cashflow_twd"),other,MONEY_TOL)
        checks["cashflow_residual"]=delta(cash.get("unexplained_twd"),w["unexplained_twd"],MONEY_TOL)
    else:checks["cashflow_identity"]={"status":"UNAVAILABLE","error":None}
    if fx and "identity_error_twd" in fx:
        checks["fx_identity"]=delta(fx["identity_error_twd"],0,MONEY_TOL)
    else:checks["fx_identity"]={"status":"UNAVAILABLE","error":None}
    residual=finite(w["unexplained_twd"])
    # Use opening NAV as denominator, not near-zero net profit.
    residual_pct=abs(residual)/nav[a]*100
    reasons=[]
    if w.get("missing"):reasons.append("MISSING_ASSET_PNL")
    if w.get("partial_decomposition"):reasons.append("ENDPOINT_ONLY_DECOMPOSITION")
    if abs(residual)>max(10.,nav[a]*.001):reasons.append("MATERIAL_UNEXPLAINED_PNL")
    if any(x["type"] not in KNOWN_TYPES for x in events):reasons.append("UNKNOWN_LEDGER_TYPE")
    if cash.get("unclassified"):reasons.append("UNCLASSIFIED_CASHFLOW")
    if any(v["status"]=="UNAVAILABLE" for v in checks.values()):reasons.append("PNL_CHECK_UNAVAILABLE")
    status="FAIL" if any(v["status"]=="FAIL" for v in checks.values()) else "REVIEW_REQUIRED" if reasons or any(v["status"]!="PASS" for v in checks.values()) else "ARITHMETIC_PASS"
    return {"start":w["start"],"end":w["end"],"status":status,"checks":checks,"reasons":reasons,
            "actual_pnl_twd":actual,"external_flow_twd":external,"dietz_denominator_twd":den,
            "residual_twd":residual,"abs_residual_pct_opening_nav":residual_pct,
            "missing_tickers":[r["ticker"] for r in w.get("missing",[])],
            "endpoint_only_tickers":w.get("partial_decomposition",[]),
            "unclassified_cashflow_count":len(cash.get("unclassified",[]))}

def audit_benchmark(nav,report,gate):
    cfg=report.get("benchmark") or {}
    dates=sorted(nav);pairs={(str(a.date()),str(b.date())) for a,b in zip(dates[:-1],dates[1:])}
    rows=report.get("periods") or [];keys=[(r["start"],r["end"]) for r in rows]
    bad=[]
    for r,k in zip(rows,keys):
        try:
            err=delta(r["active_return_pp"],finite(r["portfolio_return_pct"])-finite(r["benchmark_return_pct"]),PP_TOL)
            identity=delta(r["active_return_pp"],math.fsum(finite(x) for x in r["effects_pp"].values()),PP_TOL)
            if k not in pairs or err["status"]!="PASS" or identity["status"]!="PASS":bad.append({"start":k[0],"end":k[1]})
        except (KeyError,ValueError,TypeError):bad.append({"start":k[0],"end":k[1]})
    # Distinguish policy-scope exclusions from missing data within scope.
    effective=cfg.get("effective_date")
    scope={k for k in pairs if not effective or k[0]>=effective}
    reasons=[]
    if cfg.get("approved") is not True:reasons.append("BENCHMARK_NOT_APPROVED")
    if cfg.get("approved") is True and effective and not scope:reasons.append("WAITING_POLICY_EFFECTIVE_HISTORY")
    elif not rows:reasons.append("NO_BENCHMARK_INTERVALS")
    if len(set(keys)&scope)!=len(scope):reasons.append("IN_SCOPE_COVERAGE_GAPS")
    if gate and gate.get("review_intervals",0):reasons.append("QUALITY_REVIEW_INTERVALS")
    invalid=len(keys)!=len(set(keys)) or bool(bad) or not set(keys)<=scope
    return {"status":"FAIL" if invalid else "REVIEW_REQUIRED" if reasons else "ARITHMETIC_PASS",
            "source_status":report.get("status"),"approved":cfg.get("approved") is True,"effective_date":effective,
            "return_basis":cfg.get("return_basis","price"),"weights":cfg.get("weights"),"proxies":cfg.get("proxies"),
            "observed_intervals":len(pairs),"in_scope_intervals":len(scope),"eligible_intervals":len(set(keys)&scope),
            "excluded_by_policy_scope":len(pairs-scope),"identity_failures":bad,"duplicate_intervals":len(keys)-len(set(keys)),
            "latest_segment":{k:report["latest_segment"].get(k) for k in ("start","end","period_count","active_return_pp")} if report.get("latest_segment") else None,
            "reasons":reasons}

def audit_factor(nav,f):
    c=f.get("coverage") or {};windows=f.get("windows") or {}
    checks={k:delta(w.get("total_return_pct"),math.fsum(finite(v) for v in w.get("contributions_pp",{}).values()),PP_TOL)
            for k,w in windows.items()}
    reasons=[]
    if f.get("status")!="OK":reasons.append("FACTOR_UNAVAILABLE_OR_INSUFFICIENT")
    if c.get("lag_days") is None or c["lag_days"]>7:reasons.append("FACTOR_STALE_OR_UNKNOWN")
    if c.get("available_intervals",0)<len(nav)-1:reasons.append("FACTOR_COVERAGE_GAPS")
    if (f.get("status")=="OK" and not checks) or any(x["status"]=="UNAVAILABLE" for x in checks.values()):
        reasons.append("FACTOR_CHECK_UNAVAILABLE")
    return {"status":"FAIL" if any(x["status"]=="FAIL" for x in checks.values()) else "REVIEW_REQUIRED" if reasons or not checks else "ARITHMETIC_PASS",
        "source_status":f.get("status"),"sample_count":f.get("sample_count"),"coverage_pct":c.get("coverage_pct"),
        "latest_factor_interval":c.get("latest_factor_interval"),"lag_days":c.get("lag_days"),
        "alpha_weekly_pct":f.get("alpha_weekly_pct"),"alpha_hac_pvalue":f.get("alpha_hac_pvalue"),
        "checks":checks,"reasons":reasons}

def audit_risk(r):
    ex=r.get("exposure") or {};hs=ex.get("holdings") or []
    reasons=[];checks={}
    if hs:
        checks["weight_sum"]=delta(math.fsum(finite(h["weight"]) for h in hs),1,1e-8)
        checks["model_nav"]=delta(ex.get("model_nav_twd"),math.fsum(finite(h["market_value_twd"]) for h in hs),MONEY_TOL)
        checks["nav_gap_identity"]=delta(ex.get("nav_gap_twd"),finite(ex["recorded_nav_twd"])-finite(ex["model_nav_twd"]),MONEY_TOL)
        if abs(finite(ex["nav_gap_pct"]))>1:reasons.append("RISK_NAV_GAP_ABOVE_1_PERCENT")
        if ex.get("basis")!="VALID_AUTOMATED_CAPTURE":reasons.append("RECONSTRUCTED_RISK_EXPOSURE")
    else:reasons.append("RISK_EXPOSURE_UNAVAILABLE")
    w=(r.get("risk_windows") or {}).get("52") or {}
    if w.get("observations",0)>=52 and w.get("rows"):
        checks["risk_euler"]=delta(w.get("annualized_vol_pct"),math.fsum(finite(x["component_ann_vol_pp"]) for x in w["rows"]),PP_TOL)
    else:reasons.append("RISK_52_WEEK_SAMPLE_UNAVAILABLE")
    look=r.get("combined_lookthrough") or {}
    if look.get("mapped_equity_pct") is not None:
        checks["lookthrough_mass"]=delta(math.fsum(finite(look[k]) for k in ("mapped_equity_pct","unmapped_pct","non_equity_pct")),100,PP_TOL)
        if look.get("unmapped_pct",0)>1e-6 or look.get("status")!="RESEARCH_ONLY":reasons.append("LOOKTHROUGH_PARTIAL")
    else:reasons.append("LOOKTHROUGH_UNAVAILABLE")
    if any(x["status"]=="UNAVAILABLE" for x in checks.values()):reasons.append("RISK_CHECK_UNAVAILABLE")
    return {"status":"FAIL" if any(x["status"]=="FAIL" for x in checks.values()) else "REVIEW_REQUIRED" if reasons else "ARITHMETIC_PASS",
        "source_status":r.get("status"),"as_of":ex.get("as_of"),"cutoff":ex.get("cutoff"),"basis":ex.get("basis"),
        "nav_gap_twd":ex.get("nav_gap_twd"),"nav_gap_pct":ex.get("nav_gap_pct"),"risk_52_week_observations":w.get("observations"),
        "lookthrough_unmapped_pct":look.get("unmapped_pct"),"checks":checks,"reasons":reasons}

def build_audit(nav,tx,pnl,quality,pit,price,tr,gate,cash,fx,factor,risk):
    windows={}
    for k,w in pnl.items():
        try:windows[k]=window_check(nav,tx,w,cash.get("windows",{}).get(k) or {},fx.get("windows",{}).get(k) or {})
        except Exception as e:windows[k]={"start":w.get("start"),"end":w.get("end"),"status":"UNAVAILABLE",
            "reason":str(e)[:180],"checks":{},"reasons":["AUDIT_WINDOW_UNAVAILABLE"]}
    modules={}
    limits=gate.get("limits") or LIMITS

    def lane_screen(report):
        return {"review_intervals":sum(interval_quality(r,nav,limits)["status"]!="RESEARCH_SCREEN_PASS"
                                       for r in report.get("periods",[]))}

    for key,fn in (("price_benchmark",lambda:audit_benchmark(nav,price,lane_screen(price))),
                   ("adjusted_benchmark",lambda:audit_benchmark(nav,tr,lane_screen(tr))),
                   ("factor",lambda:audit_factor(nav,factor)),("risk",lambda:audit_risk(risk))):
        try:modules[key]=fn()
        except Exception as e:modules[key]={"status":"UNAVAILABLE","reasons":["AUDIT_MODULE_UNAVAILABLE"],"reason":str(e)[:180]}
    snap=Counter(s.get("status","UNKNOWN") for s in pit.get("snapshots",[]))
    auto=sum(s.get("status")=="CAPTURED" and s.get("capture_mode")=="automated_completed_daily_marks" and s.get("quote_dates_verified") is True
             and s.get("fallback_count")==0 for s in pit.get("snapshots",[]))
    fallback=sum(s.get("fallback_count",0) for s in pit.get("snapshots",[]) if s.get("status")=="CAPTURED")
    ledger={"records":len(tx),"first_date":str(min(x["date"] for x in tx).date()) if tx else None,
            "after_latest_nav":sum(x["date"]>max(nav) for x in tx),"unknown_types":dict(Counter(x["type"] for x in tx if x["type"] not in KNOWN_TYPES)),
            "quarantined_tickers":[r["ticker"] for r in quality.get("inventory",[]) if r.get("status")=="QUARANTINED"]}
    capture={"snapshots":len(nav),"observed_status_counts":dict(snap),"valid_automated":auto,"cost_fallback_marks":fallback,
             "verified_adjacent_pairs":pit.get("adjacent_pair_count",0)}
    flags=[]
    def flag(priority,code,evidence,next_version):
        flags.append({"priority":priority,"code":code,"evidence":evidence,"next_version":next_version})
    if ledger["unknown_types"] or ledger["quarantined_tickers"]:flag("P0","LEDGER_REVIEW",ledger,"v4.1")
    if snap.get("INVALID") or fallback or any(p.get("status")!="OK" for p in pit.get("adjacent_pairs",[])):flag("P0","CAPTURE_REVIEW",capture,"v4.1")
    for k,w in windows.items():
        if w["status"]=="FAIL":flag("P0","ARITHMETIC_FAILURE",{"window":k,"checks":w["checks"]},"v4.1")
        if w["status"]=="UNAVAILABLE" or w.get("reasons"):flag("P0","PNL_RECONCILIATION_REVIEW",{"window":k,"reasons":w.get("reasons"),"residual_twd":w.get("residual_twd")},"v4.1")
        if w.get("unclassified_cashflow_count"):flag("P1","CASHFLOW_CLASSIFICATION",{"window":k,"count":w["unclassified_cashflow_count"]},"v4.5")
    for k,m in modules.items():
        if m["status"]!="ARITHMETIC_PASS":
            flag("P0" if m["status"]=="FAIL" or "benchmark" in k else "P1",k.upper()+"_REVIEW",{"status":m["status"],"reasons":m.get("reasons")},
                 "v4.2" if "benchmark" in k else "v4.3" if k=="factor" else "v4.4")
    flag("P0","INDEPENDENT_PROVENANCE_UNVERIFIED",{"cash":False,"exact_quote_timestamps":False,"broker_statement":False},"v4.1")
    statuses=[w["status"] for w in windows.values()]+[m["status"] for m in modules.values()]
    return {"version":"v4.0","status":"AUDIT_FAILURE" if "FAIL" in statuses else "REVIEW_REQUIRED",
            "execution_permission":False,"formal_attribution_permission":False,"nav_as_of":str(max(nav).date()),
            "ledger":ledger,"capture":capture,"windows":windows,"modules":modules,"findings":sorted(flags,key=lambda x:x["priority"]),
            "notes":["Arithmetic identity does not establish independent market or broker truth. P&L residual is not alpha.",
                     "Residual materiality inherits the P&L engine threshold (max NT$10 or 0.1% opening NAV); factor staleness >7 days and risk NAV gap >1% are existing diagnostic thresholds, not approved policy.",
                     "Benchmark coverage uses observed adjacent NAV dates and approved effective date, not calendar weeks. No benchmark weights or policy approved by this audit.",
                     "Actual audit excludes optimizer and simulated OOS results. No historical data, ledger or NAV writes."]}
