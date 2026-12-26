#!/usr/bin/env python3
"""Offline Bayesian Model Averaging & forecast combination (BAYES 0.3, research only).

Pure Python standard-library module separating two distinct weighting semantics:
1. `compute_bma_weights` (`EXACT_BERNOULLI_BMA`):
   Computes exact posterior model probabilities given a fixed candidate model set,
   strictly positive priors summing to 1, and exact Bernoulli marginal likelihoods
   evaluated on the IDENTICAL resolved event dataset D (zero epsilon clipping;
   log-sum-exp normalization; weights verified non-negative and summing to 1).
   Labeled `weighting_semantics = "POSTERIOR_MODEL_PROBABILITY"`.
2. `combine_weights_by_score` (`SCORE_WEIGHTED_COMBINATION`) & equal-weight blend:
   Historical score-based weighting (softmax of negative mean Brier score).
   Explicitly labeled `weighting_semantics = "FORECAST_COMBINATION_NOT_POSTERIOR"`
   and `is_posterior_model_probability = False`.

`evaluate_bma_replay` runs strict chronological predict-then-update replay on full
raw `forecast.v1` JSONL streams, enforcing `observed_at < cutoff`, `target_at < cutoff`,
outcome-version-aware PIT lookup, and exact common-event intersections across models.

No live/private data, forecast.v1 mutation, STAT formula change, ECON registry edit,
PERF ledger write, AOS decision, ranking, promotion, or execution authority.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from .bayes_binned_calibration import (
        _collect_outcome_versions,
        _effective_outcome_before_cutoff,
    )
    from .bayes_event_rate import _require_positive_finite_float
    from .stat_probability_calibration import (
        BASE_FLAGS,
        _parse_forecast_v1_stream,
        _parse_iso_utc,
        _require_binary_y,
        _require_prob,
        _require_sha256,
        _semantic_event_definition,
        load_strict_json,
        load_strict_jsonl,
        score_binary_predictions,
        sha256_hex,
    )
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from scripts.bayes_binned_calibration import (
        _collect_outcome_versions,
        _effective_outcome_before_cutoff,
    )
    from scripts.bayes_event_rate import _require_positive_finite_float
    from scripts.stat_probability_calibration import (
        BASE_FLAGS,
        _parse_forecast_v1_stream,
        _parse_iso_utc,
        _require_binary_y,
        _require_prob,
        _require_sha256,
        _semantic_event_definition,
        load_strict_json,
        load_strict_jsonl,
        score_binary_predictions,
        sha256_hex,
    )

VERSION = "BAYES_V030_BMA"
WEIGHT_TOL = 1e-12
DEFAULT_SCORE_ETA = 10.0

PROTOCOL_CORE: Dict[str, Any] = {
    "protocol_id": VERSION,
    "status": "FROZEN_OFFLINE_SYNTHETIC",
    "scope": "OFFLINE_SYNTHETIC_ONLY",
    "likelihood": "EXACT_BERNOULLI_COMMON_EVENTS_NO_CLIPPING",
    "normalization": "LOG_SUM_EXP",
    "weight_tolerance": WEIGHT_TOL,
    "score_combination_rule": "SOFTMAX_NEGATIVE_MEAN_BRIER",
    "score_combination_default_eta": DEFAULT_SCORE_ETA,
    "real_data_authorized": False,
}
PROTOCOL_HASH = sha256_hex(PROTOCOL_CORE)


def _validate_priors(model_priors: Dict[str, float]) -> Dict[str, float]:
    if not isinstance(model_priors, dict) or not model_priors:
        raise ValueError("PRIORS_INVALID")
    out: Dict[str, float] = {}
    for model, val in model_priors.items():
        if not isinstance(model, str) or not model.strip():
            raise ValueError("MODEL_ID_INVALID")
        out[model] = _require_positive_finite_float(val, f"prior:{model}")
    total = math.fsum(out.values())
    if not math.isfinite(total) or abs(total - 1.0) > WEIGHT_TOL:
        raise ValueError("PRIORS_DO_NOT_SUM_TO_ONE")
    return {k: out[k] for k in sorted(out)}


def _validate_simplex_weights(weights: Dict[str, float]) -> Dict[str, float]:
    if not weights:
        raise ValueError("WEIGHTS_EMPTY")
    for m, w in weights.items():
        if type(w) is not float or not math.isfinite(w) or w < 0.0:
            raise ValueError(f"WEIGHT_INVALID:{m}")
    total = math.fsum(weights.values())
    if not math.isfinite(total) or abs(total - 1.0) > WEIGHT_TOL:
        raise ValueError("WEIGHTS_DO_NOT_SUM_TO_ONE")
    return weights


def _bernoulli_log_likelihood(probs: Sequence[float], outcomes: Sequence[int]) -> Optional[float]:
    """Exact Bernoulli log marginal likelihood; returns None if any event has zero probability."""
    terms: List[float] = []
    for p, y in zip(probs, outcomes):
        if y == 1:
            if p == 1.0:
                terms.append(0.0)
            elif p == 0.0:
                return None
            else:
                terms.append(math.log(p))
        else:
            if p == 0.0:
                terms.append(0.0)
            elif p == 1.0:
                return None
            else:
                terms.append(math.log1p(-p))
    total = math.fsum(terms)
    if not math.isfinite(total):
        return None
    return total


def compute_bma_weights(
    *,
    model_priors: Dict[str, float],
    history_predictions: Dict[str, Sequence[float]],
    history_outcomes: Sequence[int],
) -> Dict[str, Any]:
    """Compute exact Bernoulli BMA posterior model probabilities on common events."""
    priors = _validate_priors(model_priors)
    models = sorted(priors.keys())
    if not isinstance(history_predictions, dict) or sorted(history_predictions.keys()) != models:
        raise ValueError("HISTORY_MODELS_MISMATCH")

    ys = [_require_binary_y(y, "history_outcome") for y in history_outcomes]
    n = len(ys)
    validated_preds: Dict[str, List[float]] = {}
    for m in models:
        seq = history_predictions[m]
        if not isinstance(seq, (list, tuple)) or len(seq) != n:
            raise ValueError(f"HISTORY_LENGTH_MISMATCH:{m}")
        validated_preds[m] = [_require_prob(p, f"history_p:{m}") for p in seq]

    if n == 0:
        w = _validate_simplex_weights({m: priors[m] for m in models})
        return {
            **BASE_FLAGS,
            "method": "EXACT_BERNOULLI_BMA",
            "weighting_semantics": "POSTERIOR_MODEL_PROBABILITY",
            "is_posterior_model_probability": True,
            "status": "PRIOR_ONLY",
            "n_history": 0,
            "priors": priors,
            "log_marginal_likelihoods": {m: 0.0 for m in models},
            "zero_likelihood_models": [],
            "weights": w,
        }

    log_liks: Dict[str, Optional[float]] = {}
    log_unnorm: Dict[str, float] = {}
    zero_models: List[str] = []
    for m in models:
        ll = _bernoulli_log_likelihood(validated_preds[m], ys)
        log_liks[m] = ll
        if ll is None:
            zero_models.append(m)
        else:
            log_unnorm[m] = math.log(priors[m]) + ll

    if not log_unnorm:
        return {
            **BASE_FLAGS,
            "method": "EXACT_BERNOULLI_BMA",
            "weighting_semantics": "POSTERIOR_MODEL_PROBABILITY",
            "is_posterior_model_probability": True,
            "status": "UNDEFINED_ALL_ZERO_LIKELIHOOD",
            "n_history": n,
            "priors": priors,
            "log_marginal_likelihoods": log_liks,
            "zero_likelihood_models": zero_models,
            "weights": None,
        }

    max_log = max(log_unnorm.values())
    exps = {m: (math.exp(log_unnorm[m] - max_log) if m in log_unnorm else 0.0) for m in models}
    denom = math.fsum(exps.values())
    if not math.isfinite(denom) or denom <= 0.0:
        raise ValueError("BMA_NORMALIZATION_OVERFLOW")

    weights = _validate_simplex_weights({m: exps[m] / denom for m in models})
    return {
        **BASE_FLAGS,
        "method": "EXACT_BERNOULLI_BMA",
        "weighting_semantics": "POSTERIOR_MODEL_PROBABILITY",
        "is_posterior_model_probability": True,
        "status": "POSTERIOR_UPDATED",
        "n_history": n,
        "priors": priors,
        "log_marginal_likelihoods": log_liks,
        "zero_likelihood_models": zero_models,
        "weights": weights,
    }


def combine_weights_by_score(
    *,
    mean_brier_scores: Dict[str, float],
    eta: float = DEFAULT_SCORE_ETA,
) -> Dict[str, Any]:
    """Compute score-based forecast combination weights (NOT posterior model probabilities)."""
    eta_f = _require_positive_finite_float(eta, "eta")
    if not isinstance(mean_brier_scores, dict) or not mean_brier_scores:
        raise ValueError("SCORES_INVALID")
    models = sorted(mean_brier_scores.keys())
    scores: Dict[str, float] = {}
    for m in models:
        if not isinstance(m, str) or not m.strip():
            raise ValueError("MODEL_ID_INVALID")
        v = mean_brier_scores[m]
        if type(v) not in (int, float) or not math.isfinite(float(v)) or not (0.0 <= float(v) <= 1.0):
            raise ValueError(f"BRIER_SCORE_INVALID:{m}")
        scores[m] = float(v)

    logits = {m: -eta_f * scores[m] for m in models}
    max_logit = max(logits.values())
    exps = {m: math.exp(logits[m] - max_logit) for m in models}
    denom = math.fsum(exps.values())
    if not math.isfinite(denom) or denom <= 0.0:
        raise ValueError("SCORE_NORMALIZATION_OVERFLOW")

    weights = _validate_simplex_weights({m: exps[m] / denom for m in models})
    return {
        **BASE_FLAGS,
        "method": "SCORE_WEIGHTED_COMBINATION",
        "weighting_semantics": "FORECAST_COMBINATION_NOT_POSTERIOR",
        "is_posterior_model_probability": False,
        "eta": eta_f,
        "mean_brier_scores": scores,
        "weights": weights,
    }


def predict_weighted_probability(
    *,
    weights: Dict[str, float],
    forecasts: Dict[str, float],
) -> float:
    """Compute convex combination of candidate probabilities."""
    w = _validate_simplex_weights(dict(weights))
    models = sorted(w.keys())
    if not isinstance(forecasts, dict) or sorted(forecasts.keys()) != models:
        raise ValueError("FORECAST_MODELS_MISMATCH")
    terms = [w[m] * _require_prob(forecasts[m], f"forecast:{m}") for m in models]
    combined = math.fsum(terms)
    if not math.isfinite(combined):
        raise ValueError("COMBINED_PROBABILITY_INVALID")
    # Guard only floating-point rounding sliver on convex combinations (e.g. 1.0 + 1e-16).
    if -1e-12 <= combined < 0.0:
        return 0.0
    if 1.0 < combined <= 1.0 + 1e-12:
        return 1.0
    if not (0.0 <= combined <= 1.0):
        raise ValueError("COMBINED_PROBABILITY_OUT_OF_RANGE")
    return combined


def evaluate_bma_replay(
    records: Iterable[Dict[str, Any]],
    *,
    as_of: str,
    model_priors: Dict[str, float],
    score_eta: float = DEFAULT_SCORE_ETA,
    expected_contract_hash: Optional[str] = None,
    baseline_p_fixed: Optional[float] = None,
    hide_post_as_of_outcomes: bool = False,
) -> Dict[str, Any]:
    """Run strict predict-then-update BMA replay on a full forecast.v1 JSONL stream."""
    priors = _validate_priors(model_priors)
    models = sorted(priors.keys())
    eta_f = _require_positive_finite_float(score_eta, "score_eta")
    if baseline_p_fixed is not None:
        baseline_p_fixed = _require_prob(baseline_p_fixed, "baseline_p_fixed")
    if expected_contract_hash is not None:
        _require_sha256(expected_contract_hash, "expected_contract_hash")
    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")

    rec_list = list(records)
    (
        universes,
        events,
        event_times,
        forecasts_by_slot,
        _decisions_by_fc,
        effective_outcomes,
        duplicates_ignored,
    ) = _parse_forecast_v1_stream(
        rec_list,
        as_of_dt=as_of_dt,
        expected_contract_hash=expected_contract_hash,
        hide_post_as_of_outcomes=hide_post_as_of_outcomes,
    )
    outcome_versions = _collect_outcome_versions(rec_list, as_of_dt=as_of_dt)

    # Cohort isolation includes calendar and source_id.
    groups: Dict[Tuple[str, str, str, str, str, str], Dict[str, Any]] = {}
    for eid in sorted(events):
        ev = events[eid]
        sem_def = _semantic_event_definition(ev["event_definition"])
        def_hash = sha256_hex(sem_def)
        gkey = (ev["protocol_hash"], def_hash, ev["horizon"], ev["currency"], ev["calendar"], ev["source_id"])
        bucket = groups.get(gkey)
        if bucket is None:
            bucket = {
                "protocol_hash": ev["protocol_hash"],
                "event_definition_hash": def_hash,
                "event_definition": sem_def,
                "horizon": ev["horizon"],
                "currency": ev["currency"],
                "calendar": ev["calendar"],
                "source_id": ev["source_id"],
                "events": [],
            }
            groups[gkey] = bucket
        bucket["events"].append(ev)

    equal_w = _validate_simplex_weights({m: 1.0 / len(models) for m in models})
    ref_p = baseline_p_fixed

    def _score(ps: Sequence[float], outcomes: Sequence[int]) -> Dict[str, Any]:
        if ref_p is None:
            if not outcomes:
                return {
                    **BASE_FLAGS,
                    "status": "INSUFFICIENT_EVIDENCE",
                    "n": 0,
                    "brier": {"value": None, "status": "UNDEFINED"},
                    "bss": {"value": None, "status": "UNDEFINED", "reason": "NO_PRE_FIXED_BASELINE"},
                    "log_loss": {"value": None, "status": "UNDEFINED", "infinite_error_count": 0},
                }
            res = score_binary_predictions(ps, outcomes, reference_probability=0.5)
            res["bss"] = {"value": None, "status": "UNDEFINED", "reason": "NO_PRE_FIXED_BASELINE", "reference_brier": None}
            return res
        return score_binary_predictions(ps, outcomes, reference_probability=ref_p)

    cohorts_out: List[Dict[str, Any]] = []
    for gkey in sorted(groups.keys()):
        bucket = groups[gkey]
        ordered = sorted(bucket["events"], key=lambda e: (event_times[e["event_id"]][0], e["event_id"]))
        matched_ids: List[str] = []
        excluded_events: Dict[str, Dict[str, str]] = {}
        training_exclusions: Counter[str] = Counter()
        predictions: List[Dict[str, Any]] = []

        bma_ps: List[float] = []
        bma_ys: List[int] = []
        eq_ps: List[float] = []
        score_ps: List[float] = []
        model_ps: Dict[str, List[float]] = {m: [] for m in models}
        undefined_bma_count = 0

        for ev in ordered:
            eid = ev["event_id"]
            uni = universes[ev["universe_id"]]
            if not all(m in uni["expected_model_versions"] for m in models):
                excluded_events[eid] = {
                    m: ("IN_UNIVERSE" if m in uni["expected_model_versions"] else "NOT_IN_MODEL_UNIVERSE")
                    for m in models
                }
                continue

            eval_out = effective_outcomes[eid]
            cur_statuses: Dict[str, str] = {}
            cur_fcs: Dict[str, float] = {}
            for m in models:
                fc = forecasts_by_slot.get((eid, m, ev["protocol_hash"]))
                if fc is None:
                    cur_statuses[m] = "MISSING"
                elif fc["status"] != "FORECAST":
                    cur_statuses[m] = fc["status"]
                else:
                    cur_statuses[m] = "FORECAST"
                    cur_fcs[m] = float(fc["p"])

            if len(cur_fcs) != len(models) or eval_out["resolution"] != "RESOLVED":
                if eval_out["resolution"] != "RESOLVED":
                    for m in models:
                        if cur_statuses[m] == "FORECAST":
                            cur_statuses[m] = f"OUTCOME_{eval_out['resolution']}"
                excluded_events[eid] = cur_statuses
                continue

            cutoff_dt, _ = event_times[eid]
            y_eval = int(eval_out["y"])

            # Common resolved prior dataset D strictly before cutoff_dt (with overlap purge).
            hist_preds: Dict[str, List[float]] = {m: [] for m in models}
            hist_ys: List[int] = []
            for prev_ev in ordered:
                prev_eid = prev_ev["event_id"]
                if prev_eid == eid:
                    continue
                _, prev_target_dt = event_times[prev_eid]
                prev_eff, excl_reason = _effective_outcome_before_cutoff(
                    outcome_versions.get(prev_eid, ()),
                    cutoff_dt=cutoff_dt,
                )
                if prev_eff is None:
                    if excl_reason in ("EQUAL_TO_CUTOFF", "POST_CUTOFF_OUTCOME"):
                        training_exclusions[excl_reason] += 1
                    continue
                if prev_target_dt >= cutoff_dt:
                    training_exclusions["OVERLAPPING_HORIZON"] += 1
                    continue
                prev_fcs: Dict[str, float] = {}
                for m in models:
                    pfc = forecasts_by_slot.get((prev_eid, m, prev_ev["protocol_hash"]))
                    if pfc is not None and pfc["status"] == "FORECAST":
                        prev_fcs[m] = float(pfc["p"])
                if len(prev_fcs) != len(models):
                    training_exclusions["INCOMPLETE_MODEL_SET"] += 1
                    continue
                for m in models:
                    hist_preds[m].append(prev_fcs[m])
                hist_ys.append(int(prev_eff["y"]))

            bma = compute_bma_weights(
                model_priors=priors,
                history_predictions=hist_preds,
                history_outcomes=hist_ys,
            )
            if bma["weights"] is None:
                bma_p: Optional[float] = None
                undefined_bma_count += 1
            else:
                bma_p = predict_weighted_probability(weights=bma["weights"], forecasts=cur_fcs)
                bma_ps.append(bma_p)
                bma_ys.append(y_eval)

            eq_p = predict_weighted_probability(weights=equal_w, forecasts=cur_fcs)
            eq_ps.append(eq_p)

            if hist_ys:
                mean_briers = {
                    m: math.fsum((p - y) ** 2 for p, y in zip(hist_preds[m], hist_ys)) / len(hist_ys)
                    for m in models
                }
                sc_res = combine_weights_by_score(mean_brier_scores=mean_briers, eta=eta_f)
                score_w = sc_res["weights"]
            else:
                score_w = equal_w
            score_p = predict_weighted_probability(weights=score_w, forecasts=cur_fcs)
            score_ps.append(score_p)

            for m in models:
                model_ps[m].append(cur_fcs[m])
            matched_ids.append(eid)

            predictions.append({
                "event_id": eid,
                "cutoff": ev["cutoff"],
                "y": y_eval,
                "n_history_common": len(hist_ys),
                "bma_status": bma["status"],
                "bma_weights": bma["weights"],
                "bma_p": bma_p,
                "equal_weight_p": eq_p,
                "score_weights": score_w,
                "score_combination_p": score_p,
                "model_forecasts": cur_fcs,
            })

        matched_ys = [row["y"] for row in predictions]
        def_rows = [row for row in predictions if row["bma_p"] is not None]
        def_ids = [row["event_id"] for row in def_rows]
        def_ys = [row["y"] for row in def_rows]
        common_defined_cmp = {
            "bma": _score([row["bma_p"] for row in def_rows], def_ys),
            "equal_weight": _score([row["equal_weight_p"] for row in def_rows], def_ys),
            "score_combination": _score([row["score_combination_p"] for row in def_rows], def_ys),
            "individual_models": {
                m: _score([row["model_forecasts"][m] for row in def_rows], def_ys)
                for m in models
            },
        }
        methods_out: Dict[str, Any] = {
            "bma": {
                "weighting_semantics": "POSTERIOR_MODEL_PROBABILITY",
                "is_posterior_model_probability": True,
                "undefined_event_count": undefined_bma_count,
                "matched_defined_event_count": len(def_rows),
                "sample_mismatch_with_comparators": undefined_bma_count > 0,
                "metrics": _score(bma_ps, bma_ys),
            },
            "equal_weight": {
                "weighting_semantics": "FORECAST_COMBINATION_NOT_POSTERIOR",
                "is_posterior_model_probability": False,
                "metrics": _score(eq_ps, matched_ys),
            },
            "score_combination": {
                "weighting_semantics": "FORECAST_COMBINATION_NOT_POSTERIOR",
                "is_posterior_model_probability": False,
                "eta": eta_f,
                "metrics": _score(score_ps, matched_ys),
            },
            "individual_models": {
                m: _score(model_ps[m], matched_ys)
                for m in models
            },
        }
        cohorts_out.append({
            "group": {
                "protocol_hash": bucket["protocol_hash"],
                "event_definition_hash": bucket["event_definition_hash"],
                "event_definition": bucket["event_definition"],
                "horizon": bucket["horizon"],
                "currency": bucket["currency"],
                "calendar": bucket["calendar"],
                "source_id": bucket["source_id"],
                "candidate_models": models,
                "model_priors": priors,
            },
            "matched_event_ids": matched_ids,
            "matched_event_count": len(matched_ids),
            "matched_defined_bma_event_ids": def_ids,
            "matched_defined_bma_event_count": len(def_ids),
            "n_excluded_all_zero_likelihood": undefined_bma_count,
            "common_defined_bma_comparison": common_defined_cmp,
            "excluded_events": excluded_events,
            "training_exclusions": dict(sorted(training_exclusions.items())),
            "methods": methods_out,
            "predictions": predictions,
        })

    return {
        **BASE_FLAGS,
        "version": VERSION,
        "protocol_hash": PROTOCOL_HASH,
        "protocol": PROTOCOL_CORE,
        "as_of": as_of_iso,
        "hide_post_as_of_outcomes": hide_post_as_of_outcomes,
        "duplicates_ignored": duplicates_ignored,
        "econ_registry_modified": False,
        "cohorts": cohorts_out,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline BAYES 0.3 Bayesian Model Averaging evaluator")
    parser.add_argument("--input", required=True, help="Path to full forecast.v1 JSONL stream")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 replay timestamp")
    parser.add_argument("--priors-json", required=True, help="JSON file mapping candidate model_version -> prior probability")
    parser.add_argument("--score-eta", type=float, default=DEFAULT_SCORE_ETA, help="Softmax temperature for score-based combination")
    parser.add_argument("--baseline-p", type=float, default=None, help="Optional pre-fixed constant BSS reference")
    parser.add_argument("--expected-contract-hash", default=None, help="Optional forecast.v1 protocol_hash check")
    parser.add_argument("--hide-post-as-of-outcomes", action="store_true", help="Mask post-as_of outcomes as PENDING")
    parser.add_argument("--out", default=None, help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        records = load_strict_jsonl(args.input)
        priors = load_strict_json(args.priors_json)
        report = evaluate_bma_replay(
            records,
            as_of=args.as_of,
            model_priors=priors,
            score_eta=args.score_eta,
            expected_contract_hash=args.expected_contract_hash,
            baseline_p_fixed=args.baseline_p,
            hide_post_as_of_outcomes=args.hide_post_as_of_outcomes,
        )
    except (OSError, ValueError) as exc:
        print(f"BAYES_V030_BLOCKED {exc}", file=sys.stderr)
        return 1

    rendered = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
