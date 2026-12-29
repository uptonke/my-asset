"""Standalone research audit of the offline CIO/CRO benchmark."""
import argparse
from datetime import date, timedelta
from decimal import Decimal
import math
import json

from .dual_benchmark import CASES, _role, benchmark_pair, benchmark_role
from .dual_research_agent import VERSION as DUAL_VERSION, run_dual_research
from .independent_financial import (REQUIRED, WEEKS, financial_context, financial_panel,
                                    recompute_financial)
from .independent_te import check_tracking_error, fixture_panel
from .provider_contract import ContractError, parse_json
from .safe_function_calling import CALL_TIMEOUT_MS, SHA, Policy, digest, exact, require
from .single_research_agent import run_research

COMPLETE = "COMPLETE_SYNTHETIC_RESEARCH"
ROLES = ("CIO", "CRO")


FINANCIAL_MISSION = "fixture-financial"
FINANCIAL_ASSIGNMENTS = {
    "CIO": tuple(pair for pair in REQUIRED if pair[0] != "estimate_risk"),
    "CRO": tuple(pair for pair in REQUIRED if pair[0] == "estimate_risk"),
}


def _preflight(report, context, pin, *, financial=False):
    require(exact(report, "version mode mission_id manifest_sha256 anchor_date decision_at "
                  "status reason reserved_limits roles actual_provider_calls "
                  "actual_provider_spend_usd_micros research_only source_verified "
                  "execution_permission report_sha256"), "REPORT_SCHEMA")
    body = report.copy()
    require(body.pop("report_sha256") == pin == digest(body), "REPORT_DIGEST_MISMATCH")
    require(report["version"] == DUAL_VERSION and report["mode"] == "SYNTHETIC_ONLY"
            and report["mission_id"] == (FINANCIAL_MISSION if financial else "fixture-benchmark")
            and report["manifest_sha256"] == context.expected_sha256
            and report["anchor_date"] == context.anchor_date
            and report["decision_at"] == context.decision_at, "CONTEXT_MISMATCH")
    require(report["research_only"] is True and report["execution_permission"] is False
            and report["source_verified"] is False
            and all(type(report[key]) is int and report[key] == 0 for key in
                    ("actual_provider_calls", "actual_provider_spend_usd_micros")), "AUTHORITY_MISMATCH")
    calls = len(REQUIRED) if financial else 2
    limits = dict(calls=calls, rows=calls, worker_ms_reserved=calls * CALL_TIMEOUT_MS,
                  manifest_bytes_reserved=calls * context.manifest_bytes, provider_usd_micros=0)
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
    for name, role in report["roles"].items():
        count = len(FINANCIAL_ASSIGNMENTS[name]) if financial else 1
        require(role["status"] == COMPLETE and role["reason"] is None
                and len(role["evidence"]) == count and all(isinstance(item, dict) for item in role["evidence"]),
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


def financial_policy(context, required=REQUIRED, *, rounds=1):
    tools = tuple(dict.fromkeys(tool for tool, _ in required))
    calls = len(required) * rounds
    return Policy(tools, calls, calls, calls * CALL_TIMEOUT_MS, calls * context.manifest_bytes)


def financial_role(name, context, invalid_plan=False):
    required = FINANCIAL_ASSIGNMENTS[name]
    return _role(f"{FINANCIAL_MISSION}-{name.lower()}", context,
                 financial_policy(context, required), required, invalid_plan)


def _submitted_evidence(submission, context):
    # Rebuild both plans from trusted assignments, never from the submitted captures.
    replay = run_dual_research(FINANCIAL_MISSION, context=context, budget=financial_policy(context),
                               cio=financial_role("CIO", context), cro=financial_role("CRO", context))
    require(replay["status"] == COMPLETE, "FINANCIAL_REPLAY_INCOMPLETE")
    require(digest(submission) == digest(replay), "FINANCIAL_SUBMISSION_MISMATCH")
    return [item for name in ROLES for item in submission["roles"][name]["evidence"]]


def _standalone_evidence(context):
    budget = financial_policy(context)
    mission = "fixture-financial-audit"
    plan = _role(mission, context, budget, REQUIRED)
    return run_research(mission, context=context, policy=budget, required_evidence=REQUIRED,
                        provider=plan.provider, captures=(plan.capture,),
                        expected_capture_sha256=(plan.capture_sha256,))


def compare_financial(evidence, context, panel, expected):
    start = (date.fromisoformat(context.anchor_date) - timedelta(weeks=WEEKS)).isoformat()
    verified = {}
    for item in evidence:
        row = item["row"]
        metric, source = row["id"], row["source"]
        require(source["source_sha256"] != panel.expected_sha256, "FINANCIAL_SOURCE_REUSED")
        if metric != "PORT_NAV":
            require(source["sample_start"] == start and source["sample_end"] == context.anchor_date
                    and source["sample_weeks"] == source["statistical_n"] == WEEKS,
                    "FINANCIAL_SAMPLE_MISMATCH")
        require(expected[metric] is not None, "SHARPE_UNDEFINED")
        tolerance = 0.01 if metric == "PORT_NAV" else 1e-9
        require(math.isclose(row["value"], expected[metric], rel_tol=0, abs_tol=tolerance),
                "INDEPENDENT_" + metric + "_CONFLICT")
        verified[metric] = row["value"]
    require(verified.keys() == expected.keys(), "FINANCIAL_INCOMPLETE")
    return verified


def audit_financial(context, panel, *, submission=None):
    """Verify a complete dual submission or run the standalone four-claim fixture."""
    result = dict(version="AOS_FINANCIAL_AUDIT_V1", mode="SYNTHETIC_ONLY",
                  manifest_sha256=context.expected_sha256, status="BLOCKED", reason=None,
                  research_only=True, execution_permission=False, ledger_write_permission=False,
                  source_verified=False, formal_inference_permission=False,
                  actual_provider_calls=0, actual_provider_spend_usd_micros=0, verified={})
    try:
        if submission is not None:
            require(isinstance(submission, dict) and isinstance(submission.get("report_sha256"), str)
                    and SHA.fullmatch(submission["report_sha256"]), "INVALID_PIN")
            submission = parse_json(json.dumps(submission, allow_nan=False))
            result["target_sha256"] = submission["report_sha256"]
            _preflight(submission, context, result["target_sha256"], financial=True)
            if submission["status"] == "ABSTAIN":
                result["status"] = "ABSTENTION_RECORDED"
                result["audit_sha256"] = digest(result)
                return result
            evidence = _submitted_evidence(submission, context)
            if panel is None:
                panel = financial_panel()
        expected = recompute_financial(panel, context)
        result["panel_sha256"] = panel.expected_sha256
        if submission is None:
            report = _standalone_evidence(context)
            result["research_sha256"] = report["report_sha256"]
            require(report["status"] == COMPLETE, report["reason"] or "FINANCIAL_INCOMPLETE")
            evidence = report["evidence"]
        verified = compare_financial(evidence, context, panel, expected)
        result.update(status="MATCHED", verified=verified, sample_weeks=WEEKS,
                      receipt_sha256=[item["receipt_sha256"] for item in evidence])
    except ContractError as error:
        result["reason"] = str(error)
    except (TypeError, ValueError, RecursionError):
        result["reason"] = "REPORT_SCHEMA"
    result["audit_sha256"] = digest(result)
    return result


def audit_holdings(rows, cio, cro):
    def matches(actual, expected):
        return type(actual) in (int, float) and math.isclose(actual, float(expected), rel_tol=1e-12, abs_tol=0)

    amounts = {}
    currencies = {}
    for row in rows:
        amount = Decimal(str(row["market_value_twd"]))
        amounts[row["ticker"]] = amount
        currency = row["currency"]
        currencies[currency] = currencies.get(currency, 0) + amount
    total = sum(amounts.values())
    require(exact(cio, "total_twd weights currency_weights currency_twd") and matches(cio["total_twd"], total),
            "HOLDINGS_TOTAL")
    require(exact(cro, "largest top_three hhi effective_count loss_twd_1pct"), "HOLDINGS_RISK_FIELDS")
    for error, actual, expected in (
        ("HOLDINGS_WEIGHTS", cio["weights"], {k: v / total for k, v in amounts.items()}),
        ("HOLDINGS_WEIGHTS", cio["currency_weights"], {k: v / total for k, v in currencies.items()}),
        ("HOLDINGS_CURRENCY", cio["currency_twd"], currencies),
        ("HOLDINGS_SCENARIO", cro["loss_twd_1pct"], {k: v - v * Decimal("0.99") for k, v in amounts.items()}),
    ):
        require(type(actual) is dict and actual.keys() == expected.keys() and
                all(matches(actual[k], v) for k, v in expected.items()), error)
    largest = max(amounts.values())
    leader = min(k for k, v in amounts.items() if v == largest)
    squares = sum(v * v for v in amounts.values())
    require(cro["largest"] == leader and matches(cro["top_three"], sum(sorted(amounts.values())[-3:]) / total)
            and matches(cro["hhi"], squares / (total * total))
            and matches(cro["effective_count"], (total * total) / squares), "HOLDINGS_CONCENTRATION")
    return "REPRODUCED"


def audit_weekly_bridge(before, after, stages):
    amounts = [[], [], [], []]
    for ticker in sorted(before.keys() | after.keys()):
        a, b = before.get(ticker), after.get(ticker)
        initial = Decimal(str(a["market_value_twd"])) if a else Decimal(0)
        final = Decimal(str(b["market_value_twd"])) if b else Decimal(0)
        price = fx = Decimal(0)
        if a and b:
            quantity = Decimal(str(a["shares"]))
            new_price = Decimal(str(b["native_price"]))
            old_rate = Decimal(str(a["fx_to_twd"]))
            price = quantity * (new_price - Decimal(str(a["native_price"]))) * old_rate
            fx = quantity * new_price * (Decimal(str(b["fx_to_twd"])) - old_rate)
        for bucket, value in zip(amounts, (initial, initial + price, initial + price + fx, final)):
            bucket.append(value)
    for bucket, stage in zip(amounts, stages, strict=True):
        total = sum(bucket)
        hhi = sum(value * value for value in bucket) / (total * total)
        require(math.isclose(stage["CIO"]["total_twd"], float(total), rel_tol=1e-12, abs_tol=1e-8)
                and math.isclose(stage["CRO"]["hhi"], float(hhi), rel_tol=1e-12, abs_tol=1e-12),
                "WEEKLY_ATTRIBUTION_MISMATCH")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[case.name for case in CASES])
    parser.add_argument("--independent-te", action="store_true")
    parser.add_argument("--financial", action="store_true", help="audit NAV, Dietz, volatility and Sharpe")
    args = parser.parse_args()
    if args.financial:
        if args.case or args.independent_te:
            parser.error("--financial uses its own 52-week sample")
        result = audit_financial(financial_context(), financial_panel())
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result["status"] == "MATCHED" else 1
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


def audit_close(rows, cio, cro):
    from fractions import Fraction

    total = loss = value = 0
    if set(rows) != set(cio["pnl"]):
        return "MISMATCH"
    for code, p in rows.items():
        qty = Fraction(p.opening)
        reference = Fraction(p.close if p.close is not None else p.previous)
        contribution = qty * (reference - Fraction(p.previous)) if qty else Fraction(0)
        for delta, flow in p.trades:
            qty += Fraction(delta)
            contribution += Fraction(delta) * reference + Fraction(flow)
        if qty < 0 or (qty and p.close is None) or contribution != cio["pnl"][code]:
            return "MISMATCH"
        value += qty * reference
        total += contribution
        loss += min(0, contribution)
    if total != cio["total"] or cro != dict(value=value, loss=loss, shock=value / 100):
        return "MISMATCH"
    return "REPRODUCED"
