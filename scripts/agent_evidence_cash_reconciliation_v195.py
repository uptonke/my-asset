"""Historical cash diagnostics, not a ledger repair or an actual/PIT valuation."""
from collections import Counter
from datetime import timedelta
import math
import json
from agent_evidence_nav_lanes_v194 import day, number, close, dietz, metrics, rounded

VERSION="CRO_CASH_RECONCILIATION_V195"
IDS=("BASELINE","OFFSET_PLUS_5000","OFFSET_PLUS_10000","WINDOW_MINIMUM_OFFSET")
TYPES=("deposit","withdraw","buy","sell","dividend","expense","other")
EPS=1e-8

def episodes(mask,end):
    first=end-timedelta(days=364);out=[];start=None
    for i,c in enumerate(mask+"X"):
        if c=="N" and start is None:start=i
        if c!="N" and start is not None:
            out.append([str(first+timedelta(days=start)),str(first+timedelta(days=i-1)),i-start])
            start=None
    return out

def scenario_summary(returns,recorded,baseline,rf):
    latest=[]
    for x in returns:
        if x is None:break
        latest.append(x)
    pairs=[100*(x-y) for x,y in zip(returns,recorded) if x is not None and y is not None]
    before=[100*(x-y) for x,y in zip(returns,baseline) if x is not None and y is not None]
    return {**metrics(latest,rf),"valid_weeks":sum(x is not None for x in returns),
            "recorded_pairs":len(pairs),"recorded_mae_pp":rounded(sum(map(abs,pairs))/len(pairs)) if pairs else None,
            "baseline_pairs":len(before),"baseline_mean_diff_pp":rounded(sum(before)/len(before)) if before else None}

