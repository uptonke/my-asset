"""1.0.5–1.0.7 / 1.5.6.2: private benchmark source and coverage audit.

Source attempts are observations of the current acquisition, not historical
vendor release records. Weekly coverage is reconstructed from the canonical
panel. No benchmark substitution, reweighting, or PIT certification.
"""
from collections import Counter
import pandas as pd
from econometrics_panel import COLUMNS
from econometrics_panel_factor import finite
from econometrics_research_extensions import envelope

def source_sections(shared):
    rows=shared.get("source_audit",[])
    if not isinstance(rows,list):raise ValueError("Invalid benchmark source audit")
    available=0;recovered=0;seen=set()
    for r in rows:
        if r["bucket"] in seen or r["status"] not in ("AVAILABLE","UNAVAILABLE"):
            raise ValueError("Invalid benchmark source identity")
        seen.add(r["bucket"])
        if r["basis"]!=("SPOT_CLOSE" if r["bucket"] in ("crypto","fx") else "ADJUSTED_CLOSE"):
            raise ValueError("Invalid benchmark source basis")
        attempts=r["attempts"]
        if not 1<=len(attempts)<=4 or any(a["source"] not in ("YAHOO_QUERY1","YAHOO_QUERY2") or a["status"] not in ("SUCCESS","FAILED") for a in attempts):
            raise ValueError("Invalid benchmark recovery attempts")
        if r["status"]=="AVAILABLE":
            if r["quotes"]<=0 or r["source"]!=attempts[-1]["source"] or attempts[-1]["status"]!="SUCCESS":
                raise ValueError("Invalid available benchmark source")
            if not r["first_quote"] or not r["last_quote"] or r["first_quote"]>r["last_quote"]:
                raise ValueError("Invalid benchmark quote dates")
            available+=1;recovered+=int(len(attempts)>1)
        elif r["quotes"]!=0 or r["source"] is not None or r["first_quote"] is not None or r["last_quote"] is not None:
            raise ValueError("Invalid unavailable benchmark source")
    if rows and (shared.get("available_series")!=available or shared.get("expected_series")!=len(rows)):
        raise ValueError("Benchmark source count mismatch")
    return {**envelope("1.0.5","RESEARCH_ONLY" if rows and available==len(rows) else "PARTIAL" if available else "INSUFFICIENT_DATA"),
            "requested_start":shared.get("requested_start"),"source_status":shared.get("status","NOT_RECORDED"),
            "expected_series":len(rows),"available_series":available,"recovered_series":recovered,"rows":rows,
            "notes":["Exact configured symbol/currency/basis. Bounded Yahoo query1/query2 retries; optional shorter original NAV range, never splice. Current-vintage only."]},{
            **envelope("1.0.6","RESEARCH_ONLY" if rows else "INSUFFICIENT_DATA"),
            "available_series":available,"unavailable_series":len(rows)-available,
            "unavailable_buckets":[r["bucket"] for r in rows if r["status"]=="UNAVAILABLE"],
            "reason_counts":dict(Counter(a["reason"] for r in rows for a in r["attempts"] if a["status"]=="FAILED")),
            "notes":["One failed series does not discard other valid series. Composite intervals still require every required positive-weight benchmark and currency conversion; no weight renormalization. Standalone legacy fetch remains strict."]}

