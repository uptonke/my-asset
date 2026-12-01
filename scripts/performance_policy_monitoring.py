"""v4.4 current exposure monitoring, separate from benchmark approval."""
import math
from datetime import datetime,timezone
import pandas as pd

GROUPS=("global_equity","taiwan_equity","crypto","gold","cash")
LIMITS=("max_crypto_risk_share_pct","max_usd_weight_pct","max_single_holding_pct","max_unmapped_pct")
TOL=1e-6

def number(v,low,high):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not low<=v<=high:
        raise ValueError("Invalid policy numeric")
    return float(v)

def allocation_versions(raw,now=None):
    now=now or datetime.now(timezone.utc)
    if raw is None:return []
    if not isinstance(raw,dict):raise ValueError("Invalid policy storage")
    records=raw.get("allocation_versions",[])
    if not isinstance(records,list):raise ValueError("Invalid allocation timeline")
    out=[]
    for p in records:
        if not isinstance(p,dict) or p.get("approved") is not True:raise ValueError("Explicit allocation approval required")
        stamp=pd.Timestamp(p["approved_at"])
        d=pd.Timestamp(p["effective_date"])
        if stamp.tzinfo is None or stamp>pd.Timestamp(now) or d.tzinfo is not None or d!=d.normalize() or d.date()<=stamp.tz_convert("Asia/Taipei").date():
            raise ValueError("Allocation policy must be prospective")
        vid=p.get("version_id")
        if not isinstance(vid,str) or not vid.strip() or vid in {r["version_id"] for r in out}:raise ValueError("Invalid or duplicate allocation version")
        if out and (d<=pd.Timestamp(out[-1]["effective_date"]) or stamp<pd.Timestamp(out[-1]["approved_at"])):
            raise ValueError("Allocation timeline out of order")
        targets=p["targets"];bands=p["bands"];limits=p.get("limits",{})
        if set(targets)!=set(GROUPS) or set(bands)!=set(GROUPS) or not isinstance(limits,dict) or not set(limits)<=set(LIMITS):
            raise ValueError("Allocation policy bucket or limit mismatch")
        w={g:number(targets[g],0,1) for g in GROUPS}
        if abs(math.fsum(w.values())-1)>1e-9:raise ValueError("Targets must sum to one")
        bounds={}
        for g in GROUPS:
            band=bands[g]
            if not isinstance(band,dict) or set(band)!={"min","max"}:raise ValueError("Explicit min/max bands required")
            lo,hi=number(band["min"],0,1),number(band["max"],0,1)
            if not lo<=w[g]<=hi:raise ValueError("Target outside band")
            bounds[g]={"min":lo,"max":hi}
        out.append({"version_id":vid,"approved":True,"approved_at":stamp.isoformat(),"effective_date":str(d.date()),
                    "targets":w,"bands":bounds,"limits":{k:number(v,0,100) for k,v in limits.items()}})
    return out

