"""Private execution receipt wrapper; no retries, raw outputs or financial payloads."""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, date
from pathlib import Path
from uuid import UUID

TABLE="agent_research_telemetry_v1861"
SCRIPTS={"SHADOW":"agent_shadow_v18.py","TRADE":"cro_trade_detection_v185.py"}
MARKERS={
 "SHADOW_WEEKLY_RESEARCH_OK":"PASS","SHADOW_DRY_RUN_PASS":"PASS",
 "SHADOW_SKIPPED_OUTSIDE_WINDOW":"SKIPPED","SHADOW_ALREADY_COMPLETED":"SKIPPED",
 "SHADOW_DISABLED":"SKIPPED","SHADOW_WAITING_FOR_NAV":"WAITING",
 "TRADE_DETECTION_DISABLED":"SKIPPED","TRADE_DETECTION_UNCHANGED":"UNCHANGED",
 "TRADE_OBSERVATION_RECORDED":"PASS"}
COVERAGE_KEYS={"RETURN","EFFICIENCY","COMMON_WEEKLY_ALPHA","XRAY","ETF_LOOKTHROUGH","REBALANCE","CRISIS","TAIL","EVT","JUMP_STRESS"}
COVERAGE_VALUES={"PARTIAL_CERTIFIED_WINDOW","SHARED_ENGINE","ELIGIBLE","UNAVAILABLE","UNAVAILABLE_UNBOUND_SOURCE","UNAVAILABLE_POLICY_PARITY","RECEIPTED_HOLDINGS_EX_CASH","RECEIPTED_CURRENT_WEIGHT_PROXY","RECEIPTED_HISTORICAL_PROXY_ONLY"}
BLOCKS={"FUTURE_NAV","SATURDAY_NAV_REQUIRED","ANCHOR_UNVERIFIED","WEIGHT_INPUT","NAV_IDENTITY","WEIGHT_ROUNDING","VERIFIED_WEEK_PAIR_REQUIRED","INVALID_RESEARCH_RF","CRO_CONTEXT_INVALID","POLICY_NOT_APPROVED","WORKER_CREDENTIAL_REQUIRED","PORTFOLIO_SCOPE","OWNER_MISMATCH"}
FAILURES={"PORTFOLIO_UNAVAILABLE","EXISTING_RUN_REQUIRES_REVIEW","NO_RETRY","WRITE_UNCONFIRMED","FINISH_UNCONFIRMED","SOURCE_CHANGED","REGISTRY_LIMIT","NONTERMINAL","POST_START_ELIGIBILITY","UNCLASSIFIED"}

def classify(lane,code,stdout):
    # Only exact allowlisted markers from the selected worker are retained.
    prefix="SHADOW_" if lane=="SHADOW" else "TRADE_"
    for line in reversed(stdout.splitlines()):
        marker=line.split(" ",1)[0].rstrip(":")
        if not marker.startswith(prefix):continue
        if code==0 and marker in MARKERS:return MARKERS[marker],marker
        if code!=0:
            if marker in {"SHADOW_BLOCKED_"+x for x in BLOCKS}:return "BLOCKED",marker
            if marker in {"SHADOW_FAILED_"+x for x in FAILURES} or marker=="TRADE_DETECTION_BLOCKED_OR_UNCONFIRMED":return "FAILED",marker
    return "FAILED","WORKER_RESULT_UNCONFIRMED"