def canonical(raw,lanes):
    if not isinstance(raw,dict) or not isinstance(lanes,dict) or raw.get("version")!=VERSION:return None
    if lanes.get("reconstruction_source")!="VERIFIED_ECON_DETAIL" or raw.get("nav_date")!=lanes.get("nav_date") or raw.get("detail_sha256")!=lanes.get("detail_sha256"):return None
    end=day(raw["nav_date"]);mask=raw.get("daily_mask")
    if not isinstance(mask,str) or len(mask)!=365 or set(mask)-set("UNP"):return None
    offset=raw.get("opening_offset_twd");minimum=raw.get("minimum_cash_twd")
    if not number(offset) or not number(minimum) or (minimum < -EPS)!=("N" in mask):return None
    opening=raw.get("anchor_date")
    if day(opening)>end:return None
    ep=episodes(mask,end);triggers=raw.get("triggers")
    if not isinstance(triggers,list) or len(triggers)!=min(12,len(ep)):return None
    for t,e in zip(triggers,ep):
        if not isinstance(t,dict) or set(t)!={"date","net_flow_twd","flows_twd","event_count","closing_cash_twd"} or t["date"]!=e[0]:return None
        if not isinstance(t["flows_twd"],list) or len(t["flows_twd"])!=len(TYPES) or not all(map(number,t["flows_twd"])) or not number(t["net_flow_twd"]) or not close(sum(t["flows_twd"]),t["net_flow_twd"]):return None
        if type(t["event_count"]) is not int or t["event_count"]<0 or not number(t["closing_cash_twd"]) or t["closing_cash_twd"]>=-EPS:return None
    diag=raw.get("diagnostics")
    keys={"ledger_events","duplicate_candidate_groups","duplicate_candidate_excess","unknown_type_events",
          "currency_mismatch_events","currency_unverified_events","unverified_settlement_events",
          "unverified_fx_events","bridge_max_error_twd","decimal_max_error_twd","cent_rounding_max_delta_twd",
          "cutoff_pairs","prior_mae_twd","eod_mae_twd","audt_status","audt_intervals","audt_timing_pairs"}
    if not isinstance(diag,dict) or set(diag)!=keys:return None
    counts=keys-{"bridge_max_error_twd","decimal_max_error_twd","cent_rounding_max_delta_twd","prior_mae_twd","eod_mae_twd","audt_status"}
    if any(type(diag[k]) is not int or diag[k]<0 for k in counts):return None
    if any(diag[k]>diag["ledger_events"] for k in ("duplicate_candidate_groups","duplicate_candidate_excess","unknown_type_events","currency_mismatch_events","currency_unverified_events","unverified_settlement_events","unverified_fx_events")):return None
    for k in ("bridge_max_error_twd","decimal_max_error_twd","cent_rounding_max_delta_twd"):
        if not number(diag[k]) or diag[k]<0:return None
    if diag["bridge_max_error_twd"]>.01:return None
    if diag["audt_status"] not in ("MATCHED_SOURCE","UNAVAILABLE"):return None
    if diag["audt_status"]=="UNAVAILABLE" and (diag["audt_intervals"] or diag["audt_timing_pairs"]):return None
    for k in ("prior_mae_twd","eod_mae_twd"):
        if (diag[k] is None)!=(diag["cutoff_pairs"]==0) or (diag[k] is not None and (not number(diag[k]) or diag[k]<0)):return None
    scenarios=raw.get("scenarios")
    if not isinstance(scenarios,list) or len(scenarios)!=4:return None
    baseline=[r[3] for r in lanes["rows"]];recorded=[r[2] for r in lanes["rows"]]
    shifts=[0,5000,10000,math.ceil(max(0,-minimum)*100)/100]
    latest_recorded=raw.get("latest_recorded_nav_twd")
    if not number(latest_recorded) or latest_recorded<=0:return None
    out=[]
    for i,s in enumerate(scenarios):
        if not isinstance(s,dict) or s.get("id")!=IDS[i] or s.get("shift_twd")!=shifts[i]:return None
        xs=s.get("returns");negative=s.get("negative_days")
        if not isinstance(xs,list) or len(xs)!=52 or any(x is not None and (not number(x) or x<=-1) for x in xs):return None
        if type(negative) is not int or not 0<=negative<=mask.count("N"):return None
        if i==0 and (negative!=mask.count("N") or any((x is None)!=(y is None) or x is not None and not close(x,y) for x,y in zip(xs,baseline))):return None
        if i==0 and any(x is not None and mask[357-j*7:365-j*7]!="P"*8 for j,x in enumerate(xs)):return None
        if i>0 and any(y is not None and (x is None or abs(x)>abs(y)+1e-9 or x*y< -1e-12) for x,y in zip(xs,baseline)):return None
        latest_nav=s.get("latest_nav_twd")
        if latest_nav is not None and (not number(latest_nav) or latest_nav<=0):return None
        if i==0 and ((latest_nav is None)!=(lanes["rows"][0][5] is None) or latest_nav is not None and not close(100*(latest_nav-latest_recorded)/latest_recorded,lanes["rows"][0][5])):return None
        if i>0 and out[0]["latest_nav_twd"] is not None and (latest_nav is None or not close(latest_nav,out[0]["latest_nav_twd"]+shifts[i])):return None
        if shifts[i]>=max(0,-minimum) and negative!=0:return None
        out.append({"id":IDS[i],"shift_twd":shifts[i],"negative_days":negative,"returns":xs,
                    "latest_nav_twd":latest_nav,"latest_nav_diff_twd":rounded(latest_nav-latest_recorded) if latest_nav is not None else None,
                    **scenario_summary(xs,recorded,baseline,lanes["rf_pct"])})
    return {"version":VERSION,"nav_date":str(end),"detail_sha256":lanes["detail_sha256"],
            "anchor_date":opening,"opening_offset_twd":offset,"minimum_cash_twd":minimum,"latest_recorded_nav_twd":latest_recorded,
            "daily_mask":mask,"negative_days":mask.count("N"),"episodes":ep,"triggers":triggers,
            "diagnostics":diag,"scenarios":out,"research_only":True,"execution_permission":False,
            "ranking_permission":False,"ledger_write_permission":False}

