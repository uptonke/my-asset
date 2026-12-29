"""Coordinate a CIO and CRO on one point-in-time synthetic research snapshot."""
from copy import deepcopy
from dataclasses import dataclass
import math
import re

from .provider_contract import ContractError
from .safe_function_calling import Policy, ReplayContext, check_resources, digest, require
from .single_research_agent import _check_capture, _prepare_plan, build_planner_request, run_research

VERSION = "AOS_DUAL_RESEARCH_V1"
ROLE_TOOLS = {
    "CIO": ("get_portfolio_snapshot", "analyze_performance", "compare_allocations"),
    "CRO": ("get_portfolio_snapshot", "estimate_risk", "check_policy"),
}


@dataclass(frozen=True)
class RoleReplay:
    """One caller-supplied planner capture and an independently pinned digest."""

    policy: Policy
    required_evidence: tuple
    provider: str
    capture: dict
    capture_sha256: str


def _role_inputs(mission_id, role, context, replay):
    require(type(replay) is RoleReplay and type(replay.policy) is Policy, "DUAL_ROLE")
    require(set(replay.policy.approved_names) <= set(ROLE_TOOLS[role]), "DUAL_ROLE_SCOPE")
    kwargs = dict(context=context, policy=replay.policy,
                  required_evidence=replay.required_evidence, provider=replay.provider)
    request = build_planner_request(mission_id, **kwargs)
    if role == "CRO":
        require(any(tool == "estimate_risk" for tool, _ in replay.required_evidence),
                "DUAL_ROLE_SCOPE")
    _check_capture(replay.capture, replay.capture_sha256)
    return request, kwargs


def _evidence_by_metric(report):
    return {(item["tool"], item["row"]["id"]): item["row"] for item in report["evidence"]}


def run_dual_research(mission_id, *, context, budget, cio, cro):
    """Replay two independent plans sequentially with disjoint budget allocations.

    The caller fixes each role's evidence and limits. Both reports must complete
    before evidence is published, and any shared rows must agree in full.
    """
    require(type(mission_id) is str and re.fullmatch(r"fixture-[a-z0-9-]{1,20}", mission_id)
            and type(context) is ReplayContext and type(budget) is Policy, "DUAL_MISSION")
    replays = {"CIO": deepcopy(cio), "CRO": deepcopy(cro)}
    inputs = {}
    for role, replay in replays.items():
        role_id = f"{mission_id}-{role.lower()}"
        inputs[role] = _role_inputs(role_id, role, context, replay)
        require(set(replay.policy.approved_names) <= set(budget.approved_names), "DUAL_BUDGET_SCOPE")

    policies = [replay.policy for replay in replays.values()]
    reserved = {
        "calls": sum(p.max_calls for p in policies),
        "rows": sum(p.max_rows for p in policies),
        "worker_ms_reserved": sum(p.max_worker_ms for p in policies),
        "manifest_bytes_reserved": sum(p.max_manifest_bytes_total for p in policies),
        "provider_usd_micros": 0,
    }
    check_resources(reserved, budget)

    reports = {}
    for role, (request, _) in inputs.items():
        replay = replays[role]
        receipts = []
        try:
            _, reason = _prepare_plan(request, replay.capture, replay.capture_sha256,
                                      context, replay.policy, replay.required_evidence, receipts)
        except ContractError:
            reason = "PLANNER_REJECTED"
        reports[role] = {"status": "ABSTAIN", "reason": reason, "planner_receipts": receipts,
                         "resources_reserved": None, "evidence": []}
    if any(r["reason"] for r in reports.values()):
        for r in reports.values():
            r["reason"] = r["reason"] or "PEER_PLAN_REJECTED"
            r["report_sha256"] = digest(r)
    else:
        for role, (_, kwargs) in inputs.items():
            replay = replays[role]
            reports[role] = run_research(f"{mission_id}-{role.lower()}", **kwargs,
                                         captures=(replay.capture,),
                                         expected_capture_sha256=(replay.capture_sha256,))

    complete = all(r["status"] == "COMPLETE_SYNTHETIC_RESEARCH" for r in reports.values())
    reason = None if complete else "ROLE_INCOMPLETE"
    if complete:
        left, right = (_evidence_by_metric(reports[role]) for role in ("CIO", "CRO"))
        if any(left[key] != right[key] for key in left.keys() & right.keys()):
            complete, reason = False, "SHARED_EVIDENCE_CONFLICT"

    report = {
        "version": VERSION,
        "mode": "SYNTHETIC_ONLY",
        "mission_id": mission_id,
        "manifest_sha256": context.expected_sha256,
        "anchor_date": context.anchor_date,
        "decision_at": context.decision_at,
        "status": "COMPLETE_SYNTHETIC_RESEARCH" if complete else "ABSTAIN",
        "reason": reason,
        "reserved_limits": reserved,
        "roles": {
            role: {
                "status": result["status"], "reason": result["reason"],
                "report_sha256": result["report_sha256"],
                "planner_receipts": result["planner_receipts"],
                "resources_reserved": result["resources_reserved"],
                "evidence": result["evidence"] if complete else [],
            }
            for role, result in reports.items()
        },
        "actual_provider_calls": 0,
        "actual_provider_spend_usd_micros": 0,
        "research_only": True,
        "source_verified": False,
        "execution_permission": False,
    }
    report["report_sha256"] = digest(report)
    return report


def cio_holdings(rows):
    total = math.fsum(row["market_value_twd"] for row in rows)
    weights = {row["ticker"]: row["market_value_twd"] / total for row in rows}
    currency_twd = {c: math.fsum(r["market_value_twd"] for r in rows if r["currency"] == c)
                    for c in sorted({r["currency"] for r in rows})}
    return dict(total_twd=total, weights=weights, currency_twd=currency_twd,
                currency_weights={c: v / total for c, v in currency_twd.items()})


def cro_holdings(rows):
    ranked = sorted(rows, key=lambda r: (-r["market_value_twd"], r["ticker"]))
    values = [r["market_value_twd"] for r in ranked]
    total = math.fsum(values)
    hhi = math.fsum((v / total) ** 2 for v in values)
    return dict(largest=ranked[0]["ticker"], top_three=math.fsum(values[:3]) / total,
                hhi=hhi, effective_count=1 / hhi,
                loss_twd_1pct={r["ticker"]: r["market_value_twd"] / 100 for r in ranked})


def cio_close(rows):
    pnl = {code: p.closing_value - p.opening_value + sum(flow for _, flow in p.trades)
           for code, p in rows.items()}
    return dict(pnl=pnl, total=sum(pnl.values()))


def cro_close(rows):
    value = sum(p.closing_value for p in rows.values())
    loss = sum(min(0, p.closing_value + sum(f for _, f in p.trades) - p.opening_value)
               for p in rows.values())
    return dict(value=value, loss=loss, shock=value / 100)
