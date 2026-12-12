"""Private weekly AI shadow study. No human decision or portfolio writes."""
import hashlib
import json
import math
import os
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from uuid import UUID, uuid4

TAIPEI=ZoneInfo("Asia/Taipei")
POLICY="SHADOW_FIXED_TARGET_V1"
from agent_gemini_model_v1862 import MODELS, resolve_model

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def weights(anchor):
    if anchor.get("status")!="RECORDED_AUTOMATED_RECONCILED":raise ValueError("ANCHOR_UNVERIFIED")
    values=[(a["id"],a["currency"],a["value"]) for a in anchor["holdings"]]+[("CASH_TWD","TWD",anchor["cash"])]
    if len(values)>40 or len({a[0] for a in values})!=len(values) or any(not re.fullmatch(r"[A-Z0-9][A-Z0-9._^=-]{0,39}",a[0]) or a[1] not in ("TWD","USD") or not math.isfinite(a[2]) or a[2]<0 for a in values):raise ValueError("WEIGHT_INPUT")
    nav=anchor["nav"]
    if not math.isfinite(nav) or nav<=0 or abs(math.fsum(a[2] for a in values)-nav)>.01:raise ValueError("NAV_IDENTITY")
    values.sort()
    raw=[a[2]/nav*10000 for a in values]
    base=[math.floor(x) for x in raw]
    for i in sorted(range(len(raw)),key=lambda i:(-(raw[i]-base[i]),values[i][0]))[:10000-sum(base)]:base[i]+=1
    if sum(base)!=10000 or any(b==0 and a[0]!="CASH_TWD" for a,b in zip(values,base)):raise ValueError("WEIGHT_ROUNDING")
    return [{"id":a[0],"currency":a[1],"baseline_bps":b,"alternative_bps":b} for a,b in zip(values,base)]

def dietz_week(a,b,flows):
    den=a+math.fsum(v*(7-day)/7 for day,v in flows)
    if den<=0:return None
    r=(b-a-math.fsum(v for _,v in flows))/den
    return r if math.isfinite(r) and r>-1 else None

class ShadowSkip(Exception):
    """Only pre-inference eligibility skips are handled as successful exits."""

def nav_gate(latest,now):
    local=now.astimezone(TAIPEI).date()
    if latest>local:raise ValueError("FUTURE_NAV")
    if local.weekday() not in (5,6):return "SKIPPED_OUTSIDE_WINDOW"
    if latest.weekday()!=5 or not 0<=(local-latest).days<=1:return "WAITING_FOR_NAV"
    return "ELIGIBLE"

