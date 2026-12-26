#!/usr/bin/env python3
"""Offline binned Bayesian calibration & point-in-time replay (BAYES 0.2, research only).

Pure Python standard-library module implementing the frozen offline synthetic
BAYES 0.2 protocol (`BAYES_V020_BINNED_CALIBRATION`):
- Reuses `scripts/bayes_event_rate.py` (`estimate_event_rate`) for conjugate
  Beta-Bernoulli updates per pre-fixed probability bin.
- Reuses `scripts/stat_probability_calibration.py` (`BIN_SPEC`, `_bin_index`,
  `score_binary_predictions`, `estimate_calibration_slope`, stream validator).
- Enforces strict predict-then-update replay (`observed_at < cutoff` and
  `target_at < cutoff`), version-aware point-in-time outcome lookup so late
  revisions cannot leak backwards, multi-model event deduplication for the
  historical base rate, and cohort isolation including `calendar` & `source_id`.

Does not mutate forecast.v1, STAT calibration.v1, ECON prospective registries,
PERF ledgers, AOS decisions, databases, or frontend bundles.
No live/private data, ranking, promotion, execution, or provider authority.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from .bayes_event_rate import _require_positive_finite_float, estimate_event_rate
    from .stat_probability_calibration import (
        BASE_FLAGS,
        BIN_COUNT,
        BIN_SPEC,
        _bin_index,
        _parse_forecast_v1_stream,
        _parse_iso_utc,
        _require_prob,
        _require_sha256,
        _semantic_event_definition,
        _sigmoid,
        estimate_calibration_slope,
        load_strict_jsonl,
        score_binary_predictions,
        sha256_hex,
    )
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from scripts.bayes_event_rate import _require_positive_finite_float, estimate_event_rate
    from scripts.stat_probability_calibration import (
        BASE_FLAGS,
        BIN_COUNT,
        BIN_SPEC,
        _bin_index,
        _parse_forecast_v1_stream,
        _parse_iso_utc,
        _require_prob,
        _require_sha256,
        _semantic_event_definition,
        _sigmoid,
        estimate_calibration_slope,
        load_strict_jsonl,
        score_binary_predictions,
        sha256_hex,
    )

VERSION = "BAYES_V021_BINNED_CALIBRATION"
PROTOCOL_CORE: Dict[str, Any] = {
    "protocol_id": VERSION,
    "supersedes": "BAYES_V020_BINNED_CALIBRATION",
    "supersedes_hash": "92877a28534904576fd1e6e0401404090f0b9968423a4f91c63c4b70311d5e95",
    "status": "FROZEN_OFFLINE_SYNTHETIC",
    "frozen_date_taipei": "2026-12-26",
    "scope": "OFFLINE_SYNTHETIC_ONLY",
    "event_definition_default": "TOTAL_RETURN_GT_ZERO",
    "horizon_default": "5TD",
    "currency_default": "TWD",
    "bin_spec": dict(BIN_SPEC),
    "prior_family": "MIDPOINT_CENTERED_BETA",
    "prior_midpoint_formula": "alpha_b = kappa * m_b, beta_b = kappa * (1 - m_b), m_b = (b + 0.5) / 10",
    "primary_kappa": 10.0,
    "sensitivity_kappas": [2.0, 10.0, 50.0],
    "min_bin_trials_for_update": 1,
    "sparse_bin_threshold": 10,
    "empty_bin_fallback": "FALLBACK_RAW_P_EMPTY_BIN",
    "min_improvement_delta_brier": -0.005,
    "min_effective_sample": 200,
    "stop_checks_sensitivity_sign": True,
    "block_bootstrap": {
        "block_length_days": 5,
        "block_basis": "OBSERVED_CUTOFF_DATE_INDEX",
        "p_value_basis": "UNCENTERED_SIGN_TAIL_DESCRIPTIVE",
        "n_resamples": 2000,
        "seed": 20261226,
        "confidence_level": 0.95,
        "multiplicity_correction": "HOLM_BONFERRONI",
    },
    "multi_model_dedup": {
        "bin_calibration_key": ["cohort_key", "model_version", "event_id"],
        "historical_base_rate_key": ["cohort_key", "event_id"],
    },
    "real_data_authorized": False,
}
PROTOCOL_HASH = sha256_hex(PROTOCOL_CORE)


def bin_prior(bin_index: int, kappa: float) -> Tuple[float, float]:
    """Return midpoint-centered Beta(alpha_b, beta_b) prior parameters for a bin."""
    if type(bin_index) is not int or not (0 <= bin_index < BIN_COUNT):
        raise ValueError("BIN_INDEX_INVALID")
    k = _require_positive_finite_float(kappa, "kappa")
    midpoint = (bin_index + 0.5) / float(BIN_COUNT)
    alpha_b = k * midpoint
    beta_b = k * (1.0 - midpoint)
    if not (math.isfinite(alpha_b) and math.isfinite(beta_b) and alpha_b > 0.0 and beta_b > 0.0):
        raise ValueError("PRIOR_OVERFLOW:kappa")
    return alpha_b, beta_b


def _collect_outcome_versions(
    records: Sequence[Dict[str, Any]],
    *,
    as_of_dt: datetime,
) -> Dict[str, List[Dict[str, Any]]]:
    """Index already-validated OUTCOME versions (observed_at <= as_of_dt) per event_id."""
    by_event: Dict[str, Dict[int, Dict[str, Any]]] = {}
    for rec in records:
        if rec.get("record_type") != "OUTCOME":
            continue
        obs_dt, obs_iso = _parse_iso_utc(rec["observed_at"], "observed_at")
        if obs_dt > as_of_dt:
            continue
        eid = rec["event_id"]
        ver = rec["outcome_version"]
        by_event.setdefault(eid, {})[ver] = {
            "event_id": eid,
            "outcome_version": ver,
            "observed_dt": obs_dt,
            "observed_at": obs_iso,
            "resolution": rec["resolution"],
            "y": rec["y"],
        }
    return {
        eid: [versions[v] for v in sorted(versions)]
        for eid, versions in by_event.items()
    }


def _effective_outcome_before_cutoff(
    versions: Sequence[Dict[str, Any]],
    *,
    cutoff_dt: datetime,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Return latest outcome version strictly before cutoff_dt, or exclusion reason."""
    if not versions:
        return None, "NO_OUTCOME"
    strictly_prior = [v for v in versions if v["observed_dt"] < cutoff_dt]
    if not strictly_prior:
        if any(v["observed_dt"] == cutoff_dt for v in versions):
            return None, "EQUAL_TO_CUTOFF"
        return None, "POST_CUTOFF_OUTCOME"
    eff = max(strictly_prior, key=lambda v: (v["outcome_version"], v["observed_dt"]))
    if eff["resolution"] != "RESOLVED":
        return None, f"OUTCOME_{eff['resolution']}"
    return eff, None


