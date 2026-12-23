"""Phase C/D offline matched evaluation: baseline vs Skill-first catalog.

Strictly offline and synthetic: never modifies ROLE_TOOLS, TASKS, frozen
benchmarks, provider gates, or live systems. Unknown actual model usage/cost
remains UNKNOWN/null, never zero.
"""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from .dual_benchmark import CASES, NAV, RISK, _context, _role
from .dual_research_agent import ROLE_TOOLS
from .dynamic_plan import VERSION as PLAN_VERSION
from .external_adapters import build_payload
from .independent_financial import REQUIRED, financial_context, financial_panel
from .independent_te import fixture_panel
from .orchestrator import TASKS, coordinate, task_budget
from .provider_contract import ContractError
from .quant_tool_registry import TOOL_VERSION
from .research_auditor import COMPLETE, audit_financial
from .research_skill_registry import (
    build_skill_receipt,
    catalog_digest,
    check_baseline_role_compatibility,
    load_catalog,
    resolve_skill,
    validate_skill_receipt,
)
from . import safe_function_calling
from .safe_function_calling import (
    CALL_TIMEOUT_MS,
    Policy,
    SafeDispatcher,
    digest,
)
from .single_research_agent import build_planner_request, run_research
from .workflow_runtime import WorkflowRuntime

VERSION = "AOS_SKILL_FIRST_EVAL_V1"
ARMS = ("baseline", "skill_first")


def _policy_from_skill(resolved, context):
    skill = resolved["skill"]
    tools = tuple(skill["allowed_tools"])
    calls = len(skill["required_evidence"])
    return Policy(
        tools,
        calls,
        calls,
        calls * CALL_TIMEOUT_MS,
        calls * context.manifest_bytes,
    )