def build_context(row,now,*,dry_run=False):
    from build_performance_attribution import parse_inputs
    from publish_cro_counterfactual_v1710 import read_anchor
    nav,tx,_=parse_inputs(row)
    latest=max(nav).date()
    gate=nav_gate(latest,now)
    if not dry_run and gate!="ELIGIBLE":raise ShadowSkip(gate)
    # Dry run can inspect an older Saturday, but not a future or non-Saturday mark.
    if latest.weekday()!=5:raise ValueError("SATURDAY_NAV_REQUIRED")
    anchor=read_anchor(row,latest)
    assets=weights(anchor)
    # Use the rounded NAV actually used by the browser, after verifying marks.
    dates=[latest];nav_break={"date":None,"reason":"WINDOW_LIMIT"}
    checked_anchors={latest:anchor}
    for i in range(1,53):
        prev=latest-timedelta(weeks=i)
        previous=read_anchor(row,prev)
        checked_anchors[prev]=previous
        if previous.get("status")!="RECORDED_AUTOMATED_RECONCILED":
            nav_break={"date":str(prev),"reason":previous.get("reason","ANCHOR_UNVERIFIED")};break
        dates.insert(0,prev)
    if len(dates)<2:raise ValueError("VERIFIED_WEEK_PAIR_REQUIRED")
    verified=[{"date":str(d),"assets":nav[next(k for k in nav if k.date()==d)]} for d in dates]
    # Retain the raw full source only in the subprocess input for alpha cache binding.
    # The persistent context contains hashes and diagnostics, not full raw ledger.
    full_history=row.get("history_data",[])
    full_ledger=row.get("ledger_data",[])
    flows=[{"date":str(t["date"].date()),"type":t["type"],"totalCashFlow":t["flow"]} for t in tx if t["type"] in ("deposit","withdraw")]
    rf=float(os.environ.get("AGENT_SHADOW_RF_PCT") or "1.5")
    if not math.isfinite(rf) or rf<=-100:raise ValueError("INVALID_RESEARCH_RF")
    cache=(row.get("chaos_meta") or {}).get("alpha_regression")
    from cro_risk_receipts_v183 import select_bound_risk
    bound=select_bound_risk(row,anchor,str(latest),now)
    source_mode="SAVED_RECEIPTS"
    # Candidate is evaluated only by explicit fresh dry run, never promoted to paid live inference.
    if dry_run and os.environ.get("AGENT_SHADOW_REFRESH_SOURCES")=="true" and gate=="ELIGIBLE":
        try:
            from cro_anchor_risk_refresh_v1866 import refresh_anchor_candidate
            overlay,failures=refresh_anchor_candidate(row,anchor,str(latest),now)
            candidate={**row,"chaos_meta":{**(row.get("chaos_meta") or {}),**overlay}}
            for key in ("tail_meta","evt_robustness"):
                if key not in overlay:candidate["chaos_meta"].pop(key,None)
            bound=select_bound_risk(candidate,anchor,str(latest),datetime.now(timezone.utc))
            for k,v in failures.items():bound["diagnostics"][k].append(v)
            source_mode="ANCHOR_CANDIDATE_DRY_RUN"
        except Exception:
            bound["diagnostics"]["XRAY"].append("ANCHOR_RECOMPUTE_FAILED")
    if dry_run and os.environ.get("AGENT_SHADOW_REFRESH_SOURCES")=="true" and gate!="ELIGIBLE":
        bound["diagnostics"]["XRAY"].append("ANCHOR_REFRESH_OUTSIDE_WINDOW")
    payload={"boundRisk":bound,"history":verified,"ledger":flows,"fullHistory":full_history,"fullLedger":full_ledger,"alpha":cache,"now":now.isoformat(),"rfPct":rf}
    p=subprocess.run(["node",str(Path(__file__).resolve().parent/"cro_server_worker_v183.mjs")],input=json.dumps(payload,allow_nan=False),capture_output=True,text=True,timeout=30,check=True)
    result=json.loads(p.stdout)
    if result.get("contract")!="CRO_EVIDENCE_SELECTION_V120" or not result.get("rows") or not result.get("rule_focus_ids"):raise ValueError("CRO_CONTEXT_INVALID")
    if result["coverage"].get("COMMON_WEEKLY_ALPHA")!="ELIGIBLE":
        bound["diagnostics"]["COMMON_WEEKLY_ALPHA"]=[result.get("provenance",{}).get("alpha_cache","SAMPLE_MISMATCH_OR_UNAVAILABLE")]
    # Revalidate private sources on eligible scheduled live runs as well as manual dry runs.
    # No candidate becomes a formal ranking fact until the promotion gates are implemented and accepted.
    from cro_governed_evidence_v18610 import governed_check
    research={} if dry_run else None
    policy_mc_candidates=governed_check(row,anchor,str(latest),datetime.now(timezone.utc),**({'preview_sources':research} if dry_run else {}))
    # New evidence is isolated to manual dry runs; no change to live ranking or identities.
    if dry_run:
        try:
            from agent_evidence_sources_v190 import preview_coverage
            from agent_evidence_research_v190 import read_history
            from agent_evidence_sources_v190 import utc
            research["governed"]=policy_mc_candidates
            try:research["history"]=read_history(row,utc(anchor["captured_at"]))
            except Exception:research["history"]={}
            comparison={};selection={}
            result["cross_module_preview"]=preview_coverage(row,anchor,str(latest),datetime.now(timezone.utc),result,payload,research=research,comparison_out=comparison,selection_out=selection)
            result["cro_review_preview"]=comparison
            result["cro_selection_preview"]=selection
        except Exception:
            result["cross_module_preview_error"]="PREVIEW_BLOCKED"
    if dry_run:
        try:
            from agent_evidence_nav_audit_v193 import build_audit
            result["nav_sample_audit"]=build_audit(row,latest,dates,result,read_anchor,checked_anchors)
        except Exception:
            # Audit is diagnostic only; retain the original certified panel and ranking.
            result["nav_sample_audit_error"]="AUDIT_BLOCKED"
    if dry_run and result.get("nav_sample_audit"):
        try:
            from agent_evidence_nav_lanes_v194 import build
            # Existing authenticated detail reader already checked source fingerprint and chunks.
            detail=research.get("detail")
            try:
                result["nav_research_lanes"]=build(row,nav,tx,dates,result,payload,result["nav_sample_audit"],detail,datetime.now(timezone.utc))
            except Exception:
                # An invalid ECON source must not erase the independent recorded NAV lane.
                result["nav_research_lanes"]=build(row,nav,tx,dates,result,payload,result["nav_sample_audit"],None,datetime.now(timezone.utc))
        except Exception:
            result["nav_research_lanes_error"]="LANES_BLOCKED"
    if dry_run and result.get("nav_research_lanes"):
        try:
            from agent_evidence_cash_reconciliation_v195 import build
            result["cash_reconciliation"]=build(row,tx,research.get("detail"),result["nav_research_lanes"])
        except Exception as exc:
            from agent_research_telemetry_v1861 import CASH_REASONS
            reason=str(exc) if isinstance(exc,ValueError) else "BUILD_ERROR"
            result["cash_reconciliation_error"]="CASH_RESEARCH_BLOCKED"
            result["cash_reconciliation_reason"]=reason if reason in CASH_REASONS else "BUILD_ERROR"
    if dry_run and result.get("cash_reconciliation"):
        try:
            from agent_evidence_nav_remediation_v196 import build
            result["nav_remediation"]=build(row,tx,research.get("detail"),result["nav_research_lanes"],result["cash_reconciliation"])
        except Exception as exc:
            from agent_research_telemetry_v1861 import REMEDIATION_REASONS
            reason=str(exc) if isinstance(exc,ValueError) else "BUILD_ERROR"
            result["nav_remediation_error"]="REMEDIATION_BLOCKED"
            result["nav_remediation_reason"]=reason if reason in REMEDIATION_REASONS else "BUILD_ERROR"
    # Capital sleeve diagnostics are not mislabeled as look-through FX exposure.
    return {"version":"VERIFIED_NAV_CRO_CONTEXT_V3","nav_date":str(latest),"capture_at":anchor["captured_at"],"verified_contiguous_weeks":len(dates)-1,"assets":assets,"capital_diagnostics":{"usd_capital_weight_pct":sum(a["baseline_bps"] for a in assets if a["currency"]=="USD")/100,"max_sleeve_pct":max(a["baseline_bps"] for a in assets)/100},"source_manifest_sha256":digest({"history":full_history,"ledger":full_ledger}),"alpha_cache_sha256":digest(cache) if result["coverage"]["COMMON_WEEKLY_ALPHA"]=="ELIGIBLE" else None,"research_only":True,"execution_permission":False,"source_diagnostics":bound.get("diagnostics",{}),"nav_break":nav_break,"source_mode":source_mode,"eligible_evidence_count":len(result["rows"]),"policy_mc_candidates":policy_mc_candidates,**result}