def _select_eligible_prior(
    history_rows: Sequence[Dict[str, Any]],
    *,
    eval_cutoff_dt: datetime,
    exclude_event_id: str,
) -> Tuple[List[Dict[str, Any]], Counter[str]]:
    """Filter candidate historical rows enforcing strict cutoff and overlap purge."""
    eligible: List[Dict[str, Any]] = []
    exclusions: Counter[str] = Counter()
    for row in history_rows:
        if row["event_id"] == exclude_event_id:
            continue
        obs_dt = row["observed_dt"]
        if obs_dt == eval_cutoff_dt:
            exclusions["EQUAL_TO_CUTOFF"] += 1
            continue
        if obs_dt > eval_cutoff_dt:
            exclusions["POST_CUTOFF_OUTCOME"] += 1
            continue
        if row["target_dt"] >= eval_cutoff_dt:
            exclusions["OVERLAPPING_HORIZON"] += 1
            continue
        if row["resolution"] != "RESOLVED":
            exclusions[f"OUTCOME_{row['resolution']}"] += 1
            continue
        eligible.append(row)
    return eligible, exclusions


def _holm_bonferroni(p_values: Sequence[Optional[float]]) -> List[Optional[float]]:
    """Apply Holm-Bonferroni step-down multiplicity adjustment (preserving None)."""
    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None]
    out: List[Optional[float]] = [None] * len(p_values)
    if not indexed:
        return out
    indexed.sort(key=lambda pair: pair[1])
    m = len(indexed)
    running_max = 0.0
    for rank, (orig_idx, p_val) in enumerate(indexed):
        adj = min(1.0, p_val * (m - rank))
        running_max = max(running_max, adj)
        out[orig_idx] = running_max
    return out


