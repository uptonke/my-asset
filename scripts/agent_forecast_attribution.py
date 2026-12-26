#!/usr/bin/env python3
"""Offline P1 selected-vs-unselected matched comparison and 4-way attribution.

Consumes a verified forecast.v1 replay_as_of() snapshot, a pre-cutoff frozen
portfolio specification, post-expiry synthetic/observed return records, optional
conditional payoff forecasts, and an optional read-only PERF reference.

Strictly separates:
1. forecast_error (probability error on FORECAST+RESOLVED rows, incl. REJECT)
2. conditional_pnl_error (expected return error where explicitly provided)
3. policy_exclusion_effect (matched capital/currency/timing/cost/rebalance arms,
   keeping DELISTED / MISSING_QUOTE / UNVALUABLE rows explicitly unvalued)
4. actual_performance_reference (read-only PERF context, never mutates ledger)

Research only; no ranking, execution, ledger write, PIT, or provider authority.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from agent_forecast_registry import (
    CONTRACT as REGISTRY_CONTRACT,
    CURRENCY_RE,
    PERMISSIONS,
    PERFORMANCE_QUALITY,
    ForecastRegistry,
    _is_finite_number,
    _no_duplicate_keys,
    _parse_iso_utc,
    _reject_constant,
    _require_id,
    _require_non_empty_str,
    _require_sha256,
    load_jsonl,
    sha256_hex,
)

ATTRIBUTION_CONTRACT = "forecast.attribution.v1"
UNVALUED_STATUSES = frozenset({"DELISTED", "MISSING_QUOTE", "UNVALUABLE"})
OBSERVATION_STATUSES = frozenset({"VALUED"}) | UNVALUED_STATUSES
WEIGHT_TOL = 1e-12


def _verify_replay(replay: Dict[str, Any]) -> str:
    if not isinstance(replay, dict):
        raise ValueError("REPLAY_INVALID")
    if replay.get("contract") != REGISTRY_CONTRACT:
        raise ValueError("REPLAY_CONTRACT_UNSUPPORTED")
    if replay.get("research_only") is not True or replay.get("ledger_write_permission") is not False:
        raise ValueError("REPLAY_BOUNDARY_INVALID")
    digest = replay.get("reproducible_digest")
    if not isinstance(digest, str):
        raise ValueError("REPLAY_DIGEST_MISMATCH")
    body = {k: v for k, v in replay.items() if k != "reproducible_digest"}
    if sha256_hex(body) != digest:
        raise ValueError("REPLAY_DIGEST_MISMATCH")
    return digest


def _validate_portfolio_spec(spec: Dict[str, Any], replay: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(spec, dict) or spec.get("contract") != ATTRIBUTION_CONTRACT:
        raise ValueError("SPEC_CONTRACT_INVALID")
    spec_hash = _require_sha256(spec.get("spec_hash"), "spec_hash")
    expected_hash = sha256_hex({k: v for k, v in spec.items() if k != "spec_hash"})
    if spec_hash != expected_hash:
        raise ValueError("SPEC_HASH_MISMATCH")

    spec_id = _require_id(spec.get("spec_id"), "spec_id")
    protocol_hash = _require_sha256(spec.get("protocol_hash"), "protocol_hash")
    model_version = _require_id(spec.get("model_version"), "model_version")
    rebalance_rule = _require_id(spec.get("rebalance_rule"), "rebalance_rule")
    frozen_dt, frozen_iso = _parse_iso_utc(spec.get("frozen_at"), "frozen_at")
    cutoff_dt, cutoff_iso = _parse_iso_utc(spec.get("cutoff"), "cutoff")
    target_dt, target_iso = _parse_iso_utc(spec.get("target_at"), "target_at")
    as_of_dt, _ = _parse_iso_utc(replay.get("as_of"), "as_of")

    if frozen_dt > cutoff_dt:
        raise ValueError("SPEC_FROZEN_AFTER_CUTOFF")
    if frozen_dt > as_of_dt:
        raise ValueError("SPEC_NOT_VISIBLE_AS_OF")
    if not (cutoff_dt < target_dt):
        raise ValueError("SPEC_TIME_INVALID")

    initial_capital = spec.get("initial_capital")
    if not _is_finite_number(initial_capital) or float(initial_capital) <= 0.0:
        raise ValueError("INITIAL_CAPITAL_INVALID")
    currency = spec.get("currency")
    if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
        raise ValueError("CURRENCY_INVALID")

    cost_model = spec.get("cost_model")
    if not isinstance(cost_model, dict) or cost_model.get("type") != "SYMMETRIC_ONE_WAY_BPS":
        raise ValueError("COST_MODEL_INVALID")
    bps = cost_model.get("one_way_cost_bps")
    cash_bps = cost_model.get("cash_cost_bps", 0.0)
    if not _is_finite_number(bps) or float(bps) < 0.0 or not _is_finite_number(cash_bps) or float(cash_bps) < 0.0:
        raise ValueError("COST_MODEL_INVALID")
    charge_entry = cost_model.get("charge_entry", True)
    charge_exit = cost_model.get("charge_exit", True)
    if not isinstance(charge_entry, bool) or not isinstance(charge_exit, bool):
        raise ValueError("COST_MODEL_INVALID")

    cash_rule = spec.get("cash_substitution_rule")
    if not isinstance(cash_rule, dict) or cash_rule.get("mode") != "RETAIN_CASH":
        raise ValueError("CASH_RULE_INVALID")
    cash_asset_id = _require_id(cash_rule.get("cash_asset_id"), "cash_asset_id")
    cash_return = cash_rule.get("cash_return")
    if not _is_finite_number(cash_return) or float(cash_return) <= -1.0:
        raise ValueError("CASH_RETURN_INVALID")

    weights_raw = spec.get("weights")
    if not isinstance(weights_raw, dict) or not weights_raw:
        raise ValueError("WEIGHTS_INVALID")
    weights: Dict[str, float] = {}
    for eid, w in weights_raw.items():
        _require_id(eid, "event_id")
        if not _is_finite_number(w) or float(w) < 0.0:
            raise ValueError("WEIGHT_INVALID")
        weights[eid] = float(w)
    if math.fsum(weights.values()) > 1.0 + WEIGHT_TOL:
        raise ValueError("WEIGHTS_EXCEED_ONE")

    events_by_id = {ev["event_id"]: ev for ev in replay.get("events", [])}
    for eid in weights:
        ev = events_by_id.get(eid)
        if ev is None:
            raise ValueError(f"EVENT_NOT_IN_REPLAY:{eid}")
        if ev["protocol_hash"] != protocol_hash:
            raise ValueError("PROTOCOL_HASH_MISMATCH")
        if ev["currency"] != currency:
            raise ValueError("CURRENCY_MISMATCH")
        ev_cutoff_dt, _ = _parse_iso_utc(ev["cutoff"], "event.cutoff")
        ev_target_dt, _ = _parse_iso_utc(ev["target_at"], "event.target_at")
        if ev_cutoff_dt != cutoff_dt or ev_target_dt != target_dt:
            raise ValueError("EVENT_TIMING_MISMATCH")
        if model_version not in ev["forecasts"]:
            raise ValueError("MODEL_NOT_IN_REPLAY")

    return {
        "spec_id": spec_id,
        "spec_hash": spec_hash,
        "protocol_hash": protocol_hash,
        "model_version": model_version,
        "frozen_at": frozen_iso,
        "cutoff": cutoff_iso,
        "target_at": target_iso,
        "target_dt": target_dt,
        "initial_capital": float(initial_capital),
        "currency": currency,
        "rebalance_rule": rebalance_rule,
        "cost_model": {
            "type": "SYMMETRIC_ONE_WAY_BPS",
            "one_way_cost_bps": float(bps),
            "charge_entry": charge_entry,
            "charge_exit": charge_exit,
            "cash_cost_bps": float(cash_bps),
        },
        "cash_substitution_rule": {
            "mode": "RETAIN_CASH",
            "cash_asset_id": cash_asset_id,
            "cash_return": float(cash_return),
        },
        "weights": weights,
    }


def _validate_observations(
    observations: List[Dict[str, Any]],
    spec: Dict[str, Any],
    events_by_id: Dict[str, Dict[str, Any]],
    event_defs_by_id: Optional[Dict[str, Any]] = None,
) -> Dict[str, Dict[str, Any]]:
    if not isinstance(observations, list):
        raise ValueError("OBSERVATIONS_INVALID")
    by_event: Dict[str, Dict[str, Any]] = {}
    for row in observations:
        if not isinstance(row, dict):
            raise ValueError("OBSERVATION_INVALID")
        eid = _require_id(row.get("event_id"), "event_id")
        if eid in by_event:
            raise ValueError("OBSERVATION_DUPLICATE")
        if eid not in spec["weights"]:
            raise ValueError("OBSERVATION_EVENT_UNEXPECTED")
        obs_dt, obs_iso = _parse_iso_utc(row.get("observed_at"), "observed_at")
        if obs_dt < spec["target_dt"]:
            raise ValueError("OBSERVATION_TIME_INVALID")
        currency = row.get("currency")
        if currency != spec["currency"]:
            raise ValueError("CURRENCY_MISMATCH")
        source_hash = _require_sha256(row.get("source_hash"), "source_hash")
        status = row.get("status")
        if status not in OBSERVATION_STATUSES:
            raise ValueError("OBSERVATION_STATUS_INVALID")
        ret = row.get("total_return")
        if status == "VALUED":
            if not _is_finite_number(ret) or float(ret) <= -1.0:
                raise ValueError("OBSERVATION_RETURN_INVALID")
            ret_val: Optional[float] = float(ret)
            outcome = events_by_id[eid]["outcome"]
            ev_def = (event_defs_by_id or {}).get(eid, events_by_id[eid].get("event_definition"))
            if (
                outcome["resolution"] == "RESOLVED"
                and isinstance(ev_def, dict)
                and ev_def.get("rule") == "TOTAL_RETURN_GT_ZERO"
            ):
                if outcome["y"] == 1 and ret_val <= 0.0:
                    raise ValueError("OBSERVATION_OUTCOME_MISMATCH")
                if outcome["y"] == 0 and ret_val > 0.0:
                    raise ValueError("OBSERVATION_OUTCOME_MISMATCH")
        else:
            if ret is not None:
                raise ValueError("UNVALUED_RETURN_MUST_BE_NULL")
            ret_val = None
        by_event[eid] = {
            "event_id": eid,
            "observed_at": obs_iso,
            "status": status,
            "total_return": ret_val,
            "currency": currency,
            "source_hash": source_hash,
        }
    return by_event


def _evaluate_arm(
    arm_name: str,
    legs: List[Dict[str, Any]],
    spec: Dict[str, Any],
) -> Dict[str, Any]:
    c0 = spec["initial_capital"]
    cost = spec["cost_model"]
    rate = cost["one_way_cost_bps"] / 10000.0
    entry_mult = (1.0 - rate) if cost["charge_entry"] else 1.0
    exit_mult = (1.0 - rate) if cost["charge_exit"] else 1.0
    cash_ret = spec["cash_substitution_rule"]["cash_return"]

    risky_weight = math.fsum(leg["weight"] for leg in legs)
    cash_weight = max(0.0, 1.0 - risky_weight)
    unvalued_rows = [
        {
            "event_id": leg["event_id"],
            "forecast_id": leg["forecast_id"],
            "action": leg["action"],
            "weight": leg["weight"],
            "status": leg["obs_status"],
            "reason": "MISSING_OR_UNVALUABLE_QUOTE_NOT_ZEROED",
        }
        for leg in legs
        if leg["obs_status"] != "VALUED"
    ]

    leg_details: List[Dict[str, Any]] = []
    for leg in legs:
        w = leg["weight"]
        if leg["obs_status"] == "VALUED":
            r = leg["total_return"]
            gross_contrib = w * r
            end_val_ratio = w * entry_mult * (1.0 + r) * exit_mult
            leg_details.append({
                "event_id": leg["event_id"],
                "forecast_id": leg["forecast_id"],
                "action": leg["action"],
                "weight": w,
                "status": "VALUED",
                "total_return": r,
                "gross_contribution": gross_contrib,
                "net_end_value_ratio": end_val_ratio,
                "net_end_capital": c0 * end_val_ratio,
            })
        else:
            leg_details.append({
                "event_id": leg["event_id"],
                "forecast_id": leg["forecast_id"],
                "action": leg["action"],
                "weight": w,
                "status": leg["obs_status"],
                "total_return": None,
                "gross_contribution": None,
                "net_end_value_ratio": None,
                "net_end_capital": None,
            })

    if unvalued_rows:
        return {
            "arm": arm_name,
            "valuation_status": "PARTIAL_UNVALUABLE",
            "initial_capital": c0,
            "currency": spec["currency"],
            "risky_weight": risky_weight,
            "cash_weight": cash_weight,
            "gross_return": None,
            "net_return": None,
            "cost_drag": None,
            "end_capital": None,
            "legs": leg_details,
            "unvalued_rows": unvalued_rows,
        }

    gross_return = math.fsum(d["gross_contribution"] for d in leg_details) + cash_weight * cash_ret
    end_ratio = math.fsum(d["net_end_value_ratio"] for d in leg_details) + cash_weight * (1.0 + cash_ret)
    net_return = end_ratio - 1.0
    cost_drag = gross_return - net_return
    return {
        "arm": arm_name,
        "valuation_status": "COMPLETE_VALUED",
        "initial_capital": c0,
        "currency": spec["currency"],
        "risky_weight": risky_weight,
        "cash_weight": cash_weight,
        "gross_return": gross_return,
        "net_return": net_return,
        "cost_drag": cost_drag,
        "end_capital": c0 * end_ratio,
        "legs": leg_details,
        "unvalued_rows": [],
    }


def _build_perf_reference(perf_reference: Optional[Dict[str, Any]], spec: Dict[str, Any], replay: Dict[str, Any]) -> Dict[str, Any]:
    if perf_reference is None:
        return {
            "status": "NOT_PROVIDED",
            "ledger_mutated": False,
            "comparison_basis": "READ_ONLY_PERF_REFERENCE",
            "net_return": None,
            "actual_capital": None,
        }
    if not isinstance(perf_reference, dict):
        raise ValueError("PERF_REFERENCE_INVALID")
    if perf_reference.get("mutates_ledger") is not False:
        raise ValueError("PERF_REFERENCE_MUTATION_FORBIDDEN")
    if perf_reference.get("read_only") is not True:
        raise ValueError("PERF_REFERENCE_MUST_BE_READ_ONLY")
    if perf_reference.get("currency") != spec["currency"]:
        raise ValueError("CURRENCY_MISMATCH")
    _, perf_as_of = _parse_iso_utc(perf_reference.get("as_of"), "perf_reference.as_of")
    if perf_as_of != replay["as_of"]:
        raise ValueError("PERF_REFERENCE_AS_OF_MISMATCH")
    net_ret = perf_reference.get("net_return")
    cap = perf_reference.get("actual_capital")
    if net_ret is not None and (not _is_finite_number(net_ret) or float(net_ret) <= -1.0):
        raise ValueError("PERF_REFERENCE_RETURN_INVALID")
    if cap is not None and (not _is_finite_number(cap) or float(cap) < 0.0):
        raise ValueError("PERF_REFERENCE_CAPITAL_INVALID")
    return {
        "status": "READ_ONLY_PERF_REFERENCE",
        "source_id": _require_id(perf_reference.get("source_id"), "perf_reference.source_id"),
        "as_of": perf_as_of,
        "currency": spec["currency"],
        "net_return": float(net_ret) if net_ret is not None else None,
        "actual_capital": float(cap) if cap is not None else None,
        "read_only": True,
        "ledger_mutated": False,
        "comparison_basis": "READ_ONLY_PERF_REFERENCE",
    }


def evaluate_attribution(
    replay: Dict[str, Any],
    portfolio_spec: Dict[str, Any],
    observations: List[Dict[str, Any]],
    *,
    conditional_payoff_forecasts: Optional[Dict[str, Dict[str, Any]]] = None,
    perf_reference: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    replay_digest = _verify_replay(replay)
    spec = _validate_portfolio_spec(portfolio_spec, replay)
    events_by_id = {ev["event_id"]: ev for ev in replay["events"]}
    event_defs_by_id = {
        rec["event_id"]: rec.get("event_definition")
        for rec in replay.get("event_stream", [])
        if isinstance(rec, dict) and rec.get("record_type") == "EVENT" and "event_id" in rec
    }
    obs_by_event = _validate_observations(observations, spec, events_by_id, event_defs_by_id)
    cond_map = {} if conditional_payoff_forecasts is None else conditional_payoff_forecasts
    if not isinstance(cond_map, dict):
        raise ValueError("CONDITIONAL_PAYOFF_INVALID")

    model = spec["model_version"]
    calibration_rows: List[Dict[str, Any]] = []
    excluded_counts = {k: 0 for k in ("ABSTAIN", "NO_DATA", "ERROR", "MISSING", "PENDING", "UNRESOLVED")}
    cond_rows: List[Dict[str, Any]] = []
    cond_unvalued: List[Dict[str, Any]] = []

    selected_legs: List[Dict[str, Any]] = []
    unselected_legs: List[Dict[str, Any]] = []
    other_legs: List[Dict[str, Any]] = []
    all_unvalued: List[Dict[str, Any]] = []

    for eid in sorted(spec["weights"]):
        ev = events_by_id[eid]
        fc = ev["forecasts"][model]
        outcome = ev["outcome"]
        dec = fc.get("decision")
        action = dec["action"] if isinstance(dec, dict) else "NO_DECISION"
        w = spec["weights"][eid]

        # 1. Forecast error (probability calibration handoff; rejects stay scorable!)
        is_excluded = False
        if fc["status"] != "FORECAST":
            excluded_counts[fc["status"]] += 1
            is_excluded = True
        if outcome["resolution"] != "RESOLVED":
            excluded_counts[outcome["resolution"]] += 1
            is_excluded = True
        if not is_excluded:
            p = float(fc["p"])
            y = int(outcome["y"])
            residual = p - y
            brier_term = residual * residual
            if 0.0 < p < 1.0:
                log_loss_term: Optional[float] = -math.log(p) if y == 1 else -math.log(1.0 - p)
                log_loss_status = "EXACT"
            else:
                log_loss_term = None
                log_loss_status = "BOUNDARY_P_CLIP_DISABLED"
            calibration_rows.append({
                "event_id": eid,
                "forecast_id": fc["forecast_id"],
                "model_version": model,
                "action": action,
                "p": p,
                "y": y,
                "resolution": outcome["resolution"],
                "residual": residual,
                "brier_term": brier_term,
                "log_loss_term": log_loss_term,
                "log_loss_status": log_loss_status,
                "as_of": replay["as_of"],
                "registry_digest": replay_digest,
            })

        obs = obs_by_event.get(eid)
        obs_status = obs["status"] if obs is not None else "UNVALUABLE"
        total_return = obs["total_return"] if obs is not None else None

        # 2. Conditional PnL error (strictly separate from forecast probability error)
        fc_id = fc.get("forecast_id")
        cond_entry = cond_map.get(fc_id) if fc_id else None
        if obs_status != "VALUED" or cond_entry is None:
            cond_unvalued.append({
                "event_id": eid,
                "forecast_id": fc_id,
                "status": "NOT_PROVIDED" if cond_entry is None and obs_status == "VALUED" else obs_status,
                "error": None,
            })
        else:
            if not isinstance(cond_entry, dict) or not _is_finite_number(cond_entry.get("expected_return")):
                raise ValueError("CONDITIONAL_PAYOFF_INVALID")
            exp_ret = float(cond_entry["expected_return"])
            source = _require_non_empty_str(cond_entry.get("source"), "conditional_payoff.source")
            cap_slice = spec["initial_capital"] * w
            ret_err = exp_ret - float(total_return)
            exp_pnl = cap_slice * exp_ret
            real_pnl = cap_slice * float(total_return)
            cond_rows.append({
                "event_id": eid,
                "forecast_id": fc_id,
                "action": action,
                "capital_slice": cap_slice,
                "expected_return": exp_ret,
                "realized_return": float(total_return),
                "return_error": ret_err,
                "abs_return_error": abs(ret_err),
                "expected_pnl_ccy": exp_pnl,
                "realized_pnl_ccy": real_pnl,
                "pnl_error_ccy": exp_pnl - real_pnl,
                "source": source,
            })

        # 3. Matched arm routing
        leg = {
            "event_id": eid,
            "forecast_id": fc_id,
            "action": action,
            "weight": w,
            "obs_status": obs_status,
            "total_return": total_return,
        }
        if obs_status != "VALUED":
            all_unvalued.append({
                "event_id": eid,
                "forecast_id": fc_id,
                "action": action,
                "weight": w,
                "status": obs_status,
            })
        if action == "INCLUDE":
            selected_legs.append(leg)
        elif action == "REJECT":
            unselected_legs.append(leg)
        else:
            other_legs.append(leg)

    n_scored = len(calibration_rows)
    mean_brier = math.fsum(r["brier_term"] for r in calibration_rows) / n_scored if n_scored else None
    mean_residual = math.fsum(r["residual"] for r in calibration_rows) / n_scored if n_scored else None

    n_cond = len(cond_rows)
    mean_ret_err = math.fsum(r["return_error"] for r in cond_rows) / n_cond if n_cond else None
    mean_abs_ret_err = math.fsum(r["abs_return_error"] for r in cond_rows) / n_cond if n_cond else None

    selected_arm = _evaluate_arm("SELECTED_INCLUDE", selected_legs, spec)
    unselected_arm = _evaluate_arm("UNSELECTED_REJECT", unselected_legs, spec)
    other_arm = _evaluate_arm("DEFERRED_OR_NO_DECISION", other_legs, spec)

    base_cash_weight = max(0.0, 1.0 - math.fsum(spec["weights"].values()))
    total_reconciled = (
        selected_arm["risky_weight"]
        + unselected_arm["risky_weight"]
        + other_arm["risky_weight"]
        + base_cash_weight
    )
    if abs(total_reconciled - 1.0) > WEIGHT_TOL:
        raise ValueError("WEIGHT_RECONCILIATION_FAILED")

    both_valued = (
        selected_arm["valuation_status"] == "COMPLETE_VALUED"
        and unselected_arm["valuation_status"] == "COMPLETE_VALUED"
    )
    spread_net = selected_arm["net_return"] - unselected_arm["net_return"] if both_valued else None
    spread_gross = selected_arm["gross_return"] - unselected_arm["gross_return"] if both_valued else None
    if both_valued and all_unvalued:
        pe_status = "MATCHED_ARMS_VALUED_WITH_SEPARATE_UNVALUED"
    elif both_valued:
        pe_status = "COMPLETE_MATCHED_ARMS"
    else:
        pe_status = "PARTIAL_UNVALUABLE"

    perf_block = _build_perf_reference(perf_reference, spec, replay)

    report: Dict[str, Any] = {
        "contract": ATTRIBUTION_CONTRACT,
        "registry_contract": REGISTRY_CONTRACT,
        "registry_digest": replay_digest,
        "spec_id": spec["spec_id"],
        "spec_hash": spec["spec_hash"],
        "protocol_hash": spec["protocol_hash"],
        "model_version": model,
        "as_of": replay["as_of"],
        "matched_conditions": {
            "initial_capital": spec["initial_capital"],
            "currency": spec["currency"],
            "cutoff": spec["cutoff"],
            "target_at": spec["target_at"],
            "rebalance_rule": spec["rebalance_rule"],
            "cost_model": spec["cost_model"],
            "cash_substitution_rule": spec["cash_substitution_rule"],
        },
        "forecast_error": {
            "basis": "PROBABILITY_SCORING_ALL_RESOLVED_FORECASTS_INCL_REJECT",
            "scoring_authority": "STAT_CALIBRATION_V1",
            "stat_input_requirement": "FULL_FORECAST_V1_JSONL",
            "n_scored": n_scored,
            "n_excluded_rows": len(spec["weights"]) - n_scored,
            "mean_brier": mean_brier,
            "mean_residual": mean_residual,
            "excluded_counts": excluded_counts,
            "calibration_handoff_rows": calibration_rows,
        },
        "conditional_pnl_error": {
            "basis": "EXPLICIT_CONDITIONAL_RETURN_FORECASTS_VALUED_ONLY",
            "n_evaluated": n_cond,
            "mean_return_error": mean_ret_err,
            "mean_abs_return_error": mean_abs_ret_err,
            "rows": cond_rows,
            "unvalued_or_missing_rows": cond_unvalued,
        },
        "policy_exclusion_effect": {
            "valuation_status": pe_status,
            "scenario_evidence_status": "OBSERVED_HYPOTHETICAL_NOT_ACTUAL_TRADE",
            "exclusion_spread_gross_return": spread_gross,
            "exclusion_spread_net_return": spread_net,
            "weight_reconciliation": {
                "selected_weight": selected_arm["risky_weight"],
                "unselected_weight": unselected_arm["risky_weight"],
                "other_weight": other_arm["risky_weight"],
                "base_cash_weight": base_cash_weight,
                "total_weight": total_reconciled,
            },
            "selected_arm": selected_arm,
            "unselected_arm": unselected_arm,
            "deferred_or_no_decision_arm": other_arm,
            "unvalued_rows": all_unvalued,
        },
        "actual_performance_reference": perf_block,
        "sample_limitation": "SINGLE_HORIZON_OBSERVED_SCENARIO_ONLY",
        "unobserved_treated_as_ground_truth": False,
        "ledger_mutated": False,
        "performance_quality": PERFORMANCE_QUALITY,
        **PERMISSIONS,
    }
    report["reproducible_digest"] = sha256_hex(report)
    return report


def _load_strict_json(path: Path | str) -> Dict[str, Any]:
    raw = Path(path).read_text(encoding="utf-8")
    obj = json.loads(raw, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    if not isinstance(obj, dict):
        raise ValueError("JSON_NOT_OBJECT")
    return obj


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline P1 forecast.attribution.v1 evaluator")
    parser.add_argument("--registry", required=True, help="Path to forecast.v1 JSONL log")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 replay cutoff")
    parser.add_argument("--spec", required=True, help="Path to frozen P1 attribution JSON bundle")
    parser.add_argument("--out", help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        reg = ForecastRegistry()
        reg.ingest_all(load_jsonl(args.registry))
        replay = reg.replay_as_of(args.as_of)
        bundle = _load_strict_json(args.spec)
        report = evaluate_attribution(
            replay,
            bundle["portfolio_spec"],
            bundle["observations"],
            conditional_payoff_forecasts=bundle.get("conditional_payoff_forecasts"),
            perf_reference=bundle.get("perf_reference"),
        )
    except (OSError, ValueError, KeyError) as exc:
        print(f"FORECAST_ATTRIBUTION_BLOCKED {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