def build_policy_monitoring(nav,risk,raw,governance,now=None):
    date=str(max(nav).date())
    out={"version":"v4.4","status":"NO_APPROVED_ALLOCATION_POLICY","execution_permission":False,"formal_compliance_permission":False,
         "as_of":date,"approved_versions":[],"active_policy":None,"pending_versions":[],"rows":[],"limit_checks":[],
         "notes":["Allocation policy is independently approved; illustrative/approved benchmark weights and optimizer risk budgets are not allocation targets.",
                  "Latest exposure uses existing model NAV and recorded cash, not a broker statement. 52-week Euler risk shares are signed estimates for fixed current exposure; not historical realized active risk.",
                  "Bands compare direct capital weights. Cash includes TWD ledger cash and cash-like funds; currency exposure is denomination, not underlying economic currency. Single holding excludes TWD cash, not look-through issuer concentration.",
                  "No automatic trades, no forced target or risk-limit defaults. Historical policy versions retained; only latest exposure monitored."]}
    try:
        versions=allocation_versions(raw,now)
        out["approved_versions"]=versions
        active=[p for p in versions if p["effective_date"]<=date]
        out["active_policy"]=active[-1] if active else None
        out["pending_versions"]=[p["version_id"] for p in versions if p["effective_date"]>date]
        if versions and not active:out["status"]="WAITING_POLICY_EFFECTIVE_NAV"
    except Exception as e:
        out.update(status="INVALID_ALLOCATION_POLICY",reason=str(e)[:180]);return out
    ex=risk.get("exposure") or {}
    hs=ex.get("holdings") or []
    if not hs or ex.get("as_of")!=date:
        out.update(exposure_status="UNAVAILABLE",reason=risk.get("reason","Latest exposure missing"));return out
    if len({h["ticker"] for h in hs})!=len(hs):raise ValueError("Duplicate exposure")
    actual=dict.fromkeys(GROUPS,0.)
    for h in hs:
        if h["bucket"] not in actual or h["currency"] not in ("USD","TWD"):raise ValueError("Unknown exposure bucket/currency")
        actual[h["bucket"]]+=number(h["weight"],0,1)
    if abs(math.fsum(actual.values())-1)>1e-8:raise ValueError("Weight mass mismatch")
    nav_model=number(ex["model_nav_twd"],1e-12,float("inf"))
    quality=list(ex.get("warnings",[]))
    # Only captured, current, near-reconciled exposure can be screened;
    # even a passing screen is not independent compliance certification.
    reliable=ex.get("basis")=="VALID_AUTOMATED_CAPTURE" and not ex.get("later_ledger_events",0) and abs(float(ex["nav_gap_pct"]))<=1
    out.update(exposure_status="CAPTURED_RESEARCH_ONLY" if reliable else "REVIEW_REQUIRED",basis=ex.get("basis"),
               nav_gap_pct=ex.get("nav_gap_pct"),model_nav_twd=nav_model,cutoff=ex.get("cutoff"),
               later_ledger_events=ex.get("later_ledger_events"),warnings=quality)
    window=(risk.get("risk_windows") or {}).get("52") or {}
    shares=None
    if window.get("status")=="RESEARCH_ONLY" and window.get("observations")==52:
        groups=window.get("groups") or []
        if len({g["bucket"] for g in groups})==len(groups) and all(g["bucket"] in GROUPS for g in groups):
            candidate={g:0. for g in GROUPS};weights={g:0. for g in GROUPS}
            for g in groups:
                candidate[g["bucket"]]=float(g["risk_share_pct"])
                weights[g["bucket"]]=float(g["weight_pct"])/100
            if all(math.isfinite(v) for v in candidate.values()) and abs(math.fsum(candidate.values())-100)<=TOL and all(abs(weights[g]-actual[g])<=1e-8 for g in GROUPS):
                shares=candidate
    out["risk_sample"]={"observations":window.get("observations"),"start":window.get("start"),"end":window.get("end"),"status":"MATCHED_EXPOSURE" if shares is not None else "UNAVAILABLE"}
    research=(governance.get("illustrative_policy") or {}).get("weights") or {}
    policy=out["active_policy"]
    distance=0.
    for g in GROUPS:
        w=actual[g]
        r={"bucket":g,"actual_pct":w*100,"market_value_twd":w*nav_model,"risk_share_pct":shares[g] if shares is not None else None,
           "risk_minus_capital_pp":shares[g]-w*100 if shares is not None else None,
           "research_reference_pct":research[g]*100 if g in research else None,
           "research_gap_pp":(w-research[g])*100 if g in research else None,"band_status":"NO_APPROVED_TARGET"}
        if policy:
            t=policy["targets"][g];band=policy["bands"][g]
            distance+=abs(w-t)/2
            status="BELOW_MIN" if w<band["min"]-1e-9 else "ABOVE_MAX" if w>band["max"]+1e-9 else "WITHIN_BAND"
            r.update(target_pct=t*100,min_pct=band["min"]*100,max_pct=band["max"]*100,
                     deviation_pp=(w-t)*100,band_status=status)
        out["rows"].append(r)
    out["one_way_target_distance_pct"]=distance*100 if policy else None
    look=risk.get("combined_lookthrough") or {}
    # Do not trust a missing/invalid mapping mass as zero unmapped.
    unmapped=None
    try:
        if abs(math.fsum(number(look[k],0,100) for k in ("mapped_equity_pct","unmapped_pct","non_equity_pct"))-100)<=TOL:
            unmapped=float(look["unmapped_pct"])
    except (KeyError,ValueError,TypeError):pass
    measures={"max_crypto_risk_share_pct":shares["crypto"] if shares is not None else None,
              "max_usd_weight_pct":math.fsum(h["weight"] for h in hs if h["currency"]=="USD")*100,
              "max_single_holding_pct":max((h["weight"]*100 for h in hs if h["ticker"]!="__TWD_CASH__"),default=0.),
              "max_unmapped_pct":unmapped}
    out["observed_metrics"]=measures
    if policy:
        for k,limit in policy["limits"].items():
            v=measures[k]
            out["limit_checks"].append({"metric":k,"actual_pct":v,"limit_pct":limit,"status":"UNAVAILABLE" if v is None else "ABOVE_LIMIT" if v>limit+TOL else "WITHIN_LIMIT"})
        breach=any(r["band_status"] in ("ABOVE_MAX","BELOW_MIN") for r in out["rows"]) or any(x["status"]=="ABOVE_LIMIT" for x in out["limit_checks"])
        unknown=any(x["status"]=="UNAVAILABLE" for x in out["limit_checks"])
        out["status"]="REVIEW_REQUIRED" if not reliable or unknown else "DEVIATION_REVIEW" if breach else "WITHIN_APPROVED_BANDS_RESEARCH_ONLY"
        out["observed_breach"]=breach
    return out