def coverage(panel):
    dates=panel["timestamps"];by={}
    for v in panel["rows"]:
        r=dict(zip(COLUMNS,v));by[(r["asset_id"],r["timestamp"])]=r
    series=[]
    for a in panel["assets"]:
        if a["kind"] not in ("benchmark","fx"):continue
        aid=a["asset_id"];field="fx_return" if a["kind"]=="fx" else "twd_total_return_proxy"
        valid=[];missing=[];streak=longest=windows26=windows52=0
        for i,d in enumerate(dates):
            r=by.get((aid,d),{});v=r.get(field)
            if i==0:continue # structural price anchor, not a missing return
            contiguous=(pd.Timestamp(d)-pd.Timestamp(dates[i-1])).days==7
            if finite(v) and v>-1 and contiguous:
                valid.append(d);streak+=1;longest=max(longest,streak)
                windows26+=int(streak>=26);windows52+=int(streak>=52)
            else:
                prev=by.get((aid,dates[i-1]),{})
                missing.append({"date":d,"reason":"IRREGULAR_DATE" if not contiguous else r.get("reason") or prev.get("reason") or "RETURN_UNAVAILABLE",
                                "current_mark_reason":r.get("reason"),"previous_mark_reason":prev.get("reason")})
                streak=0
        n=len(valid);expected=max(0,len(dates)-1)
        series.append({"asset_id":aid,"ticker":a["ticker"],"source":a.get("source"),"return_field":field,
                       "status":"RESEARCH_ONLY" if n and n==expected else "PARTIAL" if n else "INSUFFICIENT_DATA",
                       "expected_returns":expected,"valid_returns":n,"missing_returns":expected-n,
                       "first_return":valid[0] if valid else None,"last_return":valid[-1] if valid else None,
                       "longest_contiguous_returns":longest,"latest_contiguous_returns":streak,
                       "valid_26w_windows":windows26,"valid_52w_windows":windows52,
                       "reason_counts":dict(Counter(r["reason"] for r in missing)),"missing":missing})
    status="RESEARCH_ONLY" if series and all(r["status"]=="RESEARCH_ONLY" for r in series) else "PARTIAL" if any(r["valid_returns"] for r in series) else "INSUFFICIENT_DATA"
    return {**envelope("1.0.7",status),"panel_start":dates[0] if dates else None,"panel_end":dates[-1] if dates else None,
            "series":series,"notes":["Coverage on actual canonical W-SAT TWD returns; first price anchor excluded. FX row is canonical asset FX, distinct from shared attribution FX. No missing-value fill; listing history or session gaps may reduce coverage."]}

def revalidation(panel,oos,extensions,factor,robustness):
    audit=extensions["regime_audit"];regime=oos["regime"]
    groups=[{"name":g["name"],"scheduled_origins":g["scheduled_origins"],"status":g["status"],
             "matched_origins":g["horizons"][0]["matched_origins"] if g["horizons"] else None} for g in regime["groups"]]
    alphas=[f["benchmark_alpha"] for h in factor["factor_power"]["horizons"] for f in h["factors"]]
    beta_idx=COLUMNS.index("market_beta_52w");asset_idx=COLUMNS.index("asset_id")
    ids={a["asset_id"] for a in panel["assets"] if a["kind"]=="asset"}
    beta_rows=sum(v[asset_idx] in ids and finite(v[beta_idx]) for v in panel["rows"])
    return {**envelope("1.5.6.2",regime["status"]),"scheduled_origins":audit["scheduled_origins"],
            "classified_origins":audit["classified_origins"],"unknown_origins":audit["scheduled_origins"]-audit["classified_origins"],
            "groups":groups,"minimum_regime_dates":regime["minimum_dates"],"market_beta_rows":beta_rows,
            "panel_robustness_status":robustness["status"],"proxy_alpha_available":sum(a["status"]=="RESEARCH_ONLY" for a in alphas),
            "proxy_alpha_expected":len(alphas),
            "notes":["Reevaluate original unchanged 1.5.6 rules on the recovered panel. Coverage does not guarantee 12 matched dates in every regime, or statistical validity. Other benchmark-dependent modules rebuilt from the same panel. No model promotion."]}

def build_benchmark_recovery(shared,panel,oos,extensions,factor,robustness):
    recovery,isolation=source_sections(shared)
    return {"revision":"1.0.7+1.5.6.2","research_only":True,"execution_permission":False,"forecast_permission":False,
            "shared_source":shared,"recovery":recovery,"isolation":isolation,"coverage":coverage(panel),
            "revalidation":revalidation(panel,oos,extensions,factor,robustness)}

def validate_benchmark_recovery(value,panel,oos,extensions,factor,robustness):
    expected=build_benchmark_recovery(value["shared_source"],panel,oos,extensions,factor,robustness)
    if expected!=value:raise ValueError("Benchmark recovery report mismatch")
    return True
