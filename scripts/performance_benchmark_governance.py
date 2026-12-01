"""v4.2: versioned ex-ante policy, independent benchmark-only coverage.
Existing illustrative BF reports remain diagnostics, not an approved policy.
"""
import math
from datetime import datetime,timezone
import pandas as pd
from performance_total_return import policy_config,adjusted_benchmark_prices
from performance_calendar import benchmark_calendar
from performance_coverage import quote
from performance_actual_reconciliation import dietz
from performance_brinson_historical import build_historical

BASIS="provider_distribution_adjusted_proxy"
RESET="observed_NAV_boundaries"
EPS=1e-6

def policy_versions(raw,now=None):
    now=now or datetime.now(timezone.utc)
    if raw is None:return []
    wrapped=isinstance(raw,dict) and "versions" in raw
    if wrapped:
        if raw.get("schema_version")!=1 or not isinstance(raw["versions"],list) or (not raw["versions"] and not raw.get("allocation_versions")):
            raise ValueError("Invalid policy timeline schema")
        records=raw["versions"]
    else:records=[raw]
    out=[]
    for i,p in enumerate(records):
        cfg=policy_config({"attributionBenchmarkPolicy":p},now)
        if not cfg["approved"]:raise ValueError("Unapproved policy")
        vid=p.get("version_id")
        if vid is None and i==0:
            vid="legacy-"+cfg["effective_date"]
        elif not isinstance(vid,str) or not vid.strip():raise ValueError("Version ID required")
        if p.get("version_id") is not None:
            if p.get("proxies")!=cfg["proxies"] or p.get("currency")!=cfg["currency"] or p.get("return_basis")!=BASIS or p.get("rebalance")!=RESET:
                raise ValueError("Unsupported or changed policy methodology")
        elif i!=0:raise ValueError("Missing version methodology")
        if out and (cfg["effective_date"]<=out[-1]["effective_date"] or pd.Timestamp(cfg["approved_at"])<pd.Timestamp(out[-1]["approved_at"])):
            raise ValueError("Policy dates must strictly advance; approvals cannot move backward")
        if vid in {v["version_id"] for v in out}:raise ValueError("Duplicate policy version")
        cfg.update(version_id=vid,legacy_record=p.get("version_id") is None)
        out.append(cfg)
    return out

def legacy_policy_for_report(raw,nav,now=None):
    # v2.5 remains a single-version diagnostic. The v4.2 timeline is
    # authoritative for version history; never reapply the newest weights.
    versions=policy_versions(raw,now)
    if not versions:return None
    latest=str(max(nav).date())
    active=[v for v in versions if v["effective_date"]<=latest]
    return (active[-1] if active else versions[0])

def policy_at(versions,a):
    d=str(a.date())
    eligible=[p for p in versions if p["effective_date"]<=d]
    return eligible[-1] if eligible else None

def benchmark_interval(cfg,bmarket,a,b):
    prices,fx=bmarket
    returns={}
    for g,w in cfg["weights"].items():
        if w==0:
            returns[g]=None
            continue
        calendar=benchmark_calendar(cfg,g)
        if calendar is None and g!="crypto":raise ValueError("Unsupported benchmark calendar")
        series=prices.get(g)
        p0,p1=(quote(series,d,7 if calendar else 0,"BENCHMARK:"+g,"adjusted benchmark close","BENCHMARK",calendar) for d in (a,b))
        f0,f1=(quote(fx,d,4,"BENCHMARK:USD/TWD","benchmark FX","FX") for d in (a,b)) if cfg["currency"][g]=="USD" else (1.,1.)
        r=p1*f1/(p0*f0)-1
        if not math.isfinite(r) or r<=-1:raise ValueError("Invalid benchmark return")
        returns[g]=r
    value=math.fsum(cfg["weights"][g]*r for g,r in returns.items() if r is not None)
    return value,returns

def linked_summary(rows):
    p=math.expm1(math.fsum(math.log1p(r["portfolio_return_pct"]/100) for r in rows))*100
    b=math.expm1(math.fsum(math.log1p(r["benchmark_return_pct"]/100) for r in rows))*100
    return {"start":rows[0]["start"],"end":rows[-1]["end"],"intervals":len(rows),
            "portfolio_return_pct":p,"benchmark_return_pct":b,"active_return_pp":p-b,
            "policy_versions":list(dict.fromkeys(r["policy_version"] for r in rows))}