def sanitize_policy_mc_candidates(candidates):
    """Shared candidate-only allowlist; no fabricated NAV sample required."""
    safe={}
    if isinstance(candidates,dict):
        reasons={"ANCHOR_UNVERIFIED","ANCHOR_VALUE_INVALID","SOURCE_TIMESTAMP_INVALID","REBALANCE_APPROVAL_MISSING","REBALANCE_TARGET_INCOMPLETE","REBALANCE_TARGET_HASH_MISMATCH","REBALANCE_APPROVAL_TIME_INVALID","REBALANCE_CONSTRAINTS_INVALID","REBALANCE_BUFFER_POLICY_MISMATCH","REBALANCE_COST_POLICY_MISMATCH","REBALANCE_UNIVERSE_MISMATCH","REBALANCE_CALCULATION_FAILED","REBALANCE_EXPLICIT_POLICY_CANDIDATE","REBALANCE_TURNOVER_CAP_EXCEEDED","REBALANCE_COST_CASH_DEFICIT","REBALANCE_BUFFER_FLOOR_BREACH","REBALANCE_TARGET_CASH_RESIDUAL","MC_CANDIDATE_NOT_REQUESTED","MC_NAV_DATE_MISMATCH","MC_SOURCE_TIME_INVALID","MC_ANCHOR_VALUE_MISMATCH","MC_ANCHOR_UNIVERSE_MISMATCH","MC_MODEL_UNAVAILABLE","CRO_JUMP_SAMPLE_INVALID","CRO_JUMP_MODEL_UNAVAILABLE","MC_SOURCE_SCOPE_INVALID","MC_PRIVATE_DETAIL_UNAVAILABLE","MC_PARENT_SOURCE_HASH_MISMATCH","MC_SOURCE_CHANGED","MC_CURRENT_VINTAGE_PROXY","CRO_JUMP_INPUT_PARITY_PENDING","MC_SOURCE_OR_MODEL_UNAVAILABLE","INVALID_RESEARCH_CONTRACT","PANEL_VALIDATION_FAILED","PANEL_EXPOSURE_DATE_MISMATCH","UNKNOWN_EXPOSURE_BASIS","INVALID_HOLDINGS","MISSING_CASH","INVALID_WEIGHTS","WEIGHT_SUM_MISMATCH","MODEL_NAV_MISMATCH","WEIGHT_VALUE_MISMATCH","NO_RISKY_ASSETS","ACTIVE_ASSET_IDENTITY_OR_CURRENCY_UNVERIFIED","INSUFFICIENT_COMMON_HISTORY","INVALID_SIMULATION_INPUT","UNKNOWN_FAILURE"}
        reasons.update({"POLICY_VERSION_READ_UNAVAILABLE","OWNER_MISMATCH","MC_PUBLISHED_REPORT_UNAVAILABLE","MC_PUBLISHED_PANEL_MISMATCH","MC_PUBLISHED_INPUT_MISMATCH","MC_PUBLISHED_REPLAY_MATCH","MC_PUBLISHED_NUMERIC_MISMATCH","MC_BROWSER_NUMERICAL_PARITY_PENDING","MC_PUBLISHED_PARITY_REQUIRED","MC_FULL_JS_REDUCER_MATCH","MC_FULL_JS_REDUCER_UNAVAILABLE","CRO_JUMP_PUBLISHED_REPLAY_MATCH","CRO_JUMP_PUBLISHED_REPLAY_REQUIRED"})
        reasons.update({"OPTIMIZER_INPUT_MATCH_NOT_NUMERICAL_REPLAY","OPTIMIZER_SOURCE_UNAVAILABLE_OR_STALE","OPTIMIZER_PENALTY_REPLAY_MATCH","OPTIMIZER_PENALTY_SOURCE_OR_REPLAY_UNAVAILABLE"})
        for k,v in candidates.items():
            if k not in ("REBALANCE","MONTE_CARLO","JUMP_STRESS","MC_PARITY","MC_PROMOTION","JUMP_PROMOTION","MC_REDUCER","JUMP_PARITY","MC_ALLOC_SHADOW","MC_ALLOC_PENALTY_SHADOW") or not isinstance(v,dict):continue
            status=v.get("status");reason=v.get("reason")
            if status not in (("BLOCKED","RESEARCH_ONLY") if k in ("MC_ALLOC_SHADOW","MC_ALLOC_PENALTY_SHADOW") else ("BLOCKED","NOT_RUN","CANDIDATE_PASS")) or not isinstance(reason,str) or reason not in reasons:continue
            item={"status":status,"reason":reason}
            weeks=v.get("sample_weeks")
            if type(weeks) is int and 0<=weeks<=5200:item["sample_weeks"]=weeks
            for field in ("input_sha256","result_sha256"):
                value=v.get(field)
                if isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value):item[field]=value
            safe[k]=item
    return safe

CRO_LEGACY_IDS=set("RET_DIETZ RET_MWR SPY_ADJ_ALPHA TW50_ADJ_ALPHA SPY_ALPHA TWII_ALPHA RET_SPREAD EFF_PSR EFF_VOL EFF_SHARPE XRAY_USD XRAY_PC1 XRAY_MAPPED XRAY_PAIR REB_TRIM REB_ADD REB_BLOCK REB_TOTAL_TRIM CRISIS_CORR DOWNSIDE_BETA TAIL_HES TAIL_JES TAIL_PROB EVT_XI EVT_ES".split())
CRO_REVIEW_IDS=CRO_LEGACY_IDS|set("ALOC_LIMIT_BREACH_COUNT ALOC_LIMIT_UNKNOWN_COUNT ALOC_BAND_BREACH_COUNT AUDT_OPEN_CASE_COUNT AUDT_FINGERPRINT_REVIEW_COUNT RISK_APPROVED_TE RISK_APPROVED_IR EFF_SORTINO OPT_CURRENT_T_ES95".split())

def sanitize_cro_review(v):
    if not isinstance(v,dict) or v.get("version")!="CRO_REVIEW_V191":return None
    keys=("legacy_count","matched_count","mismatch_count","review_count","focus_count","overlap")
    if not all(type(v.get(k)) is int and 0<=v[k]<=200 for k in keys):return None
    a,b=v.get("legacy_focus"),v.get("review_focus")
    if not all(isinstance(x,list) and len(x)<=3 and all(isinstance(i,str) and i in allowed for i in x)
        and len(set(x))==len(x) for x,allowed in ((a,CRO_LEGACY_IDS),(b,CRO_REVIEW_IDS))):return None
    if (v["matched_count"]+v["mismatch_count"]>v["legacy_count"] or len(a)>v["legacy_count"]
        or len(b)!=v["focus_count"] or len(set(a)&set(b))!=v["overlap"]):return None
    return {"version":v["version"],**{k:v[k] for k in keys},"legacy_focus":a,"review_focus":b}

