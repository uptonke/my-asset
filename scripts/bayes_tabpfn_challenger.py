#!/usr/bin/env python3
"""Offline TabPFN admission gate & matched comparison harness (BAYES 0.5, research only).

Pure Python standard-library module. Does NOT import, install, download, or call
`tabpfn`, Hugging Face, Prior Labs hosted API, or any network/paid service.

Two responsibilities:
1. `evaluate_tabpfn_admission(manifest)`:
   Fail-closed governance gate checking license, weight source/SHA-256, pinned
   version, hardware limits, dependency isolation, zero auto-download, zero data
   egress, zero paid/remote API calls, and explicit owner approval.
2. `compare_challenger_vs_simple_baselines(...)`:
   Evaluates precomputed offline challenger probabilities (explicitly labeled
   `SYNTHETIC_MOCK_CHALLENGER`, `real_weights_executed=False` unless verified)
   against simple pure-stdlib baselines (`historical_base_rate` and L2-regularized
   logistic regression fit strictly on the pre-cutoff training window with
   train-only standardization) on the EXACT same events and time windows using
   `STAT` `score_binary_predictions`.

No live/private data, ranking, promotion, execution, ledger writes, or dependencies.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from .bayes_event_rate import _require_positive_finite_float
    from .stat_probability_calibration import (
        BASE_FLAGS,
        SHA256_RE,
        _parse_iso_utc,
        _require_binary_y,
        _require_id,
        _require_prob,
        _sigmoid,
        load_strict_json,
        score_binary_predictions,
        sha256_hex,
    )
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from scripts.bayes_event_rate import _require_positive_finite_float
    from scripts.stat_probability_calibration import (
        BASE_FLAGS,
        SHA256_RE,
        _parse_iso_utc,
        _require_binary_y,
        _require_id,
        _require_prob,
        _sigmoid,
        load_strict_json,
        score_binary_predictions,
        sha256_hex,
    )

VERSION = "BAYES_V050_TABPFN_CHALLENGER"
ALLOWED_USE_SCOPES = frozenset({"PERSONAL_RESEARCH", "OFFLINE_BENCHMARK"})
LOCAL_MODEL_LIMITS: Dict[str, Dict[str, int]] = {
    "TabPFNv2": {"cpu_rows": 1000, "gpu_rows": 10000, "features": 500},
    "TabPFN-2.5": {"cpu_rows": 1000, "gpu_rows": 100000, "features": 2000},
    "TabPFN-2.6": {"cpu_rows": 1000, "gpu_rows": 100000, "features": 2000},
    "TabPFN-3": {"cpu_rows": 5000, "gpu_rows": 1000000, "features": 2000},
    "TabPFN-3.5": {"cpu_rows": 5000, "gpu_rows": 1000000, "features": 20000},
    "TabPFN-3.5-Fast": {"cpu_rows": 5000, "gpu_rows": 1000000, "features": 20000},
}
API_ONLY_MODELS = frozenset({"TabPFN-4", "TabPFN-4-Plus", "TabPFN-4-Thinking", "Thinking-TS"})
ALLOWED_CHALLENGER_SOURCES = frozenset({"SYNTHETIC_MOCK_CHALLENGER", "OFFLINE_PRECOMPUTED_BASELINE"})
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
WEIGHT_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.(safetensors|ckpt|pt)$")
LICENSE_ID_RE = re.compile(r"^(TABPFN-(2|2\.5|2\.6|3|3\.5)-License-v[0-9.]+|Prior-Labs-License-v[0-9.]+)$")

PROTOCOL_CORE: Dict[str, Any] = {
    "protocol_id": VERSION,
    "revision": "2026-12-26-audit-hardening",
    "status": "DEFER_INSTALLATION_ADMISSION_GATE_ONLY",
    "audit_date_taipei": "2026-12-26",
    "auto_download_permitted": False,
    "paid_api_permitted": False,
    "data_egress_permitted": False,
    "dependency_added_to_root": False,
    "scaler_fit_scope": "TRAIN_WINDOW_ONLY",
    "real_data_authorized": False,
    "enforces_feature_limit": True,
    "binds_approval_to_version_and_sha": True,
}
PROTOCOL_HASH = sha256_hex(PROTOCOL_CORE)


def evaluate_tabpfn_admission(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Fail-closed admission gate for any local offline TabPFN sandbox attempt."""
    if not isinstance(manifest, dict):
        raise ValueError("MANIFEST_INVALID")

    reasons: List[str] = []
    if manifest.get("dependency_isolated") is not True:
        reasons.append("DEPENDENCY_NOT_ISOLATED")
    if manifest.get("auto_download_enabled") is not False:
        reasons.append("AUTO_DOWNLOAD_FORBIDDEN")
    if manifest.get("remote_api_enabled") is not False:
        reasons.append("REMOTE_API_FORBIDDEN")
    if manifest.get("paid_service_enabled") is not False:
        reasons.append("PAID_SERVICE_FORBIDDEN")
    if manifest.get("data_egress_allowed") is not False:
        reasons.append("DATA_EGRESS_FORBIDDEN")
    if manifest.get("license_accepted") is not True:
        reasons.append("LICENSE_NOT_ACCEPTED")
    if manifest.get("use_scope") not in ALLOWED_USE_SCOPES:
        reasons.append("LICENSE_SCOPE_FORBIDDEN")
    if manifest.get("owner_explicit_approval") is not True:
        reasons.append("OWNER_APPROVAL_REQUIRED")
    if manifest.get("hardware_verified") is not True:
        reasons.append("HARDWARE_NOT_VERIFIED")

    pkg_ver = manifest.get("package_version")
    if not isinstance(pkg_ver, str) or not SEMVER_RE.fullmatch(pkg_ver):
        reasons.append("PACKAGE_VERSION_INVALID")

    lic_id = manifest.get("license_id")
    if not isinstance(lic_id, str) or not LICENSE_ID_RE.fullmatch(lic_id):
        reasons.append("LICENSE_ID_UNVERIFIED")

    weight_fn = manifest.get("weight_filename")
    if not isinstance(weight_fn, str) or not WEIGHT_FILENAME_RE.fullmatch(weight_fn):
        reasons.append("WEIGHT_FILENAME_INVALID")

    weight_sha = manifest.get("weight_sha256")
    if not isinstance(weight_sha, str) or not SHA256_RE.fullmatch(weight_sha):
        reasons.append("WEIGHT_SHA256_REQUIRED")
    if manifest.get("weight_source") != "LOCAL_OFFLINE_VERIFIED":
        reasons.append("WEIGHT_SOURCE_UNVERIFIED")

    model_ver = manifest.get("model_version")
    if manifest.get("owner_explicit_approval") is True:
        if manifest.get("approved_model_version") != model_ver:
            reasons.append("APPROVAL_MODEL_MISMATCH")
        if not isinstance(weight_sha, str) or manifest.get("approved_weight_sha256") != weight_sha:
            reasons.append("APPROVAL_WEIGHT_SHA256_MISMATCH")

    if model_ver in API_ONLY_MODELS:
        reasons.append("MODEL_API_ONLY_NO_LOCAL_WEIGHTS")
    elif model_ver not in LOCAL_MODEL_LIMITS:
        reasons.append("MODEL_VERSION_UNRECOGNIZED")
    else:
        limits = LOCAL_MODEL_LIMITS[model_ver]
        hw_mode = manifest.get("hardware_mode")
        n_rows = manifest.get("sample_rows")
        if type(n_rows) is not int or n_rows < 1:
            reasons.append("SAMPLE_ROWS_INVALID")
        elif hw_mode == "CPU" and n_rows > limits["cpu_rows"]:
            reasons.append("CPU_SAMPLE_LIMIT_EXCEEDED")
        elif hw_mode == "GPU" and n_rows > limits["gpu_rows"]:
            reasons.append("GPU_SAMPLE_LIMIT_EXCEEDED")
        elif hw_mode not in ("CPU", "GPU"):
            reasons.append("HARDWARE_MODE_INVALID")

        n_feats = manifest.get("sample_features")
        if type(n_feats) is not int or n_feats < 1:
            reasons.append("SAMPLE_FEATURES_INVALID")
        elif n_feats > limits["features"]:
            reasons.append("FEATURE_LIMIT_EXCEEDED")

    admitted = len(reasons) == 0
    return {
        **BASE_FLAGS,
        "version": VERSION,
        "status": "ADMITTED_OFFLINE_SANDBOX_ONLY" if admitted else "TABPFN_ADMISSION_BLOCKED",
        "admitted": admitted,
        "blocking_reasons": sorted(set(reasons)),
        "auto_download_permitted": False,
        "paid_api_permitted": False,
        "data_egress_permitted": False,
        "production_permitted": False,
    }


