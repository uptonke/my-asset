"""Offline quality comparison of structured evidence selection, not financial advice or model accuracy."""
import hashlib,json,math,re
from datetime import datetime
from uuid import UUID
VERSION="CRO_DECISION_QUALITY_V198"
STAT_IDS=set("RET_DIETZ RET_MWR EFF_SHARPE EFF_SORTINO EFF_PSR EFF_VOL SPY_ADJ_ALPHA TW50_ADJ_ALPHA RISK_APPROVED_TE RISK_APPROVED_IR XRAY_PC1 CRISIS_CORR DOWNSIDE_BETA TAIL_HES EVT_XI EVT_ES".split())
ID=re.compile(r"^[A-Z0-9_]{1,60}$")
def sha(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def is_id(x):return isinstance(x,str) and ID.fullmatch(x) is not None
def valid_rows(rows):
    return isinstance(rows,list) and 0<len(rows)<=62 and all(isinstance(r,list) and len(r)==5 and is_id(r[0]) and is_id(r[1]) and isinstance(r[2],str) and len(r[2])<=200 and type(r[3]) in (int,float) and math.isfinite(r[3]) and r[4] in ("","%","pp","TWD") for r in rows) and len({r[0] for r in rows})==len(rows)
def packet(ctx):
    if ctx.get("contract")!="CRO_EVIDENCE_SELECTION_V120" or ctx.get("source_mode")!="SAVED_RECEIPTS" or not valid_rows(ctx.get("rows")):return None
    return {"nav_date":ctx["nav_date"],"rows":ctx["rows"],"rule_focus_ids":ctx["rule_focus_ids"],"source_manifest_sha256":ctx["source_manifest_sha256"]}
def gemini_saved(client,owner,p):
    # Existing paid legacy Gemini only. Same source manifest AND exact ordered legacy input.
    # No provider call, no replay of paid inference, no ungrounded challenger comparison.
    try:
        rows=client.table("agent_shadow_run_v183").select("run_id,status,model,context,source_hash,selection,audit_request_id").eq("owner_id",owner).eq("nav_date",p["nav_date"]).limit(2).execute().data
        if not isinstance(rows,list) or len(rows)!=1:return {"status":"NO_SAVED_RUN"}
        r=rows[0];c=r["context"]
        if r["status"]!="PASS":return {"status":"SAVED_RUN_NOT_PASS"}
        if sha(c)!=r["source_hash"] or packet(c)!=p:return {"status":"SOURCE_MISMATCH"}
        from agent_shadow_v18 import valid_selection
        if not valid_selection(r["selection"],p["rows"]):return {"status":"CONTRACT_INVALID"}
        aid=str(UUID(r["audit_request_id"]));rid=str(UUID(r["run_id"]))
        audit=client.table("agent_inference_audit_v1812").select("result").eq("owner_id",owner).eq("request_id",aid).limit(2).execute().data
        if audit!=[{"result":"PASS"}]:return {"status":"AUDIT_UNCONFIRMED"}
        model=r["model"]
        if not isinstance(model,str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,100}",model):return {"status":"CONTRACT_INVALID"}
        return {"status":"MATCHED_LEGACY_INPUT","run_id":rid,"model":model,"audit_request_id":aid,"selection":r["selection"],"source_hash":r["source_hash"]}
    except Exception:return {"status":"READ_UNCONFIRMED"}
def build(detail,identity,p,gemini,commit):
    if not isinstance(detail,dict) or not isinstance(p,dict) or p.get("nav_date")!=detail.get("nav_date") or not valid_rows(p.get("rows")):return None
    if not re.fullmatch(r"[0-9a-f]{64}",str(p.get("source_manifest_sha256"))) or not re.fullmatch(r"[0-9a-f]{40}",str(commit)):return None
    s=detail["selection"];g=s.get("statistical_governance")
    if not isinstance(g,dict) or g.get("version")!="CRO_STATISTICAL_GOVERNANCE_V192":return None
    review=detail["health"]["cro_review_preview"]
    legacy=review["legacy_focus"];new=review["review_focus"]
    if legacy!=p["rule_focus_ids"]:return None
    by={r[0]:r for r in p["rows"]}
    if any(r["id"] not in by or [r["value"],r["unit"]]!=by[r["id"]][3:5] for r in s["legacy_details"]):return None
    if [r["id"] for r in s["review_details"]]!=new:return None
    eligible={r["id"] for r in g["rows"] if r["status"]=="ELIGIBLE_RESEARCH"}
    def score(name,ids,valid,scope):
        blocked=[i for i in ids if i in STAT_IDS and i not in eligible]
        return {"engine":name,"scope":scope,"focus_ids":ids,"contract_valid":valid,"statistical_blocked_ids":blocked,
                "statistical_gate_pass":not blocked,"policy_focus_count":sum(i.startswith(("ALOC_","AUDT_")) for i in ids)}
    scores=[score("RULE_V3",legacy,True,"LEGACY_NATIVE"),score("CRO_V192",new,True,"GOVERNED_NATIVE")]
    if scores[1]["statistical_blocked_ids"]:return None
    pairs=[];ref=set(legacy)
    if gemini["status"]=="MATCHED_LEGACY_INPUT":
        from agent_shadow_v18 import valid_selection
        if not valid_selection(gemini["selection"],p["rows"]):return None
        scores.append(score("GEMINI",gemini["selection"]["focus_ids"],True,"LEGACY_NATIVE"))
        pairs.append({"left":"RULE_V3","right":"GEMINI","basis":"EXACT_LEGACY_INPUT","overlap":len(ref&set(scores[-1]["focus_ids"]))})
    pairs.append({"left":"RULE_V3","right":"CRO_V192","basis":"DIFFERENT_NATIVE_UNIVERSES","overlap":len(ref&set(new))})
    return {"version":VERSION,"nav_date":detail["nav_date"],"run_id":identity["run_id"],"run_attempt":identity["run_attempt"],
            "commit":commit,"input_sha256":sha(p),"input":p,"gemini":gemini,"scores":scores,"pairs":pairs,
            "trial_key":sha({"commit":commit,"input":p,"gemini_run":gemini.get("run_id")}),
            "numeric_claims":"NOT_APPLICABLE_STRUCTURED_IDS","causal_claims":"NOT_APPLICABLE_STRUCTURED_IDS",
            "performance_quality":"NOT_MEASURED","research_only":True,"ranking_permission":False,"execution_permission":False,
            "ledger_write_permission":False,"pit_permission":False}