# Statistical eligibility receipts are additive, and never expand provider permission.
STAT_RULES_V192={
 "RET_DIETZ":(52,True),"RET_MWR":(52,True),"EFF_SHARPE":(52,True),"EFF_SORTINO":(52,True),
 "EFF_PSR":(52,False),"EFF_VOL":(26,True),"SPY_ADJ_ALPHA":(52,False),"TW50_ADJ_ALPHA":(52,False),
 "RISK_APPROVED_TE":(26,True),"RISK_APPROVED_IR":(52,True),
 **{k:(None,False) for k in ("XRAY_PC1","CRISIS_CORR","DOWNSIDE_BETA","TAIL_HES","EVT_XI","EVT_ES")}
}
def sanitize_statistical_governance(g,review):
    import math
    if not isinstance(g,dict) or g.get("version")!="CRO_STATISTICAL_GOVERNANCE_V192":return None
    rows=g.get("rows")
    if not isinstance(rows,list) or len(rows)>len(STAT_RULES_V192):return None
    safe=[];ids=set();eligible=set()
    for row in rows:
        if not isinstance(row,dict):return None
        id=row.get("id")
        if not isinstance(id,str) or id not in STAT_RULES_V192 or id in ids:return None
        ids.add(id)
        n=row.get("sample_count");minimum,annualized=STAT_RULES_V192[id]
        if n is not None and (type(n) is not int or not 0<=n<=5200):return None
        value=row.get("value");unit=row.get("unit")
        if type(value) not in (int,float) or not math.isfinite(value) or unit not in ("","%"):return None
        reason=("SAMPLE_BASIS_NOT_GOVERNED" if minimum is None else "SAMPLE_COUNT_UNVERIFIED" if n is None else
                ("SHORT_ANNUALIZATION" if annualized and id.startswith("RET_") else "INSUFFICIENT_SAMPLE") if n<minimum else "MINIMUM_MET")
        ok=reason=="MINIMUM_MET"
        clean={"id":id,"sample_count":n,"minimum":minimum,"status":"ELIGIBLE_RESEARCH" if ok else "DIAGNOSTIC_ONLY",
               "reason":reason,"annualized":annualized,"uncertainty":"NOT_ESTIMATED" if ok else "INSUFFICIENT_OR_UNVERIFIED","value":value,"unit":unit}
        if set(row)!=set(clean) or any(type(row[k]) is not type(v) or row[k]!=v for k,v in clean.items()):return None
        if ok:eligible.add(id)
        safe.append(clean)
    def allowed(id):return id not in STAT_RULES_V192 or id in eligible
    prior=g.get("prior_review_focus")
    if not isinstance(prior,list) or len(prior)>3 or not all(isinstance(i,str) and i in CRO_REVIEW_IDS for i in prior) or len(set(prior))!=len(prior):return None
    if g.get("legacy_focus_eligible")!=[id for id in review["legacy_focus"] if allowed(id)] or g.get("governed_review_focus")!=review["review_focus"] or not all(map(allowed,review["review_focus"])):return None
    return {"version":g["version"],"rows":safe,"legacy_focus_eligible":g["legacy_focus_eligible"],"prior_review_focus":prior,"governed_review_focus":review["review_focus"]}

# Only selected, computed scalar facts; no holdings/ledger/raw provider text.
def sanitize_selection(v,review):
    import math
    if not isinstance(v,dict) or not isinstance(review,dict) or v.get("contract")!="CRO_REVIEW_SELECTION_V191" or v.get("provider_permission") is not False or v.get("execution_permission") is not False:return None
    n=v.get("eligible_count")
    if type(n) is not int or not review["focus_count"]<=n<=62:return None
    bases=set("CAPTURED_NAV CERTIFIED_CONTIGUOUS_NAV_PANEL COMMON_WEEKLY_ADJUSTED_BENCHMARKS HOLDINGS_EX_CASH ETF_LOOKTHROUGH CURRENT_WEIGHT_MARKET_PROXY HISTORICAL_PROXY CURRENT_WEIGHT_EVT_PROXY CAPTURED_POLICY_SCREEN LEGACY_OPEN_RESEARCH_CASES CAPTURE_FINGERPRINT_REVIEW APPROVED_ACTIVE_RISK_FULL MC_OPT_13W_CURRENT_VINTAGE_LOSS LEGACY_ONLY LEGACY_MISMATCH".split())
    qualities=set("ANCHOR_RECONCILED RECOMPUTED_RESEARCH RECEIPTED_PROXY REPORT_BOUND_RESEARCH REPLAYED_PROXY LEGACY_ONLY".split())
    out={"contract":v["contract"],"provider_permission":False,"execution_permission":False,"eligible_count":n}
    for key,focus in (("legacy_details","legacy_focus"),("review_details","review_focus")):
        rows=v.get(key)
        if not isinstance(rows,list) or len(rows)!=len(review[focus]):return None
        clean=[]
        for r,id in zip(rows,review[focus]):
            if not isinstance(r,dict) or r.get("id")!=id or r.get("basis") not in bases or r.get("quality") not in qualities:return None
            value=r.get("value");unit=r.get("unit");weeks=r.get("sample_weeks")
            if type(value) not in (int,float) or not math.isfinite(value) or unit not in ("","%","pp","TWD"):return None
            if weeks is not None and (type(weeks) is not int or not 1<=weeks<=5200):return None
            if key=="review_details" and r["quality"]=="LEGACY_ONLY":return None
            clean.append({"id":id,"value":value,"unit":unit,"basis":r["basis"],"quality":r["quality"],"sample_weeks":weeks})
        out[key]=clean
    if "statistical_governance" in v:
        g=sanitize_statistical_governance(v["statistical_governance"],review)
        if g is None:return None
        out["statistical_governance"]=g
    return out

