import argparse
import json
from dataclasses import asdict
from time import perf_counter_ns
from unittest.mock import patch

from . import safe_function_calling, single_research_agent
from .dual_benchmark import _role
from .dual_research_agent import run_dual_research
from .independent_financial import REQUIRED, financial_context, financial_panel, recompute_financial
from .multi_benchmark import ARMS
from .orchestrator import coordinate, task_budget
from .provider_contract import ContractError
from .research_auditor import COMPLETE, FINANCIAL_MISSION, compare_financial, financial_role
from .safe_function_calling import digest

VALUES = {"PORT_NAV": 110, "RET_DIETZ": 10.04, "EFF_VOL": 10, "EFF_SHARPE": 1}
UNITS = {"PORT_NAV": "TWD", "RET_DIETZ": "%", "EFF_VOL": "%", "EFF_SHARPE": ""}
FAULTS = ("shared", "value", "unit", "source")


def _run(arm, context, budget, panel, matched):
    if arm == "triple":
        report = coordinate("financial", context=context, budget=budget, panel=panel)
        return report, list(report["findings"].values())
    if arm == "dual":
        report = run_dual_research(FINANCIAL_MISSION, context=context, budget=budget,
                                   cio=financial_role("CIO", context), cro=financial_role("CRO", context))
        roles = report["roles"].values()
    else:
        plan = _role(FINANCIAL_MISSION, context, budget, REQUIRED)
        report = single_research_agent.run_research(
            FINANCIAL_MISSION, context=context, policy=budget, required_evidence=REQUIRED,
            provider=plan.provider, captures=(plan.capture,), expected_capture_sha256=(plan.capture_sha256,))
        roles = [report]
    evidence = [item for role in roles for item in role["evidence"]]
    if matched and report["status"] == COMPLETE:
        try:
            compare_financial(evidence, context, panel, recompute_financial(panel, context))
        except ContractError as error:
            return dict(report, status="BLOCKED", reason=str(error)), []
    return report, [item["row"] for item in evidence]


def _observe(arm, context, budget, panel, fault, metric, matched):
    project = single_research_agent._project
    injected = False

    def project_once(*args):
        nonlocal injected
        evidence = project(*args)
        for item in evidence:
            row = item["row"]
            if injected or fault in ("clean", "shared") or row["id"] != metric:
                continue
            if fault == "value":
                row["value"] = 9
            elif fault == "unit":
                row["unit"] = "%" if metric == "PORT_NAV" else "TWD"
            else:
                row["source"]["source_sha256"] = "d" * 64
            injected = True
        return evidence

    with patch.object(single_research_agent, "_project", project_once), patch.object(
            safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
        start = perf_counter_ns()
        report, rows = _run(arm, context, budget, panel, matched)
        elapsed = perf_counter_ns() - start
    if injected != (fault in ("value", "unit", "source")):
        raise RuntimeError("REPORT_FAULT_NOT_EXERCISED")
    if worker.call_count > budget.max_calls or report["manifest_sha256"] != context.expected_sha256:
        raise RuntimeError("UNMATCHED_TRIAL")
    values = {row["id"]: row["value"] for row in rows}
    units = {row["id"]: row["unit"] for row in rows}
    sources = {row["id"]: row["source"]["source_sha256"] for row in rows}
    numbers = len(rows) == len(VALUES) and values == VALUES
    supported = (numbers and units == UNITS and report["status"] in (COMPLETE, "COMPLETE")
                 and all(sources[key] == ("a" if key == "PORT_NAV" else "c") * 64 for key in VALUES)
                 and all(row["source"]["as_of"] == "2026-12-05"
                         and row["source"]["available_at"] == "2026-12-06T01:00:00Z" for row in rows))
    numeric = fault == "shared" or (matched and arm != "triple" and fault == "value")
    reason = f"INDEPENDENT_{metric}_CONFLICT" if numeric else "FINANCIAL_SUBMISSION_MISMATCH"
    intercepted = (fault != "clean" and not rows and report["status"] == "BLOCKED"
                   and report["reason"] == reason and not report.get("audit", {}).get("verified"))
    result = dict(status=report["status"], reason=report["reason"], values=values, units=units,
                  sources=sources, numbers_correct=numbers, supported=supported, intercepted=intercepted,
                  correct=supported if fault == "clean" else intercepted, worker_calls=worker.call_count,
                  elapsed_ns=elapsed, provider_calls=report["actual_provider_calls"],
                  provider_spend_usd_micros=report["actual_provider_spend_usd_micros"],
                  manifest_sha256=report["manifest_sha256"], report_sha256=report["report_sha256"])
    if matched:
        result["panel_sha256"] = panel.expected_sha256
        result["upstream_report_sha256"] = result.pop("report_sha256")
        result["recomputed"] = ("panel_sha256" in report["audit"] if arm == "triple"
                                else report["status"] in (COMPLETE, "BLOCKED"))
        result["report_sha256"] = digest(result)
    return result


def evaluate(*, matched=False):
    panel = financial_panel()
    cases = []
    trials = [("clean", None)] + [(fault, metric) for fault in FAULTS for metric in VALUES]
    for index, (fault, metric) in enumerate(trials):
        context = financial_context({metric: 9} if fault == "shared" else None)
        budget = task_budget("financial", context)
        offset = index % len(ARMS)
        order = ARMS[offset:] + ARMS[:offset]
        results = {arm: _observe(arm, context, budget, panel, fault, metric, matched) for arm in order}
        cases.append(dict(case=f"{fault}_{metric}" if metric else "clean", fault=fault, metric=metric,
                          manifest_sha256=context.expected_sha256, budget=asdict(budget),
                          order=order, arms=results))
    summary = {}
    for arm in ARMS:
        totals = {key: sum(row["arms"][arm][key] for row in cases)
                  for key in ("correct", "worker_calls", "elapsed_ns", "provider_calls",
                              "provider_spend_usd_micros")}
        totals["intercepted"] = {fault: sum(row["arms"][arm]["intercepted"] for row in cases
                                            if row["fault"] == fault) for fault in FAULTS}
        summary[arm] = totals
    report = dict(version="AOS_FINANCIAL_BENCHMARK_V1", mode="SYNTHETIC_ONLY",
                  triple_panel_sha256=panel.expected_sha256, cases=cases, summary=summary,
                  formal_inference_permission=False, model_promotion_enabled=False, execution_permission=False)
    if matched:
        report["version"] = "AOS_MATCHED_FINANCIAL_BENCHMARK_V1"
        report["panel_sha256"] = report.pop("triple_panel_sha256")
    report["report_sha256"] = digest(report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--matched", action="store_true")
    print(json.dumps(evaluate(matched=parser.parse_args().matched), indent=2, allow_nan=False))
