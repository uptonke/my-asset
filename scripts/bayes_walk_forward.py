#!/usr/bin/env python3
"""Offline walk-forward evaluation & robustness checks (BAYES 0.6, research only).

Pure Python standard-library module enforcing fixed chronological evaluation rules:
- Fixed `window_mode` (`ROLLING` or `EXPANDING`; random splits strictly rejected).
- Fixed `train_window_size` (cap for ROLLING, warm-up info for EXPANDING).
- Fixed `refit_every` schedule (bin posteriors stay FROZEN between refit steps).
- Strict temporal separation between `DEV_WALK_FORWARD` (`cutoff < outer_holdout_start`)
  and `OUTER_HOLDOUT` (`cutoff >= outer_holdout_start`); no tuning on outer holdout.
- Three built-in robustness diagnostics:
  1. `future_perturbation_check`: flips the last holdout label and asserts exact
     bit-for-bit invariance on all earlier predictions.
  2. `prior_sensitivity`: evaluates all `sensitivity_kappas` without mutating
     `primary_kappa`, reporting `delta_brier_range` and `sign_consistent`.
  3. `distribution_drift`: base-rate shift, mean raw-p shift, explicit bin support
     mismatch detection, and shared-positive-support PSI (zero fake epsilon).

No live/private data, forecast.v1 mutation, STAT formula change, ECON registry edit,
PERF ledger write, AOS decision, ranking, promotion, or execution authority.
"""
from __future__ import annotations

import argparse
import copy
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
        bin_prior,
    )
    from .bayes_event_rate import _require_positive_finite_float, estimate_event_rate
    from .stat_probability_calibration import (
        BASE_FLAGS,
        BIN_COUNT,
        _bin_index,
        _parse_forecast_v1_stream,
        _parse_iso_utc,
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
        bin_prior,
    )
    from scripts.bayes_event_rate import _require_positive_finite_float, estimate_event_rate
    from scripts.stat_probability_calibration import (
        BASE_FLAGS,
        BIN_COUNT,
        _bin_index,
        _parse_forecast_v1_stream,
        _parse_iso_utc,
        _require_prob,
        _require_sha256,
        _semantic_event_definition,
        load_strict_json,
        load_strict_jsonl,
        score_binary_predictions,
        sha256_hex,
    )

VERSION = "BAYES_V060_WALK_FORWARD"
ALLOWED_WINDOW_MODES = frozenset({"ROLLING", "EXPANDING"})

PROTOCOL_CORE: Dict[str, Any] = {
    "protocol_id": VERSION,
    "status": "FROZEN_OFFLINE_SYNTHETIC",
    "scope": "OFFLINE_SYNTHETIC_ONLY",
    "random_split_allowed": False,
    "tuning_on_outer_holdout_allowed": False,
    "psi_basis": "PSI_SHARED_POSITIVE_SUPPORT",
    "real_data_authorized": False,
}
PROTOCOL_HASH = sha256_hex(PROTOCOL_CORE)


