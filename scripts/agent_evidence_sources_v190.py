"""Read-only server preview adapters; no promotion, API calls or source writes."""
import json
import math
import subprocess
from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from cro_risk_receipts_v183 import digest
from performance_ops_v108 import source_hash, base_stamp

def finite(x):
    return type(x) in (int,float) and math.isfinite(x)

def utc(x):
    t=datetime.fromisoformat(x.replace("Z","+00:00"))
    if t.tzinfo is None:raise ValueError("NAIVE_TIME")
    return t.astimezone(timezone.utc)

def iso(t):
    return t.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

def build_inputs(row,anchor,nav_date,now,server,payload,*,research=None):
    """Inputs are the existing validated anchor, server worker output and exact worker input.
    A digest records this computation, not a signed vendor receipt or PIT guarantee.
    Dates for portfolio, ledger, attribution and benchmark windows are explicitly distinct.
    """
    registry={};provenance={}
    def add(id,value,unit,source,stamp,version):
        if not finite(value):return
        try:
            p={"as_of":nav_date,"generated_at":iso(utc(stamp) if isinstance(stamp,str) else stamp),
               "source_version":version,"source_sha256":digest(source)}
        except (ValueError,TypeError,AttributeError,OverflowError):return
        if version in ("LEDGER_EXACT_7D_V1","NAV_CHANGE_V476_EXACT_7D","BF_CAPTURED_PRICE_7D"):
            section=source.get("section") or source
            interval=section.get("interval") or section
            p.update(sample_start=interval.get("start"),sample_end=interval.get("end"))
        if version in ("CRO_SERVER_V183_RECOMPUTED","CRO_COMMON_ALPHA_V183"):
            panel_source=source.get("panel") or source
            hist=panel_source.get("history") or []
            if hist:
                p.update(sample_start=hist[0]["date"],sample_end=hist[-1]["date"],sample_weeks=len(hist)-1)
                weekly=server.get("weekly") or {}
                n=(weekly.get("psr_n") if id=="EFF_PSR" else weekly.get("eligible") if id.startswith("EFF_") else len(hist)-1)
                if type(n) is int and 0<=n<=len(hist)-1:p["statistical_n"]=n
        if version=="ACTIVE_RISK_V43_APPROVED_FULL":
            n=(source.get("section") or {}).get("sample_count")
            if type(n) is int and 0<=n<=5200:p["statistical_n"]=n
        if version in ("MC_OPT_PENALTY_REPLAY","MC_OPT_13W_STUDENT_T_LOSS","MC_OPT_13W_STUDENT_T_RETURN"):
            weeks=(source.get("verification") or {}).get("sample_weeks")
            if type(weeks) is int and 1<=weeks<=5200:p["sample_weeks"]=weeks
        registry[id]={"id":id,"value":value,"unit":unit};provenance[id]=p
    def cro(ids,source,stamp,version):
        for id,unit in ids:
            add(id,(server.get("facts") or {}).get(id),unit,source,stamp,version)
    from cro_policy_mc_binding_v1869 import anchor_values
    values,nav,cash=anchor_values(anchor)
    capture=utc(anchor["captured_at"])
    if capture>now:raise ValueError("FUTURE_CAPTURE")
    for id,v,u in (("PORT_NAV",nav,"TWD"),("PORT_CASH",cash,"TWD"),
        ("HOLD_COUNT",len(values),""),("HOLD_MAX_WEIGHT",max(values.values(),default=0)/nav*100,"%")):
        add(id,v,u,anchor,capture,"RECORDED_AUTOMATED_RECONCILED")
    # Certified server panel; do not bind to report-level metadata.
    history=payload["history"];flows=payload["ledger"]
    panel={"history":history,"ledger":flows,"rfPct":payload["rfPct"]}
    if server.get("provenance",{}).get("last_nav")==nav_date and history[-1]["date"]==nav_date:
        cro([("RET_DIETZ","%"),("RET_MWR","%"),("EFF_SHARPE",""),("EFF_PSR","%"),("EFF_VOL","%"),("EFF_SORTINO","")],
            panel,now,"CRO_SERVER_V183_RECOMPUTED")
    if server.get("coverage",{}).get("COMMON_WEEKLY_ALPHA")=="ELIGIBLE" and isinstance(payload.get("alpha"),dict):
        cro([("SPY_ADJ_ALPHA","%"),("TW50_ADJ_ALPHA","%")],
            {"panel":panel,"alpha":payload["alpha"]},payload["alpha"].get("generated_at"),"CRO_COMMON_ALPHA_V183")
    # Producer receipts have already been checked by select_bound_risk. Require matching
    # receipt and coverage in the server result; preserve the exact validated payload basis.
    bound=payload.get("boundRisk") or {};cov=server.get("coverage") or {}
    for group,expected,receipt_key,module,ids in (
        ("XRAY","RECEIPTED_HOLDINGS_EX_CASH","XRAY","xray",[("XRAY_USD","%"),("XRAY_PC1","%")]),
        ("ETF_LOOKTHROUGH","RECEIPTED_HOLDINGS_EX_CASH","ETF_LOOKTHROUGH","lookthrough",[("XRAY_MAPPED","%"),("XRAY_PAIR","%")]),
        ("CRISIS","RECEIPTED_CURRENT_WEIGHT_PROXY","EMPIRICAL_TAIL","tail",[("CRISIS_CORR",""),("DOWNSIDE_BETA","")]),
        ("TAIL","RECEIPTED_HISTORICAL_PROXY_ONLY","EMPIRICAL_TAIL","tail",[("TAIL_HES","%")]),
        ("EVT","RECEIPTED_CURRENT_WEIGHT_PROXY","EVT","evt",[("EVT_XI",""),("EVT_ES","%")])):
        receipt=(bound.get("receipts") or {}).get(receipt_key)
        data=(bound.get("modules") or {}).get(module)
        if (cov.get(group)==expected and (bound.get("coverage") or {}).get(group)==expected
            and isinstance(receipt,dict) and receipt== (server.get("risk_receipts") or {}).get(receipt_key)
            and isinstance(data,dict)):
            cro(ids,{"anchor":anchor,"receipt":receipt,"validated_payload":data},receipt.get("observed_at"),"CRO_RISK_RECEIPT_V1")
    # Ledger counts and signed flows are computed over exactly the last certified seven-day interval.
    from build_performance_attribution import parse_inputs, ENGINE_VERSION
    navs,tx,_=parse_inputs(row)
    end=date.fromisoformat(nav_date)
    start=end-timedelta(days=7)
    period=[r for r in tx if start<r["date"].date()<=end]
    ledger_src={"start":str(start),"end":nav_date,"ledger":row.get("ledger_data")}
    if history[-2]["date"]==str(start):
        add("LEDG_NET_EXTERNAL",math.fsum(r["flow"] for r in period if r["type"] in ("deposit","withdraw")),"TWD",ledger_src,now,"LEDGER_EXACT_7D_V1")
        add("LEDG_TRADE_COUNT",sum(r["type"] in ("buy","sell") for r in period),"",ledger_src,now,"LEDGER_EXACT_7D_V1")
    from agent_evidence_research_v190 import market, history as history_research, econ_and_opt, policy_audit
    research=research or {}
    market(row,nav_date,capture,add,utc)
    history_research(research.get('history'),nav_date,capture,add,utc)
    # Existing private base report. OPS rebuilds must not renew old base timestamps.
    report=row.get("performance_attribution")
    if not isinstance(report,dict):return registry,provenance
    try:
        generated=utc(base_stamp(report))
        report_ok=(report.get("engine_version")==ENGINE_VERSION and report.get("version")=="v1.0"
            and report.get("execution_permission") is False and report.get("nav_as_of")==nav_date
            and str(max(navs).date())==nav_date and report.get("ledger_count")==len(tx)
            and report.get("history_count")==len(navs)
            and (report.get("production_diagnostics") or {}).get("source_fingerprint")==source_hash(row)
            and capture<=generated<=now and now-generated<=timedelta(days=7))
    except (ValueError,TypeError,AttributeError,OverflowError):report_ok=False
    if not report_ok:return registry,provenance
    def report_add(id,v,u,section,version):
        add(id,v,u,{"source_fingerprint":report["production_diagnostics"]["source_fingerprint"],
                    "section":section},generated,version)
    policy_audit(report,nav_date,nav,report_add)
    econ_and_opt(report,research.get('detail'),research.get('governed'),nav_date,capture,now,add,utc)
    # Monitor only the published policy distance; it is NOT a live alert or actionable trade.
    pol=report.get("portfolio_policy_monitoring") or {}
    if (pol.get("version")=="v4.4" and pol.get("as_of")==nav_date and pol.get("execution_permission") is False
        and pol.get("exposure_status")=="CAPTURED_RESEARCH_ONLY"
        and pol.get("status") in ("DEVIATION_REVIEW","WITHIN_APPROVED_BANDS_RESEARCH_ONLY")
        and isinstance(pol.get("active_policy"),dict) and finite(pol.get("model_nav_twd"))
        and abs(pol["model_nav_twd"]-nav)<=.01):
        report_add("MON_POLICY_DISTANCE",pol.get("one_way_target_distance_pct"),"%",pol,"POLICY_MONITOR_V44")
    change=report.get("nav_change_attribution") or {}
    w=(change.get("windows") or {}).get("1W") or {}
    comp=w.get("components_twd") or {}
    numbers=[w.get(k) for k in ("start_nav_twd","end_nav_twd","nav_change_twd","actual_pnl_twd")]+[comp.get(k) for k in ("net_external_flow_twd","unexplained_twd")]
    if (change.get("version")=="v4.7.6" and change.get("execution_permission") is False
        and w.get("status")=="RESEARCH_ONLY" and w.get("start")==str(start) and w.get("end")==nav_date
        and all(map(finite,numbers)) and abs(numbers[1]-nav)<=.01
        and abs(numbers[1]-numbers[0]-numbers[2])<=.01
        and abs(numbers[2]-numbers[3]-numbers[4])<=.01
        and "LEDG_NET_EXTERNAL" in registry and abs(numbers[4]-registry["LEDG_NET_EXTERNAL"]["value"])<=.01
        and comp and all(map(finite,comp.values())) and abs(math.fsum(comp.values())-numbers[2])<=.01):
        for id,v in (("ATTR_NAV_CHANGE",numbers[2]),("ATTR_ACTUAL_PNL",numbers[3]),("ATTR_UNEXPLAINED",numbers[5])):
            report_add(id,v,"TWD",w,"NAV_CHANGE_V476_EXACT_7D")
    # Original captured-interval price benchmark BF (not approved total return).
    bf=report.get("brinson") or {};b=bf.get("latest") or {}
    effects=[b.get(k) for k in ("allocation_pp","selection_pp","interaction_pp","active_return_pp","identity_error_pp")]
    if (bf.get("status")=="OK_RESEARCH_ONLY" and b.get("start")==str(start) and b.get("end")==nav_date
        and all(map(finite,effects)) and abs(math.fsum(effects[:3])-effects[3])<=1e-8 and abs(effects[4])<=1e-8):
        for id,v in zip(("ATTR_BF_ALLOC","ATTR_BF_SELECT","ATTR_BF_INTERACTION"),effects):
            report_add(id,v,"pp",{"benchmark":bf.get("benchmark"),"interval":b},"BF_CAPTURED_PRICE_7D")
    risk=report.get("active_risk_attribution") or {};lane=risk.get("approved") or {};r=lane.get("full") or {}
    if (risk.get("version")=="v4.3" and risk.get("execution_permission") is False
        and lane.get("approved") is True and r.get("status")=="RESEARCH_ONLY"
        and r.get("sample_end")==nav_date and type(r.get("sample_count")) is int and r["sample_count"]>=26):
        for id,k,u in (("RISK_APPROVED_TE","tracking_error_annual_pct","%"),("RISK_APPROVED_IR","information_ratio","")):
            report_add(id,r.get(k),u,r,"ACTIVE_RISK_V43_APPROVED_FULL")
    return registry,provenance

