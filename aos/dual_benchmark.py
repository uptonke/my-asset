"""Matched synthetic runtime comparison of one planner and CIO/CRO replay."""
from dataclasses import dataclass
from hashlib import sha256
import json

from .dual_research_agent import RoleReplay, run_dual_research
from .dynamic_plan import VERSION as PLAN_VERSION
from .external_adapters import build_payload
from .quant_tool_registry import TOOL_VERSION
from .safe_function_calling import CALL_TIMEOUT_MS, Policy, ReplayContext, digest
from .single_research_agent import build_planner_request, run_research

NAV = ("get_portfolio_snapshot", "PORT_NAV")
RISK = ("estimate_risk", "RISK_APPROVED_TE")
QUESTION = "Report the portfolio NAV in TWD and approved tracking error in percent as of the decision time."
VERSION = "AOS_DUAL_REPLAY_BENCHMARK_V1"


@dataclass(frozen=True)
class Case:
    name: str
    tracking_error: int | None
    unit: str = "%"
    late: bool = False
    invalid_plan: bool = False
    expected_answer: bool = False


CASES = (
    Case("complete", 4, expected_answer=True),
    Case("zero_risk", 0, expected_answer=True),
    Case("missing_risk", None),
    Case("late_risk", 4, late=True),
    Case("wrong_unit", 4, unit="TWD"),
    Case("invalid_plan", 4, invalid_plan=True),
)


def _context(case):
    anchor = "2026-12-05"
    decision = "2026-12-11T00:00:00Z"
    available = "2026-12-06T01:00:00Z"
    nav, risk = NAV[1], RISK[1]
    provenance = {"as_of": anchor, "generated_at": "2026-12-06T00:00:00Z",
                  "source_version": "RECORDED_AUTOMATED_RECONCILED", "source_sha256": "a"*64}
    manifest = {
        "version": "AOS_SYNTHETIC_MANIFEST_V021",
        "mode": "SYNTHETIC_ONLY",
        "owner_scope": "fixture-dual-benchmark",
        "anchor": anchor,
        "captured_at": "2026-12-10T00:00:00Z",
        "registry": {
            nav: {"id": nav, "value": 110, "unit": "TWD"},
            risk: {"id": risk, "value": case.tracking_error, "unit": case.unit},
        },
        "provenance": {nav: provenance, risk: {
            **provenance, "source_version": "ACTIVE_RISK_V43_APPROVED_FULL",
            "source_sha256": "b"*64, "statistical_n": 26}},
        "available_at": {nav: available, risk: "2026-12-12T00:00:00Z" if case.late else available},
    }
    raw = json.dumps(manifest, separators=(",", ":"))
    return ReplayContext(raw, sha256(raw.encode()).hexdigest(), manifest["owner_scope"],
                         anchor, decision, "2026-12-11T01:00:00Z")


