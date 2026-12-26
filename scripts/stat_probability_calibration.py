#!/usr/bin/env python3
"""Offline probability scoring, calibration, and abstention diagnostics (calibration.v1).

Pure, deterministic, research-only module aligned with forecast.v1 contracts.
Reuses canonical JSON guard semantics from scripts/stat_financial_adapters_v060.py
without modifying existing STAT scoring, release gates, or frontend bundles.

No network, provider, scheduler, database, ledger write, ranking, or promotion authority.
BSS is strictly a probability skill score relative to a pre-fixed baseline, never
economic value of information.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from .stat_financial_adapters_v060 import guard_json
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from scripts.stat_financial_adapters_v060 import guard_json

CONTRACT = "calibration.v1"
SOURCE_CONTRACT = "forecast.v1"
VERSION = "STAT_PROBABILITY_CALIBRATION_V1"

BASE_FLAGS: Dict[str, Any] = {
    "research_only": True,
    "source_authenticated": False,
    "statistical_inference": False,
    "causal_attribution": False,
    "ranking_permission": False,
    "promotion_authorized": False,
    "execution_permission": False,
    "ledger_write_permission": False,
    "provider_call_authorized": False,
    "pit_permission": False,
    "release_authorized": False,
    "cross_basis_comparison_permission": False,
    "bss_is_value_of_information": False,
}

FORECAST_STATUSES = frozenset({"FORECAST", "ABSTAIN", "NO_DATA", "ERROR"})
DECISION_ACTIONS = frozenset({"INCLUDE", "REJECT", "DEFER"})
OUTCOME_RESOLUTIONS = frozenset({"PENDING", "RESOLVED", "UNRESOLVED"})

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,100}$")
CODE_RE = re.compile(r"^[A-Z0-9_]{1,64}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3,5}$")

UNIVERSE_KEYS = frozenset({
    "contract",
    "record_type",
    "universe_id",
    "protocol_hash",
    "frozen_at",
    "event_ids",
    "expected_model_versions",
    "universe_hash",
})
EVENT_KEYS = frozenset({
    "contract",
    "record_type",
    "event_id",
    "universe_id",
    "asset_id",
    "event_definition",
    "currency",
    "calendar",
    "cutoff",
    "horizon",
    "target_at",
    "source_id",
    "protocol_hash",
})
FORECAST_REQUIRED_KEYS = frozenset({
    "contract",
    "record_type",
    "forecast_id",
    "event_id",
    "model_version",
    "input_hash",
    "available_at",
    "issued_at",
    "status",
    "p",
    "reason_code",
})
FORECAST_OPTIONAL_KEYS = frozenset({"protocol_hash"})
DECISION_REQUIRED_KEYS = frozenset({
    "contract",
    "record_type",
    "decision_id",
    "forecast_id",
    "policy_version",
    "action",
    "reason_code",
    "decided_at",
    "cost_model",
    "benchmark_id",
})
DECISION_OPTIONAL_KEYS = frozenset({
    "conditional_payoff_assumptions",
    "conditional_payoff_source",
})
OUTCOME_REQUIRED_KEYS = frozenset({
    "contract",
    "record_type",
    "event_id",
    "outcome_version",
    "observed_at",
    "source_hash",
    "resolution",
    "y",
})
OUTCOME_OPTIONAL_KEYS = frozenset({
    "supersedes",
    "revision_reason",
    "reason_code",
    "base_index",
    "target_index",
})

BIN_COUNT = 10
BIN_SPEC: Dict[str, Any] = {
    "count": BIN_COUNT,
    "width": 0.1,
    "left_inclusive": True,
    "right_inclusive_last_bin_only": True,
    "edges": [i / 10.0 for i in range(BIN_COUNT + 1)],
}

FORBIDDEN_BASELINE_METHODS = frozenset({
    "FULL_SAMPLE",
    "IN_SAMPLE",
    "EVAL_COHORT",
    "EX_POST",
    "REALIZED_BASE_RATE",
})


def canonical_json(obj: Any) -> str:
    """Deterministic ASCII-safe JSON serialization without NaN/Inf."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def sha256_hex(obj: Any) -> str:
    """SHA-256 hex digest of canonical JSON representation."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    obj: Dict[str, Any] = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("DUPLICATE_JSON_KEY")
        obj[key] = val
    return obj


def _reject_constant(token: str) -> Any:
    raise ValueError(f"NON_STANDARD_JSON_CONSTANT:{token}")


def loads_strict_json(text: str) -> Any:
    """Parse JSON while rejecting duplicate keys, NaN/Infinity, and unsafe nesting."""
    if not isinstance(text, str):
        raise ValueError("JSON_INPUT_NOT_STRING")
    obj = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    guard_json(obj)
    return obj


def load_strict_json(path: Path | str) -> Any:
    """Read and strictly parse a single JSON file."""
    return loads_strict_json(Path(path).read_text(encoding="utf-8"))


def load_strict_jsonl(path: Path | str) -> List[Dict[str, Any]]:
    """Read and strictly parse a JSONL file (no duplicate keys, no NaN/Inf)."""
    records: List[Dict[str, Any]] = []
    for line_no, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            obj = loads_strict_json(raw)
        except ValueError as exc:
            raise ValueError(f"JSONL_PARSE_ERROR:line={line_no}:{exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"JSONL_RECORD_NOT_OBJECT:line={line_no}")
        records.append(obj)
    return records


def _parse_iso_utc(value: Any, label: str) -> Tuple[datetime, str]:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"TIMESTAMP_INVALID:{label}")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"TIMESTAMP_INVALID:{label}") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"TIMEZONE_REQUIRED:{label}")
    utc = dt.astimezone(timezone.utc)
    iso = utc.isoformat().replace("+00:00", "Z")
    return utc, iso


def _require_keys(record: Dict[str, Any], required: frozenset[str], optional: frozenset[str] = frozenset()) -> None:
    keys = set(record.keys())
    missing = required - keys
    extra = keys - (required | optional)
    if missing:
        raise ValueError(f"MISSING_FIELDS:{','.join(sorted(missing))}")
    if extra:
        raise ValueError(f"UNEXPECTED_FIELDS:{','.join(sorted(extra))}")


def _require_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise ValueError(f"ID_INVALID:{label}")
    return value


def _require_code(value: Any, label: str) -> str:
    if not isinstance(value, str) or not CODE_RE.fullmatch(value):
        raise ValueError(f"CODE_INVALID:{label}")
    return value


def _require_sha256(value: Any, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ValueError(f"HASH_INVALID:{label}")
    return value


def _require_non_empty_str(value: Any, label: str, max_len: int = 240) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_len:
        raise ValueError(f"STRING_INVALID:{label}")
    if any(ord(ch) < 32 for ch in value):
        raise ValueError(f"CONTROL_CHAR_INVALID:{label}")
    return value


def _require_unique_id_list(value: Any, label: str) -> List[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"LIST_INVALID:{label}")
    out = [_require_id(item, label) for item in value]
    if len(set(out)) != len(out):
        raise ValueError(f"LIST_DUPLICATE:{label}")
    return sorted(out)


def _require_prob(value: Any, label: str = "probability") -> float:
    """Strict finite probability in [0, 1]; rejects bool, NaN, Inf, strings, None."""
    if type(value) not in (int, float):
        raise ValueError(f"PROBABILITY_INVALID:{label}")
    fval = float(value)
    if not math.isfinite(fval) or not (0.0 <= fval <= 1.0):
        raise ValueError(f"PROBABILITY_INVALID:{label}")
    return fval


def _require_binary_y(value: Any, label: str = "y") -> int:
    """Strict integer binary outcome in {0, 1}; rejects bool, float, strings, None."""
    if type(value) is not int or value not in (0, 1):
        raise ValueError(f"OUTCOME_Y_INVALID:{label}")
    return value


def _bin_index(p: float) -> int:
    """Assign p in [0, 1] to 10 equal-width bins [k/10, (k+1)/10), last bin closed at 1.

    Uses Decimal(str(p)) so decimal boundaries such as 0.1, 0.3, 0.7, 0.9 are placed
    exact-side left-closed without IEEE-754 floor drift.
    """
    scaled = Decimal(str(p)) * Decimal(BIN_COUNT)
    idx = int(scaled)
    if idx < 0:
        return 0
    if idx >= BIN_COUNT:
        return BIN_COUNT - 1
    return idx


def _compute_universe_hash(
    *,
    universe_id: str,
    protocol_hash: str,
    frozen_at_utc: str,
    event_ids: List[str],
    expected_model_versions: List[str],
) -> str:
    return sha256_hex({
        "contract": SOURCE_CONTRACT,
        "universe_id": universe_id,
        "protocol_hash": protocol_hash,
        "frozen_at": frozen_at_utc,
        "event_ids": sorted(event_ids),
        "expected_model_versions": sorted(expected_model_versions),
    })


def _semantic_event_definition(ev_def: Any) -> Any:
    """Remove per-asset identifier when grouping compatible event definitions."""
    if isinstance(ev_def, dict):
        return {k: v for k, v in ev_def.items() if k != "asset_id"}
    return ev_def


def _empty_reliability() -> Dict[str, Any]:
    bins = [
        {
            "bin_index": idx,
            "lower": idx / 10.0,
            "upper": (idx + 1) / 10.0,
            "lower_inclusive": True,
            "upper_inclusive": idx == BIN_COUNT - 1,
            "n": 0,
            "mean_p": None,
            "observed_rate": None,
            "gap": None,
            "abs_gap": None,
        }
        for idx in range(BIN_COUNT)
    ]
    return {
        "bin_spec": dict(BIN_SPEC),
        "bins": bins,
        "ece": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS"},
        "binned_brier": {
            "basis": "BINNED_MEAN_SCORE_NOT_EXACT_RAW_DECOMPOSITION",
            "exact_raw_decomposition": False,
            "raw_brier": None,
            "binned_brier_score": None,
            "binned_reliability": None,
            "binned_resolution": None,
            "binned_uncertainty": None,
            "within_bin_difference": None,
            "status": "UNDEFINED",
            "reason": "NO_SCORABLE_EVENTS",
            "note": "Computed from bin-mean probabilities; differs from raw Brier when predictions vary within a bin.",
        },
    }


def compute_reliability_bins(probabilities: Sequence[float], outcomes: Sequence[int]) -> Dict[str, Any]:
    """Compute 10 fixed equal-width reliability bins, ECE, and explicitly labeled binned Brier."""
    if len(probabilities) != len(outcomes):
        raise ValueError("LENGTH_MISMATCH")
    ps = [_require_prob(p) for p in probabilities]
    ys = [_require_binary_y(y) for y in outcomes]
    n_total = len(ps)
    if n_total == 0:
        return _empty_reliability()

    buckets: List[List[Tuple[float, int]]] = [[] for _ in range(BIN_COUNT)]
    for p, y in zip(ps, ys):
        buckets[_bin_index(p)].append((p, y))

    bins: List[Dict[str, Any]] = []
    ece_terms: List[float] = []
    rel_terms: List[float] = []
    res_terms: List[float] = []
    y_bar = math.fsum(ys) / n_total
    raw_brier = math.fsum((p - y) ** 2 for p, y in zip(ps, ys)) / n_total

    for idx, items in enumerate(buckets):
        cnt = len(items)
        if cnt == 0:
            bins.append({
                "bin_index": idx,
                "lower": idx / 10.0,
                "upper": (idx + 1) / 10.0,
                "lower_inclusive": True,
                "upper_inclusive": idx == BIN_COUNT - 1,
                "n": 0,
                "mean_p": None,
                "observed_rate": None,
                "gap": None,
                "abs_gap": None,
            })
            continue
        mean_p = math.fsum(p for p, _ in items) / cnt
        obs_rate = math.fsum(y for _, y in items) / cnt
        gap = mean_p - obs_rate
        abs_gap = abs(gap)
        weight = cnt / n_total
        ece_terms.append(weight * abs_gap)
        rel_terms.append(weight * (mean_p - obs_rate) ** 2)
        res_terms.append(weight * (obs_rate - y_bar) ** 2)
        bins.append({
            "bin_index": idx,
            "lower": idx / 10.0,
            "upper": (idx + 1) / 10.0,
            "lower_inclusive": True,
            "upper_inclusive": idx == BIN_COUNT - 1,
            "n": cnt,
            "mean_p": mean_p,
            "observed_rate": obs_rate,
            "gap": gap,
            "abs_gap": abs_gap,
        })

    ece = math.fsum(ece_terms)
    binned_rel = math.fsum(rel_terms)
    binned_res = math.fsum(res_terms)
    binned_unc = y_bar * (1.0 - y_bar)
    binned_score = binned_rel - binned_res + binned_unc
    return {
        "bin_spec": dict(BIN_SPEC),
        "bins": bins,
        "ece": {"value": ece, "status": "DEFINED", "reason": "OK"},
        "binned_brier": {
            "basis": "BINNED_MEAN_SCORE_NOT_EXACT_RAW_DECOMPOSITION",
            "exact_raw_decomposition": False,
            "raw_brier": raw_brier,
            "binned_brier_score": binned_score,
            "binned_reliability": binned_rel,
            "binned_resolution": binned_res,
            "binned_uncertainty": binned_unc,
            "within_bin_difference": raw_brier - binned_score,
            "status": "DEFINED",
            "reason": "OK",
            "note": "Computed from bin-mean probabilities; differs from raw Brier when predictions vary within a bin.",
        },
    }


def _sigmoid(z: float) -> float:
    if z >= 0.0:
        ez = math.exp(-z)
        return 1.0 / (1.0 + ez)
    ez = math.exp(z)
    return ez / (1.0 + ez)


def estimate_calibration_slope(
    probabilities: Sequence[float],
    outcomes: Sequence[int],
    *,
    min_sample: int = 2,
    max_iter: int = 50,
    tol: float = 1e-10,
) -> Dict[str, Any]:
    """Estimate descriptive logistic calibration intercept and slope on logit(p).

    Marks NOT_ESTIMABLE with explicit reason for insufficient sample, identical outcomes,
    boundary probabilities (0 or 1), constant predictions, separation, or non-convergence.
    """
    if len(probabilities) != len(outcomes):
        raise ValueError("LENGTH_MISMATCH")
    if type(min_sample) is not int or min_sample < 2:
        raise ValueError("MIN_SAMPLE_INVALID")
    ps = [_require_prob(p) for p in probabilities]
    ys = [_require_binary_y(y) for y in outcomes]
    n = len(ps)

    def _na(reason: str) -> Dict[str, Any]:
        return {
            "status": "NOT_ESTIMABLE",
            "reason": reason,
            "intercept": None,
            "slope": None,
            "n": n,
            "statistical_inference": False,
        }

    if n < min_sample:
        return _na("INSUFFICIENT_SAMPLE")
    if len(set(ys)) < 2:
        return _na("ALL_SAME_OUTCOME")
    if any(p == 0.0 or p == 1.0 for p in ps):
        return _na("BOUNDARY_PROBABILITY_INFINITE_LOGIT")
    if len(set(ps)) < 2:
        return _na("CONSTANT_PREDICTIONS")

    xs = [math.log(p / (1.0 - p)) for p in ps]
    xs_0 = [x for x, y in zip(xs, ys) if y == 0]
    xs_1 = [x for x, y in zip(xs, ys) if y == 1]
    if max(xs_0) <= min(xs_1) or max(xs_1) <= min(xs_0):
        return _na("SEPARATION_DETECTED")

    # Damped Newton-Raphson MLE for logit(P(y=1|x)) = alpha + beta * x
    y_bar = math.fsum(ys) / n
    alpha = math.log(y_bar / (1.0 - y_bar))
    beta = 0.0

    def _loglik(a: float, b: float) -> float:
        total = 0.0
        for x, y in zip(xs, ys):
            eta = a + b * x
            if eta >= 0.0:
                total += y * eta - (eta + math.log1p(math.exp(-eta)))
            else:
                total += y * eta - math.log1p(math.exp(eta))
        return total

    ll = _loglik(alpha, beta)
    for it in range(1, max_iter + 1):
        g0 = 0.0
        g1 = 0.0
        h00 = 0.0
        h01 = 0.0
        h11 = 0.0
        for x, y in zip(xs, ys):
            q = _sigmoid(alpha + beta * x)
            diff = y - q
            w = q * (1.0 - q)
            g0 += diff
            g1 += diff * x
            h00 += w
            h01 += w * x
            h11 += w * x * x
        max_grad = max(abs(g0), abs(g1))
        if max_grad <= tol:
            if not (math.isfinite(alpha) and math.isfinite(beta)) or abs(beta) > 100.0:
                return _na("NON_CONVERGENT_OR_SEPARATED")
            return {
                "status": "ESTIMATED",
                "reason": "CONVERGED",
                "intercept": alpha,
                "slope": beta,
                "iterations": it - 1,
                "max_grad": max_grad,
                "n": n,
                "statistical_inference": False,
            }
        det = h00 * h11 - h01 * h01
        if not math.isfinite(det) or det <= 1e-18:
            return _na("SINGULAR_HESSIAN")
        da = (h11 * g0 - h01 * g1) / det
        db = (-h01 * g0 + h00 * g1) / det
        if not (math.isfinite(da) and math.isfinite(db)):
            return _na("NON_CONVERGENT_OR_SEPARATED")

        step = 1.0
        accepted = False
        while step >= 1e-6:
            na = alpha + step * da
            nb = beta + step * db
            if abs(na) > 100.0 or abs(nb) > 100.0:
                step *= 0.5
                continue
            nll = _loglik(na, nb)
            if math.isfinite(nll) and nll >= ll - 1e-12:
                alpha, beta, ll = na, nb, nll
                accepted = True
                break
            step *= 0.5
        if not accepted:
            return _na("NON_CONVERGENT_OR_SEPARATED")

    return _na("NON_CONVERGENT_OR_SEPARATED")


def score_binary_predictions(
    probabilities: Sequence[float],
    outcomes: Sequence[int],
    *,
    reference_probability: float | Sequence[float],
    min_sample_for_slope: int = 2,
) -> Dict[str, Any]:
    """Compute Brier, display score, BSS, Log Loss, 10-bin reliability, ECE, and slope.

    Log Loss never silently clips certain-wrong predictions: returns JSON null with
    status="INFINITE" and exact infinite_error_count.
    """
    if len(probabilities) != len(outcomes):
        raise ValueError("LENGTH_MISMATCH")
    ps = [_require_prob(p) for p in probabilities]
    ys = [_require_binary_y(y) for y in outcomes]
    n = len(ps)

    if isinstance(reference_probability, (list, tuple)):
        if len(reference_probability) != n:
            raise ValueError("REFERENCE_LENGTH_MISMATCH")
        refs = [_require_prob(r, "reference_probability") for r in reference_probability]
    else:
        r_const = _require_prob(reference_probability, "reference_probability")
        refs = [r_const] * n

    if n == 0:
        return {
            **BASE_FLAGS,
            "contract": CONTRACT,
            "version": VERSION,
            "status": "INSUFFICIENT_EVIDENCE",
            "reason": "NO_SCORABLE_EVENTS",
            "n": 0,
            "brier": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS"},
            "display_score": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS"},
            "bss": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS", "reference_brier": None},
            "log_loss": {"value": None, "status": "UNDEFINED", "reason": "NO_SCORABLE_EVENTS", "infinite_error_count": 0},
            "reliability": _empty_reliability(),
            "calibration_slope": estimate_calibration_slope([], [], min_sample=min_sample_for_slope),
        }

    brier = math.fsum((p - y) ** 2 for p, y in zip(ps, ys)) / n
    display_score = 25.0 - 100.0 * brier
    ref_brier = math.fsum((r - y) ** 2 for r, y in zip(refs, ys)) / n

    if ref_brier == 0.0:
        bss = {
            "value": None,
            "status": "UNDEFINED",
            "reason": "ZERO_REFERENCE_BRIER",
            "reference_brier": 0.0,
        }
    else:
        bss = {
            "value": 1.0 - (brier / ref_brier),
            "status": "DEFINED",
            "reason": "OK",
            "reference_brier": ref_brier,
        }

    ll_terms: List[float] = []
    infinite_error_count = 0
    for p, y in zip(ps, ys):
        if y == 1:
            if p == 1.0:
                ll_terms.append(0.0)
            elif p == 0.0:
                infinite_error_count += 1
            else:
                ll_terms.append(-math.log(p))
        else:
            if p == 0.0:
                ll_terms.append(0.0)
            elif p == 1.0:
                infinite_error_count += 1
            else:
                ll_terms.append(-math.log1p(-p))

    if infinite_error_count > 0:
        log_loss = {
            "value": None,
            "status": "INFINITE",
            "reason": "CERTAIN_WRONG_PREDICTION",
            "infinite_error_count": infinite_error_count,
        }
    else:
        log_loss = {
            "value": math.fsum(ll_terms) / n,
            "status": "DEFINED",
            "reason": "OK",
            "infinite_error_count": 0,
        }

    return {
        **BASE_FLAGS,
        "contract": CONTRACT,
        "version": VERSION,
        "status": "DESCRIPTIVE_COMPLETE",
        "reason": "OK",
        "n": n,
        "brier": {"value": brier, "status": "DEFINED", "reason": "OK"},
        "display_score": {"value": display_score, "status": "DEFINED", "reason": "OK"},
        "bss": bss,
        "log_loss": log_loss,
        "reliability": compute_reliability_bins(ps, ys),
        "calibration_slope": estimate_calibration_slope(ps, ys, min_sample=min_sample_for_slope),
    }


def compute_historical_baseline(
    history_outcomes: Sequence[Dict[str, Any]],
    *,
    cutoff: str,
    as_of: str,
) -> Dict[str, Any]:
    """Compute a pre-fixed historical base rate strictly from events settled before cutoff."""
    cutoff_dt, cutoff_iso = _parse_iso_utc(cutoff, "cutoff")
    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")
    if not isinstance(history_outcomes, (list, tuple)):
        raise ValueError("HISTORY_OUTCOMES_INVALID")

    seen_ids: set[str] = set()
    resolved_ys: List[int] = []
    excluded_non_resolved = 0
    canonical_rows: List[Dict[str, Any]] = []

    for row in history_outcomes:
        if not isinstance(row, dict):
            raise ValueError("HISTORY_ROW_NOT_OBJECT")
        eid = _require_id(row.get("event_id"), "event_id")
        if eid in seen_ids:
            raise ValueError("BASELINE_DUPLICATE_EVENT_ID")
        seen_ids.add(eid)
        obs_dt, obs_iso = _parse_iso_utc(row.get("observed_at"), "observed_at")
        if obs_dt > as_of_dt:
            raise ValueError("FUTURE_DATA:baseline_observed_at")
        if obs_dt >= cutoff_dt:
            raise ValueError("BASELINE_POST_CUTOFF_LEAKAGE")
        resolution = row.get("resolution")
        if resolution not in OUTCOME_RESOLUTIONS:
            raise ValueError("OUTCOME_RESOLUTION_INVALID")
        if resolution == "RESOLVED":
            y_val = _require_binary_y(row.get("y"), "baseline_y")
            resolved_ys.append(y_val)
        else:
            if row.get("y") is not None:
                raise ValueError("OUTCOME_Y_MUST_BE_NULL")
            y_val = None
            excluded_non_resolved += 1
        canonical_rows.append({
            "event_id": eid,
            "observed_at": obs_iso,
            "resolution": resolution,
            "y": y_val,
        })

    canonical_rows.sort(key=lambda r: (r["observed_at"], r["event_id"]))
    source_hash = sha256_hex(canonical_rows)
    if not resolved_ys:
        return {
            "method": "HISTORICAL_PRE_CUTOFF",
            "status": "UNDEFINED",
            "reason": "NO_PRE_CUTOFF_RESOLVED_EVENTS",
            "p_ref": None,
            "resolved_count": 0,
            "excluded_non_resolved_count": excluded_non_resolved,
            "cutoff": cutoff_iso,
            "as_of": as_of_iso,
            "source_hash": source_hash,
        }
    return {
        "method": "HISTORICAL_PRE_CUTOFF",
        "status": "DEFINED",
        "reason": "PRE_CUTOFF_RESOLVED_BASE_RATE",
        "p_ref": math.fsum(resolved_ys) / len(resolved_ys),
        "resolved_count": len(resolved_ys),
        "excluded_non_resolved_count": excluded_non_resolved,
        "cutoff": cutoff_iso,
        "as_of": as_of_iso,
        "source_hash": source_hash,
    }


def _resolve_baseline(baseline_spec: Dict[str, Any], *, cohort_min_cutoff_iso: str, as_of_iso: str) -> Dict[str, Any]:
    if not isinstance(baseline_spec, dict):
        raise ValueError("BASELINE_SPEC_INVALID")
    method = baseline_spec.get("method")
    if method in FORBIDDEN_BASELINE_METHODS:
        raise ValueError("FULL_SAMPLE_BASELINE_FORBIDDEN")
    if method == "FIXED_CONSTANT":
        p_ref = _require_prob(baseline_spec.get("p_ref"), "baseline_p_ref")
        return {
            "method": "FIXED_CONSTANT",
            "status": "DEFINED",
            "reason": "PRE_FIXED_CONSTANT",
            "p_ref": p_ref,
            "cutoff": cohort_min_cutoff_iso,
            "as_of": as_of_iso,
            "source_hash": sha256_hex({"method": "FIXED_CONSTANT", "p_ref": p_ref}),
        }
    if method == "HISTORICAL_PRE_CUTOFF":
        return compute_historical_baseline(
            baseline_spec.get("history_outcomes"),  # type: ignore[arg-type]
            cutoff=cohort_min_cutoff_iso,
            as_of=as_of_iso,
        )
    raise ValueError(f"BASELINE_METHOD_UNSUPPORTED:{method}")


def _validate_and_index_fallbacks(
    fallback_forecasts: Optional[Sequence[Dict[str, Any]]],
    *,
    events_by_id: Dict[str, Dict[str, Any]],
    event_times: Dict[str, Tuple[datetime, datetime]],
    as_of_dt: datetime,
) -> Dict[Tuple[str, str], Dict[str, Any]]:
    indexed: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if fallback_forecasts is None:
        return indexed
    if not isinstance(fallback_forecasts, (list, tuple)):
        raise ValueError("FALLBACK_FORECASTS_INVALID")
    for row in fallback_forecasts:
        if not isinstance(row, dict):
            raise ValueError("FALLBACK_RECORD_NOT_OBJECT")
        if row.get("pre_saved") is not True:
            raise ValueError("FALLBACK_MUST_BE_PRE_SAVED")
        eid = _require_id(row.get("event_id"), "fallback.event_id")
        model = _require_id(row.get("model_version"), "fallback.model_version")
        p_val = _require_prob(row.get("p"), "fallback.p")
        saved_dt, saved_iso = _parse_iso_utc(row.get("saved_at"), "fallback.saved_at")
        if eid not in events_by_id:
            raise ValueError("FALLBACK_EVENT_NOT_FOUND")
        if saved_dt > as_of_dt:
            raise ValueError("FUTURE_DATA:fallback.saved_at")
        cutoff_dt, _ = event_times[eid]
        if saved_dt > cutoff_dt:
            raise ValueError("FALLBACK_TIME_INVALID")
        key = (eid, model)
        if key in indexed:
            raise ValueError("FALLBACK_DUPLICATE")
        indexed[key] = {
            "event_id": eid,
            "model_version": model,
            "p": p_val,
            "saved_at": saved_iso,
            "pre_saved": True,
        }
    return indexed


def _date_block_summary(
    events: Sequence[Dict[str, Any]],
    event_times: Optional[Dict[str, Tuple[datetime, datetime]]] = None,
) -> Dict[str, Any]:
    """Summarize cutoff/target date blocks and overlapping forecast windows (descriptive only)."""
    if not events:
        return {
            "block_count": 0,
            "cutoff_dates": [],
            "target_dates": [],
            "has_overlapping_periods": False,
            "events_per_cutoff_date": {},
            "note": "Descriptive date-block summary only; no formal inference or ranking.",
        }
    per_date = Counter(ev["cutoff"][:10] for ev in events)
    if event_times is not None:
        intervals: List[Tuple[Any, Any]] = sorted(
            (event_times[ev["event_id"]][0], event_times[ev["event_id"]][1]) for ev in events
        )
    else:
        intervals = sorted(
            (_parse_iso_utc(ev["cutoff"], "cutoff")[0], _parse_iso_utc(ev["target_at"], "target_at")[0])
            for ev in events
        )
    overlaps = False
    max_target_seen: Any = None
    for cutoff_val, target_val in intervals:
        if max_target_seen is not None and cutoff_val < max_target_seen:
            overlaps = True
            break
        if max_target_seen is None or target_val > max_target_seen:
            max_target_seen = target_val
    return {
        "block_count": len(per_date),
        "cutoff_dates": sorted(per_date.keys()),
        "target_dates": sorted({ev["target_at"][:10] for ev in events}),
        "has_overlapping_periods": overlaps,
        "events_per_cutoff_date": {k: per_date[k] for k in sorted(per_date.keys())},
        "note": "Descriptive date-block summary only; no formal inference or ranking.",
    }


def _parse_forecast_v1_stream(
    records: Iterable[Dict[str, Any]],
    *,
    as_of_dt: datetime,
    expected_contract_hash: Optional[str],
    hide_post_as_of_outcomes: bool,
) -> Tuple[
    Dict[str, Dict[str, Any]],
    Dict[str, Dict[str, Any]],
    Dict[str, Tuple[datetime, datetime]],
    Dict[Tuple[str, str, str], Dict[str, Any]],
    Dict[str, List[Dict[str, Any]]],
    Dict[str, Dict[str, Any]],
    int,
]:
    universes: Dict[str, Dict[str, Any]] = {}
    universe_times: Dict[str, datetime] = {}
    events: Dict[str, Dict[str, Any]] = {}
    event_times: Dict[str, Tuple[datetime, datetime]] = {}
    forecasts_by_id: Dict[str, Dict[str, Any]] = {}
    forecasts_by_slot: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    forecast_times: Dict[str, Tuple[datetime, datetime]] = {}
    decisions_by_id: Dict[str, Dict[str, Any]] = {}
    decisions_by_slot: Dict[Tuple[str, str], Dict[str, Any]] = {}
    decisions_by_fc: Dict[str, List[Dict[str, Any]]] = {}
    decision_times: Dict[str, datetime] = {}
    outcomes_by_event: Dict[str, Dict[int, Dict[str, Any]]] = {}
    outcome_times: Dict[Tuple[str, int], datetime] = {}
    duplicates_ignored = 0

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("RECORD_NOT_OBJECT")
        guard_json(record)
        if record.get("contract") != SOURCE_CONTRACT:
            raise ValueError("CONTRACT_UNSUPPORTED")
        rtype = record.get("record_type")

        if rtype == "UNIVERSE":
            _require_keys(record, UNIVERSE_KEYS)
            uid = _require_id(record["universe_id"], "universe_id")
            proto = _require_sha256(record["protocol_hash"], "protocol_hash")
            if expected_contract_hash is not None and proto != expected_contract_hash:
                raise ValueError("CONTRACT_HASH_MISMATCH")
            frozen_dt, frozen_iso = _parse_iso_utc(record["frozen_at"], "frozen_at")
            if frozen_dt > as_of_dt:
                raise ValueError("FUTURE_DATA:frozen_at")
            ev_ids = _require_unique_id_list(record["event_ids"], "event_ids")
            models = _require_unique_id_list(record["expected_model_versions"], "expected_model_versions")
            provided_uh = _require_sha256(record["universe_hash"], "universe_hash")
            expected_uh = _compute_universe_hash(
                universe_id=uid,
                protocol_hash=proto,
                frozen_at_utc=frozen_iso,
                event_ids=ev_ids,
                expected_model_versions=models,
            )
            if provided_uh != expected_uh:
                raise ValueError("UNIVERSE_HASH_MISMATCH")
            norm = {
                "contract": SOURCE_CONTRACT,
                "record_type": "UNIVERSE",
                "universe_id": uid,
                "protocol_hash": proto,
                "frozen_at": frozen_iso,
                "event_ids": ev_ids,
                "expected_model_versions": models,
                "universe_hash": expected_uh,
            }
            existing = universes.get(uid)
            if existing is not None:
                if existing == norm:
                    duplicates_ignored += 1
                    continue
                raise ValueError("UNIVERSE_CONFLICT")
            universes[uid] = norm
            universe_times[uid] = frozen_dt

        elif rtype == "EVENT":
            _require_keys(record, EVENT_KEYS)
            eid = _require_id(record["event_id"], "event_id")
            uid = _require_id(record["universe_id"], "universe_id")
            asset_id = _require_id(record["asset_id"], "asset_id")
            proto = _require_sha256(record["protocol_hash"], "protocol_hash")
            if expected_contract_hash is not None and proto != expected_contract_hash:
                raise ValueError("CONTRACT_HASH_MISMATCH")
            uni = universes.get(uid)
            if uni is None:
                raise ValueError("UNIVERSE_NOT_FROZEN")
            if proto != uni["protocol_hash"]:
                raise ValueError("EVENT_PROTOCOL_MISMATCH")
            if eid not in uni["event_ids"]:
                raise ValueError("EVENT_NOT_IN_FROZEN_UNIVERSE")
            ev_def = record["event_definition"]
            if isinstance(ev_def, str):
                ev_def = _require_non_empty_str(ev_def, "event_definition", max_len=512)
            elif isinstance(ev_def, dict) and ev_def:
                pass
            else:
                raise ValueError("EVENT_DEFINITION_INVALID")
            currency = record["currency"]
            if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
                raise ValueError("CURRENCY_INVALID")
            calendar = _require_id(record["calendar"], "calendar")
            horizon = _require_non_empty_str(record["horizon"], "horizon", max_len=64)
            source_id = _require_id(record["source_id"], "source_id")
            cutoff_dt, cutoff_iso = _parse_iso_utc(record["cutoff"], "cutoff")
            target_dt, target_iso = _parse_iso_utc(record["target_at"], "target_at")
            if universe_times[uid] > cutoff_dt:
                raise ValueError("UNIVERSE_FROZEN_AFTER_CUTOFF")
            if not (cutoff_dt < target_dt):
                raise ValueError("EVENT_TIME_INVALID")
            norm = {
                "contract": SOURCE_CONTRACT,
                "record_type": "EVENT",
                "event_id": eid,
                "universe_id": uid,
                "asset_id": asset_id,
                "event_definition": ev_def,
                "currency": currency,
                "calendar": calendar,
                "cutoff": cutoff_iso,
                "horizon": horizon,
                "target_at": target_iso,
                "source_id": source_id,
                "protocol_hash": proto,
            }
            existing = events.get(eid)
            if existing is not None:
                if existing == norm:
                    duplicates_ignored += 1
                    continue
                raise ValueError("EVENT_CONFLICT")
            events[eid] = norm
            event_times[eid] = (cutoff_dt, target_dt)

        elif rtype == "FORECAST":
            _require_keys(record, FORECAST_REQUIRED_KEYS, FORECAST_OPTIONAL_KEYS)
            fid = _require_id(record["forecast_id"], "forecast_id")
            eid = _require_id(record["event_id"], "event_id")
            model = _require_id(record["model_version"], "model_version")
            input_hash = _require_sha256(record["input_hash"], "input_hash")
            avail_dt, avail_iso = _parse_iso_utc(record["available_at"], "available_at")
            issued_dt, issued_iso = _parse_iso_utc(record["issued_at"], "issued_at")
            status = record["status"]
            reason_code = _require_code(record["reason_code"], "reason_code")
            if status not in FORECAST_STATUSES:
                raise ValueError("FORECAST_STATUS_INVALID")
            if status == "FORECAST":
                p_val: Optional[float] = _require_prob(record["p"], "forecast.p")
            else:
                if record["p"] is not None:
                    raise ValueError("PROBABILITY_MUST_BE_NULL")
                p_val = None
            ev = events.get(eid)
            if ev is None:
                raise ValueError("EVENT_NOT_FOUND")
            uni = universes[ev["universe_id"]]
            if model not in uni["expected_model_versions"]:
                raise ValueError("MODEL_NOT_IN_FROZEN_UNIVERSE")
            proto = ev["protocol_hash"]
            if "protocol_hash" in record:
                if _require_sha256(record["protocol_hash"], "protocol_hash") != proto:
                    raise ValueError("FORECAST_PROTOCOL_MISMATCH")
            if avail_dt > as_of_dt or issued_dt > as_of_dt:
                raise ValueError("FUTURE_DATA:forecast")
            cutoff_dt, target_dt = event_times[eid]
            if universe_times[ev["universe_id"]] > issued_dt:
                raise ValueError("UNIVERSE_FROZEN_AFTER_FORECAST")
            if not (avail_dt <= issued_dt <= cutoff_dt < target_dt):
                raise ValueError("FORECAST_TIME_INVALID")
            norm = {
                "contract": SOURCE_CONTRACT,
                "record_type": "FORECAST",
                "forecast_id": fid,
                "event_id": eid,
                "model_version": model,
                "protocol_hash": proto,
                "input_hash": input_hash,
                "available_at": avail_iso,
                "issued_at": issued_iso,
                "status": status,
                "p": p_val,
                "reason_code": reason_code,
            }
            slot = (eid, model, proto)
            by_id = forecasts_by_id.get(fid)
            by_slot = forecasts_by_slot.get(slot)
            if by_id is not None or by_slot is not None:
                if by_id == norm and by_slot == norm:
                    duplicates_ignored += 1
                    continue
                raise ValueError("FORECAST_CONFLICT")
            forecasts_by_id[fid] = norm
            forecasts_by_slot[slot] = norm
            forecast_times[fid] = (avail_dt, issued_dt)

        elif rtype == "DECISION":
            _require_keys(record, DECISION_REQUIRED_KEYS, DECISION_OPTIONAL_KEYS)
            did = _require_id(record["decision_id"], "decision_id")
            fid = _require_id(record["forecast_id"], "forecast_id")
            policy = _require_id(record["policy_version"], "policy_version")
            action = record["action"]
            if action not in DECISION_ACTIONS:
                raise ValueError("DECISION_ACTION_INVALID")
            reason_code = _require_code(record["reason_code"], "reason_code")
            decided_dt, decided_iso = _parse_iso_utc(record["decided_at"], "decided_at")
            benchmark_id = _require_id(record["benchmark_id"], "benchmark_id")
            cost_model = record["cost_model"]
            if isinstance(cost_model, str):
                cost_model = _require_id(cost_model, "cost_model")
            elif isinstance(cost_model, dict) and cost_model:
                pass
            else:
                raise ValueError("COST_MODEL_INVALID")
            fc = forecasts_by_id.get(fid)
            if fc is None:
                raise ValueError("FORECAST_NOT_FOUND")
            if decided_dt > as_of_dt:
                raise ValueError("FUTURE_DATA:decision")
            _, issued_dt = forecast_times[fid]
            cutoff_dt, _ = event_times[fc["event_id"]]
            if not (issued_dt <= decided_dt <= cutoff_dt):
                raise ValueError("DECISION_TIME_INVALID")
            norm = {
                "contract": SOURCE_CONTRACT,
                "record_type": "DECISION",
                "decision_id": did,
                "forecast_id": fid,
                "policy_version": policy,
                "action": action,
                "reason_code": reason_code,
                "decided_at": decided_iso,
                "cost_model": cost_model,
                "benchmark_id": benchmark_id,
            }
            if "conditional_payoff_assumptions" in record and record["conditional_payoff_assumptions"] is not None:
                if not isinstance(record["conditional_payoff_assumptions"], dict):
                    raise ValueError("PAYOFF_ASSUMPTIONS_INVALID")
                norm["conditional_payoff_assumptions"] = record["conditional_payoff_assumptions"]
            if "conditional_payoff_source" in record and record["conditional_payoff_source"] is not None:
                norm["conditional_payoff_source"] = _require_non_empty_str(
                    record["conditional_payoff_source"], "conditional_payoff_source"
                )
            slot = (fid, policy)
            by_id = decisions_by_id.get(did)
            by_slot = decisions_by_slot.get(slot)
            if by_id is not None or by_slot is not None:
                if by_id == norm and by_slot == norm:
                    duplicates_ignored += 1
                    continue
                raise ValueError("DECISION_CONFLICT")
            decisions_by_id[did] = norm
            decisions_by_slot[slot] = norm
            decisions_by_fc.setdefault(fid, []).append(norm)
            decision_times[did] = decided_dt

        elif rtype == "OUTCOME":
            _require_keys(record, OUTCOME_REQUIRED_KEYS, OUTCOME_OPTIONAL_KEYS)
            eid = _require_id(record["event_id"], "event_id")
            ev = events.get(eid)
            if ev is None:
                raise ValueError("EVENT_NOT_FOUND")
            ver = record["outcome_version"]
            if type(ver) is not int or ver < 1:
                raise ValueError("OUTCOME_VERSION_INVALID")
            obs_dt, obs_iso = _parse_iso_utc(record["observed_at"], "observed_at")
            source_hash = _require_sha256(record["source_hash"], "source_hash")
            resolution = record["resolution"]
            if resolution not in OUTCOME_RESOLUTIONS:
                raise ValueError("OUTCOME_RESOLUTION_INVALID")
            if resolution == "RESOLVED":
                y_val: Optional[int] = _require_binary_y(record["y"], "outcome.y")
            else:
                if record["y"] is not None:
                    raise ValueError("OUTCOME_Y_MUST_BE_NULL")
                y_val = None
            cutoff_dt, target_dt = event_times[eid]
            if resolution == "PENDING":
                if obs_dt < cutoff_dt:
                    raise ValueError("OUTCOME_TIME_INVALID")
            else:
                if obs_dt < target_dt:
                    raise ValueError("OUTCOME_TIME_INVALID")
            if obs_dt > as_of_dt and not hide_post_as_of_outcomes:
                raise ValueError("FUTURE_DATA:outcome")

            supersedes = record.get("supersedes")
            revision_reason = record.get("revision_reason")
            if ver == 1:
                if supersedes is not None or revision_reason is not None:
                    raise ValueError("OUTCOME_REVISION_INVALID")
            else:
                if type(supersedes) is not int or supersedes != ver - 1:
                    raise ValueError("OUTCOME_REVISION_INVALID")
                revision_reason = _require_non_empty_str(revision_reason, "revision_reason")

            base_idx = record.get("base_index")
            target_idx = record.get("target_index")
            if base_idx is not None:
                if type(base_idx) not in (int, float) or not math.isfinite(base_idx) or float(base_idx) <= 0.0:
                    raise ValueError("BASE_INDEX_INVALID")
                base_idx = float(base_idx)
            if target_idx is not None:
                if type(target_idx) not in (int, float) or not math.isfinite(target_idx) or float(target_idx) < 0.0:
                    raise ValueError("TARGET_INDEX_INVALID")
                target_idx = float(target_idx)
            ev_def = ev["event_definition"]
            if resolution == "RESOLVED" and isinstance(ev_def, dict) and ev_def.get("rule") == "TOTAL_RETURN_GT_ZERO":
                if "target_index" in record and target_idx is None:
                    raise ValueError("OUTCOME_VALUE_MISMATCH")
                if base_idx is not None and target_idx is not None:
                    if y_val != (1 if target_idx > base_idx else 0):
                        raise ValueError("OUTCOME_VALUE_MISMATCH")

            norm = {
                "contract": SOURCE_CONTRACT,
                "record_type": "OUTCOME",
                "event_id": eid,
                "outcome_version": ver,
                "observed_at": obs_iso,
                "source_hash": source_hash,
                "resolution": resolution,
                "y": y_val,
            }
            if supersedes is not None:
                norm["supersedes"] = supersedes
            if revision_reason is not None:
                norm["revision_reason"] = revision_reason
            if "reason_code" in record and record["reason_code"] is not None:
                norm["reason_code"] = _require_code(record["reason_code"], "reason_code")
            if "base_index" in record:
                norm["base_index"] = base_idx
            if "target_index" in record:
                norm["target_index"] = target_idx

            versions = outcomes_by_event.setdefault(eid, {})
            existing = versions.get(ver)
            if existing is not None:
                if existing == norm:
                    duplicates_ignored += 1
                    continue
                raise ValueError("OUTCOME_CONFLICT")
            if ver > 1:
                if supersedes not in versions:
                    raise ValueError("OUTCOME_REVISION_INVALID")
                if obs_dt < outcome_times[(eid, supersedes)]:
                    raise ValueError("OUTCOME_REVISION_TIME_INVALID")
            versions[ver] = norm
            outcome_times[(eid, ver)] = obs_dt

        else:
            raise ValueError("RECORD_TYPE_INVALID")

    for fc_decs in decisions_by_fc.values():
        fc_decs.sort(key=lambda d: (decision_times[d["decision_id"]], d["decision_id"]))

    effective_outcomes: Dict[str, Dict[str, Any]] = {}
    for eid in sorted(events):
        versions = outcomes_by_event.get(eid, {})
        visible = [(ver, rec) for ver, rec in versions.items() if outcome_times[(eid, ver)] <= as_of_dt]
        if visible:
            _, eff = max(visible, key=lambda pair: (pair[0], outcome_times[(eid, pair[0])]))
            effective_outcomes[eid] = eff
        else:
            effective_outcomes[eid] = {
                "event_id": eid,
                "outcome_version": None,
                "observed_at": None,
                "source_hash": None,
                "resolution": "PENDING",
                "y": None,
            }

    return (
        universes,
        events,
        event_times,
        forecasts_by_slot,
        decisions_by_fc,
        effective_outcomes,
        duplicates_ignored,
    )


def evaluate_forecast_v1_calibration(
    records: Iterable[Dict[str, Any]],
    *,
    as_of: str,
    baseline_spec: Dict[str, Any],
    expected_contract_hash: Optional[str] = None,
    sample_period: Optional[Dict[str, str]] = None,
    fallback_forecasts: Optional[Sequence[Dict[str, Any]]] = None,
    hide_post_as_of_outcomes: bool = False,
    min_sample_for_slope: int = 2,
) -> Dict[str, Any]:
    """Evaluate forecast.v1 records and return deterministic calibration.v1 output."""
    as_of_dt, as_of_iso = _parse_iso_utc(as_of, "as_of")
    if expected_contract_hash is not None:
        _require_sha256(expected_contract_hash, "expected_contract_hash")
    if isinstance(baseline_spec, dict) and baseline_spec.get("method") in FORBIDDEN_BASELINE_METHODS:
        raise ValueError("FULL_SAMPLE_BASELINE_FORBIDDEN")

    period_key: Optional[Tuple[str, str]] = None
    period_start_dt: Optional[datetime] = None
    period_end_dt: Optional[datetime] = None
    if sample_period is not None:
        if not isinstance(sample_period, dict) or set(sample_period.keys()) != {"start", "end"}:
            raise ValueError("SAMPLE_PERIOD_INVALID")
        period_start_dt, ps_iso = _parse_iso_utc(sample_period["start"], "sample_period.start")
        period_end_dt, pe_iso = _parse_iso_utc(sample_period["end"], "sample_period.end")
        if period_start_dt > period_end_dt:
            raise ValueError("SAMPLE_PERIOD_INVALID")
        period_key = (ps_iso, pe_iso)

    (
        universes,
        events,
        event_times,
        forecasts_by_slot,
        decisions_by_fc,
        effective_outcomes,
        duplicates_ignored,
    ) = _parse_forecast_v1_stream(
        records,
        as_of_dt=as_of_dt,
        expected_contract_hash=expected_contract_hash,
        hide_post_as_of_outcomes=hide_post_as_of_outcomes,
    )

    if period_start_dt is not None and period_end_dt is not None:
        for eid, (cutoff_dt, _) in event_times.items():
            if not (period_start_dt <= cutoff_dt <= period_end_dt):
                raise ValueError(f"EVENT_OUTSIDE_SAMPLE_PERIOD:{eid}")

    fallbacks = _validate_and_index_fallbacks(
        fallback_forecasts,
        events_by_id=events,
        event_times=event_times,
        as_of_dt=as_of_dt,
    )

    # Group events by (protocol_hash, semantic_event_definition_hash, horizon, currency, sample_period)
    groups: Dict[Tuple[str, str, str, str, str, str], Dict[str, Any]] = {}
    for eid in sorted(events):
        ev = events[eid]
        uni = universes[ev["universe_id"]]
        sem_def = _semantic_event_definition(ev["event_definition"])
        def_hash = sha256_hex(sem_def)
        if period_key is not None:
            p_start, p_end = period_key
        else:
            p_start, p_end = "AUTO", "AUTO"
        gkey = (ev["protocol_hash"], def_hash, ev["horizon"], ev["currency"], p_start, p_end)
        bucket = groups.get(gkey)
        if bucket is None:
            bucket = {
                "protocol_hash": ev["protocol_hash"],
                "event_definition_hash": def_hash,
                "event_definition": sem_def,
                "horizon": ev["horizon"],
                "currency": ev["currency"],
                "explicit_period": period_key is not None,
                "events": [],
                "models": set(),
            }
            groups[gkey] = bucket
        bucket["events"].append(ev)
        bucket["models"].update(uni["expected_model_versions"])

    cohorts_out: List[Dict[str, Any]] = []
    total_expected = 0
    total_valid = 0
    total_scorable = 0

    for gkey in sorted(groups.keys()):
        bucket = groups[gkey]
        group_events: List[Dict[str, Any]] = sorted(bucket["events"], key=lambda e: e["event_id"])
        model_versions: List[str] = sorted(bucket["models"])
        min_cutoff = min(ev["cutoff"] for ev in group_events)
        max_cutoff = max(ev["cutoff"] for ev in group_events)
        sample_period_out = (
            {"start": period_key[0], "end": period_key[1]}
            if bucket["explicit_period"] and period_key is not None
            else {"start": min_cutoff, "end": max_cutoff}
        )
        baseline = _resolve_baseline(
            baseline_spec,
            cohort_min_cutoff_iso=min_cutoff,
            as_of_iso=as_of_iso,
        )
        p_ref = baseline["p_ref"]

        models_out: Dict[str, Dict[str, Any]] = {}
        scorable_events_by_model: Dict[str, Dict[str, Tuple[float, int]]] = {}
        status_by_model_event: Dict[str, Dict[str, str]] = {}

        for model in model_versions:
            expected_count = 0
            valid_forecast_count = 0
            resolved_scorable_count = 0
            rejected_scorable_count = 0
            abstain_count = 0
            no_data_count = 0
            error_count = 0
            missing_count = 0
            resolved_count = 0
            pending_count = 0
            unresolved_count = 0
            missingness_reasons: Counter[str] = Counter()

            full_ps: List[float] = []
            full_ys: List[int] = []
            scorable_map: Dict[str, Tuple[float, int]] = {}
            status_map: Dict[str, str] = {}
            fallback_ps: List[float] = []
            fallback_ys: List[int] = []
            substituted_abstain_count = 0

            for ev in group_events:
                eid = ev["event_id"]
                uni = universes[ev["universe_id"]]
                if model not in uni["expected_model_versions"]:
                    continue
                expected_count += 1
                outcome = effective_outcomes[eid]
                res = outcome["resolution"]
                if res == "RESOLVED":
                    resolved_count += 1
                elif res == "PENDING":
                    pending_count += 1
                else:
                    unresolved_count += 1

                fc = forecasts_by_slot.get((eid, model, ev["protocol_hash"]))
                if fc is None:
                    missing_count += 1
                    missingness_reasons["MISSING:MISSING_REPLY"] += 1
                    status_map[eid] = "MISSING"
                    continue

                fstatus = fc["status"]
                if fstatus == "FORECAST":
                    valid_forecast_count += 1
                    decs = decisions_by_fc.get(fc["forecast_id"], [])
                    if decs and decs[-1]["action"] == "REJECT":
                        rejected_scorable_count += 1
                    if res == "RESOLVED":
                        resolved_scorable_count += 1
                        p_val = float(fc["p"])
                        y_val = int(outcome["y"])
                        full_ps.append(p_val)
                        full_ys.append(y_val)
                        scorable_map[eid] = (p_val, y_val)
                        fallback_ps.append(p_val)
                        fallback_ys.append(y_val)
                        status_map[eid] = "SCORABLE"
                    else:
                        missingness_reasons[f"OUTCOME_{res}"] += 1
                        status_map[eid] = res
                else:
                    if fstatus == "ABSTAIN":
                        abstain_count += 1
                        fb = fallbacks.get((eid, model))
                        if fb is not None and res == "RESOLVED":
                            fallback_ps.append(fb["p"])
                            fallback_ys.append(int(outcome["y"]))
                            substituted_abstain_count += 1
                    elif fstatus == "NO_DATA":
                        no_data_count += 1
                    elif fstatus == "ERROR":
                        error_count += 1
                    missingness_reasons[f"{fstatus}:{fc['reason_code']}"] += 1
                    status_map[eid] = fstatus

            scorable_events_by_model[model] = scorable_map
            status_by_model_event[model] = status_map
            total_expected += expected_count
            total_valid += valid_forecast_count
            total_scorable += resolved_scorable_count

            coverage_rate = (valid_forecast_count / expected_count) if expected_count > 0 else None
            denominators = {
                "expected_count": expected_count,
                "valid_forecast_count": valid_forecast_count,
                "resolved_scorable_count": resolved_scorable_count,
                "rejected_scorable_count": rejected_scorable_count,
                "abstain_count": abstain_count,
                "no_data_count": no_data_count,
                "error_count": error_count,
                "missing_count": missing_count,
                "resolved_count": resolved_count,
                "pending_count": pending_count,
                "unresolved_count": unresolved_count,
                "coverage_rate": coverage_rate,
                "coverage_basis": "MATERIALIZED_EVENTS_ONLY",
            }

            if p_ref is None:
                metrics = {
                    **BASE_FLAGS,
                    "contract": CONTRACT,
                    "version": VERSION,
                    "status": "INSUFFICIENT_EVIDENCE",
                    "reason": "BASELINE_UNDEFINED",
                    "n": len(full_ps),
                    "brier": {"value": None, "status": "UNDEFINED", "reason": "BASELINE_UNDEFINED"},
                    "display_score": {"value": None, "status": "UNDEFINED", "reason": "BASELINE_UNDEFINED"},
                    "bss": {"value": None, "status": "UNDEFINED", "reason": "BASELINE_UNDEFINED", "reference_brier": None},
                    "log_loss": {"value": None, "status": "UNDEFINED", "reason": "BASELINE_UNDEFINED", "infinite_error_count": 0},
                    "reliability": _empty_reliability(),
                    "calibration_slope": estimate_calibration_slope([], [], min_sample=min_sample_for_slope),
                }
            else:
                metrics = score_binary_predictions(
                    full_ps,
                    full_ys,
                    reference_probability=p_ref,
                    min_sample_for_slope=min_sample_for_slope,
                )

            if fallback_forecasts is None or not any(
                (ev["event_id"], model) in fallbacks for ev in group_events
            ):
                abstention_scenario: Dict[str, Any] = {
                    "status": "NOT_EVALUABLE_NO_PRE_SAVED_FALLBACK",
                    "separated_from_main_sample": True,
                    "has_pre_saved_fallback": False,
                    "substituted_abstain_count": 0,
                    "coverage_rate": coverage_rate,
                    "metrics": None,
                }
            elif p_ref is None:
                abstention_scenario = {
                    "status": "INSUFFICIENT_EVIDENCE_BASELINE_UNDEFINED",
                    "separated_from_main_sample": True,
                    "has_pre_saved_fallback": True,
                    "substituted_abstain_count": substituted_abstain_count,
                    "coverage_rate": coverage_rate,
                    "metrics": None,
                }
            else:
                fb_metrics = score_binary_predictions(
                    fallback_ps,
                    fallback_ys,
                    reference_probability=p_ref,
                    min_sample_for_slope=min_sample_for_slope,
                )
                abstention_scenario = {
                    "status": "EVALUATED_SEPARATE_FALLBACK",
                    "separated_from_main_sample": True,
                    "has_pre_saved_fallback": True,
                    "substituted_abstain_count": substituted_abstain_count,
                    "coverage_rate": coverage_rate,
                    "effective_scenario_count": len(fallback_ps),
                    "metrics": fb_metrics,
                }

            models_out[model] = {
                "denominators": denominators,
                "missingness_reasons": {k: missingness_reasons[k] for k in sorted(missingness_reasons)},
                "metrics": metrics,
                "abstention_scenario": abstention_scenario,
                "date_blocks": _date_block_summary(
                    [ev for ev in group_events if model in universes[ev["universe_id"]]["expected_model_versions"]],
                    event_times=event_times,
                ),
            }

        # Cross-model exact event_id intersection
        if len(model_versions) < 2:
            matched_comparison: Dict[str, Any] = {
                "status": "SINGLE_MODEL_NO_COMPARISON",
                "matched_event_ids": [],
                "matched_event_count": 0,
                "models": {},
                "excluded_events": {},
                "ranking_permission": False,
            }
        else:
            common_ids = sorted(
                set.intersection(*(set(scorable_events_by_model[m].keys()) for m in model_versions))
            )
            excluded_events: Dict[str, Dict[str, str]] = {}
            for ev in group_events:
                eid = ev["event_id"]
                if eid in common_ids:
                    continue
                excluded_events[eid] = {
                    m: status_by_model_event[m].get(eid, "NOT_IN_MODEL_UNIVERSE")
                    for m in model_versions
                }
            if not common_ids:
                matched_comparison = {
                    "status": "INSUFFICIENT_EVIDENCE",
                    "reason": "EMPTY_EVENT_INTERSECTION",
                    "matched_event_ids": [],
                    "matched_event_count": 0,
                    "models": {},
                    "excluded_events": excluded_events,
                    "ranking_permission": False,
                }
            elif p_ref is None:
                matched_comparison = {
                    "status": "INSUFFICIENT_EVIDENCE",
                    "reason": "BASELINE_UNDEFINED",
                    "matched_event_ids": common_ids,
                    "matched_event_count": len(common_ids),
                    "models": {},
                    "excluded_events": excluded_events,
                    "ranking_permission": False,
                }
            else:
                matched_models = {}
                for m in model_versions:
                    mps = [scorable_events_by_model[m][eid][0] for eid in common_ids]
                    mys = [scorable_events_by_model[m][eid][1] for eid in common_ids]
                    matched_models[m] = score_binary_predictions(
                        mps,
                        mys,
                        reference_probability=p_ref,
                        min_sample_for_slope=min_sample_for_slope,
                    )
                matched_comparison = {
                    "status": "DESCRIPTIVE_MATCHED_INTERSECTION",
                    "reason": "COMMON_RESOLVED_FORECAST_EVENTS_ONLY",
                    "matched_event_ids": common_ids,
                    "matched_event_count": len(common_ids),
                    "models": matched_models,
                    "excluded_events": excluded_events,
                    "ranking_permission": False,
                }

        cohort_payload = {
            "group": {
                "protocol_hash": bucket["protocol_hash"],
                "event_definition_hash": bucket["event_definition_hash"],
                "event_definition": bucket["event_definition"],
                "horizon": bucket["horizon"],
                "currency": bucket["currency"],
                "sample_period": sample_period_out,
                "model_versions": model_versions,
                "expected_event_ids": [ev["event_id"] for ev in group_events],
            },
            "baseline": baseline,
            "models": models_out,
            "matched_comparison": matched_comparison,
        }
        cohort_payload["cohort_hash"] = sha256_hex({
            "contract": CONTRACT,
            "source_contract": SOURCE_CONTRACT,
            "as_of": as_of_iso,
            "group": cohort_payload["group"],
            "baseline": baseline,
            "bin_spec": BIN_SPEC,
        })
        cohorts_out.append(cohort_payload)

    cohort_hash = sha256_hex({
        "contract": CONTRACT,
        "source_contract": SOURCE_CONTRACT,
        "as_of": as_of_iso,
        "cohorts": [c["cohort_hash"] for c in cohorts_out],
        "bin_spec": BIN_SPEC,
    })

    declared_event_ids = {
        eid
        for uni in universes.values()
        for eid in uni["event_ids"]
    }
    unmaterialized_count = len(declared_event_ids - set(events.keys()))
    declared_slots = {
        (eid, model)
        for uni in universes.values()
        for eid in uni["event_ids"]
        for model in uni["expected_model_versions"]
    }
    materialized_slots = {
        (ev["event_id"], model)
        for ev in events.values()
        for model in universes[ev["universe_id"]]["expected_model_versions"]
    }
    total_declared_slots = len(declared_slots)
    unmaterialized_slot_count = len(declared_slots - materialized_slots)

    overall_status = "DESCRIPTIVE_COMPLETE" if total_scorable > 0 else "INSUFFICIENT_EVIDENCE"
    return {
        **BASE_FLAGS,
        "contract": CONTRACT,
        "source_contract": SOURCE_CONTRACT,
        "version": VERSION,
        "status": overall_status,
        "as_of": as_of_iso,
        "cohort_hash": cohort_hash,
        "contract_hash_verified": expected_contract_hash is not None,
        "expected_contract_hash": expected_contract_hash,
        "hide_post_as_of_outcomes": hide_post_as_of_outcomes,
        "duplicates_ignored": duplicates_ignored,
        "denominators": {
            "cohort_count": len(cohorts_out),
            "total_expected_count": total_expected,
            "total_declared_slot_count": total_declared_slots,
            "total_valid_forecast_count": total_valid,
            "total_resolved_scorable_count": total_scorable,
            "unmaterialized_universe_event_count": unmaterialized_count,
            "unmaterialized_slot_count": unmaterialized_slot_count,
            "coverage_basis": "MATERIALIZED_EVENTS_ONLY",
            "overall_coverage_rate": (total_valid / total_expected) if total_expected > 0 else None,
            "universe_coverage_rate": (total_valid / total_declared_slots) if total_declared_slots > 0 else None,
        },
        "cohorts": cohorts_out,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline STAT probability scoring and calibration evaluator (calibration.v1)"
    )
    parser.add_argument("--input", required=True, help="Path to forecast.v1 JSONL input file")
    parser.add_argument("--as-of", required=True, help="Timezone-aware ISO 8601 evaluation timestamp")
    baseline_group = parser.add_mutually_exclusive_group(required=True)
    baseline_group.add_argument("--baseline-p", type=float, help="Pre-fixed constant baseline probability in [0, 1]")
    baseline_group.add_argument("--baseline-json", help="Path to JSON file containing baseline_spec")
    parser.add_argument("--expected-contract-hash", help="Optional SHA-256 protocol hash binding")
    parser.add_argument("--hide-post-as-of-outcomes", action="store_true", help="Replay mode: treat outcomes after as_of as PENDING")
    parser.add_argument("--out", help="Optional output path for deterministic JSON result")
    args = parser.parse_args(argv)

    try:
        records = load_strict_jsonl(args.input)
        if args.baseline_json:
            baseline_spec = load_strict_json(args.baseline_json)
        else:
            baseline_spec = {"method": "FIXED_CONSTANT", "p_ref": args.baseline_p}
        report = evaluate_forecast_v1_calibration(
            records,
            as_of=args.as_of,
            baseline_spec=baseline_spec,
            expected_contract_hash=args.expected_contract_hash,
            hide_post_as_of_outcomes=args.hide_post_as_of_outcomes,
        )
    except (OSError, ValueError) as exc:
        print(f"CALIBRATION_BLOCKED {exc}", file=sys.stderr)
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