def benchmark_lane(nav,tx,versions,bmarket,approved):
    dates=sorted(nav)
    out={"status":"WAITING_POLICY_HISTORY" if approved else "UNAVAILABLE","approved":approved,
         "observed_intervals":max(0,len(dates)-1),"in_scope_intervals":0,"periods":[],"skipped":[],"segments":[]}
    current=[]
    def flush():
        if current:out["segments"].append(linked_summary(current));current.clear()
    for a,b in zip(dates[:-1],dates[1:]):
        s,e=str(a.date()),str(b.date())
        cfg=policy_at(versions,a) if approved else versions[0]
        if cfg is None:
            flush();out["skipped"].append({"start":s,"end":e,"reason":"BEFORE_POLICY_EFFECTIVE_BOUNDARY"});continue
        out["in_scope_intervals"]+=1
        try:
            r=dietz(nav,tx,a,b)
            if r["status"]!="OK":raise ValueError("Invalid recorded NAV Dietz")
            rb,groups=benchmark_interval(cfg,bmarket,a,b)
            rp=r["dietz_return_pct"]
            row={"start":s,"end":e,"days":(b-a).days,"policy_version":cfg["version_id"],
                 "portfolio_return_pct":rp,"benchmark_return_pct":rb*100,"active_return_pp":rp-rb*100,
                 "benchmark_weights":cfg["weights"],"benchmark_bucket_return_pct":{k:v*100 if v is not None else None for k,v in groups.items()}}
            out["periods"].append(row);current.append(row)
        except Exception as exc:
            flush();out["skipped"].append({"start":s,"end":e,"reason":str(exc)[:180],"diagnostics":getattr(exc,"detail",None)})
    flush()
    out["eligible_intervals"]=len(out["periods"])
    out["excluded_by_policy_scope"]=out["observed_intervals"]-out["in_scope_intervals"]
    out["coverage_pct"]=len(out["periods"])/out["in_scope_intervals"]*100 if out["in_scope_intervals"] else None
    out["latest_segment"]=out["segments"][-1] if out["segments"] else None
    out["latest_nav_covered"]=bool(out["periods"] and out["periods"][-1]["end"]==str(dates[-1].date()))
    if out["periods"]:out["status"]="RECORDED_NAV_RESEARCH_ONLY" if len(out["periods"])==out["in_scope_intervals"] else "PARTIAL_RESEARCH_ONLY"
    return out