def build(row,tx,detail,lanes):
    """Reuse existing ECON audit and compare its events to the exact normalized ledger.
    Scenario offset is a constant change to inferred opening cash, NOT a deposit.
    """
    from econometrics_history_audits import cash_audit
    from econometrics_nav_followups import precision_audit, cutoff_reconciliation
    if lanes.get("reconstruction_source")!="VERIFIED_ECON_DETAIL":raise ValueError("SOURCE_UNAVAILABLE")
    parent=row["performance_attribution"];manifest=parent["financial_econometrics"]
    if manifest["detail_sha256"]!=lanes["detail_sha256"] or parent["nav_as_of"]!=lanes["nav_date"]:raise ValueError("SOURCE_MISMATCH")
    daily=detail["daily_nav_reconstruction"];cash=detail["historical_cash_audit"]
    if cash.get("version")!="1.0.11.1" or cash.get("research_only") is not True or cash.get("execution_permission") is not False or cash.get("opening_cash_independently_verified") is not False:raise ValueError("CASH_CONTRACT")
    ev=cash["evidence"]["events"]
    def event_key(e):return (e["date"],e["type"],e["ticker"],e["category"],e["amount_twd"])
    expected=Counter((str(x["date"].date()),x["type"],x["ticker"],x["category"],x["flow"]) for x in tx)
    if Counter(map(event_key,ev))!=expected or cash_audit(daily,cash["evidence"])!=cash:raise ValueError("ECON_CASH_REPLAY_MISMATCH")
    if cash.get("max_ledger_bridge_error_twd",1)>.01:raise ValueError("LEDGER_BRIDGE")
    precision=precision_audit(cash);cutoff=cutoff_reconciliation(daily,cash)
    if precision!=detail.get("ledger_precision_audit") or cutoff!=detail.get("valuation_cutoff_audit"):raise ValueError("ECON_FOLLOWUP_MISMATCH")
    # Full original normalized event signature; identical entries are review candidates, not proof of duplicates.
    signatures=Counter(json.dumps({**x,"date":str(x["date"].date())},sort_keys=True,allow_nan=False) for x in tx)
    # The historical settlement report is from the same fingerprint-bound PERF parent.
    audt=(parent.get("actual_portfolio_audit") or {}).get("cash_settlement_reconciliation") or {}
    ar=audt.get("rows");audt_ok=(audt.get("version")=="v4.9.15" and audt.get("research_only") is True and
        audt.get("execution_permission") is False and audt.get("independent_settlement_evidence") is False and isinstance(ar,list)
        and all(number(r.get("identity_error_twd")) and r["identity_error_twd"]<=.01 for r in ar))
    timing_pairs=0
    if audt_ok:
        for r in ar:
            for z in r.get("external_flow_timing_scenarios",[]):
                if z.get("two_interval_identity_error_twd") is not None:
                    if not number(z["two_interval_identity_error_twd"]) or abs(z["two_interval_identity_error_twd"])>.01:audt_ok=False
                    else:timing_pairs+=1
    diag={"ledger_events":len(ev),"duplicate_candidate_groups":sum(n>1 for n in signatures.values()),
          "duplicate_candidate_excess":sum(n-1 for n in signatures.values()),
          "unknown_type_events":sum(e["type"] not in TYPES[:-1] for e in ev),
          "currency_mismatch_events":sum(e["instrument_currency_status"]=="MISMATCH" for e in ev),
          "currency_unverified_events":sum(e["instrument_currency_status"]=="UNVERIFIED" for e in ev),
          "unverified_settlement_events":sum(e["settlement_evidence"]=="UNAVAILABLE" for e in ev),
          "unverified_fx_events":sum(e["transaction_fx_evidence"]=="UNAVAILABLE" for e in ev),
          "bridge_max_error_twd":cash["max_ledger_bridge_error_twd"],"decimal_max_error_twd":precision["max_decimal_replay_error_twd"],
          "cent_rounding_max_delta_twd":precision["max_cent_rounding_delta_twd"],
          "cutoff_pairs":cutoff["matched_snapshots"],"prior_mae_twd":cutoff["prior_metrics"]["mae_twd"],
          "eod_mae_twd":cutoff["eod_metrics"]["mae_twd"],"audt_status":"MATCHED_SOURCE" if audt_ok else "UNAVAILABLE",
          "audt_intervals":len(ar) if audt_ok else 0,"audt_timing_pairs":timing_pairs if audt_ok else 0}
    end=day(lanes["nav_date"]);start=end-timedelta(days=364);dates=[str(start+timedelta(days=i)) for i in range(365)]
    anchor=daily["anchor_date"];offset=daily["opening_cash_offset_twd"];by={r["date"]:r for r in daily["rows"]}
    cb={r["date"]:r for r in cash["rows"]}
    if len(by)!=len(daily["rows"]) or len(cb)!=len(cash["rows"]) or set(by)!=set(cb) or not number(offset) or anchor not in by:raise ValueError("DAILY_GRID")
    values={};marks={};flows={}
    external_by_day={}
    for e in ev:
        if e["type"] in ("deposit","withdraw"):external_by_day.setdefault(e["date"],[]).append(e["amount_twd"])
    for k in dates:
        r=by.get(k)
        if r is None:continue
        c=r["implied_cash_twd"]
        if c is None:continue
        if not number(c) or not close(c,r["ledger_cashflow_cumulative_twd"]+offset):raise ValueError("CASH_IDENTITY")
        values[k]=c
        mv=r["marked_assets_twd"]
        if (number(mv) and mv>=0 and not r["missing"] and r.get("reason") in (None,"NEGATIVE_IMPLIED_CASH","NONPOSITIVE_NAV")
            and close(r["ledger_cashflow_cumulative_twd"],cb[k]["ledger_closing_twd"])
            and close(r["external_flow_twd"],math.fsum(external_by_day.get(k,[])))):marks[k]=mv
        flows[k]=r["external_flow_twd"]
    if not values:raise ValueError("NO_CASH_WINDOW")
    minimum=min(values.values())
    mask="".join("U" if k not in values else "N" if values[k]<-EPS else "P" for k in dates)
    triggers=[]
    for k,_,_ in episodes(mask,end)[:12]:
        r=cb[k];totals=r["flows_by_type_twd"]
        grouped=[totals.get(t,0) for t in TYPES[:-1]]+[math.fsum(v for t,v in totals.items() if t not in TYPES[:-1])]
        triggers.append({"date":k,"net_flow_twd":r["net_flow_twd"],"flows_twd":grouped,"event_count":r["event_count"],"closing_cash_twd":values[k]})
    scenarios=[]
    for id,shift in zip(IDS,[0,5000,10000,math.ceil(max(0,-minimum)*100)/100]):
        series={k:mv+values[k]+shift for k,mv in marks.items() if values[k]+shift>=-EPS and mv+values[k]+shift>0}
        returns=[]
        for i in range(52):
            b=end-timedelta(weeks=i);a=b-timedelta(days=7);keys=[str(a+timedelta(days=j)) for j in range(8)]
            r=dietz(series[keys[0]],series[keys[-1]],[(j,flows[keys[j]]) for j in range(1,8)]) if all(k in series for k in keys) else None
            returns.append(rounded(r))
        scenarios.append({"id":id,"shift_twd":shift,"negative_days":sum(c+shift<-EPS for c in values.values()),"returns":returns,
                          "latest_nav_twd":series.get(str(end))})
    clean=canonical({"version":VERSION,"nav_date":str(end),"detail_sha256":lanes["detail_sha256"],
         "anchor_date":anchor,"opening_offset_twd":offset,"minimum_cash_twd":minimum,"daily_mask":mask,
         "triggers":triggers,"diagnostics":diag,"scenarios":scenarios,
         "latest_recorded_nav_twd":by[str(end)]["recorded_nav_twd"]},lanes)
    if clean is None:raise ValueError("CASH_RESEARCH_PARITY")
    return clean