def config():
    owner=str(UUID(os.environ["CRO_COUNTERFACTUAL_OWNER_UID"]))
    try:model=resolve_model("SHADOW")
    except ValueError:raise ValueError("POLICY_NOT_APPROVED") from None
    cost=int(os.environ["AGENT_SHADOW_COST_BPS"]);cash=int(os.environ["AGENT_SHADOW_CASH_ANNUAL_BPS"])
    if model not in MODELS or not 0<=cost<=1000 or not -1000<=cash<=1000:raise ValueError("POLICY_NOT_APPROVED")
    return owner,model,cost,cash

def valid_selection(x,rows):
    if not isinstance(x,dict) or set(x)!={"contract","focus_ids","decision_draft","scenario_draft"} or x["contract"]!="CRO_EVIDENCE_SELECTION_V120":return False
    ids=x["focus_ids"];groups={r[0]:r[1] for r in rows}
    return isinstance(ids,list) and len(ids)==min(3,len(set(groups.values()))) and all(isinstance(i,str) and i in groups for i in ids) and len({groups[i] for i in ids})==len(ids) and x["decision_draft"] in ("REVIEW_ONLY","DEFER","NO_ACTION") and x["scenario_draft"] in ("NONE","FIXED_TARGET")

def single_write(client,table,record):
    saved=client.table(table).insert(record).execute().data
    if not isinstance(saved,list) or len(saved)!=1 or any(saved[0].get(k)!=v for k,v in record.items()):raise RuntimeError("WRITE_UNCONFIRMED")
    return saved[0]

def finish(client,owner,run,status,reason,**extra):
    r=client.table("agent_shadow_run_v183").update({"status":status,"reason":reason,**extra}).eq("owner_id",owner).eq("run_id",run).in_("status",["READY","CALLING"]).execute().data
    if not isinstance(r,list) or len(r)!=1:raise RuntimeError("FINISH_UNCONFIRMED")

