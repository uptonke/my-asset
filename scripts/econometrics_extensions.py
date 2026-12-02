"""Econometrics 1.0.1/1.0.2 and 1.1.1: independent research-only diagnostics."""
from collections import Counter, defaultdict
import math
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests
from performance_calendar import benchmark_calendar
from econometrics_panel import valid_series,validate_panel,COLUMNS

def align_benchmark_history(market,bmarket,governance):
    """Use one whole verified same-symbol asset series, never splice vintages.
    Preserve original shared benchmark object for production attribution.
    """
    prices,fx=bmarket
    result=dict(prices);audit=[]
    cfg=governance.get("illustrative_policy",{})
    for bucket,symbol in sorted(cfg.get("proxies",{}).items()):
        currency=cfg["currency"][bucket];cal=benchmark_calendar(cfg,bucket)
        base=prices.get(bucket)
        row={"bucket":bucket,"symbol":symbol,"currency":currency,"status":"SHARED_ONLY",
             "shared_rows":len(base) if base is not None else 0,"overlap":0}
        candidates=[(t,m) for t,m in market.get("assets",{}).items()
                    if str(m.get("instrument_id","")).upper()==symbol.upper() and m.get("currency")==currency]
        try:
            if len(candidates)!=1:raise ValueError("IDENTITY_NOT_UNIQUE")
            t,m=candidates[0]
            if m.get("error") or m.get("fund") or t in market.get("quarantined",{}):raise ValueError("ASSET_NOT_VERIFIED")
            if m.get("calendar")!=cal or (cal is None and bucket!="crypto"):raise ValueError("CALENDAR_CONFLICT")
            if m.get("foreign") is not (currency=="USD"):raise ValueError("CURRENCY_CONFLICT")
            if bucket!="crypto" and m.get("adjusted_status")!="PROVIDER_ADJUSTED_PROXY":raise ValueError("ADJUSTED_BASIS_UNAVAILABLE")
            candidate=valid_series(m.get("price") if bucket=="crypto" else m.get("adjusted_price"))
            base=valid_series(base)
            overlap=base.index.intersection(candidate.index)
            row["overlap"]=len(overlap)
            row["asset_rows"]=len(candidate)
            if len(overlap)<20:raise ValueError("INSUFFICIENT_OVERLAP")
            a=base.loc[overlap].to_numpy(dtype=float);b=candidate.loc[overlap].to_numpy(dtype=float)
            if not np.isfinite(a).all() or not np.isfinite(b).all() or min(a.min(),b.min())<=0:raise ValueError("INVALID_OVERLAP")
            ratios=b/a
            # Same return basis may be expressed on a different adjusted-price scale.
            err=float(np.max(np.abs(ratios/np.median(ratios)-1)))
            row["max_relative_scale_deviation"]=err
            if err>1e-4:raise ValueError("OVERLAP_RETURN_BASIS_CONFLICT")
            if candidate.index[0]>=base.index[0]:raise ValueError("NO_EARLIER_HISTORY")
            if not base.index.isin(candidate.index).all():raise ValueError("CANDIDATE_LOSES_SHARED_SESSIONS")
            result[bucket]=candidate
            row.update(status="REUSED_FULL_ASSET_SERIES",source_ticker=t,source=m.get("source"),selected_rows=len(candidate))
        except Exception as e:row.update(reason=str(e)[:120],selected_rows=row["shared_rows"])
        audit.append(row)
    return (result,fx),{"version":"1.0.1","status":"RESEARCH_ONLY","execution_permission":False,"rows":audit,
        "notes":["Exact provider symbol/currency and calendar, verified adjustment basis, at least 20 overlapping dates and relative scale deviation <=0.01%. Entire series selected only if earlier and retains every shared date. No splice, fill, rescaling or production benchmark change."]}

