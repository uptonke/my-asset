"""AOS V050 single research agent, isolated synthetic capture replay only.

No provider transport, arbitrary callable, production storage or financial
recommendation. The caller fixes the required evidence before planning.
"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re

from .provider_contract import (VERSION as PROVIDER_VERSION, ContractError,
                                parse_json, validate_request, validate_response)
from .external_adapters import (build_payload, OpenAIReplayAdapter,
                                AnthropicReplayAdapter)
from .dynamic_plan import VERSION as PLAN_VERSION, validate_plan
from .quant_tool_registry import TOOL_VERSION, offline_definitions
from .safe_function_calling import (Policy, ReplayContext, digest, exact, require,
                                    validate_call, validate_output, uint)
from .workflow_runtime import WorkflowRuntime, SUCCESS

VERSION = "AOS_SINGLE_AGENT_V050"
MAX_PLAN_TOKENS = 2048
PROVIDERS = {"openai": OpenAIReplayAdapter, "anthropic": AnthropicReplayAdapter}
FIXTURE_MODEL = "synthetic-planner"
USAGE = ("input_tokens", "output_tokens", "reasoning_tokens",
         "cached_input_tokens", "total_tokens")


def _obj(fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def _enum(values):
    return {"type": "string", "enum": list(values)}


def _array(items):
    return {"type": "array", "items": items}


def _arguments(context, ids):
    return {"tool_version": TOOL_VERSION, "anchor_date": context.anchor_date,
            "decision_at": context.decision_at, "source_manifest_sha256": context.expected_sha256,
            "metric_ids": list(ids)}


def _mission(mission_id, context, policy, required_evidence, provider, max_revisions, max_parallel):
    require(type(mission_id) is str and re.fullmatch(r"fixture-[a-z0-9-]{1,24}", mission_id)
            and type(context) is ReplayContext and type(policy) is Policy
            and type(provider) is str and provider in PROVIDERS and uint(max_revisions, 2)
            and type(max_parallel) is int and 1 <= max_parallel <= 4,
            "AGENT_MISSION")
    require(type(required_evidence) is tuple and 1 <= len(required_evidence) <= 50
            and all(type(p) is tuple and len(p) == 2 and all(type(k) is str for k in p)
                    for p in required_evidence)
            and len(set(required_evidence)) == len(required_evidence), "AGENT_EVIDENCE")
    for name, mid in required_evidence:
        validate_call(name, _arguments(context, (mid,)), context, policy)
    return {"mission_id": mission_id, "mode": "SYNTHETIC_ONLY",
            "required_evidence": [list(x) for x in required_evidence],
            "anchor_date": context.anchor_date, "decision_at": context.decision_at,
            "source_manifest_sha256": context.expected_sha256,
            "policy": {"approved_names": list(policy.approved_names),
                       "max_calls": policy.max_calls, "max_rows": policy.max_rows,
                       "max_worker_ms": policy.max_worker_ms,
                       "max_manifest_bytes_total": policy.max_manifest_bytes_total,
                       "max_provider_usd_micros": 0},
            "max_revisions": max_revisions, "max_parallel": max_parallel, "provider": provider}


def revision_context(snapshot):
    """Only prior control state, no raw evidence values or provider prose."""
    require(snapshot["status"] == "INCOMPLETE" and snapshot["completion_satisfied"] is False,
            "AGENT_REPLAN_STATE")
    return {"revision": snapshot["revision"], "admission_sha256": snapshot["admission_sha256"],
            "checkpoint_sha256": snapshot["checkpoint_sha256"],
            "resources_reserved": deepcopy(snapshot["resources_reserved"]),
            "steps": [{"id": sid, "status": snapshot["steps"][sid]["status"],
                       "reason": snapshot["steps"][sid]["reason"]} for sid in snapshot["order"]]}


def build_planner_request(mission_id, *, context, policy, required_evidence,
                          provider, max_revisions=0, max_parallel=1, prior=None):
    """Build an inert, strict V010 request for an offline capture.

    Only exact requested fixture model identity is accepted. Gemini's current
    grouped-selection gateway is not a general planner; do not bypass it.
    """
    m = _mission(mission_id, context, policy, required_evidence, provider, max_revisions, max_parallel)
    definitions = offline_definitions(policy.approved_names)
    metrics = sorted({mid for d in definitions
                      for mid in d["input_schema"]["properties"]["metric_ids"]["items"]["enum"]})
    require(bool(definitions) and bool(metrics), "AGENT_NO_TOOLS")
    if prior is not None:
        require(exact(prior, "revision admission_sha256 checkpoint_sha256 resources_reserved steps")
                and uint(prior["revision"], 1) and prior["revision"] < max_revisions,
                "AGENT_REPLAN_STATE")
        prior = parse_json(json.dumps(prior, allow_nan=False))
    i = 0 if prior is None else prior["revision"] + 1
    strtype = {"type": "string"}
    arguments = _obj({"tool_version": _enum((TOOL_VERSION,)),
                      "anchor_date": _enum((context.anchor_date,)),
                      "decision_at": _enum((context.decision_at,)),
                      "source_manifest_sha256": _enum((context.expected_sha256,)),
                      "metric_ids": _array(_enum(metrics))})
    schema = _obj({"version": _enum((PLAN_VERSION,)),
                   "plan_id": _enum((mission_id,)),
                   "steps": _array(_obj({"id": strtype,
                                         "tool": _enum(policy.approved_names),
                                         "arguments": arguments,
                                         "depends_on": _array(strtype)})),
                   "completion": _enum(("ALL_STEPS_ALL_METRICS_CANDIDATE",))})
    data = {"mission": m, "round": i, "approved_definitions": definitions, "prior": prior}
    request = {"contract": PROVIDER_VERSION, "request_id": f"{mission_id}-plan-{i}",
               "model": {"provider": provider, "id": FIXTURE_MODEL, "version": None},
               "messages": [{"role": "system", "content":
                             "Synthetic replay. Propose a literal research DAG only. "
                             "Preserve required evidence, context and limits. No trade, prose, "
                             "code, arbitrary functions or live calls."},
                            {"role": "user", "content": json.dumps(data, sort_keys=True,
                                                                    separators=(",", ":"))}],
               "output_schema": schema, "tools": [], "max_output_tokens": MAX_PLAN_TOKENS}
    validate_request(request)
    return request


def _check_capture(c, expected):
    require(exact(c, "request_sha256 payload_sha256 response_id http_status raw_body latency_ms")
            and type(c["raw_body"]) is str and len(c["raw_body"]) <= 262144
            and type(c["response_id"]) is str and 0 < len(c["response_id"]) <= 128
            and type(c["http_status"]) is int and 100 <= c["http_status"] <= 599
            and (c["latency_ms"] is None or uint(c["latency_ms"], 2**53-1)),
            "AGENT_CAPTURE")
    require(all(type(c[k]) is str and re.fullmatch(r"[0-9a-f]{64}", c[k])
                for k in ("request_sha256", "payload_sha256")), "AGENT_CAPTURE_BINDING")
    try:
        require(len(c["raw_body"].encode("utf-8")) <= 262144, "AGENT_CAPTURE_SIZE")
        require(type(expected) is str and re.fullmatch(r"[0-9a-f]{64}", expected)
                and digest(c) == expected, "AGENT_CAPTURE_DIGEST")
    except UnicodeError:
        raise ContractError("AGENT_CAPTURE_ENCODING") from None


def _replay(request, c, expected):
    _check_capture(c, expected)
    provider = request["model"]["provider"]
    require(digest(request) == c["request_sha256"]
            and digest(build_payload(request, provider)) == c["payload_sha256"],
            "AGENT_REQUEST_BINDING")
    adapter = PROVIDERS[provider](request, c["http_status"], c["raw_body"],
                                  expected_response_id=c["response_id"],
                                  latency_ms=c["latency_ms"])
    response = adapter.complete(request)
    validate_response(request, response)
    receipt = {"request_sha256": digest(request), "capture_sha256": expected,
               "normalized_response_sha256": digest(response), "status": response["status"],
               "served_model": deepcopy(response["served_model"]),
               "usage": deepcopy(response["usage"]), "cost": deepcopy(response["cost"]),
               "latency_ms": response["latency_ms"], "capture_authenticated": False}
    return response, receipt


def _prepare_plan(request, capture, expected, context, policy, required, receipts):
    """Normalize a capture and admit its plan without starting any worker."""
    response, receipt = _replay(request, capture, expected)
    receipts.append(receipt)
    if response["status"] != "OK":
        return None, "PLANNER_" + response["status"]
    require(response["served_model"] == request["model"], "AGENT_MODEL_MISMATCH")
    n = response["usage"]["output_tokens"]
    require(n is None or n <= MAX_PLAN_TOKENS, "AGENT_OUTPUT_BUDGET")
    plan = json.dumps(response["output"]["value"], allow_nan=False)
    validate_plan(plan, context=context, policy=policy, required_evidence=required)
    return plan, None


def _project(snapshot, revision, required, context):
    """No model-generated numbers or prose. Every emitted row is receipt-bound."""
    require(snapshot["status"] == "COMPLETE" and snapshot["completion_satisfied"] is True
            and snapshot["admission_sha256"] == revision["admission_sha256"]
            and snapshot["steps"] == revision["steps"], "AGENT_COMPLETION")
    found = {}
    for step in revision["plan"]["steps"]:
        record = snapshot["steps"][step["id"]]
        require(record["status"] in SUCCESS, "AGENT_STEP_INCOMPLETE")
        out = validate_output(record["result"], step["tool"], step["arguments"], context)
        require(out["status"] == "CANDIDATE_ONLY"
                and record["receipt"]["result_sha256"] == digest(out), "AGENT_RECEIPT")
        for row in out["rows"]:
            key = (step["tool"], row["id"])
            require(row["status"] == "CANDIDATE_ONLY", "AGENT_ROW_INCOMPLETE")
            if key in found:
                require(found[key]["row"] == row, "AGENT_CONFLICT")
            else:
                found[key] = {"tool": step["tool"], "row": deepcopy(row),
                              "step_id": step["id"],
                              "receipt_sha256": digest(record["receipt"]),
                              "result_sha256": digest(out)}
    require(set(required) <= set(found), "AGENT_REQUIRED_MISSING")
    return [found[key] for key in required]


def run_research(mission_id, *, context, policy, required_evidence, provider,
                 captures, expected_capture_sha256, max_revisions=0, max_parallel=1):
    """One synchronous disposable research session, never a live agent.

    Expected capture hashes are independently supplied by a trusted fixture
    caller. They bind bytes, not authenticated provider origin. Unused
    captures are never interpreted as permission or execution.
    """
    mission = _mission(mission_id, context, policy, required_evidence, provider, max_revisions, max_parallel)
    require(type(captures) is tuple and type(expected_capture_sha256) is tuple
            and len(captures) == len(expected_capture_sha256)
            and 0 <= len(captures) <= 1 + max_revisions
            and type(max_parallel) is int and 1 <= max_parallel <= 4, "AGENT_LIMIT")
    for c, expected in zip(captures, expected_capture_sha256):
        _check_capture(c, expected)
    require(len(set(expected_capture_sha256)) == len(expected_capture_sha256),
            "AGENT_DUPLICATE_CAPTURE")
    captures = deepcopy(captures)
    receipts, rows, history = [], [], []
    attempted = 0
    snapshot = None
    status, reason = "ABSTAIN", "NO_PLANNER_CAPTURE"
    runtime = None
    with TemporaryDirectory(prefix="aos-fixture-") as directory:
        for c, expected in zip(captures, expected_capture_sha256):
            attempted += 1
            prior = None if snapshot is None else revision_context(snapshot)
            try:
                request = build_planner_request(mission_id, context=context, policy=policy,
                          required_evidence=required_evidence, provider=provider,
                          max_revisions=max_revisions, max_parallel=max_parallel, prior=prior)
                plan, reason = _prepare_plan(request, c, expected, context, policy,
                                             required_evidence, receipts)
                if reason:
                    break
            except ContractError:
                reason = "PLANNER_REJECTED"
                break
            try:
                if runtime is None:
                    runtime = WorkflowRuntime(Path(directory)/"answer.sqlite", plan, context=context,
                              policy=policy, required_evidence=required_evidence,
                              max_parallel=max_parallel, max_revisions=max_revisions, create=True)
                else:
                    runtime.replan(plan)
            except ContractError:
                reason = "PLAN_ADMISSION_BLOCKED"
                break
            except Exception:
                snapshot = None
                reason = "RUNTIME_BLOCKED"
                break
            try:
                snapshot = runtime.run()
                revisions = runtime.history()
                history = [{"admission_sha256": r["admission_sha256"], "order": r["order"],
                            "steps": [{"id": sid, "status": r["steps"][sid]["status"],
                                       "reason": r["steps"][sid]["reason"],
                                       "receipt_sha256": digest(r["steps"][sid]["receipt"])
                                       if r["steps"][sid]["receipt"] is not None else None}
                                      for sid in r["order"]]} for r in revisions]
                if snapshot["status"] == "COMPLETE":
                    rows = _project(snapshot, revisions[-1], required_evidence, context)
                    status, reason = "COMPLETE_SYNTHETIC_RESEARCH", None
                    break
                reason = "EVIDENCE_INCOMPLETE"
                if snapshot["status"] != "INCOMPLETE":
                    reason = "RUNTIME_NOT_COMPLETE"
                    break
            except Exception:
                # No partial numerical answer on uncertainty. Do not retry.
                snapshot = None
                rows = []
                reason = "RUNTIME_BLOCKED"
                break
    report = {"version": VERSION, "mode": "SYNTHETIC_ONLY",
              "mission_sha256": digest(mission), "manifest_sha256": context.expected_sha256,
              "anchor_date": context.anchor_date, "decision_at": context.decision_at,
              "status": status, "reason": reason, "evidence": rows,
              "planner_receipts": receipts, "revision_history": history,
              "checkpoint_sha256": None if snapshot is None else snapshot["checkpoint_sha256"],
              "resources_reserved": None if snapshot is None else snapshot["resources_reserved"],
              "capture_slots": len(captures), "captures_consumed": attempted,
              "captures_normalized": len(receipts),
              "replay_usage_totals": {k: sum(r["usage"][k] for r in receipts)
                    if receipts and len(receipts) == attempted and all(r["usage"][k] is not None for r in receipts) else None for k in USAGE},
              "replay_cost_usd_micros": None, "actual_provider_calls": 0,
              "actual_provider_spend_usd_micros": 0,
              "local_checkpoint_retained": False, "research_only": True,
              "source_verified": False, "owner_authenticated": False,
              "formal_inference_permission": False, "provider_permission": False,
              "execution_permission": False, "ledger_write_permission": False,
              "model_promotion_enabled": False}
    report["report_sha256"] = digest(report)
    return report
