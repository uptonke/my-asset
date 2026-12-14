"""V110b inert Gemini DAG mapping and fixed public gateway response validation.

No HTTP or credential access. An actual gateway response is not authenticated
merely by passing these checks. No private input or live authority.
"""
from copy import deepcopy
import json
import re
from hashlib import sha256
from .provider_contract import VERSION, validate_request, validate_response
from .safe_function_calling import require, digest, exact, uint
from .provider_probe_v110a import _fixed_context, MISSION, REQUIRED, NAV
from .dynamic_plan import validate_plan
from .quant_tool_registry import TOOL_VERSION
from .single_research_agent import _obj, _enum, _array
from scripts.agent_gemini_model_v1862 import MODELS

GATEWAY_VERSION = "AOS_GEMINI_PLANNER_V110B"
MAX_OUTPUT_TOKENS = 512
SHA = re.compile(r"[0-9a-f]{64}")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def build_payload(request):
    """Generic inert structured planner mapping; no tool execution or transport."""
    validate_request(request)
    require(request["model"]["provider"] == "gemini"
            and request["model"]["id"] in MODELS and request["model"]["version"] is None
            and not request["tools"] and request["output_schema"] is not None
            and request["output_schema"]["type"] == "object"
            and [m["role"] for m in request["messages"]] == ["system", "user"],
            "GEMINI_PLANNER_REQUEST")
    return {"systemInstruction":{"parts":[{"text":request["messages"][0]["content"]}]},
            "contents":[{"role":"user","parts":[{"text":request["messages"][1]["content"]}]}],
            "generationConfig":{"candidateCount":1,"maxOutputTokens":request["max_output_tokens"],
                                "responseMimeType":"application/json",
                                "responseJsonSchema":deepcopy(request["output_schema"])}}


def prepare_public(model, *, thinking_low=False):
    c,_ = _fixed_context()
    args = {"tool_version":TOOL_VERSION,"anchor_date":c.anchor_date,"decision_at":c.decision_at,
            "source_manifest_sha256":c.expected_sha256,"metric_ids":["PORT_NAV"]}
    system = "Public synthetic research only. Return the literal JSON DAG. No prose, tools, trading or private data."
    user = "Plan one read-only synthetic NAV evidence request. Use these exact arguments: "+json.dumps(args,separators=(",",":"))+". Plan ID: "+MISSION+". One step, no dependencies."
    schema = _obj({"version":_enum(("AOS_DYNAMIC_PLAN_V030",)),"plan_id":_enum((MISSION,)),
                   "steps":_array(_obj({"id":{"type":"string"},"tool":_enum((NAV,)),
                      "arguments":_obj({k:_array(_enum(v)) if k=="metric_ids" else _enum((v,)) for k,v in args.items()}),
                      "depends_on":_array({"type":"string"})})),
                   "completion":_enum(("ALL_STEPS_ALL_METRICS_CANDIDATE",))})
    request = {"contract":VERSION,"request_id":"fixture-gemini-probe",
               "model":{"provider":"gemini","id":model,"version":None},
               "messages":[{"role":"system","content":system},{"role":"user","content":user}],
               "output_schema":schema,"tools":[],"max_output_tokens":MAX_OUTPUT_TOKENS}
    payload = build_payload(request)
    if thinking_low:
        require(model == "gemini-3.8-flash", "GEMINI_THINKING_MODEL")
        payload["generationConfig"]["thinkingConfig"] = {"thinkingLevel":"LOW"}
    wire = json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return {"request":request,"request_sha256":digest(request),"payload_sha256":sha256(wire.encode()).hexdigest(),"wire":wire}