DETAIL_BUDGET=16000
CASH_DETAIL_BUDGET=32000
REMEDIATION_REASONS={'SOURCE_MISMATCH','CASH_ROOT_REPLAY','CASH_IDENTITY','CASH_BASELINE_PARITY','REMEDIATION_PARITY','BUILD_ERROR','RECEIPT_VALIDATION_FAILED','DETAIL_BUDGET_EXCEEDED'}
CASH_REASONS={"SOURCE_UNAVAILABLE","SOURCE_MISMATCH","CASH_CONTRACT","ECON_CASH_REPLAY_MISMATCH","LEDGER_BRIDGE","ECON_FOLLOWUP_MISMATCH","DAILY_GRID","CASH_IDENTITY","NO_CASH_WINDOW","CASH_RESEARCH_PARITY","BUILD_ERROR","RECEIPT_VALIDATION_FAILED","DETAIL_BUDGET_EXCEEDED"}
def split_health(health):
    """Full sanitized detail + existing compact summary, in ONE immutable row."""
    full=json.loads(json.dumps(health,allow_nan=False))
    selection=full.pop("cro_selection_preview",None)
    summary={k:v for k,v in full.items() if k not in ("nav_sample_audit","nav_research_lanes","cash_reconciliation","nav_remediation")}
    if selection is None or "cross_module_preview_error" in full or "cro_review_preview_error" in full:
        return budget_health(summary),None
    detail={"version":"CRO_RESEARCH_DETAIL_V1918","nav_date":full["nav_date"],"health":full,"selection":selection}
    cash=full.get("cash_reconciliation")
    cash_extended=(isinstance(cash,dict) and cash.get("version")=="CRO_CASH_RECONCILIATION_V195"
        and cash.get("research_only") is True and all(cash.get(k) is False for k in ("execution_permission","ranking_permission","ledger_write_permission")))
    limit=CASH_DETAIL_BUDGET if cash_extended else DETAIL_BUDGET
    if health_bytes(detail)>limit and "nav_remediation" in full:
        full.pop("nav_remediation")
        for target in (full,summary):
            target["nav_remediation_error"]="REMEDIATION_BLOCKED"
            target["nav_remediation_reason"]="DETAIL_BUDGET_EXCEEDED"
    if health_bytes(detail)>limit and "cash_reconciliation" in full:
        full.pop("cash_reconciliation")
        for target in (full,summary):
            target["cash_reconciliation_error"]="CASH_RESEARCH_BLOCKED"
            target["cash_reconciliation_reason"]="DETAIL_BUDGET_EXCEEDED"
        limit=DETAIL_BUDGET
    if health_bytes(detail)>limit and "nav_research_lanes" in full:
        full.pop("nav_research_lanes")
        full["nav_research_lanes_error"]="LANES_BLOCKED"
        summary["nav_research_lanes_error"]="LANES_BLOCKED"
    if health_bytes(detail)>limit:
        if "nav_sample_audit" not in full:raise ValueError("DETAIL_BUDGET_EXCEEDED")
        # Preserve the previously valid receipt even if the additive audit does not fit.
        full.pop("nav_sample_audit")
        full["nav_sample_audit_error"]="AUDIT_BLOCKED"
        summary["nav_sample_audit_error"]="AUDIT_BLOCKED"
        if health_bytes(detail)>limit:raise ValueError("DETAIL_BUDGET_EXCEEDED")
    return budget_health(summary),detail

