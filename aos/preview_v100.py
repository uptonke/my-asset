"""V100 offline preview of fixed public synthetic cases only.

No server, file input, private data, provider transport or frontend deployment.
Render a self-contained static report from an actual V050 local replay.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
from html import escape
import json

from .dynamic_plan import VERSION as PLAN_VERSION
from .external_adapters import build_payload
from .quant_tool_registry import TOOL_VERSION
from .safe_function_calling import Policy, ReplayContext, digest, require
from .single_research_agent import (VERSION as AGENT_VERSION, FIXTURE_MODEL,
                                    build_planner_request, run_research)

VERSION = "AOS_OFFLINE_PREVIEW_V100"
CASES = ("complete", "missing", "conflict", "late", "refusal", "budget")
NAV = "get_portfolio_snapshot"
MISSION = "fixture-preview"


def run_demo(case):
    """No caller-controlled input other than the exact public case label."""
    require(type(case) is str and case in CASES, "PREVIEW_CASE")
    anchor = "2026-12-05"
    manifest = {"version":"AOS_SYNTHETIC_MANIFEST_V021","mode":"SYNTHETIC_ONLY",
                "owner_scope":"fixture-preview","anchor":anchor,
                "captured_at":"2026-12-10T00:00:00Z","registry":{},
                "provenance":{},"available_at":{}}
    facts = {"PORT_NAV":110}
    if case != "missing":
        facts["PORT_CASH"] = 111 if case == "conflict" else 0
    for mid,value in facts.items():
        manifest["registry"][mid] = {"id":mid,"value":value,"unit":"TWD"}
        manifest["provenance"][mid] = {
            "as_of":anchor,"generated_at":"2026-12-06T00:00:00Z",
            "source_version":"RECORDED_AUTOMATED_RECONCILED","source_sha256":"a"*64}
        manifest["available_at"][mid] = "2026-12-06T01:00:00Z"
    if case == "late":
        manifest["available_at"]["PORT_CASH"] = "2026-12-11T00:00:01Z"
    raw = json.dumps(manifest,separators=(",",":"))
    context = ReplayContext(raw,sha256(raw.encode()).hexdigest(),"fixture-preview",anchor,
                            "2026-12-11T00:00:00Z","2026-12-11T01:00:00Z")
    policy = Policy((NAV,),0 if case=="budget" else 1,2,10000,context.manifest_bytes)
    required = ((NAV,"PORT_NAV"),(NAV,"PORT_CASH"))
    request = build_planner_request(MISSION,context=context,policy=policy,
                                     required_evidence=required,provider="openai")
    plan = {"version":PLAN_VERSION,"plan_id":MISSION,
            "completion":"ALL_STEPS_ALL_METRICS_CANDIDATE",
            "steps":[{"id":"capital","tool":NAV,"depends_on":[],
                      "arguments":{"tool_version":TOOL_VERSION,"anchor_date":anchor,
                        "decision_at":context.decision_at,
                        "source_manifest_sha256":context.expected_sha256,
                        "metric_ids":["PORT_NAV","PORT_CASH"]}}]}
    # This wire body is authored public test data, NOT a real LLM response.
    content = [{"type":"output_text","text":json.dumps(plan,separators=(",",":")),
                "annotations":[]}]
    if case == "refusal":
        content = [{"type":"refusal","refusal":"Public synthetic refusal"}]
    body = {"object":"response","id":"resp_preview_fixture","model":FIXTURE_MODEL,
            "status":"completed","error":None,"incomplete_details":None,
            "output":[{"type":"message","role":"assistant","status":"completed",
                       "content":content}],
            "usage":{"input_tokens":20,"output_tokens":10,"total_tokens":30}}
    cap = {"request_sha256":digest(request),
           "payload_sha256":digest(build_payload(request,"openai")),
           "response_id":body["id"],"http_status":200,
           "raw_body":json.dumps(body),"latency_ms":None}
    return run_research(MISSION,context=context,policy=policy,required_evidence=required,
                        provider="openai",captures=(cap,),expected_capture_sha256=(digest(cap),))


def _check(report):
    # Local checksum and scope checks; NOT proof of authentic source.
    r = deepcopy(report)
    expected = r.pop("report_sha256",None)
    require(digest(r)==expected and r["version"]==AGENT_VERSION
            and r["mode"]=="SYNTHETIC_ONLY" and r["research_only"] is True
            and all(r[k] is False for k in (
                "source_verified","owner_authenticated","formal_inference_permission",
                "provider_permission","execution_permission","ledger_write_permission",
                "model_promotion_enabled","local_checkpoint_retained"))
            and type(r["actual_provider_calls"]) is int and r["actual_provider_calls"]==0
            and type(r["actual_provider_spend_usd_micros"]) is int
            and r["actual_provider_spend_usd_micros"]==0
            and r["replay_cost_usd_micros"] is None,"PREVIEW_REPORT_SCOPE")
    require(r["status"] in ("COMPLETE_SYNTHETIC_RESEARCH","ABSTAIN")
            and ((r["status"]=="ABSTAIN" and r["evidence"]==[])
                 or (r["status"]=="COMPLETE_SYNTHETIC_RESEARCH" and bool(r["evidence"])
                     and all(e["row"]["status"]=="CANDIDATE_ONLY" for e in r["evidence"]))),
            "PREVIEW_REPORT_STATUS")


def _text(value):
    return escape("UNKNOWN" if value is None else str(value),quote=True)


def _table(head, rows):
    return ("<div class='table-wrap'><table><thead><tr>"
            +"".join("<th scope='col'>"+_text(c)+"</th>" for c in head)
            +"</tr></thead><tbody>"
            +"".join("<tr>"+"".join("<td>"+_text(c)+"</td>" for c in row)+"</tr>" for row in rows)
            +"</tbody></table></div>")


def _render(case, report):
    """Private renderer of internal demo outputs; no arbitrary report loader."""
    require(case in CASES,"PREVIEW_CASE")
    _check(report)
    r=report
    evidence=[]
    for e in r["evidence"]:
        x=e["row"]
        evidence.append((x["id"],x["value"],x["unit"],x["basis"],x["quality"],
                         x["source"]["as_of"],x["source"]["source_version"],
                         x["source"]["available_at"],e["receipt_sha256"]))
    trace=[(i,step["id"],step["status"],step["reason"],step["receipt_sha256"])
           for i,rev in enumerate(r["revision_history"]) for step in rev["steps"]]
    planners=[(i,p["status"],p["served_model"]["id"] if p["served_model"] else None,
               p["usage"]["total_tokens"],p["cost"]["usd_micros"],p["latency_ms"],
               p["capture_sha256"]) for i,p in enumerate(r["planner_receipts"])]
    reservation=r["resources_reserved"] or {}
    accounting=[("Actual provider calls",r["actual_provider_calls"]),
                ("Actual provider spend (USD micros)",r["actual_provider_spend_usd_micros"]),
                ("Replay cost (USD micros)",r["replay_cost_usd_micros"]),
                ("Replay total tokens",r["replay_usage_totals"]["total_tokens"]),
                ("Reserved tool calls",reservation.get("calls")),
                ("Reserved worker milliseconds (not elapsed time)",reservation.get("worker_ms_reserved")),
                ("Reserved manifest bytes",reservation.get("manifest_bytes_reserved"))]
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AOS 1.0.0 - Offline Research Preview</title>
<style>
:root{color-scheme:light dark;font-family:system-ui,sans-serif;line-height:1.5}
body{max-width:1050px;margin:auto;padding:24px;color:CanvasText;background:Canvas}
h1{font-size:1.8rem;margin:.3em 0}h2{font-size:1.15rem;margin-top:2em}
.notice{border:1px solid GrayText;border-left:4px solid #b8791c;padding:12px 16px;margin:16px 0}
.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{padding:9px;text-align:left;border-bottom:1px solid GrayText;vertical-align:top}
td{overflow-wrap:anywhere;min-width:80px}code{overflow-wrap:anywhere}
small{color:GrayText}footer{border-top:1px solid GrayText;margin-top:32px;padding-top:12px}
</style></head><body>
<small>RESEARCH PREVIEW / PUBLIC SYNTHETIC FIXTURE</small>
<h1>AOS 1.0.0 - Offline Research Preview</h1>
<p class="notice"><strong>SYNTHETIC ONLY.</strong> No real account, live model, source authentication,
statistical inference, trade, ledger write or promotion authority. No production release or deployment is implied.</p>
""" + "<h2>Run summary</h2>" + _table(("Field","Value"),(
        ("Case",case),("Status",r["status"]),("Reason",r["reason"]),
        ("Anchor",r["anchor_date"]),("Decision UTC",r["decision_at"]),
        ("Source verified",False),("Checkpoint retained",False))) + (
        "<h2>Required evidence</h2>" +
        (_table(("Metric","Value","Unit","Basis","Quality","As of","Source version","Available UTC","Receipt SHA-256"),evidence)
         if evidence else "<p>ABSTAIN: no numerical conclusion emitted.</p>") +
        "<h2>Execution trace</h2>" +
        (_table(("Revision","Step","Status","Reason","Receipt SHA-256"),trace)
         if trace else "<p>No executed steps recorded.</p>") +
        "<h2>Planner replay receipts</h2>" +
        (_table(("Index","Status","Fixture model","Tokens","Replay cost (USD micros)","Latency ms","Capture SHA-256"),planners)
         if planners else "<p>No normalized capture.</p>") +
        "<h2>Accounting</h2>"+_table(("Measure","Value"),accounting) +
        "<footer><small>Local report integrity hash (not a signature): </small><code>"+
        _text(r["report_sha256"])+"</code><p><small>Generated only from an isolated public test case. "
        "The temporary execution ledger was removed.</small></p></footer></body></html>\n")


def main():
    parser=argparse.ArgumentParser(description="Run fixed public AOS synthetic preview.")
    parser.add_argument("--case",choices=CASES,default="complete")
    parser.add_argument("--format",choices=("html","json"),default="html")
    opts=parser.parse_args()
    report=run_demo(opts.case)
    _check(report)
    print(_render(opts.case,report) if opts.format=="html" else json.dumps(report,indent=2))


if __name__=="__main__":
    main()
