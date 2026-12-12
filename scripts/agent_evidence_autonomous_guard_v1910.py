"""Read-only autonomous research safeguards. Never authorizes paid inference or execution."""
from datetime import timedelta
from zoneinfo import ZoneInfo
VERSION="CRO_AUTONOMOUS_GUARD_V1910"
TABLE="agent_auto_slot_claim_v1910"
AUTO={"schedule","workflow_run"}
DETAIL_MODULES={"NAV_AUDIT":"nav_sample_audit","NAV_LANES":"nav_research_lanes","CASH_RECONCILIATION":"cash_reconciliation","NAV_REMEDIATION":"nav_remediation"}
ROW_MODULES={"UNCERTAINTY":"stat_uncertainty_v197","DECISION_QUALITY":"decision_quality_v198","PROSPECTIVE":"prospective_v199"}
def slot(now):
    if now.tzinfo is None:raise ValueError("TIMEZONE_REQUIRED")
    d=now.astimezone(ZoneInfo("Asia/Taipei")).date()
    return str(d-timedelta(days=d.weekday()-5)) if d.weekday() in (5,6) else None
def guard_mode(event,mode,refresh):
    if event in AUTO and (mode!="DRY_RUN" or refresh):raise ValueError("AUTOMATIC_DRY_ONLY")
    return event if event in AUTO else "manual"
def claim_slot(client,owner,identity,trigger,week):
    if trigger not in AUTO or week is None:raise ValueError("AUTO_SLOT")
    q=client.table(TABLE).select("run_id,run_attempt").eq("owner_id",owner).eq("slot_date",week).limit(2).execute().data
    if not isinstance(q,list) or len(q)>1:raise RuntimeError("AUTO_CLAIM_READ")
    if q:return False
    value={"owner_id":owner,"slot_date":week,"run_id":identity["run_id"],"run_attempt":identity["run_attempt"],"trigger":trigger}
    saved=client.table(TABLE).insert(value).execute().data
    if not isinstance(saved,list) or len(saved)!=1 or any(saved[0].get(k)!=v for k,v in value.items()):raise RuntimeError("AUTO_CLAIM_UNCONFIRMED")
    return True
def build_guard(row,trigger,week):
    health=row["health"];detail=row.get("research_detail_v191") or {}
    h=detail.get("health") or {}
    states={"CORE_DETAIL":bool(detail)}
    states.update({k:isinstance(h.get(v),dict) for k,v in DETAIL_MODULES.items()})
    states.update({k:isinstance(row.get(v),dict) for k,v in ROW_MODULES.items()})
    fresh=week is not None and health.get("nav_date")==week and health.get("gate")=="ELIGIBLE"
    worker=row["status"]
    if worker in ("FAILED","BLOCKED"):status="WORKER_FAILED_OR_BLOCKED"
    elif worker!="PASS":status="WORKER_SKIPPED_OR_WAITING"
    elif not fresh:status="STALE_OR_OUTSIDE_WINDOW"
    elif not all(states.values()):status="PARTIAL_RESEARCH_RECEIPT"
    else:status="COMPLETE_RESEARCH_RECEIPT"
    return {"version":VERSION,"run_id":row["run_id"],"run_attempt":row["run_attempt"],"trigger":trigger,"slot_date":week,
            "nav_date":health.get("nav_date"),"worker_status":worker,"worker_reason":row["reason"],"fresh_nav":fresh,
            "module_states":states,"status":status,"research_only":True,"execution_permission":False,"ranking_permission":False,
            "ledger_write_permission":False,"pit_permission":False,"provider_permission":False,"automatic_retry_permission":False}
def auto_failure(trigger,g):
    return trigger in AUTO and g["status"]!="COMPLETE_RESEARCH_RECEIPT"