def _validate_wf_spec(wf_spec: Dict[str, Any]) -> Tuple[Dict[str, Any], datetime]:
    if not isinstance(wf_spec, dict):
        raise ValueError("WF_SPEC_INVALID")
    mode = wf_spec.get("window_mode")
    if mode not in ALLOWED_WINDOW_MODES:
        raise ValueError(f"WINDOW_MODE_INVALID:{mode}")
    tw = wf_spec.get("train_window_size")
    if type(tw) is not int or tw < 1:
        raise ValueError("TRAIN_WINDOW_SIZE_INVALID")
    refit_every = wf_spec.get("refit_every")
    if type(refit_every) is not int or refit_every < 1:
        raise ValueError("REFIT_EVERY_INVALID")
    holdout_dt, holdout_iso = _parse_iso_utc(wf_spec.get("outer_holdout_start"), "outer_holdout_start")
    primary_kappa = _require_positive_finite_float(wf_spec.get("primary_kappa"), "primary_kappa")
    sens_raw = wf_spec.get("sensitivity_kappas")
    if not isinstance(sens_raw, (list, tuple)) or not sens_raw:
        raise ValueError("SENSITIVITY_KAPPAS_INVALID")
    sens_kappas = [_require_positive_finite_float(k, "sensitivity_kappa") for k in sens_raw]
    thr_rate = _require_positive_finite_float(wf_spec.get("drift_threshold_abs_rate"), "drift_threshold_abs_rate")
    if thr_rate > 1.0:
        raise ValueError("DRIFT_THRESHOLD_RATE_INVALID")
    thr_psi = _require_positive_finite_float(wf_spec.get("drift_threshold_psi"), "drift_threshold_psi")
    norm = {
        "window_mode": mode,
        "train_window_size": tw,
        "refit_every": refit_every,
        "outer_holdout_start": holdout_iso,
        "primary_kappa": primary_kappa,
        "sensitivity_kappas": sens_kappas,
        "drift_threshold_abs_rate": thr_rate,
        "drift_threshold_psi": thr_psi,
    }
    return norm, holdout_dt


def _score_with_optional_ref(
    ps: Sequence[float],
    ys: Sequence[int],
    baseline_p_fixed: Optional[float],
) -> Dict[str, Any]:
    if not ys:
        return {
            **BASE_FLAGS,
            "status": "INSUFFICIENT_EVIDENCE",
            "n": 0,
            "brier": {"value": None, "status": "UNDEFINED"},
            "bss": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS"},
            "log_loss": {"value": None, "status": "UNDEFINED", "infinite_error_count": 0},
        }
    if baseline_p_fixed is not None:
        return score_binary_predictions(ps, ys, reference_probability=baseline_p_fixed)
    res = score_binary_predictions(ps, ys, reference_probability=0.5)
    res["bss"] = {
        "value": None,
        "status": "UNDEFINED",
        "reason": "NO_PRE_FIXED_BASELINE",
        "reference_brier": None,
    }
    return res


