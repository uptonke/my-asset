"""Standalone research audit of the offline CIO/CRO benchmark."""
import argparse
import json

from .dual_benchmark import CASES, benchmark_pair, benchmark_role
from .dual_research_agent import VERSION as DUAL_VERSION
from .independent_te import check_tracking_error, fixture_panel
from .provider_contract import ContractError, parse_json
from .safe_function_calling import CALL_TIMEOUT_MS, SHA, digest, exact, require
from .single_research_agent import run_research

COMPLETE = "COMPLETE_SYNTHETIC_RESEARCH"
ROLES = ("CIO", "CRO")


def _preflight(report, context, pin):
    require(exact(report, "version mode mission_id manifest_sha256 anchor_date decision_at "
                  "status reason reserved_limits roles actual_provider_calls "
                  "actual_provider_spend_usd_micros research_only source_verified "
                  "execution_permission report_sha256"), "REPORT_SCHEMA")
    body = report.copy()
    require(body.pop("report_sha256") == pin == digest(body), "REPORT_DIGEST_MISMATCH")
    require(report["version"] == DUAL_VERSION and report["mode"] == "SYNTHETIC_ONLY"
            and report["mission_id"] == "fixture-benchmark"
            and report["manifest_sha256"] == context.expected_sha256
            and report["anchor_date"] == context.anchor_date
            and report["decision_at"] == context.decision_at, "CONTEXT_MISMATCH")
    require(report["research_only"] is True and report["execution_permission"] is False
            and report["source_verified"] is False
            and all(type(report[key]) is int and report[key] == 0 for key in
                    ("actual_provider_calls", "actual_provider_spend_usd_micros")), "AUTHORITY_MISMATCH")
    limits = dict(calls=2, rows=2, worker_ms_reserved=2 * CALL_TIMEOUT_MS,
                  manifest_bytes_reserved=2 * context.manifest_bytes, provider_usd_micros=0)
    require(digest(report["reserved_limits"]) == digest(limits), "BUDGET_MISMATCH")
    require(exact(report["roles"], "CIO CRO"), "ROLE_SCOPE")
    for role in report["roles"].values():
        require(exact(role, "status reason report_sha256 planner_receipts resources_reserved evidence")
                and isinstance(role["evidence"], list), "ROLE_SCHEMA")
    if report["status"] == "ABSTAIN":
        require(all(r["evidence"] == [] for r in report["roles"].values()), "PARTIAL_DISCLOSURE")
        for role in report["roles"].values():
            require((role["status"] == COMPLETE and role["reason"] is None)
                    or (role["status"] == "ABSTAIN" and isinstance(role["reason"], str)
                        and role["reason"]), "STATUS_MISMATCH")
        require(report["reason"] == "ROLE_INCOMPLETE"
                and any(r["status"] == "ABSTAIN" for r in report["roles"].values()), "STATUS_MISMATCH")
        return
    require(report["status"] == COMPLETE and report["reason"] is None, "STATUS_MISMATCH")
    for role in report["roles"].values():
        require(role["status"] == COMPLETE and role["reason"] is None
                and len(role["evidence"]) == 1 and isinstance(role["evidence"][0], dict),
                "ROLE_INCOMPLETE")


def _check_role(name, claimed, context):
    # Only the fixed benchmark defines the allowed tool, metric and plan.
    replay = benchmark_role(name, context)
    fresh = run_research(f"fixture-benchmark-{name.lower()}", context=context,
                         policy=replay.policy, required_evidence=replay.required_evidence,
                         provider=replay.provider, captures=(replay.capture,),
                         expected_capture_sha256=(replay.capture_sha256,))
    require(fresh["status"] == COMPLETE, name + "_REPLAY_INCOMPLETE")
    original = claimed["evidence"][0]
    observed = fresh["evidence"][0]
    require(digest(original.get("row")) == digest(observed["row"]), name + "_ROW_MISMATCH")
    require(original.get("receipt_sha256") == observed["receipt_sha256"], name + "_RECEIPT_MISMATCH")
    projection = {key: fresh[key] for key in claimed}
    require(digest(claimed) == digest(projection), name + "_REPORT_MISMATCH")
    return observed["receipt_sha256"]


def audit(report, *, context, expected_sha256, panel=None):
    """Check an independently pinned report. Abstentions get a disclosure check only."""
    result = dict(version="AOS_RESEARCH_AUDIT_V1", mode="SYNTHETIC_ONLY",
                  status="BLOCKED", reason=None, manifest_sha256=context.expected_sha256,
                  research_only=True, source_verified=False, formal_inference_permission=False,
                  execution_permission=False, actual_provider_calls=0, actual_provider_spend_usd_micros=0,
                  roles_attempted=[], replay_receipts={})
    try:
        require(type(expected_sha256) is str and SHA.fullmatch(expected_sha256), "INVALID_PIN")
        result["target_sha256"] = expected_sha256
        snapshot = parse_json(json.dumps(report, allow_nan=False))
        _preflight(snapshot, context, expected_sha256)
        if snapshot["status"] == "ABSTAIN":
            result["status"] = "ABSTENTION_RECORDED"
        else:
            receipts = {}
            for name in ROLES:
                result["roles_attempted"].append(name)
                receipts[name] = _check_role(name, snapshot["roles"][name], context)
            if panel is not None:
                risk = snapshot["roles"]["CRO"]["evidence"][0]["row"]
                result["independent_te"] = check_tracking_error(panel, context, risk)
            result.update(status="REPRODUCED", replay_receipts=receipts)
    except ContractError as error:
        result["reason"] = str(error)
    except (TypeError, ValueError, RecursionError):
        result["reason"] = "REPORT_SCHEMA"
    result["audit_sha256"] = digest(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[case.name for case in CASES])
    parser.add_argument("--independent-te", action="store_true")
    args = parser.parse_args()
    failed = False
    for case in CASES:
        if args.case and args.case != case.name:
            continue
        context, report = benchmark_pair(case)
        panel = fixture_panel(flat=case.name == "zero_risk") if args.independent_te else None
        result = audit(report, context=context, expected_sha256=report["report_sha256"], panel=panel)
        print(json.dumps({"case": case.name, "audit": result}, sort_keys=True))
        expected = "REPRODUCED" if case.expected_answer else "ABSTENTION_RECORDED"
        failed |= result["status"] != expected
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