def read_portfolio(client):
    row=client.table("portfolio_db").select("*").eq("id",1).single().execute().data
    if not isinstance(row,dict):raise ValueError("PORTFOLIO_UNAVAILABLE")
    return row

def generate(client,row,owner,model,cost,cash,now):
    import requests
    try:
        ctx=build_context(row,now)
    except ShadowSkip as exc:
        print("SHADOW_"+str(exc));return
    from agent_research_telemetry_v1861 import write_health
    write_health(ctx,"ELIGIBLE")
    ctx["policy"]={"version":POLICY,"cost_bps":cost,"cash_annual_bps":cash}
    existing=client.table("agent_shadow_run_v183").select("run_id,status").eq("owner_id",owner).eq("nav_date",ctx["nav_date"]).limit(2).execute().data
    if existing:
        if len(existing)==1 and existing[0].get("status")=="PASS":
            print("SHADOW_ALREADY_COMPLETED");return
        raise RuntimeError("EXISTING_RUN_REQUIRES_REVIEW")
    run=str(uuid4())
    single_write(client,"agent_shadow_run_v183",{"run_id":run,"owner_id":owner,"nav_date":ctx["nav_date"],"source_hash":digest(ctx),"policy_version":POLICY,"model":model,"context":ctx})
    key=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    try:
        r=requests.post(os.environ["SUPABASE_URL"].rstrip("/")+"/functions/v1/agent-gemini-v1805",headers={"Authorization":"Bearer "+key,"apikey":key},json={"action":"shadow_generate","owner_id":owner,"run_id":run,"model":model,"unified":True,"rows":ctx["rows"]},timeout=240)
    except requests.RequestException:
        finish(client,owner,run,"UNCONFIRMED","PROVIDER_OR_NETWORK_UNCONFIRMED");raise RuntimeError("NO_RETRY")
    if not r.ok:
        finish(client,owner,run,"FAIL","PROXY_HTTP_"+str(r.status_code));raise RuntimeError("NO_RETRY")
    try:
        out=r.json();sel=json.loads(out["candidates"][0]["content"]["parts"][0]["text"]);aid=str(UUID(out["audit_request_id"]))
        if not valid_selection(sel,ctx["rows"]):raise ValueError("CONTRACT")
        binding=client.table("agent_shadow_run_v183").select("audit_request_id,status").eq("owner_id",owner).eq("run_id",run).single().execute().data
        if binding.get("audit_request_id")!=aid or binding.get("status")!="CALLING":raise ValueError("BINDING")
        audit=client.table("agent_inference_audit_v1812").select("result").eq("owner_id",owner).eq("request_id",aid).single().execute().data
        if audit.get("result")!="PASS":raise ValueError("AUDIT")
    except Exception:
        finish(client,owner,run,"UNCONFIRMED","RESPONSE_OR_AUDIT_UNCONFIRMED");raise RuntimeError("NO_RETRY")
    # Re-read and revalidate before registration; never use updated/future data.
    import update_stock_meta as q
    fresh=read_portfolio(client)
    after=build_context(fresh,datetime.now(timezone.utc));after["policy"]=ctx["policy"]
    if digest(after)!=digest(ctx):
        finish(client,owner,run,"FAIL","SOURCE_CHANGED");raise RuntimeError("SOURCE_CHANGED")
    if sel["scenario_draft"]=="FIXED_TARGET":
        spec={"assets":ctx["assets"],"cost_bps":cost,"cash_annual_bps":cash,"anchor_policy":"RECORDED_ANCHOR_REBASE_V2","rationale":"AI shadow: no trade versus one adjustment to registered fixed weights at verified future anchor; preapproved assumptions; no human decision."}
        single_write(client,"agent_shadow_registry_v187",{"run_id":run,"owner_id":owner,"spec":spec})
    finish(client,owner,run,"PASS","VALID",selection=sel)
    print("SHADOW_WEEKLY_RESEARCH_OK")