def health_payload(ctx,gate):
    nav=ctx.get("nav_date")
    if not isinstance(nav,str) or date.fromisoformat(nav).isoformat()!=nav:raise ValueError("NAV")
    coverage=ctx.get("coverage",{})
    if not isinstance(coverage,dict):raise ValueError("COVERAGE")
    n=ctx.get("verified_contiguous_weeks")
    if type(n) is not int or not 1<=n<=53:raise ValueError("WEEKS")
    if gate not in ("ELIGIBLE","SKIPPED_OUTSIDE_WINDOW","WAITING_FOR_NAV"):raise ValueError("GATE")
    out={"nav_date":nav,"verified_weeks":n,"gate":gate,"coverage":{k:v if isinstance(v,str) and v in COVERAGE_VALUES else "UNRECOGNIZED_STATUS" for k,v in coverage.items() if k in COVERAGE_KEYS}}
    allowed={"RECEIPT_MISSING","RECEIPT_VERSION_OR_KIND","PAYLOAD_HASH_MISMATCH","RECEIPT_TIME_INVALID_OR_STALE","PORTFOLIO_SOURCE_HASH_MISMATCH","ANCHOR_VALUATION_OR_WEIGHT_MISMATCH","MARKET_AFTER_NAV","MARKET_COVERAGE_OR_STALENESS","MARKET_SYMBOL_SET_MISMATCH","XRAY_METRICS_MISSING","UPSTREAM_XRAY_BLOCKED","MALFORMED_SOURCE","XRAY_HASH_MISMATCH","ETF_SOURCE_OR_COVERAGE_INCOMPLETE","ETF_SNAPSHOT_HASH_MISMATCH","ETF_SNAPSHOT_AFTER_NAV_OR_INVALID","MARKET_SYMBOL_OR_WEIGHT_COVERAGE","SAMPLE_AFTER_NAV_OR_INVALID","TAIL_HORIZON_OR_LOSS_IDENTITY","EVT_HORIZON_OR_LOSS_IDENTITY","APPROVED_POLICY_BINDING_NOT_IMPLEMENTED","CRO_STRESS_BINDING_NOT_IMPLEMENTED","ANCHOR_RECOMPUTE_FAILED","ANCHOR_REFRESH_OUTSIDE_WINDOW","SOURCE_MISMATCH_OR_STALE","SAMPLE_MISMATCH_OR_UNAVAILABLE"}
    d=ctx.get("source_diagnostics")
    if isinstance(d,dict):out["source_diagnostics"]={k:[v for v in values if isinstance(v,str) and v in allowed][:12] for k,values in d.items() if k in COVERAGE_KEYS and isinstance(values,list)}
    b=ctx.get("nav_break")
    if isinstance(b,dict) and b.get("reason") in {"WINDOW_LIMIT","ANCHOR_UNVERIFIED","ANCHOR_NAV_MISSING_OR_DUPLICATE","ANCHOR_CAPTURE_MISSING_OR_UNSUPPORTED","ANCHOR_NOT_AUTOMATED","ANCHOR_NEGATIVE_CASH","ANCHOR_LEDGER_OR_MARK_RECONCILIATION_FAILED"}:
        stamp=b.get("date")
        if stamp is None or isinstance(stamp,str) and date.fromisoformat(stamp).isoformat()==stamp:out["nav_break"]={"date":stamp,"reason":b["reason"]}
    if ctx.get("source_mode") in ("SAVED_RECEIPTS","ANCHOR_CANDIDATE_DRY_RUN"):out["source_mode"]=ctx["source_mode"]
    count=ctx.get("eligible_evidence_count")
    if type(count) is int and 0<=count<=200:out["eligible_evidence_count"]=count
    candidates=ctx.get("policy_mc_candidates")
    if isinstance(candidates,dict):out["policy_mc_candidates"]=sanitize_policy_mc_candidates(candidates)
    modules=("PORT","HOLD","MON","LEDG","PERF","ATTR","RISK","RCTL","MKT","ECON","OPT","AGENT","ALOC","AUDT")
    preview=ctx.get("cross_module_preview")
    # The child emits a list; the first sanitizer stores a canonical map.
    # Revalidate the map on readback rather than silently dropping it.
    if isinstance(preview,dict):
        preview=[{**v,"module":k} if isinstance(v,dict) and "module" not in v else None for k,v in preview.items()]
    if preview is not None:
        safe={}
        invalid=not isinstance(preview,list) or len(preview)!=len(modules)
        for item in preview if isinstance(preview,list) else []:
            if not isinstance(item,dict):
                invalid=True
                continue
            module=item.get("module");status=item.get("status")
            fields=("registered","candidates","blocked","unavailable")
            counts=[item.get(k) for k in fields]
            if (module not in modules or module in safe or status not in ("ADAPTER_PENDING","CANDIDATE_ONLY","NO_CANDIDATE")
                or not all(type(n) is int and 0<=n<=200 for n in counts) or counts[0]!=sum(counts[1:])):
                invalid=True
                continue
            expected="ADAPTER_PENDING" if not counts[0] else "CANDIDATE_ONLY" if counts[1] else "NO_CANDIDATE"
            if status!=expected:
                invalid=True
                continue
            safe[module]={"status":status,**dict(zip(fields,counts))}
        if not invalid and set(safe)==set(modules):out["cross_module_preview"]=safe
        else:out["cross_module_preview_error"]="PREVIEW_BLOCKED"
    if ctx.get("cross_module_preview_error")=="PREVIEW_BLOCKED":out["cross_module_preview_error"]="PREVIEW_BLOCKED"
    cr=ctx.get("cro_review_preview")
    if cr is not None:
        safe_review=sanitize_cro_review(cr)
        if safe_review is not None and "cross_module_preview" in out:out["cro_review_preview"]=safe_review
        else:out["cro_review_preview_error"]="PREVIEW_BLOCKED"
    if ctx.get("cro_review_preview_error")=="PREVIEW_BLOCKED":out["cro_review_preview_error"]="PREVIEW_BLOCKED"
    sel=ctx.get("cro_selection_preview")
    if sel is not None:
        safe=sanitize_selection(sel,out.get("cro_review_preview"))
        if safe is not None:out["cro_selection_preview"]=safe
        else:out["cro_selection_preview_error"]="PREVIEW_BLOCKED"
    if ctx.get("cro_selection_preview_error")=="PREVIEW_BLOCKED":out["cro_selection_preview_error"]="PREVIEW_BLOCKED"
    audit=ctx.get("nav_sample_audit")
    if audit is not None:
        from agent_evidence_nav_audit_v193 import canonical, matches_governance
        clean=canonical(audit,nav,n)
        b=out.get("nav_break") or {}
        first=clean["first_break"] if clean is not None else None
        reason={"NAV_MISSING":"ANCHOR_NAV_MISSING_OR_DUPLICATE","NAV_DUPLICATE":"ANCHOR_NAV_MISSING_OR_DUPLICATE"}
        expected_break={"date":first[0],"reason":reason.get(first[1],first[1])} if first else {"date":None,"reason":"WINDOW_LIMIT"}
        if (clean is not None and clean==audit and b==expected_break and
            matches_governance(clean,out.get("cro_selection_preview") or {})):
            out["nav_sample_audit"]=clean
        else:out["nav_sample_audit_error"]="AUDIT_BLOCKED"
    if ctx.get("nav_sample_audit_error")=="AUDIT_BLOCKED":
        out.pop("nav_sample_audit",None)
        out["nav_sample_audit_error"]="AUDIT_BLOCKED"
    lanes=ctx.get("nav_research_lanes")
    if lanes is not None:
        from agent_evidence_nav_lanes_v194 import canonical, matches_actual_governance
        try:clean=canonical(lanes,nav,out.get("nav_sample_audit"))
        except (ValueError,TypeError,KeyError,OverflowError):clean=None
        if clean is not None and clean==lanes and matches_actual_governance(clean,out.get("cro_selection_preview") or {}):out["nav_research_lanes"]=clean
        else:out["nav_research_lanes_error"]="LANES_BLOCKED"
    if ctx.get("nav_research_lanes_error")=="LANES_BLOCKED":
        out.pop("nav_research_lanes",None)
        out["nav_research_lanes_error"]="LANES_BLOCKED"
    cash=ctx.get("cash_reconciliation")
    if cash is not None:
        from agent_evidence_cash_reconciliation_v195 import canonical
        try:clean=canonical(cash,out.get("nav_research_lanes"))
        except (ValueError,TypeError,KeyError,OverflowError,IndexError):clean=None
        if clean is not None and clean==cash:out["cash_reconciliation"]=clean
        else:
            out["cash_reconciliation_error"]="CASH_RESEARCH_BLOCKED"
            out["cash_reconciliation_reason"]="RECEIPT_VALIDATION_FAILED"
    if ctx.get("cash_reconciliation_error")=="CASH_RESEARCH_BLOCKED":
        out.pop("cash_reconciliation",None)
        out["cash_reconciliation_error"]="CASH_RESEARCH_BLOCKED"
        reason=ctx.get("cash_reconciliation_reason")
        out["cash_reconciliation_reason"]=reason if isinstance(reason,str) and reason in CASH_REASONS else "BUILD_ERROR"
    remediation=ctx.get("nav_remediation")
    if remediation is not None:
        from agent_evidence_nav_remediation_v196 import canonical
        try:clean=canonical(remediation,out.get("nav_research_lanes"),out.get("cash_reconciliation"))
        except (ValueError,TypeError,KeyError,OverflowError,IndexError,AttributeError):clean=None
        if clean is not None and clean==remediation:out["nav_remediation"]=clean
        else:
            out["nav_remediation_error"]="REMEDIATION_BLOCKED"
            out["nav_remediation_reason"]="RECEIPT_VALIDATION_FAILED"
    if ctx.get("nav_remediation_error")=="REMEDIATION_BLOCKED":
        out.pop("nav_remediation",None)
        out["nav_remediation_error"]="REMEDIATION_BLOCKED"
        reason=ctx.get("nav_remediation_reason")
        out["nav_remediation_reason"]=reason if isinstance(reason,str) and reason in REMEDIATION_REASONS else "BUILD_ERROR"
    return out