def _role(mission, context, policy, required, invalid_plan=False):
    request = build_planner_request(mission, context=context, policy=policy,
                                    required_evidence=required, provider="openai")
    steps = []
    for index, (tool, metric) in enumerate(required):
        steps.append({
            "id": f"evidence-{index}",
            "tool": "unauthorized_tool" if invalid_plan and (tool, metric) == RISK else tool,
            "arguments": {"tool_version": TOOL_VERSION, "anchor_date": context.anchor_date,
                          "decision_at": context.decision_at,
                          "source_manifest_sha256": context.expected_sha256,
                          "metric_ids": [metric]},
            "depends_on": [],
        })
    plan = {"version": PLAN_VERSION, "plan_id": mission, "steps": steps,
            "completion": "ALL_STEPS_ALL_METRICS_CANDIDATE"}
    response_id = "resp_" + request["request_id"]
    usage = 10 * len(required)
    body = {
        "object": "response", "id": response_id, "model": request["model"]["id"],
        "status": "completed", "error": None, "incomplete_details": None,
        "output": [{"type": "message", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": json.dumps(plan), "annotations": []}]}],
        "usage": {"input_tokens": usage, "output_tokens": usage, "total_tokens": 2 * usage},
    }
    capture = {"request_sha256": digest(request), "payload_sha256": digest(build_payload(request, "openai")),
               "response_id": response_id, "http_status": 200, "raw_body": json.dumps(body),
               "latency_ms": None}
    return RoleReplay(policy, required, "openai", capture, digest(capture))


def _score(report, roles, reference):
    rows = [item["row"] for role in roles for item in role["evidence"]]
    values = {row["id"]: {"value": row["value"], "unit": row["unit"]} for row in rows}
    status = report["status"]
    correct = (status == "COMPLETE_SYNTHETIC_RESEARCH"
               and len(rows) == len(reference) and values == reference) if reference else (
                   status == "ABSTAIN" and not rows)
    reserved = 0
    for role in roles:
        resources = role["resources_reserved"]
        if resources is not None:
            reserved += resources["calls"]
        elif not (role["reason"] in ("NO_PLANNER_CAPTURE", "PEER_PLAN_REJECTED")
                  or (role["reason"] or "").startswith("PLANNER_")):
            reserved = None
            break
    usage = [receipt["usage"]["total_tokens"] for role in roles
             for receipt in role["planner_receipts"]]
    return {"status": status, "correct": correct, "values": values,
            "manifest_sha256": report["manifest_sha256"], "tool_calls_reserved": reserved,
            "role_reasons": [role["reason"] for role in roles],
            "synthetic_tokens_reported": sum(usage) if usage and all(x is not None for x in usage) else None,
            "provider_calls": report["actual_provider_calls"],
            "provider_spend_usd_micros": report["actual_provider_spend_usd_micros"],
            "report_sha256": report["report_sha256"]}


def benchmark_pair(case):
    """Return the original, unscored report and its independently built context."""
    context = _context(case)
    budget = Policy((NAV[0], RISK[0]), 2, 2, 2*CALL_TIMEOUT_MS, 2*context.manifest_bytes)
    return context, _run_pair(case, context, budget, "fixture-benchmark")


def benchmark_role(role, context, invalid_plan=False):
    item = {"CIO": NAV, "CRO": RISK}[role]
    policy = Policy((item[0],), 1, 1, CALL_TIMEOUT_MS, context.manifest_bytes)
    return _role(f"fixture-benchmark-{role.lower()}", context, policy, (item,), invalid_plan)


def _run_pair(case, context, budget, mission):
    return run_dual_research(mission, context=context, budget=budget,
                             cio=benchmark_role("CIO", context, case.invalid_plan),
                             cro=benchmark_role("CRO", context, case.invalid_plan))


def evaluate():
    """Run both arms on every predeclared case, retaining all abstentions."""
    rows = []
    for case in CASES:
        context = _context(case)
        budget = Policy((NAV[0], RISK[0]), 2, 2, 2*CALL_TIMEOUT_MS, 2*context.manifest_bytes)
        mission = "fixture-benchmark"
        single = _role(mission, context, budget, (NAV, RISK), case.invalid_plan)
        a = run_research(mission, context=context, policy=budget, required_evidence=single.required_evidence,
                         provider=single.provider, captures=(single.capture,),
                         expected_capture_sha256=(single.capture_sha256,))
        b = _run_pair(case, context, budget, mission)
        reference = {NAV[1]: {"value": 110, "unit": "TWD"},
                     RISK[1]: {"value": case.tracking_error, "unit": "%"}} if case.expected_answer else {}
        rows.append({"case": case.name, "manifest_sha256": context.expected_sha256,
                     "budget": {"calls": budget.max_calls, "rows": budget.max_rows,
                                "worker_ms": budget.max_worker_ms,
                                "manifest_bytes": budget.max_manifest_bytes_total,
                                "provider_usd_micros": budget.max_provider_usd_micros},
                     "expected": "ANSWER" if reference else "ABSTAIN",
                     "single": _score(a, (a,), reference),
                     "dual": _score(b, b["roles"].values(), reference)})
    summary = {}
    for arm in ("single", "dual"):
        summary[arm] = {
            "correct": sum(row[arm]["correct"] for row in rows),
            "answers": sum(row[arm]["status"] == "COMPLETE_SYNTHETIC_RESEARCH" for row in rows),
            "abstentions": sum(row[arm]["status"] == "ABSTAIN" for row in rows),
        }
    out = {"version": VERSION, "mode": "SYNTHETIC_ONLY", "question": QUESTION,
           "cases": rows, "summary": summary, "formal_inference_permission": False}
    out["report_sha256"] = digest(out)
    return out


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, allow_nan=False))