def _time_block_bootstrap(
    dated_deltas: Sequence[Tuple[str, float]],
    *,
    block_length_days: int,
    n_resamples: int,
    seed: int,
    confidence_level: float = 0.95,
) -> Dict[str, Any]:
    """Deterministic moving circular time-block bootstrap on cutoff-date blocks."""
    if type(block_length_days) is not int or block_length_days < 1:
        raise ValueError("BOOTSTRAP_BLOCK_LENGTH_INVALID")
    if type(n_resamples) is not int or n_resamples < 1:
        raise ValueError("BOOTSTRAP_RESAMPLES_INVALID")
    if type(seed) is not int:
        raise ValueError("BOOTSTRAP_SEED_INVALID")
    if not (0.0 < confidence_level < 1.0):
        raise ValueError("BOOTSTRAP_CONFIDENCE_INVALID")

    by_date: Dict[str, Tuple[float, int]] = {}
    for d_str, delta in dated_deltas:
        prev_sum, prev_cnt = by_date.get(d_str, (0.0, 0))
        by_date[d_str] = (prev_sum + delta, prev_cnt + 1)

    dates = sorted(by_date.keys())
    n_blocks = len(dates)
    if n_blocks < 2:
        return {
            "status": "INSUFFICIENT_BLOCKS_FOR_BOOTSTRAP",
            "n_date_blocks": n_blocks,
            "block_length_days": block_length_days,
            "n_resamples": n_resamples,
            "seed": seed,
            "confidence_level": confidence_level,
            "ci_lower": None,
            "ci_upper": None,
            "two_sided_p_value": None,
            "observed_delta_brier": None,
            "statistical_inference": False,
        }

    block_sums = [by_date[d][0] for d in dates]
    block_cnts = [by_date[d][1] for d in dates]
    total_cnt = sum(block_cnts)
    obs_delta = math.fsum(block_sums) / total_cnt if total_cnt else None

    eff_len = min(block_length_days, n_blocks)
    n_picks = math.ceil(n_blocks / eff_len)
    rng = random.Random(seed)

    draws: List[float] = []
    for _ in range(n_resamples):
        s_acc = 0.0
        c_acc = 0
        taken = 0
        for _ in range(n_picks):
            start = rng.randrange(n_blocks)
            for offset in range(eff_len):
                if taken >= n_blocks:
                    break
                idx = (start + offset) % n_blocks
                s_acc += block_sums[idx]
                c_acc += block_cnts[idx]
                taken += 1
        draws.append(s_acc / c_acc)

    draws.sort()
    alpha = 1.0 - confidence_level
    lo_idx = max(0, min(n_resamples - 1, int(math.floor((alpha / 2.0) * (n_resamples - 1)))))
    hi_idx = max(0, min(n_resamples - 1, int(math.ceil((1.0 - alpha / 2.0) * (n_resamples - 1)))))

    # Uncentered percentile sign-tail diagnostic (descriptive only; statistical_inference=False).
    # Blocks slice sorted unique observed cutoff dates by index, not calendar-day gaps.
    p_ge = sum(1 for v in draws if v >= 0.0) / n_resamples
    p_le = sum(1 for v in draws if v <= 0.0) / n_resamples
    p_two = min(1.0, 2.0 * min(p_ge, p_le))

    return {
        "status": "DESCRIPTIVE_BOOTSTRAP_COMPLETE",
        "n_date_blocks": n_blocks,
        "block_length_days": block_length_days,
        "block_basis": "OBSERVED_CUTOFF_DATE_INDEX",
        "p_value_basis": "UNCENTERED_SIGN_TAIL_DESCRIPTIVE",
        "effective_block_length_days": eff_len,
        "n_resamples": n_resamples,
        "seed": seed,
        "confidence_level": confidence_level,
        "observed_delta_brier": obs_delta,
        "ci_lower": draws[lo_idx],
        "ci_upper": draws[hi_idx],
        "two_sided_p_value": p_two,
        "statistical_inference": False,
    }