# PostgreSQL constrains octet_length(health::text) <= 4096. All sanitized
# fields here are ASCII strings, ints, null, arrays and maps; default JSON
# spacing matches jsonb::text and the margin protects serialization drift.
HEALTH_BUDGET=4000

def health_bytes(health):
    return len(json.dumps(health,ensure_ascii=True,allow_nan=False).encode("utf-8"))

def budget_health(health):
    """Only compact already sanitized telemetry, not the private source receipt.
    Preserve module coverage and policy/MC statuses/reasons; explicitly label
    omitted diagnostics. No retry, schema relaxation, or numerical promotion.
    """
    if health_bytes(health)<=HEALTH_BUDGET:return health
    out=json.loads(json.dumps(health))
    out["health_compaction"]="HASHES_OMITTED"
    for name,item in out.get("policy_mc_candidates",{}).items():
        for key in ("input_sha256","result_sha256"):
            if (name=="MC_ALLOC_PENALTY_SHADOW" and key=="result_sha256" and item.get("status")=="RESEARCH_ONLY"
                and item.get("reason")=="OPTIMIZER_PENALTY_REPLAY_MATCH"):continue
            item.pop(key,None)
    if health_bytes(out)<=HEALTH_BUDGET:return out
    out["health_compaction"]="HASHES_AND_DIAGNOSTIC_DETAILS_OMITTED"
    # Keep per-group primary reason, never change eligibility or fill missing data.
    out["source_diagnostics"]={k:v[:1] for k,v in out.get("source_diagnostics",{}).items()}
    if health_bytes(out)<=HEALTH_BUDGET:return out
    out.pop("source_diagnostics",None)
    out["health_compaction"]="HASHES_AND_SOURCE_DIAGNOSTICS_OMITTED"
    if health_bytes(out)>HEALTH_BUDGET:raise ValueError("HEALTH_BUDGET_EXCEEDED")
    return out