def validate_public_receipt(model, packet, *, expected_approval_id, expected_served_model,
                            expected_receipt_sha256, expected_input_upper,
                            expected_output_upper, expected_reserved_micros, thinking_low=False):
    """Only completed public plan. Caller independently reads the stored receipt.

    Receipt digest equality is integrity, not proof that readback was performed.
    """
    require(type(expected_served_model) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}",expected_served_model),"GEMINI_SERVED_MODEL")
    require(uint(expected_input_upper,32768) and expected_input_upper>0
            and uint(expected_output_upper,32768) and expected_output_upper>=MAX_OUTPUT_TOKENS
            and uint(expected_reserved_micros,100000) and expected_reserved_micros>0,
            "GEMINI_APPROVED_BUDGET")
    p = prepare_public(model, thinking_low=thinking_low)
    require(exact(packet,"receipt plan") and type(packet["receipt"]) is dict,"GEMINI_GATEWAY_FIELDS")
    r = deepcopy(packet["receipt"])
    h = r.pop("receipt_sha256",None)
    require(type(expected_receipt_sha256) is str and SHA.fullmatch(expected_receipt_sha256)
            and h==expected_receipt_sha256==digest(r),"GEMINI_RECEIPT_HASH")
    require(exact(r,"version mode approval_id model request_sha256 payload_sha256 status usage served_model plan_sha256 network_attempted http_status latency_ms reserved_assumed_usd_micros actual_billed_usd_micros billing_settled source_verified execution_permission ledger_write_permission model_promotion_enabled")
            and r["version"]==GATEWAY_VERSION and r["mode"]=="PUBLIC_SYNTHETIC_ONLY"
            and type(expected_approval_id) is str and UUID.fullmatch(expected_approval_id)
            and r["approval_id"]==expected_approval_id and r["model"]==model
            and r["request_sha256"]==p["request_sha256"] and r["payload_sha256"]==p["payload_sha256"]
            and r["status"]=="PUBLIC_PLAN_VALIDATED" and r["served_model"]==expected_served_model
            and r["network_attempted"] is True and r["http_status"]==200
            and uint(r["reserved_assumed_usd_micros"],100000) and r["reserved_assumed_usd_micros"]==expected_reserved_micros
            and r["actual_billed_usd_micros"] is None
            and all(r[k] is False for k in ("billing_settled","source_verified","execution_permission","ledger_write_permission","model_promotion_enabled")),
            "GEMINI_RECEIPT_BINDING")
    require(r["plan_sha256"]==digest(packet["plan"]),"GEMINI_PLAN_DIGEST")
    u=r["usage"]
    require(exact(u,"input_tokens output_tokens reasoning_tokens cached_input_tokens total_tokens")
            and all(uint(u[k],2147483647) for k in ("input_tokens","output_tokens","reasoning_tokens","total_tokens"))
            and u["input_tokens"]<=expected_input_upper
            and u["output_tokens"]<=MAX_OUTPUT_TOKENS
            and u["output_tokens"]+u["reasoning_tokens"]<=expected_output_upper
            and u["total_tokens"]==u["input_tokens"]+u["output_tokens"]+u["reasoning_tokens"]
            and (u["cached_input_tokens"] is None or uint(u["cached_input_tokens"],u["input_tokens"])),
            "GEMINI_USAGE")
    response={"contract":VERSION,"request_id":p["request"]["request_id"],
              "requested_model":p["request"]["model"],
              "served_model":{"provider":"gemini","id":expected_served_model,"version":None},
              "status":"OK","output":{"kind":"structured","value":deepcopy(packet["plan"])},
              "tool_calls":[],"usage":u,"cost":{"basis":"UNKNOWN","usd_micros":None,"reference":None},
              "latency_ms":r["latency_ms"],"error":None}
    validate_response(p["request"],response)
    c,policy=_fixed_context()
    admission=validate_plan(json.dumps(packet["plan"]),context=c,policy=policy,required_evidence=REQUIRED)
    return {"response":response,"admission":admission,"receipt_sha256":h,
            "receipt_authenticated":False,"source_verified":False,"execution_permission":False}


def validate_bound_public_packet(model, packet, *, expected_evidence, expected_evidence_sha256,
                                 expected_execution_db_sha256, **receipt_expectations):
    """V110B51 packet with independently retrieved sidecar and context.
    Hash equality is integrity, not attestation; no execution authority.
    """
    require(exact(packet,"receipt plan evidence") and type(packet["receipt"]) is dict
            and type(expected_evidence) is dict and packet["evidence"]==expected_evidence,
            "GEMINI_BOUND_PACKET")
    e=deepcopy(expected_evidence)
    h=e.pop("evidence_sha256",None)
    require(exact(e,"version receipt_sha256 review_permit_sha256 project_ref_sha256 execution_db_sha256 credential_version deployment_source_sha256 approved_cap_micros provider_response_id_sha256 service_tier tool_prompt_tokens")
            and e["version"]=="AOS_RECEIPT_EVIDENCE_V110B51"
            and all(type(e[k]) is str and SHA.fullmatch(e[k]) and e[k]!="0"*64
                    for k in ("receipt_sha256","review_permit_sha256","project_ref_sha256","execution_db_sha256","deployment_source_sha256","provider_response_id_sha256"))
            and type(expected_evidence_sha256) is str and SHA.fullmatch(expected_evidence_sha256)
            and h==expected_evidence_sha256==digest(e)
            and e["receipt_sha256"]==packet["receipt"].get("receipt_sha256")
            and e["execution_db_sha256"]==expected_execution_db_sha256
            and type(e["credential_version"]) is str and re.fullmatch(r"[A-Za-z0-9._-]{1,64}",e["credential_version"])
            and uint(e["approved_cap_micros"],100000)
            and e["approved_cap_micros"]>=receipt_expectations["expected_reserved_micros"]
            and e["service_tier"]=="STANDARD" and type(e["tool_prompt_tokens"]) is int and e["tool_prompt_tokens"]==0,
            "GEMINI_BOUND_EVIDENCE")
    result=validate_public_receipt(model,{"receipt":packet["receipt"],"plan":packet["plan"]},
                                  thinking_low=True,**receipt_expectations)
    return {**result,"evidence_sha256":h,"evidence_authenticated":False}
