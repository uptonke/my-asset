"""AOS 0.3.0–0.3.1: restricted DAG plan and offline admission.

No scheduler, executor, LLM, generated code, interpolation or runtime state.
Plan acceptance is not permission to execute or proof of evidence completeness.
"""
import re
from .provider_contract import parse_json
from .safe_function_calling import (Policy, ReplayContext, require, exact, digest,
                                    validate_call, resources, check_resources)

VERSION = "AOS_DYNAMIC_PLAN_V030"
VALIDATOR_VERSION = "AOS_PLAN_VALIDATOR_V031"
STEP_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")


def validate_plan(raw_plan, *, context, policy, required_evidence):
    """Validate literal arguments and deterministic topological order.

    required_evidence is a nonempty trusted tuple of (tool, metric_id) pairs.
    Every step must request explicit metrics and require every requested metric
    to reach CANDIDATE_ONLY; partial outputs are never completion evidence.
    """
    require(type(context) is ReplayContext and type(policy) is Policy, "PLAN_CONTEXT")
    require(type(required_evidence) is tuple and 1 <= len(required_evidence) <= 320
            and all(type(p) is tuple and len(p) == 2 and all(type(v) is str for v in p)
                    for p in required_evidence), "PLAN_REQUIRED_EVIDENCE")
    require(len(set(required_evidence)) == len(required_evidence), "PLAN_REQUIRED_EVIDENCE")
    p = parse_json(raw_plan)
    require(exact(p, "version plan_id steps completion") and p["version"] == VERSION
            and type(p["plan_id"]) is str and STEP_ID.fullmatch(p["plan_id"])
            and p["completion"] == "ALL_STEPS_ALL_METRICS_CANDIDATE", "PLAN_SCHEMA")
    steps = p["steps"]
    require(type(steps) is list and 1 <= len(steps) <= 32, "PLAN_STEPS")
    by_id, pairs, signatures = {}, set(), set()
    for s in steps:
        require(exact(s, "id tool arguments depends_on")
                and type(s["id"]) is str and STEP_ID.fullmatch(s["id"])
                and s["id"] not in by_id and type(s["depends_on"]) is list
                and len(s["depends_on"]) <= 31
                and all(type(d) is str and STEP_ID.fullmatch(d) for d in s["depends_on"])
                and len(set(s["depends_on"])) == len(s["depends_on"]), "PLAN_STEP")
        validate_call(s["tool"], s["arguments"], context, policy)
        signature = (s["tool"], tuple(sorted(s["arguments"]["metric_ids"])))
        require(signature not in signatures, "PLAN_REDUNDANT_STEP")
        signatures.add(signature)
        by_id[s["id"]] = s
        pairs.update((s["tool"], mid) for mid in s["arguments"]["metric_ids"])
    require(set(required_evidence) <= pairs, "PLAN_EVIDENCE_MISSING")
    for s in steps:
        require(s["id"] not in s["depends_on"] and all(d in by_id for d in s["depends_on"]),
                "PLAN_DEPENDENCY")
    # Deterministic Kahn traversal; order independent of input order.
    pending = set(by_id)
    order = []
    while pending:
        ready = sorted(i for i in pending if all(d in order for d in by_id[i]["depends_on"]))
        require(bool(ready), "PLAN_CYCLE")
        order.extend(ready)
        pending.difference_update(ready)
    reservation = resources(steps, context)
    check_resources(reservation, policy)
    # Bind trusted policy and context as well as the plan for the future executor.
    policy_record = {"approved_names": list(policy.approved_names), "max_calls": policy.max_calls,
                     "max_rows": policy.max_rows, "max_worker_ms": policy.max_worker_ms,
                     "max_manifest_bytes_total": policy.max_manifest_bytes_total,
                     "max_provider_usd_micros": policy.max_provider_usd_micros}
    binding = {"plan_sha256": digest(p), "policy": policy_record,
               "manifest_sha256": context.expected_sha256,
               "owner_scope": context.expected_owner_scope, "anchor_date": context.anchor_date,
               "decision_at": context.decision_at, "now": context.now,
               "required_evidence": [list(v) for v in required_evidence]}
    return {"version": VALIDATOR_VERSION, "mode": "SYNTHETIC_ONLY",
            "status": "PLAN_VALIDATED_OFFLINE", "plan": p, "plan_sha256": binding["plan_sha256"],
            "admission_sha256": digest(binding), "order": order, "resources_reserved_estimate": reservation,
            "completion_satisfied": False, "source_verified": False,
            "provider_permission": False, "execution_permission": False,
            "ledger_write_permission": False, "model_promotion_enabled": False}
