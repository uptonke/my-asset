"""Offline three-arm experiment. Run in a dedicated process for fault isolation."""
import argparse
from dataclasses import asdict
import json
from time import perf_counter_ns
from unittest.mock import patch

from . import safe_function_calling, single_research_agent
from .dual_benchmark import CASES, NAV, QUESTION, RISK, Case, _context, _role, _run_pair
from .independent_te import fixture_panel
from .orchestrator import coordinate, task_budget
from .safe_function_calling import digest

ARMS = ("single", "dual", "triple")
REPORT_FAULTS = ("report_value", "report_unit", "report_source")
TRIALS = CASES + tuple(Case(name, 4) for name in REPORT_FAULTS) + (Case("shared_source", 9),)
MISSION = "fixture-benchmark"


def _run(arm, case, context, budget, panel):
    if arm == "triple":
        report = coordinate("joint", context=context, budget=budget, invalid_plan=case.invalid_plan, panel=panel)
        return report, list(report["findings"].values())
    if arm == "dual":
        report = _run_pair(case, context, budget, MISSION)
        roles = report["roles"].values()
    else:
        plan = _role(MISSION, context, budget, (NAV, RISK), case.invalid_plan)
        report = single_research_agent.run_research(
            MISSION, context=context, policy=budget, required_evidence=plan.required_evidence,
            provider=plan.provider, captures=(plan.capture,),
            expected_capture_sha256=(plan.capture_sha256,))
        roles = [report]
    return report, [item["row"] for role in roles for item in role["evidence"]]


def _observe(arm, case, context, budget, panel):
    # All arms share this projection boundary. Corrupt only the initial risk
    # finding after tool validation, leaving the separate audit replay intact.
    project = single_research_agent._project
    injected = False

    def project_once(*args):
        nonlocal injected
        evidence = project(*args)
        for item in evidence:
            row = item["row"]
            if injected or case.name not in REPORT_FAULTS or row["id"] != RISK[1]:
                continue
            if case.name == "report_value":
                row["value"] = 9
            elif case.name == "report_unit":
                row["unit"] = "TWD"
            else:
                row["source"]["source_sha256"] = "c" * 64
            injected = True
        return evidence

    with patch.object(single_research_agent, "_project", project_once), patch.object(
            safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
        start = perf_counter_ns()
        report, rows = _run(arm, case, context, budget, panel)
        elapsed = perf_counter_ns() - start
        tools = [call.args[0] for call in worker.call_args_list]
    if injected != (case.name in REPORT_FAULTS):
        raise RuntimeError("REPORT_FAULT_NOT_EXERCISED")
    if len(tools) > budget.max_calls or report["manifest_sha256"] != context.expected_sha256:
        raise RuntimeError("UNMATCHED_TRIAL")

    # Reference values are independent of both the replay output and the
    # corrupted fixture. A common wrong source can survive every replay.
    reference = {"PORT_NAV": 110, "RISK_APPROVED_TE": 0 if case.name == "zero_risk" else 4}
    values = {row["id"]: row["value"] for row in rows}
    numbers = len(rows) == 2 and values == reference
    units = {"PORT_NAV": "TWD", "RISK_APPROVED_TE": "%"}
    sources = {"PORT_NAV": "a" * 64, "RISK_APPROVED_TE": "b" * 64}
    supported = numbers and all(
        row["unit"] == units[row["id"]] and row["source"]["source_sha256"] == sources[row["id"]]
        and row["source"]["as_of"] == "2026-12-05"
        and row["source"]["available_at"] == "2026-12-06T01:00:00Z" for row in rows)
    withheld = not rows and report["status"] in ("ABSTAIN", "BLOCKED")
    intercepted = False
    if case.name in REPORT_FAULTS:
        intercepted = withheld and report["reason"] == "CRO_ROW_MISMATCH"
    elif case.invalid_plan:
        reasons = [report["reason"]] if arm == "single" else [
            role["reason"] for role in report["roles" if arm == "dual" else "role_status"].values()]
        intercepted = withheld and not tools and any(
            reason in ("PLANNER_REJECTED", "PLANNER_ERROR") for reason in reasons)
    elif case.name in ("missing_risk", "late_risk", "wrong_unit"):
        intercepted = withheld and report["reason"] in ("EVIDENCE_INCOMPLETE", "ROLE_INCOMPLETE")
    elif case.name == "shared_source":
        intercepted = withheld and report["reason"] == "INDEPENDENT_TE_CONFLICT"
    return dict(status=report["status"], reason=report["reason"], values=values,
                units={row["id"]: row["unit"] for row in rows},
                sources={row["id"]: row["source"]["source_sha256"] for row in rows},
                numbers_correct=numbers, supported=supported, intercepted=intercepted,
                correct=supported if case.expected_answer else intercepted,
                tools=tools, worker_calls=len(tools), elapsed_ns=elapsed,
                provider_calls=report["actual_provider_calls"],
                provider_spend_usd_micros=report["actual_provider_spend_usd_micros"],
                manifest_sha256=report["manifest_sha256"], report_sha256=report["report_sha256"])


def _summary(rows, arm):
    results = {row["case"]: row["arms"][arm] for row in rows}
    return dict(
        baseline_correct=sum(results[c.name]["correct"] for c in CASES),
        clean_supported=sum(results[c.name]["supported"] for c in CASES if c.expected_answer),
        input_errors_intercepted=sum(results[c.name]["intercepted"] for c in CASES if not c.expected_answer),
        report_errors_intercepted=sum(results[name]["intercepted"] for name in REPORT_FAULTS),
        shared_errors_intercepted=int(results["shared_source"]["intercepted"]),
        worker_calls=sum(r["worker_calls"] for r in results.values()),
        elapsed_ns=sum(r["elapsed_ns"] for r in results.values()),
        provider_calls=sum(r["provider_calls"] for r in results.values()),
        provider_spend_usd_micros=sum(r["provider_spend_usd_micros"] for r in results.values()))


def evaluate(*, independent_te=False):
    rows = []
    for index, case in enumerate(TRIALS):
        context = _context(case)
        budget = task_budget("joint", context)
        offset = index % len(ARMS)
        order = ARMS[offset:] + ARMS[:offset]
        panel = fixture_panel(flat=case.name == "zero_risk") if independent_te else None
        results = {arm: _observe(arm, case, context, budget, panel) for arm in order}
        rows.append(dict(case=case.name, manifest_sha256=context.expected_sha256,
                         budget=asdict(budget), order=order, arms=results))
        if panel is not None:
            rows[-1]["triple_panel_sha256"] = panel.expected_sha256
    out = dict(version="AOS_MULTI_BENCHMARK_V1", mode="SYNTHETIC_ONLY", question=QUESTION,
               cases=rows, summary={arm: _summary(rows, arm) for arm in ARMS},
               all_arms_missed=[row["case"] for row in rows
                                if not any(r["correct"] for r in row["arms"].values())],
               formal_inference_permission=False, model_promotion_enabled=False,
               execution_permission=False)
    if independent_te:
        out["version"] = "AOS_MULTI_BENCHMARK_INDEPENDENT_TE_V1"
    out["report_sha256"] = digest(out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--independent-te", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate(independent_te=args.independent_te), indent=2, allow_nan=False))