def write_health(ctx,gate):
    target=os.environ.get("AGENT_RESEARCH_HEALTH_FILE")
    if target:Path(target).write_text(json.dumps(health_payload(ctx,gate)),encoding="utf-8")

def build_uncertainty_module(detail,identity):
    """Bounded same-row module; reuse exact post-budget sanitized source, never promote a lane."""
    if not isinstance(detail,dict) or not detail.get("health",{}).get("nav_research_lanes"):
        return None
    payload={"detail":detail,"identity":{"run_id":identity["run_id"],"run_attempt":identity["run_attempt"]}}
    try:
        p=subprocess.run(["node",str(Path(__file__).with_name("agent_evidence_uncertainty_worker_v197.mjs"))],
            input=json.dumps(payload,allow_nan=False),capture_output=True,text=True,timeout=30,check=True)
        v=json.loads(p.stdout)
        if (v.get("version")!="CRO_STAT_UNCERTAINTY_V197" or v.get("nav_date")!=detail["nav_date"]
            or v.get("run_id")!=identity["run_id"] or v.get("run_attempt")!=identity["run_attempt"]
            or v.get("research_only") is not True or any(v.get(k) is not False for k in ("ranking_permission","execution_permission","ledger_write_permission","pit_permission"))
            or health_bytes(v)>15000):
            return None
        return v
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
        return None

