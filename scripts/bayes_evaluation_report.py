#!/usr/bin/env python3
"""Unified offline BAYES 0.7 / 1.0 evaluation & governance report builder (research only).

Pure Python standard-library orchestrator running authoritative `STAT` `calibration.v1`
alongside `BAYES 0.2` (binned calibration), `BAYES 0.3` (exact Bernoulli BMA vs score
combination), and `BAYES 0.6` (fixed walk-forward & robustness) on the EXACT same
full raw `forecast.v1` JSONL stream.

Guarantees:
- Exact sample & Brier parity verification between `STAT` and `BAYES 0.2` raw_p.
- Failed / worse-than-baseline trials are retained verbatim (never filtered out).
- Strict separation of independent review status (`PENDING_HUMAN_REVIEW`),
  version approval status (`PENDING_OWNER_APPROVAL`), and production integration
  (`production_integration_authorized=False`, `auto_integrate_production=False`).
- Conservative conclusion (`INSUFFICIENT_EVIDENCE`, `NO_IMPROVEMENT_RETAIN_BASELINE`,
  or `OFFLINE_SCREENING_CANDIDATE_ONLY`). Never auto-promotes or touches live systems.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

try:
    from .bayes_binned_calibration import evaluate_binned_calibration
    from .bayes_model_averaging import evaluate_bma_replay
    from .bayes_walk_forward import evaluate_walk_forward_robustness
    from .stat_probability_calibration import (
        BASE_FLAGS,
        evaluate_forecast_v1_calibration,
        load_strict_json,
        load_strict_jsonl,
        sha256_hex,
    )
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from scripts.bayes_binned_calibration import evaluate_binned_calibration
    from scripts.bayes_model_averaging import evaluate_bma_replay
    from scripts.bayes_walk_forward import evaluate_walk_forward_robustness
    from scripts.stat_probability_calibration import (
        BASE_FLAGS,
        evaluate_forecast_v1_calibration,
        load_strict_json,
        load_strict_jsonl,
        sha256_hex,
    )

VERSION = "BAYES_V070_V100_EVALUATION"
PARITY_TOL = 1e-12

PROTOCOL_CORE: Dict[str, Any] = {
    "protocol_id": VERSION,
    "status": "OFFLINE_SYNTHETIC_REPORTING_ONLY",
    "authoritative_scorer": "STAT_CALIBRATION_V1",
    "retains_failed_trials": True,
    "auto_integrate_production": False,
    "separates_review_and_approval": True,
    "real_data_authorized": False,
}
PROTOCOL_HASH = sha256_hex(PROTOCOL_CORE)


def _validate_failed_trials(failed_trials: Optional[Sequence[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    if failed_trials is None:
        return []
    if not isinstance(failed_trials, (list, tuple)):
        raise ValueError("FAILED_TRIALS_INVALID")
    out: List[Dict[str, Any]] = []
    for item in failed_trials:
        if not isinstance(item, dict):
            raise ValueError("FAILED_TRIAL_NOT_OBJECT")
        tid = item.get("trial_id")
        outcome = item.get("outcome")
        if not isinstance(tid, str) or not tid.strip():
            raise ValueError("FAILED_TRIAL_ID_INVALID")
        if not isinstance(outcome, str) or not outcome.strip():
            raise ValueError("FAILED_TRIAL_OUTCOME_INVALID")
        out.append(dict(item))
    return out


def _check_sample_parity(stat_rep: Dict[str, Any], b02_rep: Dict[str, Any]) -> Dict[str, Any]:
    """Reconcile resolved sample count and raw Brier between STAT and BAYES 0.2 per (model)."""
    stat_by_model: Dict[str, Dict[str, Any]] = {}
    for cohort in stat_rep.get("cohorts", []):
        for model, mdata in cohort.get("models", {}).items():
            entry = stat_by_model.setdefault(model, {"n": 0, "brier_sum": 0.0})
            n = mdata["denominators"]["resolved_scorable_count"]
            bv = mdata["metrics"]["brier"]["value"]
            entry["n"] += n
            if bv is not None:
                entry["brier_sum"] += bv * n

    b02_by_model: Dict[str, Dict[str, Any]] = {}
    for cohort in b02_rep.get("cohorts", []):
        for model, mdata in cohort.get("models", {}).items():
            entry = b02_by_model.setdefault(model, {"n": 0, "brier_sum": 0.0})
            n = mdata["n_scored"]
            bv = mdata["comparison"]["raw_p"]["brier"]["value"]
            entry["n"] += n
            if bv is not None:
                entry["brier_sum"] += bv * n

    models = sorted(set(stat_by_model.keys()) | set(b02_by_model.keys()))
    checks: Dict[str, Any] = {}
    all_matched = True
    for m in models:
        sm = stat_by_model.get(m, {"n": 0, "brier_sum": 0.0})
        bm = b02_by_model.get(m, {"n": 0, "brier_sum": 0.0})
        n_ok = sm["n"] == bm["n"]
        sb = (sm["brier_sum"] / sm["n"]) if sm["n"] > 0 else None
        bb = (bm["brier_sum"] / bm["n"]) if bm["n"] > 0 else None
        if sb is None and bb is None:
            brier_ok = True
        elif sb is None or bb is None:
            brier_ok = False
        else:
            brier_ok = abs(sb - bb) <= PARITY_TOL
        matched = n_ok and brier_ok
        if not matched:
            all_matched = False
        checks[m] = {
            "matched": matched,
            "stat_n": sm["n"],
            "bayes_02_n": bm["n"],
            "stat_raw_brier": sb,
            "bayes_02_raw_brier": bb,
        }
    return {"all_matched": all_matched, "models": checks}


def _derive_conclusion(b02_rep: Dict[str, Any], wf_rep: Dict[str, Any]) -> str:
    """Conservatively classify overall offline research evidence."""
    any_adequate = False
    any_meets_screen = False
    for cohort in b02_rep.get("cohorts", []):
        for mdata in cohort.get("models", {}).values():
            if mdata["sample_regime"] == "MEETS_MIN_BLOCKS":
                any_adequate = True
                if mdata["stop_evaluation"]["decision"] == "CANDIDATE_MEETS_SCREENING_THRESHOLDS":
                    any_meets_screen = True
    if not any_adequate:
        return "INSUFFICIENT_EVIDENCE"
    # Check prior sensitivity / drift across walk-forward cohorts before screening pass.
    for cohort in wf_rep.get("cohorts", []):
        for mdata in cohort.get("models", {}).values():
            if mdata["prior_sensitivity"]["status"] == "PRIOR_SENSITIVE":
                return "NO_IMPROVEMENT_RETAIN_BASELINE"
    return "OFFLINE_SCREENING_CANDIDATE_ONLY" if any_meets_screen else "NO_IMPROVEMENT_RETAIN_BASELINE"


def build_bayes_evaluation_report(
    records: Iterable[Dict[str, Any]],
    *,
    wf_spec: Dict[str, Any],
    model_priors: Dict[str, float],
    as_of: str,
    expected_contract_hash: Optional[str] = None,
    baseline_p_fixed: Optional[float] = None,
    hide_post_as_of_outcomes: bool = False,
    failed_trials: Optional[Sequence[Dict[str, Any]]] = None,
    bootstrap_resamples: Optional[int] = None,
    is_synthetic: bool = True,
) -> Dict[str, Any]:
    """Run unified STAT + BAYES 0.2 / 0.3 / 0.6 evaluation on the same raw forecast.v1 stream."""
    rec_list = list(records)
    retained_failures = _validate_failed_trials(failed_trials)

    if baseline_p_fixed is not None:
        baseline_spec: Dict[str, Any] = {"method": "FIXED_CONSTANT", "p_ref": baseline_p_fixed}
    else:
        baseline_spec = {"method": "FIXED_CONSTANT", "p_ref": 0.5}

    stat_rep = evaluate_forecast_v1_calibration(
        rec_list,
        as_of=as_of,
        baseline_spec=baseline_spec,
        expected_contract_hash=expected_contract_hash,
        hide_post_as_of_outcomes=hide_post_as_of_outcomes,
    )
    b02_rep = evaluate_binned_calibration(
        rec_list,
        as_of=as_of,
        kappa=wf_spec.get("primary_kappa", 10.0),
        sensitivity_kappas=wf_spec.get("sensitivity_kappas"),
        expected_contract_hash=expected_contract_hash,
        baseline_p_fixed=baseline_p_fixed,
        hide_post_as_of_outcomes=hide_post_as_of_outcomes,
        is_synthetic=is_synthetic,
        bootstrap_resamples=bootstrap_resamples,
    )
    b03_rep = evaluate_bma_replay(
        rec_list,
        as_of=as_of,
        model_priors=model_priors,
        expected_contract_hash=expected_contract_hash,
        baseline_p_fixed=baseline_p_fixed,
        hide_post_as_of_outcomes=hide_post_as_of_outcomes,
    )
    wf_rep = evaluate_walk_forward_robustness(
        rec_list,
        wf_spec=wf_spec,
        as_of=as_of,
        expected_contract_hash=expected_contract_hash,
        baseline_p_fixed=baseline_p_fixed,
        hide_post_as_of_outcomes=hide_post_as_of_outcomes,
    )

    parity = _check_sample_parity(stat_rep, b02_rep)
    conclusion = _derive_conclusion(b02_rep, wf_rep)

    governance = {
        **BASE_FLAGS,
        "independent_review_status": "PENDING_HUMAN_REVIEW",
        "version_approval_status": "PENDING_OWNER_APPROVAL",
        "production_integration_authorized": False,
        "auto_integrate_production": False,
        "econ_registry_modified": False,
        "real_data_evaluated": not is_synthetic,
    }

    return {
        **BASE_FLAGS,
        "version": VERSION,
        "protocol_hash": PROTOCOL_HASH,
        "as_of": as_of,
        "is_synthetic": is_synthetic,
        "conclusion": conclusion,
        "governance": governance,
        "sample_parity": parity,
        "failed_trials": retained_failures,
        "stat_authoritative": stat_rep,
        "bayes_v020_binned": b02_rep,
        "bayes_v030_bma": b03_rep,
        "bayes_v060_walk_forward": wf_rep,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Unified offline BAYES 0.7/1.0 evaluation report builder")
    parser.add_argument("--input", required=True, help="Path to full forecast.v1 JSONL stream")
    parser.add_argument("--wf-spec", required=True, help="Path to frozen walk-forward spec JSON")
    parser.add_argument("--priors-json", required=True, help="JSON mapping candidate model_version -> prior")
    parser.add_argument("--failed-trials", default=None, help="Optional JSON list of failed/negative trials to retain")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 evaluation timestamp")
    parser.add_argument("--baseline-p", type=float, default=None, help="Optional pre-fixed constant BSS reference")
    parser.add_argument("--expected-contract-hash", default=None, help="Optional forecast.v1 protocol_hash check")
    parser.add_argument("--hide-post-as-of-outcomes", action="store_true", help="Mask post-as_of outcomes as PENDING")
    parser.add_argument("--bootstrap-resamples", type=int, default=2000, help="Block bootstrap resample count")
    parser.add_argument("--out", default=None, help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        records = load_strict_jsonl(args.input)
        wf_spec = load_strict_json(args.wf_spec)
        priors = load_strict_json(args.priors_json)
        failed = load_strict_json(args.failed_trials) if args.failed_trials else None
        report = build_bayes_evaluation_report(
            records,
            wf_spec=wf_spec,
            model_priors=priors,
            as_of=args.as_of,
            expected_contract_hash=args.expected_contract_hash,
            baseline_p_fixed=args.baseline_p,
            hide_post_as_of_outcomes=args.hide_post_as_of_outcomes,
            failed_trials=failed,
            bootstrap_resamples=args.bootstrap_resamples,
            is_synthetic=True,
        )
    except (OSError, ValueError) as exc:
        print(f"BAYES_V070_BLOCKED {exc}", file=sys.stderr)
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