def _compute_drift_diagnostics(
    dev_rows: Sequence[Dict[str, Any]],
    holdout_rows: Sequence[Dict[str, Any]],
    *,
    threshold_abs_rate: float,
    threshold_psi: float,
) -> Dict[str, Any]:
    if not dev_rows or not holdout_rows:
        return {
            "drift_status": "INSUFFICIENT_SAMPLE_FOR_DRIFT",
            "n_dev": len(dev_rows),
            "n_holdout": len(holdout_rows),
            "abs_base_rate_shift": None,
            "abs_mean_p_shift": None,
            "psi_basis": "PSI_SHARED_POSITIVE_SUPPORT",
            "psi_shared_support": None,
            "shared_mass_fraction_dev": None,
            "shared_mass_fraction_holdout": None,
            "support_mismatch": False,
            "zero_count_bins_excluded": 0,
        }

    dev_rate = math.fsum(r["y"] for r in dev_rows) / len(dev_rows)
    hold_rate = math.fsum(r["y"] for r in holdout_rows) / len(holdout_rows)
    dev_mp = math.fsum(r["raw_p"] for r in dev_rows) / len(dev_rows)
    hold_mp = math.fsum(r["raw_p"] for r in holdout_rows) / len(holdout_rows)
    abs_rate_shift = abs(hold_rate - dev_rate)
    abs_mp_shift = abs(hold_mp - dev_mp)

    dev_counts = [0] * BIN_COUNT
    hold_counts = [0] * BIN_COUNT
    for r in dev_rows:
        dev_counts[_bin_index(r["raw_p"])] += 1
    for r in holdout_rows:
        hold_counts[_bin_index(r["raw_p"])] += 1

    support_mismatch = False
    zero_excluded = 0
    shared_dev = 0
    shared_hold = 0
    psi_terms: List[float] = []
    for b in range(BIN_COUNT):
        cd = dev_counts[b]
        ch = hold_counts[b]
        if cd == 0 and ch == 0:
            zero_excluded += 1
            continue
        if cd == 0 or ch == 0:
            support_mismatch = True
            zero_excluded += 1
            continue
        shared_dev += cd
        shared_hold += ch
        pd = cd / len(dev_rows)
        ph = ch / len(holdout_rows)
        psi_terms.append((ph - pd) * math.log(ph / pd))

    psi_val: Optional[float] = math.fsum(psi_terms) if psi_terms else None
    drift_reasons: List[str] = []
    if abs_rate_shift >= threshold_abs_rate:
        drift_reasons.append("BASE_RATE_SHIFT")
    if support_mismatch:
        drift_reasons.append("BIN_SUPPORT_MISMATCH")
    if psi_val is not None and psi_val >= threshold_psi:
        drift_reasons.append("PSI_EXCEEDED")

    return {
        "drift_status": "DRIFT_DETECTED" if drift_reasons else "NO_MATERIAL_DRIFT_DETECTED",
        "drift_reasons": drift_reasons,
        "n_dev": len(dev_rows),
        "n_holdout": len(holdout_rows),
        "dev_base_rate": dev_rate,
        "holdout_base_rate": hold_rate,
        "abs_base_rate_shift": abs_rate_shift,
        "dev_mean_raw_p": dev_mp,
        "holdout_mean_raw_p": hold_mp,
        "abs_mean_p_shift": abs_mp_shift,
        "psi_basis": "PSI_SHARED_POSITIVE_SUPPORT",
        "psi_shared_support": psi_val,
        "shared_mass_fraction_dev": shared_dev / len(dev_rows),
        "shared_mass_fraction_holdout": shared_hold / len(holdout_rows),
        "support_mismatch": support_mismatch,
        "zero_count_bins_excluded": zero_excluded,
    }