def _fit_standard_scaler(x_train: Sequence[Sequence[float]]) -> Tuple[List[float], List[float]]:
    n = len(x_train)
    d = len(x_train[0])
    means = [math.fsum(row[j] for row in x_train) / n for j in range(d)]
    stds: List[float] = []
    for j in range(d):
        var = math.fsum((row[j] - means[j]) ** 2 for row in x_train) / n
        sd = math.sqrt(var)
        stds.append(sd if sd > 1e-12 else 1.0)
    return means, stds


def _transform_scaler(x_rows: Sequence[Sequence[float]], means: Sequence[float], stds: Sequence[float]) -> List[List[float]]:
    return [[(row[j] - means[j]) / stds[j] for j in range(len(means))] for row in x_rows]


def _fit_l2_logistic(
    x_std: Sequence[Sequence[float]],
    ys: Sequence[int],
    *,
    l2_lambda: float = 1.0,
    max_iter: int = 200,
    lr: float = 0.2,
    tol: float = 1e-9,
) -> Tuple[float, List[float]]:
    """Deterministic pure-stdlib L2-regularized logistic regression (gradient descent with line-search)."""
    lam = _require_positive_finite_float(l2_lambda, "l2_lambda")
    n = len(x_std)
    d = len(x_std[0])
    y_bar = math.fsum(ys) / n
    y_bar_safe = min(max(y_bar, 1e-6), 1.0 - 1e-6)
    bias = math.log(y_bar_safe / (1.0 - y_bar_safe))
    weights = [0.0] * d

    def _loss(b: float, w: Sequence[float]) -> float:
        nll = 0.0
        for row, y in zip(x_std, ys):
            eta = b + math.fsum(w[j] * row[j] for j in range(d))
            if eta >= 0.0:
                nll += (eta + math.log1p(math.exp(-eta))) - y * eta
            else:
                nll += math.log1p(math.exp(eta)) - y * eta
        reg = 0.5 * lam * math.fsum(wj * wj for wj in w)
        return nll / n + reg / n

    cur_loss = _loss(bias, weights)
    for _ in range(max_iter):
        gb = 0.0
        gw = [0.0] * d
        for row, y in zip(x_std, ys):
            eta = bias + math.fsum(weights[j] * row[j] for j in range(d))
            diff = _sigmoid(eta) - y
            gb += diff
            for j in range(d):
                gw[j] += diff * row[j]
        gb /= n
        gw = [(gw[j] + lam * weights[j]) / n for j in range(d)]
        grad_norm = max([abs(gb)] + [abs(g) for g in gw])
        if grad_norm <= tol:
            break

        step = lr
        accepted = False
        while step >= 1e-6:
            nb = bias - step * gb
            nw = [weights[j] - step * gw[j] for j in range(d)]
            nl = _loss(nb, nw)
            if math.isfinite(nl) and nl <= cur_loss + 1e-12:
                bias, weights, cur_loss = nb, nw, nl
                accepted = True
                break
            step *= 0.5
        if not accepted:
            break
    return bias, weights