def matched_bf(nav,adjusted,categories,market,lane,versions,bmarket,legacy_tr):
    """Independent benchmark lane is not restricted by holdings quality.
    BF risk effects are attached only when portfolio and benchmark returns match.
    """
    from performance_quality_gate import interval_quality
    by={}; rejected={}
    cfg_by={v["version_id"]:v for v in versions}
    # Group by policy and contiguous observed boundaries. Use existing
    # adjusted BF rows only when methodology AND weights match.
    runs=[];current=[]
    for r in lane["periods"]:
        if current and (r["start"]!=current[-1]["end"] or r["policy_version"]!=current[-1]["policy_version"]):
            runs.append(current);current=[]
        current.append(r)
    if current:runs.append(current)
    for run in runs:
        cfg=cfg_by[run[0]["policy_version"]]
        legacy_cfg=legacy_tr.get("benchmark") or {}
        keys={(r["start"],r["end"]) for r in run}
        if all(legacy_cfg.get(k)==cfg.get(k) for k in ("weights","proxies","currency","return_basis","approved","effective_date")):
            candidate=[r for r in legacy_tr.get("periods",[]) if (r["start"],r["end"]) in keys]
            rejected.update({(r["start"],r["end"]):r for r in legacy_tr.get("skipped",[]) if (r["start"],r["end"]) in keys})
        else:
            subset={d:nav[d] for d in sorted(nav) if run[0]["start"]<=str(d.date())<=run[-1]["end"]}
            report=build_historical(subset,adjusted,categories,market,cfg,bmarket)
            candidate=report.get("periods",[])
            rejected.update({(r["start"],r["end"]):r for r in report.get("skipped",[])})
        for r in candidate:
            key=(r["start"],r["end"])
            if key in keys:by[key]=r
    for r in lane["periods"]:
        bf=by.get((r["start"],r["end"]))
        if not bf:
            r["bf_status"]="UNAVAILABLE"
            r["bf_diagnostics"]=rejected.get((r["start"],r["end"]),{"reason":"No matched BF interval"})
            continue
        fields=("portfolio_return_pct","benchmark_return_pct","active_return_pp")
        differences={k:float(bf[k])-r[k] for k in fields}
        if any(abs(v)>EPS for v in differences.values()):
            r["bf_status"]="RETURN_BASIS_MISMATCH"
            r["bf_diagnostics"]={"difference_pp":differences,"bf_returns":{k:bf[k] for k in fields},
                "lane_returns":{k:r[k] for k in fields},"reason":"Matched date returns disagree; no tolerance relaxation"}
            continue
        effects={}
        for z in bf.get("rows",[]):
            for k in ("allocation","selection","interaction"):
                effects[k+":"+z["bucket"]]=float(z[k+"_pp"])
        for k in ("execution_other","nav_bridge"):effects[k]=float(bf["effects_pp"][k])
        if abs(math.fsum(effects.values())-r["active_return_pp"])>EPS:
            r["bf_status"]="IDENTITY_FAIL";continue
        q=interval_quality(bf,nav)
        r.update(bf_status="MATCHED_RESEARCH_ONLY",bf_effects_pp=effects,bf_quality=q)
        from performance_decision_attribution import bridge_detail
        try:r["bridge_detail"]=bridge_detail(bf,nav,adjusted)
        except Exception as exc:r["bridge_detail"]={"status":"UNAVAILABLE","reason":str(exc)[:160]}
    return lane

def build_governance(nav,tx,adjusted,categories,market,raw_policy,legacy_tr,bmarket=None,now=None):
    illustrative=policy_config({})
    illustrative["version_id"]="illustrative-v1"
    out={"version":"v4.2","status":"UNAPPROVED_RESEARCH_ONLY","execution_permission":False,
         "formal_attribution_permission":False,"return_basis":BASIS,"currency":"TWD","rebalance":RESET,
         "illustrative_policy":illustrative,"approved_versions":[],
         "notes":["Provider distribution-adjusted ETF proxies and BTC spot, TWD; not official index total return or domestic risk-free. Recorded NAV Modified Dietz; not exact TWR or broker-certified.",
                  "Policy version chosen at opening observed NAV date. A change between observations takes effect at the next observed NAV boundary. No retroactive allocation, no mixing illustrative and approved policy returns.",
                  "Benchmark reset at each observed NAV boundary, including extra observations; no assumed transactions or missing NAV interpolation. Same-date-or-earlier exchange-calendar marks; exact timestamps not verified.",
                  "Benchmark-only coverage does not require reconstructing every holding. BF effect attribution is a separate matched subset. Legacy v2.5 shows a single active version only."]}
    try:
        versions=policy_versions(raw_policy,now)
        out["approved_versions"]=versions
        out["active_policy"]=policy_at(versions,max(nav))
        out["pending_versions"]=[p["version_id"] for p in versions if p["effective_date"]>str(max(nav).date())]
        if versions:out["status"]="APPROVED_POLICY_RESEARCH_ONLY" if out["active_policy"] else "WAITING_POLICY_EFFECTIVE_HISTORY"
    except Exception as exc:
        versions=[]
        out.update(status="INVALID_POLICY",policy_error=str(exc)[:180],active_policy=None,pending_versions=[])
    try:
        bmarket=bmarket if bmarket is not None else adjusted_benchmark_prices(illustrative,min(nav))
    except Exception as exc:
        out.update(source_status="BENCHMARK_UNAVAILABLE",source_error=str(exc)[:180])
        return out
    for name,vs,approved in (("illustrative", [illustrative],False),("approved",versions,True)):
        if approved and not vs:continue
        lane=benchmark_lane(nav,tx,vs,bmarket,approved)
        try:matched_bf(nav,adjusted,categories,market,lane,vs,bmarket,legacy_tr)
        except Exception as exc:lane["bf_error"]=str(exc)[:180]
        out[name]=lane
    return out
