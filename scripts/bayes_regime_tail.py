#!/usr/bin/env python3
"""Offline regime filtering & tail-event probability model (BAYES 0.4, research only).

Pure Python standard-library module enforcing strict observable event definitions,
horizon, currency, and label-availability rules:
- Observable tail event: `TOTAL_RETURN_LE_THRESHOLD` (`y = 1` iff `total_return <= threshold_return`).
- Latent regimes use FORWARD-ONLY HMM filtered probabilities `P(S_t = s | x_{1:t})`
  computed in log-space with log-sum-exp normalization. Full-sample smoothing is
  explicitly prohibited (`smoothing_used = False`, `filtering_mode = "FORWARD_ONLY_FILTERED"`).
- Missing signal values (`x_t is None`) propagate via the transition prediction step
  only (`MISSING_PREDICT_ONLY`) and are NEVER imputed to zero.
- Tail-event probabilities update strictly predict-then-update from resolved events
  with `observed_at < cutoff` and `target_at < cutoff` (overlap purge), using each
  prior event's own point-in-time filtered state weights. Also records a hard-state
  `BAYES 0.1` (`estimate_event_rate`) integer-count cross-check.
- Rare-event priors must be explicitly supplied (never silently defaulted to Beta(5, 5)).
- When observed tail events (`y == 1`) fall below `min_tail_events`, reports
  `tail_evidence_status = "INSUFFICIENT_TAIL_EVENTS"` and `evaluation_status = "INSUFFICIENT_EVIDENCE"`.

No live/private data, forecast.v1 mutation, STAT formula change, ECON registry edit,
PERF ledger write, AOS decision, ranking, promotion, or execution authority.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from .bayes_event_rate import _require_positive_finite_float, estimate_event_rate
    from .bayes_model_averaging import WEIGHT_TOL, _validate_simplex_weights
    from .stat_probability_calibration import (
        BASE_FLAGS,
        CURRENCY_RE,
        OUTCOME_RESOLUTIONS,
        _parse_iso_utc,
        _require_binary_y,
        _require_id,
        _require_non_empty_str,
        _require_prob,
        load_strict_json,
        score_binary_predictions,
        sha256_hex,
    )
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from scripts.bayes_event_rate import _require_positive_finite_float, estimate_event_rate
    from scripts.bayes_model_averaging import WEIGHT_TOL, _validate_simplex_weights
    from scripts.stat_probability_calibration import (
        BASE_FLAGS,
        CURRENCY_RE,
        OUTCOME_RESOLUTIONS,
        _parse_iso_utc,
        _require_binary_y,
        _require_id,
        _require_non_empty_str,
        _require_prob,
        load_strict_json,
        score_binary_predictions,
        sha256_hex,
    )

VERSION = "BAYES_V040_REGIME_TAIL"
SUPPORTED_RULE = "TOTAL_RETURN_LE_THRESHOLD"
LOG_2PI = math.log(2.0 * math.pi)

PROTOCOL_CORE: Dict[str, Any] = {
    "protocol_id": VERSION,
    "status": "FROZEN_OFFLINE_SYNTHETIC",
    "scope": "OFFLINE_SYNTHETIC_ONLY",
    "supported_rule": SUPPORTED_RULE,
    "filtering_mode": "FORWARD_ONLY_FILTERED",
    "smoothing_used": False,
    "missing_signal_policy": "PREDICT_ONLY_NO_ZERO_IMPUTATION",
    "tail_update_order": "PREDICT_THEN_UPDATE_STRICT_PRIOR_CUTOFF",
    "insufficient_tail_policy": "REPORT_INSUFFICIENT_EVIDENCE",
    "real_data_authorized": False,
}
PROTOCOL_HASH = sha256_hex(PROTOCOL_CORE)


def _validate_event_spec(event_spec: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(event_spec, dict):
        raise ValueError("EVENT_SPEC_INVALID")
    rule = event_spec.get("rule")
    if rule != SUPPORTED_RULE:
        raise ValueError(f"EVENT_RULE_UNSUPPORTED:{rule}")
    thr = event_spec.get("threshold_return")
    if type(thr) not in (int, float) or not math.isfinite(float(thr)) or float(thr) <= -1.0:
        raise ValueError("THRESHOLD_RETURN_INVALID")
    horizon = _require_non_empty_str(event_spec.get("horizon"), "horizon", max_len=64)
    currency = event_spec.get("currency")
    if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
        raise ValueError("CURRENCY_INVALID")
    calendar = _require_id(event_spec.get("calendar"), "calendar")
    source_id = _require_id(event_spec.get("source_id"), "source_id")
    min_tail = event_spec.get("min_tail_events")
    if type(min_tail) is not int or min_tail < 1:
        raise ValueError("MIN_TAIL_EVENTS_INVALID")
    min_eff_n = _require_positive_finite_float(event_spec.get("min_state_effective_n"), "min_state_effective_n")
    norm: Dict[str, Any] = {
        "event_id_prefix": _require_id(event_spec.get("event_id_prefix", "TAIL"), "event_id_prefix"),
        "rule": rule,
        "threshold_return": float(thr),
        "horizon": horizon,
        "currency": currency,
        "calendar": calendar,
        "source_id": source_id,
        "min_tail_events": min_tail,
        "min_state_effective_n": min_eff_n,
    }
    return norm


def _validate_regime_model(regime_model: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(regime_model, dict):
        raise ValueError("REGIME_MODEL_INVALID")
    states_raw = regime_model.get("states")
    if not isinstance(states_raw, list) or len(states_raw) < 2:
        raise ValueError("STATES_INVALID")
    states = [_require_id(s, "state") for s in states_raw]
    if len(set(states)) != len(states):
        raise ValueError("STATES_DUPLICATE")

    init_raw = regime_model.get("initial_probs")
    if not isinstance(init_raw, dict) or set(init_raw.keys()) != set(states):
        raise ValueError("INITIAL_PROBS_INVALID")
    init = {s: _require_positive_finite_float(init_raw[s], f"initial_prob:{s}") for s in states}
    _validate_simplex_weights(init)

    trans_raw = regime_model.get("transition_matrix")
    if not isinstance(trans_raw, dict) or set(trans_raw.keys()) != set(states):
        raise ValueError("TRANSITION_MATRIX_INVALID")
    trans: Dict[str, Dict[str, float]] = {}
    for sp in states:
        row_raw = trans_raw[sp]
        if not isinstance(row_raw, dict) or set(row_raw.keys()) != set(states):
            raise ValueError(f"TRANSITION_ROW_INVALID:{sp}")
        row: Dict[str, float] = {}
        for sn in states:
            v = row_raw[sn]
            if type(v) not in (int, float) or not math.isfinite(float(v)) or float(v) < 0.0:
                raise ValueError(f"TRANSITION_VALUE_INVALID:{sp}->{sn}")
            row[sn] = float(v)
        _validate_simplex_weights(row)
        trans[sp] = row

    em_raw = regime_model.get("emissions")
    if not isinstance(em_raw, dict) or set(em_raw.keys()) != set(states):
        raise ValueError("EMISSIONS_INVALID")
    emissions: Dict[str, Dict[str, float]] = {}
    for s in states:
        cfg = em_raw[s]
        if not isinstance(cfg, dict):
            raise ValueError(f"EMISSION_INVALID:{s}")
        mu = cfg.get("mean")
        if type(mu) not in (int, float) or not math.isfinite(float(mu)):
            raise ValueError(f"EMISSION_MEAN_INVALID:{s}")
        sd = _require_positive_finite_float(cfg.get("std"), f"emission_std:{s}")
        emissions[s] = {"mean": float(mu), "std": sd}

    priors_raw = regime_model.get("tail_priors")
    if not isinstance(priors_raw, dict) or set(priors_raw.keys()) != set(states):
        raise ValueError("TAIL_PRIORS_INVALID")
    tail_priors: Dict[str, Dict[str, float]] = {}
    for s in states:
        pr = priors_raw[s]
        if not isinstance(pr, dict):
            raise ValueError(f"TAIL_PRIOR_INVALID:{s}")
        tail_priors[s] = {
            "alpha": _require_positive_finite_float(pr.get("alpha"), f"tail_prior_alpha:{s}"),
            "beta": _require_positive_finite_float(pr.get("beta"), f"tail_prior_beta:{s}"),
        }

    return {
        "states": states,
        "initial_probs": init,
        "transition_matrix": trans,
        "emissions": emissions,
        "tail_priors": tail_priors,
    }


def _gaussian_logpdf(x: float, mean: float, std: float) -> float:
    z = (x - mean) / std
    return -0.5 * (LOG_2PI + z * z) - math.log(std)


def _forward_filter_step(
    *,
    prev_filtered: Optional[Dict[str, float]],
    signal_value: Optional[float],
    model: Dict[str, Any],
) -> Tuple[Dict[str, float], Dict[str, float], str]:
    """Single forward-only HMM step: predict then optionally update with x_t."""
    states = model["states"]
    if prev_filtered is None:
        pred = dict(model["initial_probs"])
    else:
        trans = model["transition_matrix"]
        pred = {
            s: math.fsum(prev_filtered[sp] * trans[sp][s] for sp in states)
            for s in states
        }
    pred = _validate_simplex_weights(pred)

    if signal_value is None:
        return pred, dict(pred), "MISSING_PREDICT_ONLY"

    log_unnorm: Dict[str, float] = {}
    em = model["emissions"]
    for s in states:
        if pred[s] == 0.0:
            log_unnorm[s] = -math.inf
        else:
            log_unnorm[s] = math.log(pred[s]) + _gaussian_logpdf(signal_value, em[s]["mean"], em[s]["std"])

    finite_logs = [v for v in log_unnorm.values() if math.isfinite(v)]
    if not finite_logs:
        raise ValueError("FILTER_NUMERICAL_UNDERFLOW")
    max_log = max(finite_logs)
    exps = {s: (math.exp(log_unnorm[s] - max_log) if math.isfinite(log_unnorm[s]) else 0.0) for s in states}
    denom = math.fsum(exps.values())
    if not math.isfinite(denom) or denom <= 0.0:
        raise ValueError("FILTER_NORMALIZATION_OVERFLOW")
    filtered = _validate_simplex_weights({s: exps[s] / denom for s in states})
    return pred, filtered, "OBSERVED"


def evaluate_regime_tail(
    observations: Sequence[Dict[str, Any]],
    *,
    event_spec: Dict[str, Any],
    regime_model: Dict[str, Any],
    as_of: str,
    baseline_p_fixed: Optional[float] = None,
    hide_post_as_of_outcomes: bool = False,
) -> Dict[str, Any]:
    """Run forward-only regime filtering and rare-tail probability evaluation."""
    spec = _validate_event_spec(event_spec)
    model = _validate_regime_model(regime_model)
    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")
    if baseline_p_fixed is not None:
        baseline_p_fixed = _require_prob(baseline_p_fixed, "baseline_p_fixed")
    if not isinstance(observations, (list, tuple)):
        raise ValueError("OBSERVATIONS_INVALID")

    seen_ids: set[str] = set()
    seen_cutoffs = set()
    parsed: List[Dict[str, Any]] = []
    for row in observations:
        if not isinstance(row, dict):
            raise ValueError("OBSERVATION_NOT_OBJECT")
        eid = _require_id(row.get("event_id"), "event_id")
        if eid in seen_ids:
            raise ValueError("DUPLICATE_EVENT_ID")
        seen_ids.add(eid)

        if row.get("currency") != spec["currency"]:
            raise ValueError("CURRENCY_MISMATCH")
        if row.get("horizon") != spec["horizon"]:
            raise ValueError("HORIZON_MISMATCH")
        if row.get("calendar") != spec["calendar"]:
            raise ValueError("CALENDAR_MISMATCH")
        if row.get("source_id") != spec["source_id"]:
            raise ValueError("SOURCE_ID_MISMATCH")

        cutoff_dt, cutoff_iso = _parse_iso_utc(row.get("cutoff"), "cutoff")
        if cutoff_dt in seen_cutoffs:
            raise ValueError("DUPLICATE_CUTOFF_TIMESTAMP")
        seen_cutoffs.add(cutoff_dt)
        target_dt, target_iso = _parse_iso_utc(row.get("target_at"), "target_at")
        sig_avail_dt, sig_avail_iso = _parse_iso_utc(row.get("signal_available_at"), "signal_available_at")
        if not (cutoff_dt < target_dt):
            raise ValueError("EVENT_TIME_INVALID")
        if sig_avail_dt > cutoff_dt:
            raise ValueError("FUTURE_DATA:signal")
        if cutoff_dt > as_of_dt:
            raise ValueError("FUTURE_DATA:cutoff")

        sig_raw = row.get("signal_value")
        if sig_raw is None:
            sig_val: Optional[float] = None
        else:
            if type(sig_raw) not in (int, float) or not math.isfinite(float(sig_raw)):
                raise ValueError("SIGNAL_VALUE_INVALID")
            sig_val = float(sig_raw)

        resolution = row.get("resolution")
        if resolution not in OUTCOME_RESOLUTIONS:
            raise ValueError("OUTCOME_RESOLUTION_INVALID")
        obs_raw = row.get("observed_at")
        if obs_raw is not None:
            obs_dt, obs_iso = _parse_iso_utc(obs_raw, "observed_at")
            if resolution == "PENDING":
                if obs_dt < cutoff_dt:
                    raise ValueError("OUTCOME_TIME_INVALID")
            else:
                if obs_dt < target_dt:
                    raise ValueError("OUTCOME_TIME_INVALID")
            if obs_dt > as_of_dt:
                if not hide_post_as_of_outcomes:
                    raise ValueError("FUTURE_DATA:outcome")
                resolution = "PENDING"
                obs_dt = None
                obs_iso = None
                y_val: Optional[int] = None
                total_ret: Optional[float] = None
            else:
                total_ret = row.get("total_return")
                if resolution == "RESOLVED":
                    y_val = _require_binary_y(row.get("y"), "y")
                    if total_ret is not None:
                        if type(total_ret) not in (int, float) or not math.isfinite(float(total_ret)) or float(total_ret) <= -1.0:
                            raise ValueError("TOTAL_RETURN_INVALID")
                        total_ret = float(total_ret)
                        expected_y = 1 if total_ret <= spec["threshold_return"] else 0
                        if y_val != expected_y:
                            raise ValueError("OUTCOME_VALUE_MISMATCH")
                else:
                    if row.get("y") is not None:
                        raise ValueError("OUTCOME_Y_MUST_BE_NULL")
                    y_val = None
        else:
            if resolution != "PENDING":
                raise ValueError("OBSERVED_AT_REQUIRED")
            obs_dt = None
            obs_iso = None
            y_val = None
            total_ret = None

        parsed.append({
            "event_id": eid,
            "cutoff_dt": cutoff_dt,
            "cutoff": cutoff_iso,
            "target_dt": target_dt,
            "target_at": target_iso,
            "signal_available_at": sig_avail_iso,
            "signal_value": sig_val,
            "observed_dt": obs_dt,
            "observed_at": obs_iso,
            "resolution": resolution,
            "total_return": total_ret,
            "y": y_val,
        })

    # Strictly chronological order; forward filter never looks ahead.
    parsed.sort(key=lambda r: (r["cutoff_dt"], r["event_id"]))
    states = model["states"]
    tail_priors = model["tail_priors"]

    filtered_by_event: Dict[str, Dict[str, float]] = {}
    prev_filtered: Optional[Dict[str, float]] = None
    training_exclusions: Counter[str] = Counter()
    steps: List[Dict[str, Any]] = []

    eval_ps: List[float] = []
    eval_ys: List[int] = []
    tail_event_count = 0
    missing_signal_count = 0

    # State-level effective sample accumulators (from strictly prior resolved events at end of run).
    final_eff_n: Dict[str, float] = {s: 0.0 for s in states}
    final_hard_counts: Dict[str, Dict[str, int]] = {s: {"s": 0, "n": 0} for s in states}

    for idx, cur in enumerate(parsed):
        eid = cur["event_id"]
        cutoff_dt = cur["cutoff_dt"]
        pred_probs, filt_probs, sig_status = _forward_filter_step(
            prev_filtered=prev_filtered,
            signal_value=cur["signal_value"],
            model=model,
        )
        if sig_status == "MISSING_PREDICT_ONLY":
            missing_signal_count += 1
        filtered_by_event[eid] = filt_probs
        prev_filtered = filt_probs

        # Strictly prior resolved events using each prior event's OWN point-in-time filtered state.
        soft_s = {s: 0.0 for s in states}
        soft_f = {s: 0.0 for s in states}
        prior_resolved = 0
        for prev in parsed[:idx]:
            if prev["resolution"] != "RESOLVED" or prev["observed_dt"] is None:
                continue
            if prev["observed_dt"] == cutoff_dt:
                training_exclusions["EQUAL_TO_CUTOFF"] += 1
                continue
            if prev["observed_dt"] > cutoff_dt:
                training_exclusions["POST_CUTOFF_OUTCOME"] += 1
                continue
            if prev["target_dt"] >= cutoff_dt:
                training_exclusions["OVERLAPPING_HORIZON"] += 1
                continue
            pw = filtered_by_event[prev["event_id"]]
            py = int(prev["y"])
            prior_resolved += 1
            for s in states:
                soft_s[s] += pw[s] * py
                soft_f[s] += pw[s] * (1 - py)

        state_tail_probs: Dict[str, float] = {}
        for s in states:
            a_post = tail_priors[s]["alpha"] + soft_s[s]
            b_post = tail_priors[s]["beta"] + soft_f[s]
            denom = a_post + b_post
            if not (math.isfinite(a_post) and math.isfinite(b_post) and math.isfinite(denom) and denom > 0.0):
                raise ValueError("TAIL_POSTERIOR_OVERFLOW")
            state_tail_probs[s] = a_post / denom

        pred_tail_p = math.fsum(filt_probs[s] * state_tail_probs[s] for s in states)
        if not math.isfinite(pred_tail_p) or not (0.0 <= pred_tail_p <= 1.0):
            raise ValueError("TAIL_PROBABILITY_OUT_OF_RANGE")

        dominant_state = max(states, key=lambda s: (filt_probs[s], s))
        if cur["resolution"] == "RESOLVED":
            y_cur = int(cur["y"])
            eval_ps.append(pred_tail_p)
            eval_ys.append(y_cur)
            if y_cur == 1:
                tail_event_count += 1
            for s in states:
                final_eff_n[s] += filt_probs[s]
            final_hard_counts[dominant_state]["n"] += 1
            final_hard_counts[dominant_state]["s"] += y_cur

        steps.append({
            "event_id": eid,
            "cutoff": cur["cutoff"],
            "signal_status": sig_status,
            "predicted_probs": pred_probs,
            "filtered_probs": filt_probs,
            "dominant_state": dominant_state,
            "prior_resolved_count": prior_resolved,
            "state_tail_probs": state_tail_probs,
            "predictive_tail_probability": pred_tail_p,
            "resolution": cur["resolution"],
            "y": cur["y"],
        })

    # Hard-state cross-check reusing BAYES 0.1 estimate_event_rate (integer counts only).
    hard_state_bayes01 = {
        s: estimate_event_rate(
            successes=final_hard_counts[s]["s"],
            trials=final_hard_counts[s]["n"],
            alpha=tail_priors[s]["alpha"],
            beta=tail_priors[s]["beta"],
        )
        for s in states
    }

    if tail_event_count < spec["min_tail_events"]:
        tail_status = "INSUFFICIENT_TAIL_EVENTS"
        eval_status = "INSUFFICIENT_EVIDENCE"
    else:
        tail_status = "SUFFICIENT_TAIL_EVENTS_DIAGNOSTIC"
        eval_status = "DESCRIPTIVE_DIAGNOSTIC_COMPLETE"

    state_sufficiency = {
        s: (
            "MEETS_MIN_EFFECTIVE_N"
            if final_eff_n[s] >= spec["min_state_effective_n"]
            else "INSUFFICIENT_STATE_SAMPLE"
        )
        for s in states
    }

    if eval_ys:
        if baseline_p_fixed is not None:
            stat_metrics = score_binary_predictions(eval_ps, eval_ys, reference_probability=baseline_p_fixed)
        else:
            stat_metrics = score_binary_predictions(eval_ps, eval_ys, reference_probability=0.5)
            stat_metrics["bss"] = {
                "value": None,
                "status": "UNDEFINED",
                "reason": "NO_PRE_FIXED_BASELINE",
                "reference_brier": None,
            }
    else:
        stat_metrics = {
            **BASE_FLAGS,
            "status": "INSUFFICIENT_EVIDENCE",
            "n": 0,
            "brier": {"value": None, "status": "UNDEFINED"},
            "bss": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS"},
            "log_loss": {"value": None, "status": "UNDEFINED", "infinite_error_count": 0},
        }

    return {
        **BASE_FLAGS,
        "version": VERSION,
        "protocol_hash": PROTOCOL_HASH,
        "event_spec": spec,
        "event_spec_hash": sha256_hex(spec),
        "as_of": as_of_iso,
        "filtering_mode": "FORWARD_ONLY_FILTERED",
        "smoothing_used": False,
        "missing_signal_count": missing_signal_count,
        "resolved_event_count": len(eval_ys),
        "tail_event_count": tail_event_count,
        "tail_evidence_status": tail_status,
        "evaluation_status": eval_status,
        "state_effective_n": final_eff_n,
        "state_sufficiency": state_sufficiency,
        "hard_state_bayes01_crosscheck": hard_state_bayes01,
        "training_exclusions": dict(sorted(training_exclusions.items())),
        "stat_metrics": stat_metrics,
        "econ_registry_modified": False,
        "steps": steps,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline BAYES 0.4 forward-only regime & tail-event evaluator")
    parser.add_argument("--input", required=True, help="JSON bundle with event_spec, regime_model, observations")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 evaluation timestamp")
    parser.add_argument("--baseline-p", type=float, default=None, help="Optional pre-fixed constant BSS reference")
    parser.add_argument("--hide-post-as-of-outcomes", action="store_true", help="Mask post-as_of outcomes as PENDING")
    parser.add_argument("--out", default=None, help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        bundle = load_strict_json(args.input)
        report = evaluate_regime_tail(
            bundle["observations"],
            event_spec=bundle["event_spec"],
            regime_model=bundle["regime_model"],
            as_of=args.as_of,
            baseline_p_fixed=args.baseline_p,
            hide_post_as_of_outcomes=args.hide_post_as_of_outcomes,
        )
    except (OSError, ValueError, KeyError) as exc:
        print(f"BAYES_V040_BLOCKED {exc}", file=sys.stderr)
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