def compare_challenger_vs_simple_baselines(
    rows: Sequence[Dict[str, Any]],
    *,
    eval_cutoff: str,
    as_of: str,
    challenger_predictions: Dict[str, float],
    challenger_source: str = "SYNTHETIC_MOCK_CHALLENGER",
    baseline_p_fixed: Optional[float] = None,
    l2_lambda: float = 1.0,
) -> Dict[str, Any]:
    """Compare precomputed challenger predictions against simple baselines on identical windows."""
    if challenger_source not in ALLOWED_CHALLENGER_SOURCES:
        raise ValueError("CHALLENGER_SOURCE_INVALID")
    eval_dt, eval_iso = _parse_iso_utc(eval_cutoff, "eval_cutoff")
    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")
    if baseline_p_fixed is not None:
        baseline_p_fixed = _require_prob(baseline_p_fixed, "baseline_p_fixed")
    _require_positive_finite_float(l2_lambda, "l2_lambda")
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("ROWS_INVALID")

    seen_ids: set[str] = set()
    n_features: Optional[int] = None
    parsed: List[Dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            raise ValueError("ROW_NOT_OBJECT")
        eid = _require_id(r.get("event_id"), "event_id")
        if eid in seen_ids:
            raise ValueError("DUPLICATE_EVENT_ID")
        seen_ids.add(eid)
        cutoff_dt, cutoff_iso = _parse_iso_utc(r.get("cutoff"), "cutoff")
        target_dt, _ = _parse_iso_utc(r.get("target_at"), "target_at")
        obs_dt, _ = _parse_iso_utc(r.get("observed_at"), "observed_at")
        if not (cutoff_dt < target_dt <= obs_dt):
            raise ValueError("ROW_TIME_INVALID")
        if obs_dt > as_of_dt:
            raise ValueError("FUTURE_DATA:observed_at")
        feats_raw = r.get("features")
        if not isinstance(feats_raw, (list, tuple)) or not feats_raw:
            raise ValueError("FEATURES_INVALID")
        if n_features is None:
            n_features = len(feats_raw)
        elif len(feats_raw) != n_features:
            raise ValueError("FEATURE_DIMENSION_MISMATCH")
        feats: List[float] = []
        for val in feats_raw:
            if type(val) not in (int, float) or not math.isfinite(float(val)):
                raise ValueError("FEATURE_VALUE_INVALID")
            feats.append(float(val))
        y_val = _require_binary_y(r.get("y"), "y")
        parsed.append({
            "event_id": eid,
            "cutoff_dt": cutoff_dt,
            "cutoff": cutoff_iso,
            "target_dt": target_dt,
            "observed_dt": obs_dt,
            "features": feats,
            "y": y_val,
        })

    parsed.sort(key=lambda r: (r["cutoff_dt"], r["event_id"]))
    train_rows: List[Dict[str, Any]] = []
    eval_rows: List[Dict[str, Any]] = []
    training_exclusions: Counter[str] = Counter()

    for r in parsed:
        if r["cutoff_dt"] < eval_dt:
            if r["observed_dt"] == eval_dt:
                training_exclusions["EQUAL_TO_CUTOFF"] += 1
            elif r["observed_dt"] > eval_dt:
                training_exclusions["POST_CUTOFF_OUTCOME"] += 1
            elif r["target_dt"] >= eval_dt:
                training_exclusions["OVERLAPPING_HORIZON"] += 1
            else:
                train_rows.append(r)
        else:
            eval_rows.append(r)

    if not train_rows:
        raise ValueError("EMPTY_TRAIN_WINDOW")
    if not eval_rows:
        raise ValueError("EMPTY_EVAL_WINDOW")

    eval_ids = [r["event_id"] for r in eval_rows]
    if not isinstance(challenger_predictions, dict) or sorted(challenger_predictions.keys()) != sorted(eval_ids):
        raise ValueError("CHALLENGER_EVENT_MISMATCH")
    ch_preds = {eid: _require_prob(challenger_predictions[eid], f"challenger:{eid}") for eid in eval_ids}

    # Baseline 1: historical pre-cutoff base rate
    train_ys = [r["y"] for r in train_rows]
    base_rate_p = math.fsum(train_ys) / len(train_ys)

    # Baseline 2: L2 logistic regression with scaler fit STRICTLY on train_rows
    x_train_raw = [r["features"] for r in train_rows]
    x_eval_raw = [r["features"] for r in eval_rows]
    means, stds = _fit_standard_scaler(x_train_raw)
    x_train_std = _transform_scaler(x_train_raw, means, stds)
    x_eval_std = _transform_scaler(x_eval_raw, means, stds)
    bias, coefs = _fit_l2_logistic(x_train_std, train_ys, l2_lambda=l2_lambda)

    eval_ys = [r["y"] for r in eval_rows]
    base_ps = [base_rate_p] * len(eval_rows)
    log_ps = [_sigmoid(bias + math.fsum(c * x for c, x in zip(coefs, xr))) for xr in x_eval_std]
    chal_ps = [ch_preds[eid] for eid in eval_ids]

    ref_p = baseline_p_fixed if baseline_p_fixed is not None else base_rate_p
    base_metrics = score_binary_predictions(base_ps, eval_ys, reference_probability=ref_p)
    log_metrics = score_binary_predictions(log_ps, eval_ys, reference_probability=ref_p)
    chal_metrics = score_binary_predictions(chal_ps, eval_ys, reference_probability=ref_p)

    per_event = {
        eid: {
            "y": y_val,
            "historical_base_rate_p": bp,
            "l2_logistic_p": lp,
            "challenger_p": cp,
        }
        for eid, y_val, bp, lp, cp in zip(eval_ids, eval_ys, base_ps, log_ps, chal_ps)
    }

    return {
        **BASE_FLAGS,
        "version": VERSION,
        "protocol_hash": PROTOCOL_HASH,
        "eval_cutoff": eval_iso,
        "as_of": as_of_iso,
        "challenger_source": challenger_source,
        "real_weights_executed": False,
        "scaler_fit_on": "TRAIN_WINDOW_ONLY",
        "scaler_stats": {"means": means, "stds": stds},
        "train_event_ids": [r["event_id"] for r in train_rows],
        "eval_event_ids": eval_ids,
        "training_exclusions": dict(sorted(training_exclusions.items())),
        "methods": {
            "historical_base_rate": {"p_train": base_rate_p, "metrics": base_metrics},
            "l2_logistic": {"l2_lambda": float(l2_lambda), "metrics": log_metrics},
            "challenger": {"source": challenger_source, "metrics": chal_metrics},
        },
        "deltas": {
            "challenger_minus_base_rate_brier": chal_metrics["brier"]["value"] - base_metrics["brier"]["value"],
            "challenger_minus_l2_logistic_brier": chal_metrics["brier"]["value"] - log_metrics["brier"]["value"],
            "l2_logistic_minus_base_rate_brier": log_metrics["brier"]["value"] - base_metrics["brier"]["value"],
        },
        "per_event": per_event,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline BAYES 0.5 TabPFN gate & matched baseline harness")
    parser.add_argument("--input", required=True, help="JSON bundle with manifest, rows, eval_cutoff, challenger_predictions")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 evaluation timestamp")
    parser.add_argument("--baseline-p", type=float, default=None, help="Optional pre-fixed constant BSS reference")
    parser.add_argument("--out", default=None, help="Optional output path for deterministic JSON report")
    args = parser.parse_args(argv)

    try:
        bundle = load_strict_json(args.input)
        admission = evaluate_tabpfn_admission(bundle.get("manifest", {}))
        comparison = compare_challenger_vs_simple_baselines(
            bundle["rows"],
            eval_cutoff=bundle["eval_cutoff"],
            as_of=args.as_of,
            challenger_predictions=bundle["challenger_predictions"],
            challenger_source=bundle.get("challenger_source", "SYNTHETIC_MOCK_CHALLENGER"),
            baseline_p_fixed=args.baseline_p,
        )
        report = {
            **BASE_FLAGS,
            "version": VERSION,
            "protocol_hash": PROTOCOL_HASH,
            "admission": admission,
            "comparison": comparison,
        }
    except (OSError, ValueError, KeyError) as exc:
        print(f"BAYES_V050_BLOCKED {exc}", file=sys.stderr)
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