def _evaluate_model_kappa(
    *,
    group_events: Sequence[Dict[str, Any]],
    event_times: Dict[str, Tuple[datetime, datetime]],
    outcome_versions: Dict[str, List[Dict[str, Any]]],
    forecasts_by_slot: Dict[Tuple[str, str, str], Dict[str, Any]],
    effective_outcomes: Dict[str, Dict[str, Any]],
    universes: Dict[str, Dict[str, Any]],
    model: str,
    kappa: float,
    baseline_p_fixed: Optional[float],
    is_synthetic: bool,
    run_bootstrap: bool,
    block_length_days: int,
    n_resamples: int,
    seed: int,
    include_details: bool,
) -> Dict[str, Any]:
    ordered_events = sorted(group_events, key=lambda e: (event_times[e["event_id"]][0], e["event_id"]))
    training_exclusions: Counter[str] = Counter()
    predictions: List[Dict[str, Any]] = []

    raw_ps: List[float] = []
    cal_ps: List[float] = []
    ys: List[int] = []
    dated_deltas: List[Tuple[str, float]] = []

    updated_cal_ps: List[float] = []
    updated_raw_ps: List[float] = []
    updated_ys: List[int] = []
    fallback_ps: List[float] = []
    fallback_ys: List[int] = []
    sparse_cal_ps: List[float] = []
    sparse_ys: List[int] = []

    hist_matched_ps: List[float] = []
    hist_matched_raw_ps: List[float] = []
    hist_matched_cal_ps: List[float] = []
    hist_matched_ys: List[int] = []

    log_matched_ps: List[float] = []
    log_matched_raw_ps: List[float] = []
    log_matched_cal_ps: List[float] = []
    log_matched_ys: List[int] = []
    logistic_not_estimable: Counter[str] = Counter()

    for ev in ordered_events:
        eid = ev["event_id"]
        uni = universes[ev["universe_id"]]
        if model not in uni["expected_model_versions"]:
            continue
        fc = forecasts_by_slot.get((eid, model, ev["protocol_hash"]))
        if fc is None or fc["status"] != "FORECAST":
            continue
        eval_out = effective_outcomes[eid]
        if eval_out["resolution"] != "RESOLVED":
            continue

        cutoff_dt, _ = event_times[eid]
        p_raw = float(fc["p"])
        y_eval = int(eval_out["y"])
        b_idx = _bin_index(p_raw)

        # Deduplicated historical base rate across ALL models in cohort (keyed by event_id)
        base_s = 0
        base_n = 0
        # Model-specific prior rows for binned Bayes & logistic recalibration
        bin_s = 0
        bin_n = 0
        prior_model_ps: List[float] = []
        prior_model_ys: List[int] = []

        for prev_ev in ordered_events:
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

            prev_y = int(prev_eff["y"])
            base_n += 1
            base_s += prev_y

            prev_fc = forecasts_by_slot.get((prev_eid, model, prev_ev["protocol_hash"]))
            if prev_fc is not None and prev_fc["status"] == "FORECAST":
                prev_p = float(prev_fc["p"])
                prior_model_ps.append(prev_p)
                prior_model_ys.append(prev_y)
                if _bin_index(prev_p) == b_idx:
                    bin_n += 1
                    bin_s += prev_y

        alpha_b, beta_b = bin_prior(b_idx, kappa)
        est_bin = estimate_event_rate(successes=bin_s, trials=bin_n, alpha=alpha_b, beta=beta_b)
        if est_bin["status"] == "PRIOR_ONLY":
            p_cal = p_raw
            cal_source = "FALLBACK_RAW_P_EMPTY_BIN"
            is_sparse = False
            fallback_ps.append(p_cal)
            fallback_ys.append(y_eval)
        else:
            p_cal = est_bin["predictive_probability"]
            cal_source = "BAYES_BIN_UPDATED"
            is_sparse = bin_n < PROTOCOL_CORE["sparse_bin_threshold"]
            updated_cal_ps.append(p_cal)
            updated_raw_ps.append(p_raw)
            updated_ys.append(y_eval)
            if is_sparse:
                sparse_cal_ps.append(p_cal)
                sparse_ys.append(y_eval)

        p_hist: Optional[float] = (base_s / base_n) if base_n > 0 else None
        if p_hist is not None:
            hist_matched_ps.append(p_hist)
            hist_matched_raw_ps.append(p_raw)
            hist_matched_cal_ps.append(p_cal)
            hist_matched_ys.append(y_eval)

        p_log: Optional[float] = None
        log_status = "NOT_ESTIMATED"
        if p_raw == 0.0 or p_raw == 1.0:
            log_status = "BOUNDARY_PROBABILITY_INFINITE_LOGIT"
            logistic_not_estimable[log_status] += 1
        else:
            log_fit = estimate_calibration_slope(prior_model_ps, prior_model_ys, min_sample=2)
            if log_fit["status"] == "ESTIMATED":
                z = math.log(p_raw / (1.0 - p_raw))
                p_log = _sigmoid(log_fit["intercept"] + log_fit["slope"] * z)
                log_status = "ESTIMATED"
                log_matched_ps.append(p_log)
                log_matched_raw_ps.append(p_raw)
                log_matched_cal_ps.append(p_cal)
                log_matched_ys.append(y_eval)
            else:
                log_status = log_fit["reason"]
                logistic_not_estimable[log_status] += 1

        raw_ps.append(p_raw)
        cal_ps.append(p_cal)
        ys.append(y_eval)
        d_brier = (p_cal - y_eval) ** 2 - (p_raw - y_eval) ** 2
        dated_deltas.append((ev["cutoff"][:10], d_brier))

        if include_details:
            predictions.append({
                "event_id": eid,
                "cutoff": ev["cutoff"],
                "raw_p": p_raw,
                "y": y_eval,
                "bin_index": b_idx,
                "prior_alpha": alpha_b,
                "prior_beta": beta_b,
                "prior_bin_successes": bin_s,
                "prior_bin_trials": bin_n,
                "calibrated_p": p_cal,
                "calibration_source": cal_source,
                "is_sparse_bin": is_sparse,
                "historical_base_rate_n": base_n,
                "historical_base_rate_p": p_hist,
                "logistic_recal_p": p_log,
                "logistic_recal_status": log_status,
                "delta_brier_vs_raw": d_brier,
            })

    ref_p: Optional[float] = baseline_p_fixed
    ref_basis = "FIXED_CONSTANT" if ref_p is not None else "NONE_UNDEFINED"

    def _score_pair(ps: Sequence[float], outcomes: Sequence[int]) -> Dict[str, Any]:
        if ref_p is None:
            if not outcomes:
                return {
                    **BASE_FLAGS,
                    "status": "INSUFFICIENT_EVIDENCE",
                    "n": 0,
                    "brier": {"value": None, "status": "UNDEFINED"},
                    "bss": {"value": None, "status": "UNDEFINED", "reason": "NO_BASELINE"},
                    "log_loss": {"value": None, "status": "UNDEFINED", "infinite_error_count": 0},
                }
            # Use 0.5 placeholder ONLY internally is forbidden; compute Brier/LogLoss directly via score_binary_predictions
            # with explicit note that BSS is suppressed!
            tmp = score_binary_predictions(ps, outcomes, reference_probability=0.5)
            tmp["bss"] = {"value": None, "status": "UNDEFINED", "reason": "NO_PRE_FIXED_BASELINE", "reference_brier": None}
            return tmp
        return score_binary_predictions(ps, outcomes, reference_probability=ref_p)

    raw_metrics = _score_pair(raw_ps, ys)
    cal_metrics = _score_pair(cal_ps, ys)
    delta_brier = (
        cal_metrics["brier"]["value"] - raw_metrics["brier"]["value"]
        if (cal_metrics["brier"]["value"] is not None and raw_metrics["brier"]["value"] is not None)
        else None
    )

    if run_bootstrap:
        bootstrap = _time_block_bootstrap(
            dated_deltas,
            block_length_days=block_length_days,
            n_resamples=n_resamples,
            seed=seed,
            confidence_level=PROTOCOL_CORE["block_bootstrap"]["confidence_level"],
        )
    else:
        bootstrap = {
            "status": "SKIPPED",
            "n_date_blocks": len({d for d, _ in dated_deltas}),
            "ci_lower": None,
            "ci_upper": None,
            "two_sided_p_value": None,
            "observed_delta_brier": delta_brier,
            "statistical_inference": False,
        }

    n_date_blocks = len({d for d, _ in dated_deltas})
    min_eff = PROTOCOL_CORE["min_effective_sample"]
    if n_date_blocks < min_eff:
        sample_regime = "SYNTHETIC_TOY_SAMPLE" if is_synthetic else "INSUFFICIENT_SAMPLE"
    else:
        sample_regime = "MEETS_MIN_BLOCKS"

    stop_reasons: List[str] = []
    if n_date_blocks < min_eff:
        stop_reasons.append("EFFECTIVE_SAMPLE_BELOW_THRESHOLD")
    if delta_brier is None or delta_brier > PROTOCOL_CORE["min_improvement_delta_brier"]:
        stop_reasons.append("IMPROVEMENT_BELOW_MIN_DELTA_BRIER")
    if bootstrap["ci_upper"] is not None and bootstrap["ci_upper"] >= 0.0:
        stop_reasons.append("BOOTSTRAP_CI_INCLUDES_ZERO_OR_WORSE")
    elif bootstrap["status"] != "DESCRIPTIVE_BOOTSTRAP_COMPLETE":
        stop_reasons.append("BOOTSTRAP_NOT_COMPLETE")

    stop_decision = "RETAIN_RAW_P" if stop_reasons else "CANDIDATE_MEETS_SCREENING_THRESHOLDS"

    out: Dict[str, Any] = {
        "kappa": float(kappa),
        "reference_basis": ref_basis,
        "n_scored": len(ys),
        "n_date_blocks": n_date_blocks,
        "sample_regime": sample_regime,
        "delta_brier_vs_raw": delta_brier,
        "bootstrap": bootstrap,
        "stop_evaluation": {
            "decision": stop_decision,
            "reasons": stop_reasons,
            "min_effective_sample": min_eff,
            "min_improvement_delta_brier": PROTOCOL_CORE["min_improvement_delta_brier"],
        },
        "comparison": {
            "raw_p": raw_metrics,
            "bayes_binned": cal_metrics,
            "delta_brier_vs_raw": delta_brier,
            "historical_base_rate": (
                {
                    "status": "MATCHED_COMPARISON",
                    "n_matched": len(hist_matched_ys),
                    "base_rate": _score_pair(hist_matched_ps, hist_matched_ys),
                    "raw_p_matched": _score_pair(hist_matched_raw_ps, hist_matched_ys),
                    "bayes_binned_matched": _score_pair(hist_matched_cal_ps, hist_matched_ys),
                }
                if hist_matched_ys
                else {"status": "INSUFFICIENT_EVIDENCE", "n_matched": 0}
            ),
            "logistic_recal": (
                {
                    "status": "MATCHED_COMPARISON",
                    "n_matched": len(log_matched_ys),
                    "not_estimable_counts": dict(sorted(logistic_not_estimable.items())),
                    "logistic": _score_pair(log_matched_ps, log_matched_ys),
                    "raw_p_matched": _score_pair(log_matched_raw_ps, log_matched_ys),
                    "bayes_binned_matched": _score_pair(log_matched_cal_ps, log_matched_ys),
                }
                if log_matched_ys
                else {
                    "status": "INSUFFICIENT_EVIDENCE",
                    "n_matched": 0,
                    "not_estimable_counts": dict(sorted(logistic_not_estimable.items())),
                }
            ),
        },
        "strata": {
            "updated_bins": {
                "n": len(updated_ys),
                "bayes_binned": _score_pair(updated_cal_ps, updated_ys),
                "raw_p": _score_pair(updated_raw_ps, updated_ys),
            },
            "empty_bin_fallback": {
                "n": len(fallback_ys),
                "metrics": _score_pair(fallback_ps, fallback_ys),
            },
            "sparse_bins_lt10": {
                "n": len(sparse_ys),
                "metrics": _score_pair(sparse_cal_ps, sparse_ys),
            },
        },
        "training_exclusions": dict(sorted(training_exclusions.items())),
    }
    if include_details:
        out["predictions"] = predictions
    return out