def outcomes(client,row,owner,now):
    from publish_cro_counterfactual_v1710 import window,read_anchor,records_for,evaluate
    registry=client.table("agent_shadow_registry_v187").select("run_id,owner_id,registered_at,spec").eq("owner_id",owner).order("registered_at").limit(1000).execute().data
    if not isinstance(registry,list) or len(registry)>=1000:raise RuntimeError("REGISTRY_LIMIT")
    cache={};today=now.astimezone(TAIPEI).date()
    for r in registry:
        run=client.table("agent_shadow_run_v183").select("status").eq("owner_id",owner).eq("run_id",r["run_id"]).single().execute().data
        if run.get("status")!="PASS":continue
        for h in (4,13):
            a,e=window(r["registered_at"],h)
            if today<e+timedelta(days=8):continue
            old=client.table("agent_shadow_outcome_v187").select("run_id").eq("owner_id",owner).eq("run_id",r["run_id"]).eq("horizon_weeks",h).limit(1).execute().data
            if old:continue
            reg={**r,"source_kind":"AI_SHADOW"}
            result=evaluate({"registry":reg,"horizonWeeks":h,"asOf":str(today),"records":records_for(client,a,e,cache),"anchor":read_anchor(row,a),"costEvidence":{"status":"ASSUMED_ONLY_AI_SHADOW","actual_cost_certified":False}})
            if result.get("status") not in ("ARCHIVED_PROXY_RESEARCH_ONLY","UNAVAILABLE"):raise RuntimeError("NONTERMINAL")
            single_write(client,"agent_shadow_outcome_v187",{"run_id":r["run_id"],"owner_id":owner,"horizon_weeks":h,"result":result})
    print("SHADOW_OUTCOME_CHECK_OK")

def dry_run_context(row,now):
    # Never call generate/outcomes or register a run. No provider call or writes.
    ctx=build_context(row,now,dry_run=True)
    gate=nav_gate(datetime.fromisoformat(ctx["nav_date"]).date(),now)
    from agent_research_telemetry_v1861 import write_health
    write_health(ctx,gate)
    target=os.environ.get("AGENT_DECISION_PACKET_FILE")
    if target:
        from agent_evidence_decision_quality_v198 import packet
        p=packet(ctx)
        if p is not None:Path(target).write_text(json.dumps(p,allow_nan=False),encoding="utf-8")
    print("SHADOW_DRY_RUN_PASS "+gate+" RESEARCH_ONLY NO_MODEL_CALL NO_WRITE")

SAFE_BLOCKS={"FUTURE_NAV","SATURDAY_NAV_REQUIRED","ANCHOR_UNVERIFIED",
             "WEIGHT_INPUT","NAV_IDENTITY","WEIGHT_ROUNDING","VERIFIED_WEEK_PAIR_REQUIRED",
             "INVALID_RESEARCH_RF","CRO_CONTEXT_INVALID","POLICY_NOT_APPROVED",
             "WORKER_CREDENTIAL_REQUIRED","PORTFOLIO_SCOPE","OWNER_MISMATCH"}
SAFE_FAILURES={"PORTFOLIO_UNAVAILABLE","EXISTING_RUN_REQUIRES_REVIEW","NO_RETRY",
               "WRITE_UNCONFIRMED","FINISH_UNCONFIRMED","SOURCE_CHANGED","REGISTRY_LIMIT","NONTERMINAL"}

def failure_code(exc):
    # Do not emit exception messages, private metrics, request bodies or credentials.
    reason=exc.args[0] if len(exc.args)==1 and isinstance(exc.args[0],str) else None
    if isinstance(exc,ValueError) and reason in SAFE_BLOCKS:return "SHADOW_BLOCKED_"+reason
    if isinstance(exc,RuntimeError) and reason in SAFE_FAILURES:return "SHADOW_FAILED_"+reason
    if isinstance(exc,ShadowSkip):return "SHADOW_FAILED_POST_START_ELIGIBILITY"
    return "SHADOW_FAILED_UNCLASSIFIED"

def main():
    if os.environ.get("AGENT_SHADOW_ENABLED")!="true":print("SHADOW_DISABLED");return
    owner,model,cost,cash=config()
    if not os.environ.get("SUPABASE_SERVICE_ROLE_KEY"):raise ValueError("WORKER_CREDENTIAL_REQUIRED")
    os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    if q.SUPABASE_TABLE!="portfolio_db" or int(q.PORTFOLIO_ROW_ID)!=1:raise ValueError("PORTFOLIO_SCOPE")
    client=q.connect_supabase();row=read_portfolio(client)
    # If the portfolio row has an explicit owner, enforce it; otherwise use the existing configured single-owner private row.
    if row.get("user_id") is not None and str(row["user_id"])!=owner:raise ValueError("OWNER_MISMATCH")
    now=datetime.now(timezone.utc)
    if os.environ.get("AGENT_SHADOW_DRY_RUN")=="true":
        dry_run_context(row,now);return
    outcomes(client,row,owner,now)
    generate(client,row,owner,model,cost,cash,now)

if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(failure_code(exc)+": inspect private registry; no automatic retry")
        raise SystemExit(1)
