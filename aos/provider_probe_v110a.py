"""V110a manually gated single public planner probe, no production caller.

The code is a transport candidate, not authority to spend. Trusted local
operator must separately approve exact request, price assumptions and scope.
No arbitrary prompts, private source, real tool execution, retries or CLI.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import stat
import time

from .provider_contract import ContractError, MAX_JSON_BYTES, parse_json, validate_request
from .external_adapters import build_payload, normalize_response
from .single_research_agent import build_planner_request
from .dynamic_plan import validate_plan
from .safe_function_calling import Policy, ReplayContext, digest, require, instant, uint

VERSION = "AOS_PUBLIC_PROVIDER_PROBE_V110A"
ENDPOINTS = {"openai": ("api.openai.com", "/v1/responses"),
             "anthropic": ("api.anthropic.com", "/v1/messages")}
MAX_OUTPUT_TOKENS = 512
TIMEOUT_SECONDS = 15
NAV = "get_portfolio_snapshot"
REQUIRED = ((NAV, "PORT_NAV"),)
MISSION = "fixture-public-probe"
SHA = re.compile(r"[a-f0-9]{64}")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
ROOT = Path(__file__).resolve().parents[1]


def _now():
    return datetime.now(timezone.utc)


def _fixed_context():
    # No caller-provided facts, dates, account identity or arbitrary messages.
    m = {"version":"AOS_SYNTHETIC_MANIFEST_V021","mode":"SYNTHETIC_ONLY",
         "owner_scope":"fixture-public-probe","anchor":"2026-12-05",
         "captured_at":"2026-12-10T00:00:00Z",
         "registry":{"PORT_NAV":{"id":"PORT_NAV","value":110,"unit":"TWD"}},
         "provenance":{"PORT_NAV":{"as_of":"2026-12-05","generated_at":"2026-12-06T00:00:00Z",
                                  "source_version":"RECORDED_AUTOMATED_RECONCILED","source_sha256":"a"*64}},
         "available_at":{"PORT_NAV":"2026-12-06T01:00:00Z"}}
    raw = json.dumps(m,separators=(",",":"))
    c = ReplayContext(raw,sha256(raw.encode()).hexdigest(),m["owner_scope"],m["anchor"],
                      "2026-12-11T00:00:00Z","2026-12-11T01:00:00Z")
    return c, Policy((NAV,),1,1,10000,c.manifest_bytes)


def prepare_probe(provider, model):
    """Inert public planner request and exact serialized request-body digest."""
    require(type(provider) is str and provider in ENDPOINTS
            and type(model) is str and MODEL.fullmatch(model)
            and not model.lower().startswith(("sk-", "key-", "token-", "synthetic-")),
            "PROBE_MODEL")
    c,p = _fixed_context()
    request = build_planner_request(MISSION,context=c,policy=p,required_evidence=REQUIRED,
                                    provider=provider)
    request["model"]["id"] = model
    request["max_output_tokens"] = MAX_OUTPUT_TOKENS
    validate_request(request)
    payload = build_payload(request,provider)
    wire = json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":"),
                      allow_nan=False).encode("utf-8")
    require(len(wire)<=16384,"PROBE_PAYLOAD_SIZE")
    return {"request":request,"request_sha256":digest(request),
            "payload_sha256":sha256(wire).hexdigest(),"wire":wire}


@dataclass(frozen=True)
class Approval:
    """Trusted operator attestation, NOT authenticated owner approval or invoice.

    Input bound and rates are independently reviewed assumptions, not provider
    guarantees. Rates are integer USD micros per million tokens; input rate
    must cover every applicable input/cache category. No default price/model.
    """
    provider: str
    model: str
    request_sha256: str
    payload_sha256: str
    rate_card_sha256: str
    expires_at: str
    input_tokens_upper_bound: int
    input_rate_usd_micros_per_million: int
    output_rate_usd_micros_per_million: int
    max_cost_usd_micros: int
    approved: bool = False


def _authorize(a, prepared, provider, model, now, enabled):
    require(enabled is True and type(a) is Approval and a.approved is True,"PROBE_DISABLED")
    require(a.provider==provider and a.model==model
            and a.request_sha256==prepared["request_sha256"]
            and a.payload_sha256==prepared["payload_sha256"]
            and type(a.rate_card_sha256) is str and SHA.fullmatch(a.rate_card_sha256),
            "PROBE_APPROVAL_BINDING")
    expiry=instant(a.expires_at)
    require(now < expiry <= now+timedelta(days=1),"PROBE_APPROVAL_EXPIRY")
    require(uint(a.input_tokens_upper_bound,32768) and a.input_tokens_upper_bound>0
            and uint(a.input_rate_usd_micros_per_million,10**10) and a.input_rate_usd_micros_per_million>0
            and uint(a.output_rate_usd_micros_per_million,10**10) and a.output_rate_usd_micros_per_million>0
            and uint(a.max_cost_usd_micros,100000) and a.max_cost_usd_micros>0,
            "PROBE_BUDGET")
    # Round UP to a whole USD micro, include every allowed output token.
    amount=(a.input_tokens_upper_bound*a.input_rate_usd_micros_per_million
            +MAX_OUTPUT_TOKENS*a.output_rate_usd_micros_per_million+999999)//1000000
    require(0<amount<=a.max_cost_usd_micros,"PROBE_BUDGET")
    return amount


def _directory(path):
    # Trusted local POSIX directory, not a multi-tenant or remote service.
    p=Path(path).absolute()
    require(os.name=="posix" and p.is_dir() and not p.is_symlink()
            and not p.resolve().is_relative_to(ROOT),"PROBE_PRIVATE_DIRECTORY")
    try:
        fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    except OSError:
        raise ContractError("PROBE_PRIVATE_DIRECTORY") from None
    s=os.fstat(fd)
    if s.st_uid!=os.geteuid() or stat.S_IMODE(s.st_mode)&0o077:
        os.close(fd)
        raise ContractError("PROBE_PRIVATE_DIRECTORY")
    return fd


def _write_once(fd, name, record):
    # Exclusive claim before network. A failed/partial write is not reusable.
    try:
        handle=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(handle,"w",encoding="utf-8") as f:
            json.dump(record,f,sort_keys=True,separators=(",",":"),allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.fsync(fd)
    except OSError:
        raise ContractError("PROBE_RECORD_EXISTS_OR_UNAVAILABLE") from None


def _send(provider, wire, key):
    """Fixed direct TLS endpoint. No redirects/proxies/retries/tool execution."""
    host,path=ENDPOINTS[provider]
    headers={"Content-Type":"application/json","Accept":"application/json","Accept-Encoding":"identity"}
    if provider=="openai":
        headers["Authorization"]="Bearer "+key
    else:
        headers["x-api-key"]=key
        headers["anthropic-version"]="2023-06-01"
    tls=ssl.create_default_context()
    # Avoid accidental TLS session-key logging via SSLKEYLOGFILE.
    tls.keylog_filename=None
    conn=http.client.HTTPSConnection(host,timeout=TIMEOUT_SECONDS,context=tls)
    try:
        conn.request("POST",path,body=wire,headers=headers)
        response=conn.getresponse()
        if response.getheader("Content-Encoding") not in (None,"identity"):
            raise ContractError("PROBE_ENCODING")
        body=response.read(MAX_JSON_BYTES+1)
        require(len(body)<=MAX_JSON_BYTES,"PROBE_RESPONSE_SIZE")
        return response.status,body.decode("utf-8")
    finally:
        conn.close()


def _observe(prepared, provider, model, status, raw, approval, elapsed):
    request=prepared["request"]
    rid=None
    if status==200:
        body=parse_json(raw)
        require(type(body) is dict,"PROBE_RESPONSE")
        rid=body.get("id")
    # Direct TLS exchange supplies body ID. Not independent provider readback.
    out=normalize_response(request,provider,status,raw,expected_response_id=rid,latency_ms=elapsed)
    usage=out["usage"]
    matched=out["served_model"]==request["model"]
    plan_sha=None
    reason="PROVIDER_"+out["status"]
    if out["status"]=="OK":
        if not matched:
            reason="MODEL_MISMATCH"
        elif usage["input_tokens"] is None or usage["output_tokens"] is None:
            reason="ACCOUNTING_UNKNOWN"
        elif (usage["input_tokens"]>approval.input_tokens_upper_bound
              or usage["output_tokens"]>MAX_OUTPUT_TOKENS):
            reason="ACCOUNTING_LIMIT_EXCEEDED"
        else:
            c,p=_fixed_context()
            try:
                admission=validate_plan(json.dumps(out["output"]["value"]),context=c,policy=p,
                                        required_evidence=REQUIRED)
                plan_sha=admission["plan_sha256"]
                reason="PUBLIC_PLAN_VALIDATED"
            except ContractError:
                reason="PLAN_REJECTED"
    return {"status":reason,"provider_status":out["status"],"model_matched":matched,
            "usage":usage,"plan_sha256":plan_sha,"http_status":status,"latency_ms":elapsed}


def run_probe(provider, model, *, approval=None, enabled=False, receipt_dir=None, api_key=None):
    """Single manually admitted attempt per private receipt directory.

    No retry even on a timeout, invalid output or unknown billing. The durable
    claim never releases its assumed reservation. New directories, processes
    with other credentials and outside callers are NOT a global budget system.
    """
    prepared=prepare_probe(provider,model)
    now=_now()
    amount=_authorize(approval,prepared,provider,model,now,enabled)
    require(type(api_key) is str and 1<=len(api_key)<=512
            and all(33<=ord(x)<=126 for x in api_key)
            and api_key.encode("ascii") not in prepared["wire"],"PROBE_KEY")
    require(receipt_dir is not None,"PROBE_PRIVATE_DIRECTORY")
    fd=_directory(receipt_dir)
    try:
        require(not os.listdir(fd),"PROBE_RECORD_EXISTS_OR_UNAVAILABLE")
        claim={"version":VERSION,"mode":"PUBLIC_SYNTHETIC_INPUT_ONLY","provider":provider,
               "request_sha256":prepared["request_sha256"],"payload_sha256":prepared["payload_sha256"],
               "approval_sha256":digest(asdict(approval)),"claimed_at":now.isoformat(),
               "reserved_assumed_usd_micros":amount,"billing_settled":False}
        _write_once(fd,"claim.json",claim)
        result={"status":"TRANSPORT_UNCERTAIN","provider_status":None,"model_matched":False,
                "usage":dict.fromkeys(("input_tokens","output_tokens","reasoning_tokens",
                                       "cached_input_tokens","total_tokens")),
                "plan_sha256":None,"http_status":None,"latency_ms":None}
        attempted=False
        if _now()>=instant(approval.expires_at):
            result["status"]="APPROVAL_EXPIRED_AFTER_CLAIM"
        else:
            attempted=True
            start=time.monotonic_ns()
            try:
                status,raw=_send(provider,prepared["wire"],api_key)
                elapsed=(time.monotonic_ns()-start)//1000000
                try:
                    result=_observe(prepared,provider,model,status,raw,approval,elapsed)
                except Exception:
                    result.update(status="RESPONSE_BLOCKED",http_status=status,latency_ms=elapsed)
            except Exception:
                # No raw errors, headers, request body or credential retained.
                result["latency_ms"]=(time.monotonic_ns()-start)//1000000
        report={"version":VERSION,"mode":"PUBLIC_SYNTHETIC_INPUT_ONLY",
                "claim_sha256":digest(claim),**result,"network_attempted":attempted,
                "actual_billed_usd_micros":None,"billing_settled":False,
                "reserved_assumed_usd_micros":amount,"retry_authorized":False,
                "source_verified":False,"owner_authenticated":False,
                "private_data_authorized":False,"production_authorized":False,
                "execution_permission":False,"ledger_write_permission":False,
                "model_promotion_enabled":False}
        report["report_sha256"]=digest(report)
        _write_once(fd,"result.json",report)
        return report
    finally:
        os.close(fd)