def main(lane):
    if lane not in SCRIPTS:raise ValueError("LANE")
    from supabase import create_client
    owner=str(UUID(os.environ["CRO_COUNTERFACTUAL_OWNER_UID"]))
    run=os.environ["GITHUB_RUN_ID"];attempt=int(os.environ["GITHUB_RUN_ATTEMPT"])
    if not re.fullmatch(r"[0-9]{1,20}",run) or not 1<=attempt<=1000:raise ValueError("RUN")
    mode="DRY_RUN" if lane=="SHADOW" and os.environ.get("AGENT_SHADOW_DRY_RUN")=="true" else "LIVE"
    from agent_evidence_autonomous_guard_v1910 import guard_mode,slot,claim_slot,build_guard,auto_failure,AUTO
    trigger=guard_mode(os.environ.get("GITHUB_EVENT_NAME","workflow_dispatch"),mode,os.environ.get("AGENT_SHADOW_REFRESH_SOURCES")=="true") if lane=="SHADOW" else "manual"
    client=create_client(os.environ["SUPABASE_URL"],os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    identity={"owner_id":owner,"lane":lane,"run_id":run,"run_attempt":attempt}
    # Verify migration and avoid executing an already-receipted attempt.
    q=client.table(TABLE).select("run_id,research_detail_v191,stat_uncertainty_v197,decision_quality_v198,prospective_v199,autonomous_guard_v1910" if mode=="DRY_RUN" else "run_id")
    for key,value in identity.items():q=q.eq(key,value)
    existing=q.limit(1).execute().data
    if not isinstance(existing,list) or existing:raise RuntimeError("RECEIPT_PREFLIGHT")
    started=datetime.now(timezone.utc)
    week=slot(started)
    if trigger in AUTO:
        if week is None:
            print("AUTO_OUTSIDE_WEEKEND_WINDOW");return 0
        if not claim_slot(client,owner,identity,trigger,week):
            print("AUTO_SLOT_ALREADY_CLAIMED_NO_RETRY");return 0
        print("AUTO_SLOT_CLAIM_CONFIRMED")
    with tempfile.TemporaryDirectory() as tmp:
        health_path=Path(tmp)/"health.json"
        packet_path=Path(tmp)/"decision_packet.json"
        child_env={**os.environ,"AGENT_RESEARCH_HEALTH_FILE":str(health_path),"AGENT_DECISION_PACKET_FILE":str(packet_path)}
        timed_out=False
        try:
            p=subprocess.run([sys.executable,str(Path(__file__).with_name(SCRIPTS[lane]))],env=child_env,capture_output=True,text=True,errors="replace",timeout=900 if mode=="DRY_RUN" else None)
            status,reason=classify(lane,p.returncode,p.stdout)
        except subprocess.TimeoutExpired:
            timed_out=True
            p=subprocess.CompletedProcess([],124,"","")
            status,reason="FAILED","WORKER_TIMEOUT"
        health={}
        if not timed_out and health_path.exists():
            try:
                raw=json.loads(health_path.read_text(encoding="utf-8"))
                health=health_payload({**raw,"verified_contiguous_weeks":raw["verified_weeks"]},raw["gate"])
            except Exception:
                health={}
        if mode=="DRY_RUN":
            health,detail=split_health(health)
        else:
            detail=None
            health=budget_health(health)
        row={**identity,"mode":mode,"started_at":started.isoformat(),"finished_at":datetime.now(timezone.utc).isoformat(),"status":status,"reason":reason,"health":health}
        if detail is not None:row["research_detail_v191"]=detail
        uncertainty=build_uncertainty_module(detail,identity) if mode=="DRY_RUN" and status=="PASS" else None
        if uncertainty is not None:row["stat_uncertainty_v197"]=uncertainty
        quality=None
        if mode=="DRY_RUN" and status=="PASS" and detail is not None and packet_path.exists():
            try:
                from agent_evidence_decision_quality_v198 import build,gemini_saved
                packet=json.loads(packet_path.read_text(encoding="utf-8"))
                quality=build(detail,identity,packet,gemini_saved(client,owner,packet),os.environ.get("AGENT_RESEARCH_COMMIT_SHA") or os.environ.get("GITHUB_SHA"))
                if quality is not None and health_bytes(quality)>12000:quality=None
            except Exception:quality=None
        if quality is not None:row["decision_quality_v198"]=quality
        prospective=None
        if quality is not None:
            try:
                from agent_evidence_prospective_v199 import build as build_prospective,read_history,archived_proxy_summary
                stamp=datetime.now(timezone.utc).isoformat()
                prospective=build_prospective(detail,quality,read_history(client,owner,stamp),stamp,identity)
                prospective["archived_proxy"]=archived_proxy_summary(client,owner)
                if health_bytes(prospective)>44000:prospective=None
                if prospective is not None:row["finished_at"]=stamp
            except Exception:prospective=None
        if prospective is not None:row["prospective_v199"]=prospective
        guard=build_guard(row,trigger,week) if mode=="DRY_RUN" else None
        if guard is not None:row["autonomous_guard_v1910"]=guard
        saved=client.table(TABLE).insert(row).execute().data
        if not isinstance(saved,list) or len(saved)!=1 or any(saved[0].get(k)!=v for k,v in identity.items()):raise RuntimeError("RECEIPT_UNCONFIRMED")
        if detail is not None and saved[0].get("research_detail_v191")!=detail:raise RuntimeError("DETAIL_UNCONFIRMED")
        if uncertainty is not None and saved[0].get("stat_uncertainty_v197")!=uncertainty:raise RuntimeError("STAT_DETAIL_UNCONFIRMED")
        if quality is not None and saved[0].get("decision_quality_v198")!=quality:raise RuntimeError("DECISION_DETAIL_UNCONFIRMED")
        if prospective is not None and saved[0].get("prospective_v199")!=prospective:raise RuntimeError("PROSPECTIVE_DETAIL_UNCONFIRMED")
        if guard is not None and saved[0].get("autonomous_guard_v1910")!=guard:raise RuntimeError("AUTO_GUARD_UNCONFIRMED")
        if guard is not None:print("AUTONOMOUS_GUARD",guard["status"])
        if mode=="DRY_RUN":print("PROSPECTIVE_MODULE","RECORDED" if prospective is not None else "UNAVAILABLE")
        if mode=="DRY_RUN":print("DECISION_QUALITY_MODULE","RECORDED" if quality is not None else "UNAVAILABLE")
        if mode=="DRY_RUN":print("STAT_UNCERTAINTY_MODULE", "RECORDED" if uncertainty is not None else "UNAVAILABLE")
        print("RESEARCH_TELEMETRY_RECORDED",lane,mode,status,reason)
        return 1 if p.returncode or status in ("FAILED","BLOCKED") or (guard is not None and auto_failure(trigger,guard)) else 0

if __name__=="__main__":
    try:
        code=main(sys.argv[1])
    except Exception:
        print("RESEARCH_TELEMETRY_UNCONFIRMED_NO_RETRY")
        code=1
    raise SystemExit(code)
