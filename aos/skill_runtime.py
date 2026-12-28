"""Opt-in Skill-first runtime wrapper emitting verified AOS_SKILL_RECEIPT_V1 sidecars.

Delegates execution to existing canonical modules (`aos.orchestrator.coordinate`
and `aos.public_monitor`) without modifying ROLE_TOOLS, TASKS, frozen benchmarks,
AOS_RUN_EVENT_V1, or live admission controls.
"""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path

from . import public_monitor as monitor
from .orchestrator import TASKS, coordinate
from .public_monitor_reader import inspect_run
from .research_skill_registry import (
    CATALOG_VERSION,
    build_skill_receipt,
    check_baseline_role_compatibility,
    resolve_skill,
    validate_skill_receipt,
)
from .safe_function_calling import SHA, digest, exact, require

BUNDLE_VERSION = "AOS_SKILL_RUNTIME_BUNDLE_V1"
_BUNDLE_FIELDS = (
    "version mode task catalog_version catalog_sha256 report skill_receipts "
    "research_only execution_permission ledger_write_permission "
    "live_call_authorized bundle_sha256"
)


def _is_sha(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def _task_role_skills(task):
    if task == "nav":
        return (("CIO", "portfolio_snapshot_check"), ("AUDITOR", "portfolio_snapshot_check"))
    if task == "risk":
        return (("CRO", "tracking_error_recompute_26w"), ("AUDITOR", "tracking_error_recompute_26w"))
    if task in ("joint", "screen"):
        return (
            ("CIO", "portfolio_snapshot_check"),
            ("CRO", "tracking_error_recompute_26w"),
            ("AUDITOR", "portfolio_snapshot_check"),
        )
    if task == "financial":
        return (("AUDITOR", "financial_recompute_52w"),)
    raise ValueError("TASK_SCOPE")


def _receipt_status(report_status):
    if report_status == "COMPLETE":
        return "COMPLETE"
    if report_status == "BLOCKED":
        return "BLOCKED"
    if report_status in ("ABSTAIN", "NEEDS_REVIEW", "CRITERIA_UNMET"):
        return "ABSTAIN"
    return "FAILED"


def run_skill_task(
    task,
    *,
    context,
    budget,
    expected_catalog_sha256,
    skill_pins=None,
    criteria=None,
    invalid_plan=False,
    panel=None,
):
    """Run an existing orchestrator task behind explicit pinned skill resolution.

    Requires an explicit catalog SHA-256 pin. Refuses any catalog that widens
    existing dual_research_agent.ROLE_TOOLS. Preserves exact orchestrator report
    bytes and attaches an AOS_SKILL_RECEIPT_V1 sidecar per participating role.
    """
    require(type(task) is str and task in TASKS, "TASK_SCOPE")
    require(_is_sha(expected_catalog_sha256), "CATALOG_DIGEST_MISMATCH")
    require(
        skill_pins is None
        or (type(skill_pins) is dict and all(type(k) is str and _is_sha(v) for k, v in skill_pins.items())),
        "SKILL_DIGEST_MISMATCH",
    )

    check_baseline_role_compatibility()
    assignments = _task_role_skills(task)
    resolved_roles = []
    for role_id, skill_id in assignments:
        resolved = resolve_skill(
            skill_id,
            role=role_id,
            expected_catalog_sha256=expected_catalog_sha256,
            expected_skill_sha256=(skill_pins or {}).get(role_id),
        )
        # Ensure caller's admitted Policy covers non-financial task tools.
        if task != "financial":
            require(
                set(resolved["skill"]["allowed_tools"]) <= set(budget.approved_names),
                "SKILL_POLICY_MISMATCH",
            )
        resolved_roles.append((role_id, resolved))

    report = coordinate(
        task,
        context=context,
        budget=budget,
        criteria=criteria,
        invalid_plan=invalid_plan,
        panel=panel,
    )
    policy_sha = digest(asdict(budget))
    rec_status = _receipt_status(report["status"])
    receipts = []
    for role_id, resolved in resolved_roles:
        tool_receipts = (
            list(report["audit"]["receipt_sha256"])
            if task == "financial" and role_id == "AUDITOR" and report["audit"].get("receipt_sha256")
            else [report["research_sha256"]]
        )
        rec = build_skill_receipt(
            task_id=f"aos-skill-{task}",
            run_id=report["report_sha256"][:32],
            role_id=role_id,
            resolved=resolved,
            tool_receipt_sha256=tool_receipts,
            input_manifest_sha256=context.expected_sha256,
            policy_sha256=policy_sha,
            admission_decision="ADMITTED",
            status=rec_status,
            reason_code=report["reason"],
        )
        receipts.append(rec)

    bundle = {
        "version": BUNDLE_VERSION,
        "mode": "SYNTHETIC_ONLY",
        "task": task,
        "catalog_version": CATALOG_VERSION,
        "catalog_sha256": expected_catalog_sha256,
        "report": report,
        "skill_receipts": receipts,
        "research_only": True,
        "execution_permission": False,
        "ledger_write_permission": False,
        "live_call_authorized": False,
    }
    bundle["bundle_sha256"] = digest(bundle)
    return bundle


def verify_skill_bundle(bundle, *, expected_bundle_sha256=None, expected_catalog_sha256=None):
    """Independently verify bundle integrity, non-execution flags, and all skill receipts."""
    require(exact(bundle, _BUNDLE_FIELDS), "BUNDLE_FIELDS")
    require(
        bundle["version"] == BUNDLE_VERSION
        and bundle["catalog_version"] == CATALOG_VERSION
        and bundle["task"] in TASKS
        and bundle["research_only"] is True
        and bundle["execution_permission"] is False
        and bundle["ledger_write_permission"] is False
        and bundle["live_call_authorized"] is False,
        "BUNDLE_AUTHORITY",
    )
    body = {k: v for k, v in bundle.items() if k != "bundle_sha256"}
    actual = bundle["bundle_sha256"]
    require(_is_sha(actual) and digest(body) == actual, "BUNDLE_DIGEST_MISMATCH")
    if expected_bundle_sha256 is not None:
        require(_is_sha(expected_bundle_sha256) and actual == expected_bundle_sha256, "BUNDLE_DIGEST_MISMATCH")
    if expected_catalog_sha256 is not None:
        require(
            _is_sha(expected_catalog_sha256) and bundle["catalog_sha256"] == expected_catalog_sha256,
            "CATALOG_DIGEST_MISMATCH",
        )

    receipts = bundle["skill_receipts"]
    require(type(receipts) is list and bool(receipts), "BUNDLE_RECEIPTS")
    report = bundle["report"]
    require(type(report) is dict and _is_sha(report.get("report_sha256")), "BUNDLE_REPORT_DIGEST_MISMATCH")
    report_body = {k: v for k, v in report.items() if k != "report_sha256"}
    require(digest(report_body) == report["report_sha256"], "BUNDLE_REPORT_DIGEST_MISMATCH")
    expected_status = _receipt_status(report["status"])
    for rec in receipts:
        validate_skill_receipt(rec)
        require(rec["catalog_sha256"] == bundle["catalog_sha256"], "CATALOG_DIGEST_MISMATCH")
        require(rec["run_id"] == report["report_sha256"][:32], "BUNDLE_REPORT_BINDING")
        require(rec["status"] == expected_status, "BUNDLE_STATUS_MISMATCH")
    require(
        [(rec["role_id"], rec["skill_id"]) for rec in receipts] == list(_task_role_skills(bundle["task"])),
        "BUNDLE_RECEIPTS",
    )
    return {
        "status": "VERIFIED",
        "bundle_sha256": actual,
        "receipt_count": len(receipts),
    }


def run_public_monitor_skill(
    root,
    source,
    day,
    *,
    expected_catalog_sha256,
    skill_sha256=None,
    body=None,
    error=None,
    fetch=None,
):
    """Run TWSE public monitor behind pinned `twse_public_monitor_brief` skill."""
    require(_is_sha(expected_catalog_sha256), "CATALOG_DIGEST_MISMATCH")
    resolved = resolve_skill(
        "twse_public_monitor_brief",
        role="PUBLIC_MONITOR",
        expected_catalog_sha256=expected_catalog_sha256,
        expected_skill_sha256=skill_sha256,
    )
    root_path = Path(root)
    if fetch is not None or (body is None and error is None):
        run_dir, events_sha = monitor.fetch_day(root_path, source, day, fetch)
    else:
        run_dir, events_sha = monitor.record(root_path, source, day, body=body, error=error)

    inspection = inspect_run(run_dir, events_sha)
    events = [json.loads(line) for line in (run_dir / "events.jsonl").read_bytes().splitlines()]
    source_event = events[1]
    policy_sha = digest({"source": source, "day": day, "role": "PUBLIC_MONITOR"})
    receipt = build_skill_receipt(
        task_id=f"twse-monitor-{day}",
        run_id=run_dir.name,
        role_id="PUBLIC_MONITOR",
        resolved=resolved,
        tool_receipt_sha256=[events_sha],
        input_manifest_sha256=source_event["response_sha256"] or events_sha,
        policy_sha256=policy_sha,
        admission_decision="ADMITTED",
        status="COMPLETE" if inspection["status"] == "COMPLETED" else "FAILED",
        reason_code=inspection["reason_code"],
    )
    validate_skill_receipt(receipt, expected_receipt_sha256=receipt["receipt_sha256"])
    return {
        "run_dir": run_dir,
        "events_sha256": events_sha,
        "inspection": inspection,
        "skill_receipt": receipt,
    }