def _run_model_walk_forward(
    *,
    group_events: Sequence[Dict[str, Any]],
    event_times: Dict[str, Tuple[datetime, datetime]],
    outcome_versions: Dict[str, List[Dict[str, Any]]],
    forecasts_by_slot: Dict[Tuple[str, str, str], Dict[str, Any]],
    effective_outcomes: Dict[str, Dict[str, Any]],
    universes: Dict[str, Dict[str, Any]],
    model: str,
    spec: Dict[str, Any],
    holdout_dt: datetime,
    kappa: float,
    baseline_p_fixed: Optional[float],
    include_details: bool,
) -> Dict[str, Any]:
    ordered = sorted(group_events, key=lambda e: (event_times[e["event_id"]][0], e["event_id"]))
    mode = spec["window_mode"]
    tw = spec["train_window_size"]
    refit_every = spec["refit_every"]

    training_exclusions: Counter[str] = Counter()
    snapshot_counts: Dict[int, Tuple[int, int]] = {b: (0, 0) for b in range(BIN_COUNT)}
    snapshot_train_n = 0
    snapshot_anchor_id: Optional[str] = None

    predictions: List[Dict[str, Any]] = []
    dev_rows: List[Dict[str, Any]] = []
    holdout_rows: List[Dict[str, Any]] = []

    step_idx = 0
    for ev in ordered:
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
        is_holdout = cutoff_dt >= holdout_dt
        segment = "OUTER_HOLDOUT" if is_holdout else "DEV_WALK_FORWARD"
        is_refit = (step_idx % refit_every == 0)

        if is_refit:
            eligible_prior: List[Tuple[datetime, str, int, int]] = []
            for prev_ev in ordered:
                prev_eid = prev_ev["event_id"]
                if prev_eid == eid:
                    continue
                prev_cutoff_dt, prev_target_dt = event_times[prev_eid]
                prev_eff, excl = _effective_outcome_before_cutoff(
                    outcome_versions.get(prev_eid, ()),
                    cutoff_dt=cutoff_dt,
                )
                if prev_eff is None:
                    if excl in ("EQUAL_TO_CUTOFF", "POST_CUTOFF_OUTCOME"):
                        training_exclusions[excl] += 1
                    continue
                if prev_target_dt >= cutoff_dt:
                    training_exclusions["OVERLAPPING_HORIZON"] += 1
                    continue
                pfc = forecasts_by_slot.get((prev_eid, model, prev_ev["protocol_hash"]))
                if pfc is None or pfc["status"] != "FORECAST":
                    continue
                b_prev = _bin_index(float(pfc["p"]))
                eligible_prior.append((prev_cutoff_dt, prev_eid, b_prev, int(prev_eff["y"])))

            eligible_prior.sort(key=lambda t: (t[0], t[1]))
            if mode == "ROLLING":
                window = eligible_prior[-tw:]
            else:
                window = eligible_prior

            counts: Dict[int, List[int]] = {b: [0, 0] for b in range(BIN_COUNT)}
            for _, _, bp, yp in window:
                counts[bp][0] += yp
                counts[bp][1] += 1
            snapshot_counts = {b: (counts[b][0], counts[b][1]) for b in range(BIN_COUNT)}
            snapshot_train_n = len(window)
            snapshot_anchor_id = eid

        p_raw = float(fc["p"])
        y_eval = int(eval_out["y"])
        b_idx = _bin_index(p_raw)
        s_b, n_b = snapshot_counts[b_idx]
        alpha_b, beta_b = bin_prior(b_idx, kappa)
        est = estimate_event_rate(successes=s_b, trials=n_b, alpha=alpha_b, beta=beta_b)
        if est["status"] == "PRIOR_ONLY":
            p_cal = p_raw
            cal_source = "FALLBACK_RAW_P_EMPTY_BIN"
        else:
            p_cal = est["predictive_probability"]
            cal_source = "BAYES_BIN_UPDATED"

        row = {
            "event_id": eid,
            "cutoff": ev["cutoff"],
            "segment": segment,
            "is_refit_step": is_refit,
            "refit_anchor_event_id": snapshot_anchor_id,
            "train_n_used": snapshot_train_n,
            "bin_index": b_idx,
            "raw_p": p_raw,
            "calibrated_p": p_cal,
            "calibration_source": cal_source,
            "y": y_eval,
        }
        if is_holdout:
            holdout_rows.append(row)
        else:
            dev_rows.append(row)
        if include_details:
            predictions.append(row)
        step_idx += 1

    def _summarize(seg_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        rps = [r["raw_p"] for r in seg_rows]
        cps = [r["calibrated_p"] for r in seg_rows]
        yss = [r["y"] for r in seg_rows]
        rm = _score_with_optional_ref(rps, yss, baseline_p_fixed)
        cm = _score_with_optional_ref(cps, yss, baseline_p_fixed)
        delta = (
            cm["brier"]["value"] - rm["brier"]["value"]
            if (cm["brier"]["value"] is not None and rm["brier"]["value"] is not None)
            else None
        )
        return {
            "n_scored": len(yss),
            "raw_p": rm,
            "bayes_binned": cm,
            "delta_brier_vs_raw": delta,
        }

    dev_sum = _summarize(dev_rows)
    hold_sum = _summarize(holdout_rows)
    drift = _compute_drift_diagnostics(
        dev_rows,
        holdout_rows,
        threshold_abs_rate=spec["drift_threshold_abs_rate"],
        threshold_psi=spec["drift_threshold_psi"],
    )

    out: Dict[str, Any] = {
        "kappa": float(kappa),
        "dev_segment": dev_sum,
        "outer_holdout": hold_sum,
        "distribution_drift": drift,
        "training_exclusions": dict(sorted(training_exclusions.items())),
    }
    if include_details:
        out["predictions"] = predictions
    return out


def evaluate_walk_forward_robustness(
    records: Iterable[Dict[str, Any]],
    *,
    wf_spec: Dict[str, Any],
    as_of: str,
    expected_contract_hash: Optional[str] = None,
    baseline_p_fixed: Optional[float] = None,
    hide_post_as_of_outcomes: bool = False,
) -> Dict[str, Any]:
    """Run fixed walk-forward evaluation with holdout separation and robustness audits."""
    spec, holdout_dt = _validate_wf_spec(wf_spec)
    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")
    if baseline_p_fixed is not None:
        baseline_p_fixed = _require_prob(baseline_p_fixed, "baseline_p_fixed")
    if expected_contract_hash is not None:
        _require_sha256(expected_contract_hash, "expected_contract_hash")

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
            primary = _run_model_walk_forward(
                group_events=group_events,
                event_times=event_times,
                outcome_versions=outcome_versions,
                forecasts_by_slot=forecasts_by_slot,
                effective_outcomes=effective_outcomes,
                universes=universes,
                model=model,
                spec=spec,
                holdout_dt=holdout_dt,
                kappa=spec["primary_kappa"],
                baseline_p_fixed=baseline_p_fixed,
                include_details=True,
            )

            # 1. Prior sensitivity across sensitivity_kappas (never tunes on holdout).
            sens_rows: List[Dict[str, Any]] = []
            holdout_deltas: List[float] = []
            dev_deltas: List[float] = []
            for sk in spec["sensitivity_kappas"]:
                sr = _run_model_walk_forward(
                    group_events=group_events,
                    event_times=event_times,
                    outcome_versions=outcome_versions,
                    forecasts_by_slot=forecasts_by_slot,
                    effective_outcomes=effective_outcomes,
                    universes=universes,
                    model=model,
                    spec=spec,
                    holdout_dt=holdout_dt,
                    kappa=sk,
                    baseline_p_fixed=baseline_p_fixed,
                    include_details=False,
                )
                dd = sr["dev_segment"]["delta_brier_vs_raw"]
                hd = sr["outer_holdout"]["delta_brier_vs_raw"]
                if dd is not None:
                    dev_deltas.append(dd)
                if hd is not None:
                    holdout_deltas.append(hd)
                sens_rows.append({
                    "kappa": sk,
                    "dev_delta_brier": dd,
                    "holdout_delta_brier": hd,
                })

            def _sign_consistent(vals: List[float]) -> Optional[bool]:
                if len(vals) < 2:
                    return None
                return all(d < 0.0 for d in vals) or all(d > 0.0 for d in vals) or all(d == 0.0 for d in vals)

            d_range = (max(holdout_deltas) - min(holdout_deltas)) if len(holdout_deltas) >= 2 else None
            sign_consistent = _sign_consistent(holdout_deltas)
            dev_sign_consistent = _sign_consistent(dev_deltas)

            primary["prior_sensitivity"] = {
                "primary_kappa": spec["primary_kappa"],
                "rows": sens_rows,
                "delta_brier_range": d_range,
                "sign_consistent": sign_consistent,
                "dev_sign_consistent": dev_sign_consistent,
                "status": (
                    "PRIOR_SENSITIVE"
                    if sign_consistent is False
                    else ("CONSISTENT_ACROSS_PRIORS" if sign_consistent is True else "INSUFFICIENT_DATA")
                ),
            }

            # 2. Automatic future perturbation checks: flip latest AND midpoint resolved event outcomes.
            def _run_perturbation(target_idx: int) -> Dict[str, Any]:
                target_eid = resolved_preds[target_idx]["event_id"]
                pert_vers = copy.deepcopy(outcome_versions)
                pert_eff = copy.deepcopy(effective_outcomes)
                if target_eid in pert_vers and pert_vers[target_eid]:
                    for v in pert_vers[target_eid]:
                        if v["resolution"] == "RESOLVED" and v["y"] in (0, 1):
                            v["y"] = 1 - v["y"]
                if pert_eff[target_eid]["resolution"] == "RESOLVED" and pert_eff[target_eid]["y"] in (0, 1):
                    pert_eff[target_eid]["y"] = 1 - pert_eff[target_eid]["y"]
                pert_run = _run_model_walk_forward(
                    group_events=group_events,
                    event_times=event_times,
                    outcome_versions=pert_vers,
                    forecasts_by_slot=forecasts_by_slot,
                    effective_outcomes=pert_eff,
                    universes=universes,
                    model=model,
                    spec=spec,
                    holdout_dt=holdout_dt,
                    kappa=spec["primary_kappa"],
                    baseline_p_fixed=baseline_p_fixed,
                    include_details=True,
                )
                diffs = [
                    abs(a["calibrated_p"] - b["calibrated_p"])
                    for a, b in zip(resolved_preds[:target_idx], pert_run["predictions"][:target_idx])
                ]
                max_diff = max(diffs) if diffs else 0.0
                return {
                    "perturbed_event_id": target_eid,
                    "checked_prior_events": len(diffs),
                    "max_abs_diff": max_diff,
                    "status": "PASS_INVARIANT" if max_diff == 0.0 else "FAIL_LEAKAGE_DETECTED",
                }

            resolved_preds = primary["predictions"]
            if len(resolved_preds) >= 2:
                last_chk = _run_perturbation(len(resolved_preds) - 1)
                mid_chk: Optional[Dict[str, Any]] = None
                overall_status = last_chk["status"]
                if len(resolved_preds) >= 3:
                    mid_chk = _run_perturbation(len(resolved_preds) // 2)
                    if mid_chk["status"] != "PASS_INVARIANT":
                        overall_status = "FAIL_LEAKAGE_DETECTED"
                primary["future_perturbation_check"] = {
                    **last_chk,
                    "status": overall_status,
                    "midpoint_check": mid_chk,
                }
            else:
                primary["future_perturbation_check"] = {
                    "status": "SKIPPED_NO_FUTURE_LABEL",
                    "max_abs_diff": None,
                    "midpoint_check": None,
                }

            models_out[model] = primary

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
            },
            "models": models_out,
        })

    return {
        **BASE_FLAGS,
        "version": VERSION,
        "protocol_hash": PROTOCOL_HASH,
        "wf_spec": spec,
        "wf_spec_hash": sha256_hex(spec),
        "as_of": as_of_iso,
        "random_split_used": False,
        "hide_post_as_of_outcomes": hide_post_as_of_outcomes,
        "duplicates_ignored": duplicates_ignored,
        "econ_registry_modified": False,
        "cohorts": cohorts_out,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline BAYES 0.6 walk-forward & robustness evaluator")
    parser.add_argument("--input", required=True, help="Path to full forecast.v1 JSONL stream")
    parser.add_argument("--spec", required=True, help="Path to frozen walk-forward spec JSON")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 evaluation timestamp")
    parser.add_argument("--baseline-p", type=float, default=None, help="Optional pre-fixed constant BSS reference")
    parser.add_argument("--expected-contract-hash", default=None, help="Optional forecast.v1 protocol_hash check")
    parser.add_argument("--hide-post-as-of-outcomes", action="store_true", help="Mask post-as_of outcomes as PENDING")
    parser.add_argument("--out", default=None, help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        records = load_strict_jsonl(args.input)
        wf_spec = load_strict_json(args.spec)
        report = evaluate_walk_forward_robustness(
            records,
            wf_spec=wf_spec,
            as_of=args.as_of,
            expected_contract_hash=args.expected_contract_hash,
            baseline_p_fixed=args.baseline_p,
            hide_post_as_of_outcomes=args.hide_post_as_of_outcomes,
        )
    except (OSError, ValueError) as exc:
        print(f"BAYES_V060_BLOCKED {exc}", file=sys.stderr)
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