def evaluate_binned_calibration(
    records: Iterable[Dict[str, Any]],
    *,
    as_of: str,
    kappa: float = 10.0,
    sensitivity_kappas: Optional[Sequence[float]] = None,
    expected_contract_hash: Optional[str] = None,
    baseline_p_fixed: Optional[float] = None,
    hide_post_as_of_outcomes: bool = False,
    is_synthetic: bool = True,
    run_bootstrap: bool = True,
    bootstrap_resamples: Optional[int] = None,
    bootstrap_block_days: Optional[int] = None,
    bootstrap_seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Run offline sequential binned Bayesian calibration on a forecast.v1 stream."""
    primary_kappa = _require_positive_finite_float(kappa, "kappa")
    if sensitivity_kappas is None:
        sens_list = [float(x) for x in PROTOCOL_CORE["sensitivity_kappas"]]
    else:
        sens_list = [_require_positive_finite_float(x, "sensitivity_kappa") for x in sensitivity_kappas]
        if not sens_list:
            raise ValueError("SENSITIVITY_KAPPAS_EMPTY")
    if baseline_p_fixed is not None:
        baseline_p_fixed = _require_prob(baseline_p_fixed, "baseline_p_fixed")
    if expected_contract_hash is not None:
        _require_sha256(expected_contract_hash, "expected_contract_hash")

    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")
    blk_days = PROTOCOL_CORE["block_bootstrap"]["block_length_days"] if bootstrap_block_days is None else bootstrap_block_days
    n_res = PROTOCOL_CORE["block_bootstrap"]["n_resamples"] if bootstrap_resamples is None else bootstrap_resamples
    b_seed = PROTOCOL_CORE["block_bootstrap"]["seed"] if bootstrap_seed is None else bootstrap_seed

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

    # Cohort isolation includes calendar and source_id (stricter than AS-04).
    groups: Dict[Tuple[str, str, str, str, str, str], Dict[str, Any]] = {}
    for eid in sorted(events):
        ev = events[eid]
        uni = universes[ev["universe_id"]]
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
                "models": set(),
            }
            groups[gkey] = bucket
        bucket["events"].append(ev)
        bucket["models"].update(uni["expected_model_versions"])

    cohorts_out: List[Dict[str, Any]] = []
    for gkey in sorted(groups.keys()):
        bucket = groups[gkey]
        group_events = bucket["events"]
        model_versions = sorted(bucket["models"])
        models_out: Dict[str, Any] = {}
        for model in model_versions:
            primary_res = _evaluate_model_kappa(
                group_events=group_events,
                event_times=event_times,
                outcome_versions=outcome_versions,
                forecasts_by_slot=forecasts_by_slot,
                effective_outcomes=effective_outcomes,
                universes=universes,
                model=model,
                kappa=primary_kappa,
                baseline_p_fixed=baseline_p_fixed,
                is_synthetic=is_synthetic,
                run_bootstrap=run_bootstrap,
                block_length_days=blk_days,
                n_resamples=n_res,
                seed=b_seed,
                include_details=True,
            )
            sens_rows: List[Dict[str, Any]] = []
            raw_ps_for_holm: List[Optional[float]] = []
            for sk in sens_list:
                sr = _evaluate_model_kappa(
                    group_events=group_events,
                    event_times=event_times,
                    outcome_versions=outcome_versions,
                    forecasts_by_slot=forecasts_by_slot,
                    effective_outcomes=effective_outcomes,
                    universes=universes,
                    model=model,
                    kappa=sk,
                    baseline_p_fixed=baseline_p_fixed,
                    is_synthetic=is_synthetic,
                    run_bootstrap=run_bootstrap,
                    block_length_days=blk_days,
                    n_resamples=n_res,
                    seed=b_seed,
                    include_details=False,
                )
                p_two = sr["bootstrap"]["two_sided_p_value"]
                raw_ps_for_holm.append(p_two)
                sens_rows.append({
                    "kappa": sk,
                    "n_scored": sr["n_scored"],
                    "delta_brier_vs_raw": sr["delta_brier_vs_raw"],
                    "ci_lower": sr["bootstrap"]["ci_lower"],
                    "ci_upper": sr["bootstrap"]["ci_upper"],
                    "two_sided_p_value": p_two,
                    "stop_decision": sr["stop_evaluation"]["decision"],
                })
            adj_ps = _holm_bonferroni(raw_ps_for_holm)
            for row, adj in zip(sens_rows, adj_ps):
                row["holm_bonferroni_p"] = adj
            primary_res["sensitivity"] = sens_rows
            if any(
                row["delta_brier_vs_raw"] is None or row["delta_brier_vs_raw"] >= 0.0
                for row in sens_rows
            ):
                stop = primary_res["stop_evaluation"]
                if "SENSITIVITY_SIGN_INCONSISTENT" not in stop["reasons"]:
                    stop["reasons"].append("SENSITIVITY_SIGN_INCONSISTENT")
                stop["decision"] = "RETAIN_RAW_P"
            models_out[model] = primary_res

        cohorts_out.append({
            "group": {
                "protocol_hash": bucket["protocol_hash"],
                "event_definition_hash": bucket["event_definition_hash"],
                "event_definition": bucket["event_definition"],
                "horizon": bucket["horizon"],
                "currency": bucket["currency"],
                "calendar": bucket["calendar"],
                "source_id": bucket["source_id"],
                "model_versions": model_versions,
                "expected_event_ids": sorted(ev["event_id"] for ev in group_events),
            },
            "models": models_out,
        })

    return {
        **BASE_FLAGS,
        "version": VERSION,
        "protocol_hash": PROTOCOL_HASH,
        "protocol": PROTOCOL_CORE,
        "as_of": as_of_iso,
        "is_synthetic": is_synthetic,
        "hide_post_as_of_outcomes": hide_post_as_of_outcomes,
        "duplicates_ignored": duplicates_ignored,
        "transaction_costs_applicable": False,
        "turnover_applicable": False,
        "econ_registry_modified": False,
        "cohorts": cohorts_out,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline BAYES 0.2 binned Bayesian calibration & replay")
    parser.add_argument("--input", required=True, help="Path to full forecast.v1 JSONL stream")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 replay timestamp")
    parser.add_argument("--kappa", type=float, default=10.0, help="Primary midpoint-centered Beta strength")
    parser.add_argument("--baseline-p", type=float, default=None, help="Optional pre-fixed constant BSS reference")
    parser.add_argument("--expected-contract-hash", default=None, help="Optional forecast.v1 protocol_hash check")
    parser.add_argument("--hide-post-as-of-outcomes", action="store_true", help="Mask post-as_of outcomes as PENDING")
    parser.add_argument("--bootstrap-resamples", type=int, default=2000, help="Deterministic block bootstrap resamples")
    parser.add_argument("--bootstrap-block-days", type=int, default=5, help="Bootstrap block length in cutoff dates")
    parser.add_argument("--bootstrap-seed", type=int, default=20261226, help="Bootstrap PRNG seed")
    parser.add_argument("--no-bootstrap", action="store_true", help="Skip block bootstrap diagnostic")
    parser.add_argument("--out", default=None, help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        records = load_strict_jsonl(args.input)
        report = evaluate_binned_calibration(
            records,
            as_of=args.as_of,
            kappa=args.kappa,
            expected_contract_hash=args.expected_contract_hash,
            baseline_p_fixed=args.baseline_p,
            hide_post_as_of_outcomes=args.hide_post_as_of_outcomes,
            is_synthetic=True,
            run_bootstrap=not args.no_bootstrap,
            bootstrap_resamples=args.bootstrap_resamples,
            bootstrap_block_days=args.bootstrap_block_days,
            bootstrap_seed=args.bootstrap_seed,
        )
    except (OSError, ValueError) as exc:
        print(f"BAYES_V020_BLOCKED {exc}", file=sys.stderr)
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