def panel_cohorts(panel):
    validate_panel(panel)
    assets={a["asset_id"]:a for a in panel["assets"] if a["kind"]=="asset"}
    by=defaultdict(dict)
    for v in panel["rows"]:
        r=dict(zip(COLUMNS,v))
        if r["asset_id"] in assets:by[r["timestamp"]][r["asset_id"]]=r
    dates=panel["timestamps"];ids=sorted(assets)
    defs=[
        ("full_unbalanced","twd_total_return_proxy",ids,"STATIC_RETROSPECTIVE"),
        ("equity","twd_total_return_proxy",[i for i in ids if assets[i].get("bucket") in ("global_equity","taiwan_equity") and not assets[i].get("fund")],"STATIC_RETROSPECTIVE"),
        ("crypto","twd_total_return_proxy",[i for i in ids if assets[i].get("bucket")=="crypto"],"STATIC_RETROSPECTIVE"),
        ("mutual_fund_price_only","twd_price_return",[i for i in ids if assets[i].get("fund") is True],"STATIC_RETROSPECTIVE"),
        ("long_history","twd_total_return_proxy",ids,"DYNAMIC_TRAILING_104_COMPLETE_WEEKS"),
        ("historical_ledger","twd_total_return_proxy",ids,"DYNAMIC_LEDGER_HELD_BEFORE_SIGNAL"),
        ("certified_pit","twd_total_return_proxy",[],"NO_CERTIFIED_UNIVERSE")]
    out=[]
    for name,field,candidates,rule in defs:
        observations=[];streak=Counter();selected=set();complete=[]
        for d in dates:
            rr=by[d]
            for i in candidates:
                streak[i]=streak[i]+1 if rr[i][field] is not None else 0
            unknown=0
            if name=="long_history":members=[i for i in candidates if streak[i]>=104]
            elif name=="historical_ledger":
                members=[i for i in candidates if rr[i]["ledger_held_before_signal"] is True]
                unknown=sum(rr[i]["ledger_held_before_signal"] is None for i in candidates)
            else:members=candidates
            valid=sum(rr[i][field] is not None for i in members)
            selected.update(members)
            if members and valid==len(members) and not unknown:complete.append(d)
            observations.append({"timestamp":d,"members":len(members),"valid":valid,"unknown_membership":unknown})
        latest=observations[-1]
        out.append({"cohort":name,"rule":rule,"return_field":field,"candidate_count":len(candidates),
            "ever_member_count":len(selected),"latest_members":latest["members"],"latest_valid":latest["valid"],
            "latest_unknown_membership":latest["unknown_membership"],"member_observations":sum(r["members"] for r in observations),
            "valid_observations":sum(r["valid"] for r in observations),"complete_dates":complete,"weekly_coverage":observations,
            "fixed_balanced_dates":complete if rule=="STATIC_RETROSPECTIVE" else None,
            "status":"RESEARCH_ONLY" if any(r["valid"] for r in observations) else "INSUFFICIENT_DATA"})
    return {"version":"1.0.2","status":"RESEARCH_ONLY","execution_permission":False,"cohorts":out,
        "notes":["Metadata-defined static groups are retrospective ledger-union cohorts, not historical opportunity sets. Dynamic groups report complete eligible dates, not fixed balanced panels. Long-history membership uses only trailing 104 contiguous observed returns through each date, not realized future performance. Ledger membership can be unknown; unknown membership prevents complete-date status. Funds use price-only and never mix with adjusted proxies. Certified PIT remains empty."]}

def cross_asset_summary(panel,diagnostics):
    """One predefined return series per identity; Holm across selected series.
    No selecting the most favorable transformation, lag, or p-value.
    """
    lookup={(r["asset_id"],r["series"]):r for r in diagnostics["series"]}
    seen=set();rows=[]
    for a in sorted(panel["assets"],key=lambda a:(a["kind"]!="asset",a["asset_id"])):
        kind=a["kind"];identity=(str(a.get("provider_symbol") or "").upper(),a.get("currency"))
        label=("recorded_dietz_simple_return" if kind=="portfolio" else "fx_simple_return" if kind=="fx" else
               "local_price_simple_return" if a.get("fund") else "twd_total_simple_return_proxy")
        r=lookup.get((a["asset_id"],label),{})
        duplicate=bool(identity[0] and identity in seen)
        if identity[0] and not duplicate:seen.add(identity)
        s=next((x for x in r.get("stationarity",[]) if x["deterministic"]=="c"),{})
        dep=r.get("dependence") or {}
        q={"asset_id":a["asset_id"],"ticker":a["ticker"],"kind":kind,"series":label,"sample_size":r.get("sample_size",0),
           "sample_start":r.get("sample",{}).get("start"),"sample_end":r.get("sample",{}).get("end"),
           "status":r.get("status","INSUFFICIENT_DATA"),"duplicate_identity":duplicate,"assessment":s.get("assessment"),
           "adf_p":s.get("adf",{}).get("p_value"),"kpss_p":s.get("kpss",{}).get("p_value")}
        for key,family,lag in (("acf1","acf",1),("ljung_box4","ljung_box",4),("arch_lm4","arch_lm",4)):
            v=next((x for x in dep.get(family,[]) if x["lag"]==lag),{})
            q[key+"_p"]=v.get("p_value") if dep.get("status")=="RESEARCH_ONLY" else None
            q[key+"_holm"]=None
            if key=="acf1":q["acf1"]=v.get("coefficient")
        rows.append(q)
    family_counts={}
    for key in ("acf1","ljung_box4","arch_lm4"):
        eligible=[r for r in rows if not r["duplicate_identity"] and r[key+"_p"] is not None and math.isfinite(r[key+"_p"])]
        family_counts[key]=len(eligible)
        if eligible:
            adjusted=multipletests([r[key+"_p"] for r in eligible],method="holm")[1]
            for r,v in zip(eligible,adjusted):r[key+"_holm"]=float(v)
    for r in rows:
        p=r["acf1_holm"]
        r["lag1_direction"]="POSITIVE" if p is not None and p<.05 and r["acf1"]>0 else "NEGATIVE" if p is not None and p<.05 and r["acf1"]<0 else "NOT_DETECTED" if p is not None else "UNAVAILABLE"
    return {"version":"1.1.1","status":"RESEARCH_ONLY","execution_permission":False,"rows":rows,"family_counts":family_counts,
            "notes":["One prespecified simple-return transformation per identity; TWD adjusted proxy, fund local NAV price-only, FX or recorded Dietz. Duplicate provider symbol/currency excluded from cross-series Holm families. ADF/KPSS paired raw assessments are descriptive. ACF lag 1 and LB/ARCH lag 4 fixed before inspecting results; Holm across identities separately for each family, robust to dependence in p-value adjustment but individual ACF p-values approximate. No skill, alpha or trade signal claim."]}