def preview_coverage(row,anchor,nav_date,now,server,payload,*,research=None,comparison_out=None,selection_out=None):
    registry,provenance=build_inputs(row,anchor,nav_date,now,server,payload,research=research)
    inp={"registry":registry,"provenance":provenance,"anchor":nav_date,"now":iso(now)}
    if comparison_out is not None:inp["legacy"]={"rows":server["rows"],"rule_focus_ids":server["rule_focus_ids"]}
    p=subprocess.run(["node",str(Path(__file__).with_name("agent_evidence_worker_v190.mjs"))],
        input=json.dumps(inp,allow_nan=False),capture_output=True,text=True,timeout=10,check=True)
    result=json.loads(p.stdout)
    if result.get("ranking_rows")!=[] or result.get("execution_permission") is not False:raise ValueError("PREVIEW_CONTRACT")
    if comparison_out is not None:
        cr=result["cro_review"]
        if cr.get("version")!="CRO_REVIEW_V191" or cr.get("execution_permission") is not False or cr.get("provider_permission") is not False:raise ValueError("CRO_REVIEW_CONTRACT")
        comparison_out.update({k:cr[k] for k in ("version","legacy_count","matched_count","mismatch_count","review_count","focus_count","overlap","legacy_focus","review_focus")})
    if selection_out is not None:
        sel=result["cro_selection"]
        if sel.get("contract")!="CRO_REVIEW_SELECTION_V191" or sel.get("provider_permission") is not False or sel.get("execution_permission") is not False:raise ValueError("CRO_SELECTION_CONTRACT")
        selection_out.update(sel)
    # Numeric focus details go only to a separate owner-scoped dry-run detail, never to provider rows.
    return result["coverage"]