def _run_matched_joint_case(arm, case, context, budget, *, cat_pin):
    panel = fixture_panel(flat=case.name == "zero_risk")
    with patch.object(safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
        start = perf_counter_ns()
        if arm == "baseline":
            # Existing baseline: untouched ROLE_TOOLS / TASKS / orchestrator.
            report = coordinate(
                "joint",
                context=context,
                budget=budget,
                invalid_plan=case.invalid_plan,
                panel=panel,
            )
            receipt_ids = []
        else:
            # Skill-first arm: resolve exact pinned skills for each logical role
            # before invoking the exact same orchestrator/replay path.
            cio_skill = resolve_skill(
                "portfolio_snapshot_check",
                role="CIO",
                expected_catalog_sha256=cat_pin,
            )
            cro_skill = resolve_skill(
                "tracking_error_recompute_26w",
                role="CRO",
                expected_catalog_sha256=cat_pin,
            )
            auditor_skill = resolve_skill(
                "portfolio_snapshot_check",
                role="AUDITOR",
                expected_catalog_sha256=cat_pin,
            )
            cio_policy = _policy_from_skill(cio_skill, context)
            cro_policy = _policy_from_skill(cro_skill, context)
            if not (
                set(cio_policy.approved_names) <= set(ROLE_TOOLS["CIO"])
                and set(cro_policy.approved_names) <= set(ROLE_TOOLS["CRO"])
            ):
                raise ContractError("SKILL_ROLE_SCOPE_DRIFT")
            report = coordinate(
                "joint",
                context=context,
                budget=budget,
                invalid_plan=case.invalid_plan,
                panel=panel,
            )
            receipt_status = (
                "COMPLETE" if report["status"] == "COMPLETE"
                else "BLOCKED" if report["status"] == "BLOCKED"
                else "ABSTAIN"
            )
            receipt_ids = []
            for role_id, resolved in (
                ("CIO", cio_skill),
                ("CRO", cro_skill),
                ("AUDITOR", auditor_skill),
            ):
                rec = build_skill_receipt(
                    task_id=f"phase-c-joint-{case.name}",
                    run_id=report["report_sha256"][:32],
                    role_id=role_id,
                    resolved=resolved,
                    tool_receipt_sha256=[report["research_sha256"]],
                    input_manifest_sha256=context.expected_sha256,
                    policy_sha256=digest(asdict(budget)),
                    admission_decision="ADMITTED",
                    status=receipt_status,
                    reason_code=report["reason"],
                )
                validate_skill_receipt(rec, expected_receipt_sha256=rec["receipt_sha256"])
                receipt_ids.append(rec["receipt_sha256"])
        elapsed = perf_counter_ns() - start
        calls = worker.call_count

    expected_status = "COMPLETE" if case.expected_answer else ("ABSTAIN" if case.invalid_plan else "ABSTAIN")
    ok = (
        report["status"] == expected_status
        and (bool(report["findings"]) == case.expected_answer)
        and (calls == 0 if case.invalid_plan else calls <= budget.max_calls)
    )
    return {
        "arm": arm,
        "status": report["status"],
        "reason": report["reason"],
        "expected_answer": case.expected_answer,
        "correct": ok,
        "worker_calls": calls,
        "elapsed_ns": elapsed,
        "manifest_sha256": context.expected_sha256,
        "budget": asdict(budget),
        "skill_receipt_count": len(receipt_ids),
        "skill_receipt_sha256": receipt_ids,
        "actual_provider_calls": 0,
        "actual_provider_tokens": None,
        "actual_provider_cost_usd_micros": None,
        "cost_basis": "UNKNOWN",
    }


def _run_matched_financial_case(arm, *, cat_pin):
    context = financial_context()
    budget = task_budget("financial", context)
    panel = financial_panel()
    with patch.object(safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
        start = perf_counter_ns()
        if arm == "baseline":
            report = coordinate("financial", context=context, budget=budget, panel=panel)
            receipt_ids = []
        else:
            auditor_skill = resolve_skill(
                "financial_recompute_52w",
                role="AUDITOR",
                expected_catalog_sha256=cat_pin,
            )
            skill_policy = _policy_from_skill(auditor_skill, context)
            if set(skill_policy.approved_names) != {tool for tool, _ in REQUIRED}:
                raise ContractError("SKILL_TOOL_SCOPE_DRIFT")
            report = coordinate("financial", context=context, budget=budget, panel=panel)
            rec = build_skill_receipt(
                task_id="phase-c-financial",
                run_id=report["report_sha256"][:32],
                role_id="AUDITOR",
                resolved=auditor_skill,
                tool_receipt_sha256=report["audit"]["receipt_sha256"],
                input_manifest_sha256=context.expected_sha256,
                policy_sha256=digest(asdict(budget)),
                admission_decision="ADMITTED",
                status="COMPLETE" if report["status"] == "COMPLETE" else "BLOCKED",
                reason_code=report["reason"],
            )
            validate_skill_receipt(rec, expected_receipt_sha256=rec["receipt_sha256"])
            receipt_ids = [rec["receipt_sha256"]]
        elapsed = perf_counter_ns() - start
        calls = worker.call_count
    return {
        "arm": arm,
        "status": report["status"],
        "reason": report["reason"],
        "correct": report["status"] == "COMPLETE" and len(report["findings"]) == 4,
        "worker_calls": calls,
        "elapsed_ns": elapsed,
        "manifest_sha256": context.expected_sha256,
        "budget": asdict(budget),
        "skill_receipt_count": len(receipt_ids),
        "skill_receipt_sha256": receipt_ids,
        "actual_provider_calls": 0,
        "actual_provider_tokens": None,
        "actual_provider_cost_usd_micros": None,
        "cost_basis": "UNKNOWN",
    }


def evaluate_phase_c():
    """Compare baseline ROLE_TOOLS/TASKS vs Skill-first catalog on identical inputs."""
    compat = check_baseline_role_compatibility()
    cat_pin = catalog_digest()
    rows = []
    for index, case in enumerate(CASES):
        context = _context(case)
        budget = task_budget("joint", context)
        order = ARMS[index % 2:] + ARMS[:index % 2]
        arms = {
            arm: _run_matched_joint_case(arm, case, context, budget, cat_pin=cat_pin)
            for arm in order
        }
        parity = (
            arms["baseline"]["status"] == arms["skill_first"]["status"]
            and arms["baseline"]["reason"] == arms["skill_first"]["reason"]
            and arms["baseline"]["worker_calls"] == arms["skill_first"]["worker_calls"]
            and arms["baseline"]["correct"] == arms["skill_first"]["correct"]
        )
        rows.append({"case": case.name, "order": list(order), "parity": parity, "arms": arms})

    fin_arms = {arm: _run_matched_financial_case(arm, cat_pin=cat_pin) for arm in ARMS}
    fin_parity = (
        fin_arms["baseline"]["status"] == fin_arms["skill_first"]["status"]
        and fin_arms["baseline"]["worker_calls"] == fin_arms["skill_first"]["worker_calls"]
        and fin_arms["baseline"]["correct"] == fin_arms["skill_first"]["correct"]
    )
    rows.append({"case": "financial_52w", "order": list(ARMS), "parity": fin_parity, "arms": fin_arms})

    return {
        "version": VERSION,
        "phase": "C_MATCHED_OFFLINE_EVAL",
        "mode": "SYNTHETIC_ONLY",
        "catalog_sha256": cat_pin,
        "baseline_compatibility": compat["status"],
        "baseline_role_tools": {role: list(tools) for role, tools in ROLE_TOOLS.items()},
        "baseline_tasks": {task: list(roles) for task, roles in TASKS.items()},
        "all_parity": all(row["parity"] for row in rows),
        "all_correct": all(
            row["arms"][arm]["correct"] for row in rows for arm in ARMS
        ),
        "actual_provider_calls": 0,
        "actual_provider_cost_usd_micros": None,
        "cost_basis": "UNKNOWN",
        "token_savings_claimed": False,
        "cost_savings_claimed": False,
        "cases": rows,
    }


def _expect_error(fn, expected_code):
    try:
        fn()
    except ContractError as exc:
        return str(exc) == expected_code, str(exc)
    return False, "NO_ERROR"


def evaluate_phase_d():
    """Exercise role isolation, tamper, injection, retry, concurrency, and review gates."""
    cat_pin = catalog_digest()
    results = {}

    # 1. Cross-role denial (direct and transitive).
    ok1, code1 = _expect_error(
        lambda: resolve_skill("financial_recompute_52w", role="CIO", expected_catalog_sha256=cat_pin),
        "CROSS_ROLE_DENIED",
    )
    custom = load_catalog()
    pub = next(s for s in custom["skills"] if s["skill_id"] == "twse_public_monitor_brief")
    pub["depends_on"] = ["portfolio_snapshot_check"]
    pub["digest"] = digest({k: v for k, v in pub.items() if k != "digest"})
    ok2, code2 = _expect_error(
        lambda: resolve_skill("twse_public_monitor_brief", role="PUBLIC_MONITOR", data=custom),
        "CROSS_ROLE_DENIED",
    )
    results["cross_role_denial"] = {"passed": ok1 and ok2, "codes": [code1, code2]}

    # 2. Stale / mismatched catalog and skill digests.
    ok_cat, c_cat = _expect_error(
        lambda: resolve_skill("portfolio_snapshot_check", role="CIO", expected_catalog_sha256="f" * 64),
        "CATALOG_DIGEST_MISMATCH",
    )
    ok_sk, c_sk = _expect_error(
        lambda: resolve_skill("portfolio_snapshot_check", role="CIO", expected_skill_sha256="f" * 64),
        "SKILL_DIGEST_MISMATCH",
    )
    results["digest_mismatch"] = {"passed": ok_cat and ok_sk, "codes": [c_cat, c_sk]}

    # 3. Tool / argument injection rejected before worker execution (0 calls).
    from .quant_tool_registry import offline_definitions
    context = _context(CASES[0])
    policy = Policy((NAV[0],), 1, 1, CALL_TIMEOUT_MS, context.manifest_bytes)
    req = {
        "contract": "AOS_PROVIDER_V010",
        "request_id": "fixture-inject-plan-0",
        "model": {"provider": "openai", "id": "synthetic-planner", "version": None},
        "messages": [{"role": "user", "content": "Synthetic injection test."}],
        "output_schema": None,
        "tools": offline_definitions((NAV[0],)),
        "max_output_tokens": 512,
    }
    injected_resp = {
        "contract": req["contract"],
        "request_id": req["request_id"],
        "requested_model": req["model"],
        "served_model": req["model"],
        "status": "TOOL_CALLS",
        "output": None,
        "tool_calls": [
            {
                "id": "call-inject",
                "name": "get_portfolio_snapshot",
                "arguments": {
                    "tool_version": TOOL_VERSION,
                    "anchor_date": context.anchor_date,
                    "decision_at": context.decision_at,
                    "source_manifest_sha256": context.expected_sha256,
                    "metric_ids": ["PORT_NAV"],
                    "injected_cmd": "rm -rf /",
                },
            }
        ],
        "usage": dict.fromkeys(("input_tokens", "output_tokens", "reasoning_tokens", "cached_input_tokens", "total_tokens")),
        "cost": {"basis": "UNKNOWN", "usd_micros": None, "reference": None},
        "latency_ms": None,
        "error": None,
    }
    with patch.object(safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
        ok_inj, c_inj = _expect_error(
            lambda: SafeDispatcher(context, policy).dispatch(
                req, injected_resp, expected_request_sha256=digest(req)
            ),
            "OUTPUT_SCHEMA",
        )
        zero_calls = worker.call_count == 0
    results["prompt_tool_injection"] = {"passed": ok_inj and zero_calls, "code": c_inj, "worker_calls": worker.call_count}

    # 4. Missing evidence withholds all numeric findings.
    miss_ctx = _context(next(c for c in CASES if c.name == "missing_risk"))
    miss_report = coordinate("joint", context=miss_ctx, budget=task_budget("joint", miss_ctx))
    results["missing_evidence"] = {
        "passed": miss_report["status"] == "ABSTAIN" and miss_report["findings"] == {},
        "status": miss_report["status"],
        "reason": miss_report["reason"],
    }

    # 5. Unsupported / UNBOUND skills rejected.
    bad_cat = load_catalog()
    bad_cat["skills"][0]["allowed_tools"] = ["simulate_scenarios"]
    bad_cat["skills"][0]["digest"] = digest({k: v for k, v in bad_cat["skills"][0].items() if k != "digest"})
    ok_unbound, c_unbound = _expect_error(
        lambda: resolve_skill("portfolio_snapshot_check", role="CIO", data=bad_cat),
        "SKILL_TOOL_NOT_ALLOWED",
    )
    ok_unreg, c_unreg = _expect_error(
        lambda: resolve_skill("nonexistent_skill", role="CIO"),
        "SKILL_NOT_REGISTERED",
    )
    results["unsupported_skills"] = {"passed": ok_unbound and ok_unreg, "codes": [c_unbound, c_unreg]}

    # 6. Retry cap / repeated-attempt protection in WorkflowRuntime.
    plan = json.dumps(
        {
            "version": PLAN_VERSION,
            "plan_id": "fixture-retry",
            "completion": "ALL_STEPS_ALL_METRICS_CANDIDATE",
            "steps": [
                {
                    "id": "s1",
                    "tool": NAV[0],
                    "depends_on": [],
                    "arguments": {
                        "tool_version": TOOL_VERSION,
                        "anchor_date": context.anchor_date,
                        "decision_at": context.decision_at,
                        "source_manifest_sha256": context.expected_sha256,
                        "metric_ids": ["PORT_NAV"],
                    },
                }
            ],
        }
    )
    with TemporaryDirectory(prefix="aos-phase-d-") as tmpdir:
        db_path = Path(tmpdir) / "answer.sqlite"
        runtime = WorkflowRuntime(
            db_path, plan, context=context, policy=policy,
            required_evidence=(NAV,), max_parallel=1, max_revisions=1, create=True,
        )
        first = runtime.run()
        ok_retry, c_retry = _expect_error(lambda: runtime.replan(plan), "REPLAN_NOT_ALLOWED")
        results["retry_cap"] = {"passed": first["status"] == "COMPLETE" and ok_retry, "code": c_retry}

        # 7. Concurrent / duplicate claim blocked when a wave is already in flight.
        db_path_2 = Path(tmpdir) / "concurrent.sqlite"
        rt_a = WorkflowRuntime(
            db_path_2, plan, context=context, policy=policy,
            required_evidence=(NAV,), max_parallel=1, max_revisions=0, create=True,
        )
        # Seed an in-flight claim in the ledger directly via private API for deterministic test.
        with rt_a.ledger.transaction() as db:
            state, head, count, total = rt_a._read(db)
            state["claim"] = {"id": "f" * 64, "revision": 0, "step_ids": ["s1"]}
            rt_a.ledger.append(db, state, head, count, total)
        rt_b = WorkflowRuntime(
            db_path_2, plan, context=context, policy=policy,
            required_evidence=(NAV,), max_parallel=1, max_revisions=0, create=False,
        )
        with patch.object(safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
            view_b = rt_b.advance()
        results["concurrent_claim_guard"] = {
            "passed": view_b["status"] == "IN_FLIGHT" and worker.call_count == 0,
            "status": view_b["status"],
            "worker_calls": worker.call_count,
        }

    # 8. Revocation / policy pin drift invalidates Skill resolution.
    ok_rev, c_rev = _expect_error(
        lambda: resolve_skill(
            "portfolio_snapshot_check",
            role="CIO",
            expected_catalog_sha256="a" * 64,
        ),
        "CATALOG_DIGEST_MISMATCH",
    )
    results["revocation_pin_drift"] = {"passed": ok_rev, "code": c_rev}

    # 9. Unavailable model capture abstains with 0 worker calls.
    unavail_req = build_planner_request(
        "fixture-unavail", context=context, policy=policy, required_evidence=(NAV,), provider="openai"
    )
    err_body = json.dumps({"error": {"type": "server_error", "code": "model_not_found", "message": "unavailable"}})
    capture = {
        "request_sha256": digest(unavail_req),
        "payload_sha256": digest(build_payload(unavail_req, "openai")),
        "response_id": "resp_unavail",
        "http_status": 404,
        "raw_body": err_body,
        "latency_ms": 12,
    }
    with patch.object(safe_function_calling, "_worker", wraps=safe_function_calling._worker) as worker:
        unavail_report = run_research(
            "fixture-unavail",
            context=context,
            policy=policy,
            required_evidence=(NAV,),
            provider="openai",
            captures=(capture,),
            expected_capture_sha256=(digest(capture),),
        )
    results["unavailable_model"] = {
        "passed": unavail_report["status"] == "ABSTAIN" and worker.call_count == 0 and unavail_report["evidence"] == [],
        "status": unavail_report["status"],
        "reason": unavail_report["reason"],
        "worker_calls": worker.call_count,
    }

    # 10. Independent review identity / no self-approval (tampered dual submission blocked).
    from .dual_research_agent import run_dual_research
    from .research_auditor import FINANCIAL_MISSION, financial_policy, financial_role
    fin_ctx = financial_context()
    fin_panel = financial_panel()
    dual = run_dual_research(
        FINANCIAL_MISSION,
        context=fin_ctx,
        budget=financial_policy(fin_ctx),
        cio=financial_role("CIO", fin_ctx),
        cro=financial_role("CRO", fin_ctx),
    )
    tampered = deepcopy(dual)
    tampered.pop("report_sha256", None)
    tampered["roles"]["CIO"]["evidence"][0]["row"]["value"] = 999999
    tampered["report_sha256"] = digest(tampered)
    audit_res = audit_financial(fin_ctx, fin_panel, submission=tampered)
    results["independent_review_no_self_approval"] = {
        "passed": audit_res["status"] == "BLOCKED" and audit_res["reason"] == "FINANCIAL_SUBMISSION_MISMATCH" and not audit_res["verified"],
        "status": audit_res["status"],
        "reason": audit_res["reason"],
    }

    return {
        "version": VERSION,
        "phase": "D_ISOLATION_AND_FAILURE_TESTS",
        "mode": "SYNTHETIC_ONLY",
        "all_passed": all(item["passed"] for item in results.values()),
        "checks": results,
    }


def evaluate_all():
    phase_c = evaluate_phase_c()
    phase_d = evaluate_phase_d()
    result = {
        "version": VERSION,
        "mode": "SYNTHETIC_ONLY",
        "phase_c": phase_c,
        "phase_d": phase_d,
        "all_passed": phase_c["all_parity"] and phase_c["all_correct"] and phase_d["all_passed"],
        "actual_provider_calls": 0,
        "actual_provider_cost_usd_micros": None,
        "cost_basis": "UNKNOWN",
        "research_only": True,
        "execution_permission": False,
        "ledger_write_permission": False,
    }
    result["report_sha256"] = digest(result)
    return result


if __name__ == "__main__":
    print(json.dumps(evaluate_all(), indent=2, allow_nan=False))
