"""Offline OFAT walk-forward evaluation & schema validator for MC innovation research.

Reuses canonical scoring, coverage, span-stratification, and MCS primitives:
  - Daily: monte_carlo_daily_garch_fhs (score_forecast, kupiec_pof, christoffersen_independence)
           and monte_carlo_daily_span_eval (_validate_spans, summarize_span_risk_bias)
  - Weekly: monte_carlo_backtest (origin_indices) and monte_carlo_model_risk (mcs_range)

RESEARCH_ONLY. Never selects a winner, promotes a model, or mutates production state.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import jsonschema
import numpy as np

import monte_carlo_backtest as bt
import monte_carlo_daily_garch_fhs as daily_fhs
import monte_carlo_daily_span_eval as span_eval
import monte_carlo_innovation_models as innov
import monte_carlo_model_risk as mr

SCHEMA_VERSION = "MC_INNOVATION_WALKFORWARD_V1"
ROOT = Path(__file__).resolve().parents[1]
DIAG_SCHEMA_PATH = ROOT / "schemas" / "monte_carlo" / "innovation_diagnostics.schema.json"
WF_SCHEMA_PATH = ROOT / "schemas" / "monte_carlo" / "innovation_walkforward.schema.json"
MIN_SCORE_N = 26


def _encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_encode(value).encode("utf-8")).hexdigest()


def _load_schema(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_diagnostics_payload(payload: Mapping[str, Any]) -> bool:
    """Validate an MC_INNOVATION_DIAGNOSTICS_V1 payload against its JSON Schema."""
    schema = _load_schema(DIAG_SCHEMA_PATH)
    jsonschema.validate(instance=dict(payload), schema=schema)
    return True


def validate_walkforward_payload(payload: Mapping[str, Any]) -> bool:
    """Validate an MC_INNOVATION_WALKFORWARD_V1 payload against its JSON Schema."""
    schema = _load_schema(WF_SCHEMA_PATH)
    jsonschema.validate(instance=dict(payload), schema=schema)
    return True


def _safe_pinball_fz0(loss: float, var_loss: float, es_loss: float | None, level: float) -> tuple[float, float | None]:
    if es_loss is not None:
        return daily_fhs.score_forecast(loss, var_loss, es_loss, level)
    for v in (loss, var_loss, level):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("INVALID_RISK_FORECAST")
    if not 0.0 < level < 1.0:
        raise ValueError("INVALID_RISK_FORECAST")
    return float((level - float(loss < var_loss)) * (loss - var_loss)), None


def summarize_ofat_folds(
    folds: Sequence[Mapping[str, Any]],
    models: Sequence[str],
    *,
    contiguous: bool,
) -> dict[str, Any]:
    """Summarize matched Pinball/FZ0 scores and own-sample coverage gates."""
    matched = [f for f in folds if all(m in f["forecasts"] for m in models)]
    models_out: dict[str, Any] = {}
    for name in models:
        own = [f for f in folds if name in f["forecasts"]]
        levels_out: dict[str, Any] = {}
        for level in daily_fhs.LEVELS:
            key = str(level)
            info: dict[str, Any] = {
                "n": len(own),
                "exceptions": None,
                "exception_rate": None,
                "nominal_rate": 1.0 - level,
                "kupiec": None,
                "independence": None,
                "independence_status": (
                    "NOT_APPLICABLE_NON_CONTIGUOUS_STRATUM" if not contiguous else "INSUFFICIENT_TRANSITIONS"
                ),
                "conditional_coverage_p": None,
                "matched_pinball": None,
                "matched_fz0": None,
                "fz0_domain_valid": False,
            }
            if own:
                hits = [1 if f["realized_loss"] > f["forecasts"][name][key]["var_loss"] else 0 for f in own]
                info["exceptions"] = int(sum(hits))
                info["exception_rate"] = float(sum(hits) / len(hits))
                cov = daily_fhs.kupiec_pof(hits, level)
                info["kupiec"] = cov
                if contiguous and len(own) == len(folds):
                    ind = daily_fhs.christoffersen_independence(hits)
                    info["independence"] = ind
                    info["independence_status"] = ind["independence_status"]
                    if cov["kupiec_p"] is not None and ind["independence_p"] is not None:
                        info["conditional_coverage_p"] = daily_fhs._chi2_df2_sf(
                            cov["kupiec_lr"] + ind["independence_lr"]
                        )
            if matched:
                scored = [
                    _safe_pinball_fz0(
                        f["realized_loss"],
                        f["forecasts"][name][key]["var_loss"],
                        f["forecasts"][name][key].get("es_loss"),
                        level,
                    )
                    for f in matched
                ]
                info["matched_pinball"] = float(sum(p for p, _ in scored) / len(scored))
                joint_ok = all(
                    (f["forecasts"][m][key].get("es_loss") is not None)
                    and (f["forecasts"][m][key]["es_loss"] > 0.0)
                    for f in matched
                    for m in models
                )
                if joint_ok and all(fz is not None for _, fz in scored):
                    info["fz0_domain_valid"] = True
                    info["matched_fz0"] = float(sum(fz for _, fz in scored) / len(scored))
            levels_out[key] = info
        models_out[name] = {
            "valid_origins": len(own),
            "failed_origins": len(folds) - len(own),
            "levels": levels_out,
        }

    status = "DESCRIPTIVE_ONLY" if len(matched) >= MIN_SCORE_N else "INSUFFICIENT_SCORE_SAMPLE"
    return {
        "planned_origins": len(folds),
        "matched_origins": len(matched),
        "contiguous": bool(contiguous),
        "status": status,
        "models": models_out,
    }


def _completion_summary(folds: Sequence[Mapping[str, Any]], models: Sequence[str]) -> dict[str, Any]:
    total = len(folds)
    out = {}
    for name in models:
        valid = sum(1 for f in folds if name in f["forecasts"])
        reasons = Counter(f.get("failures", {}).get(name, "FORECAST_MISSING") for f in folds if name not in f["forecasts"])
        out[name] = {
            "valid": valid,
            "failed": total - valid,
            "completion_rate": float(valid / total) if total else None,
            "failure_reasons": dict(sorted(reasons.items())),
        }
    return out


def _ofat_mcs(
    folds: Sequence[Mapping[str, Any]],
    models: Sequence[str],
    *,
    contiguous: bool,
    blocks: Sequence[int] = (4, 8),
    reps: int = mr.MCS_REPS,
) -> list[dict[str, Any]]:
    """Run canonical range-statistic MCS only when all eligibility gates pass."""
    n = len(folds)
    out = []
    for level in daily_fhs.LEVELS:
        key = str(level)
        for score_name in ("PINBALL", "FZ0"):
            rec: dict[str, Any] = {
                "status": "BLOCKED",
                "level": level,
                "score": score_name,
                "models": list(models),
                "n": n,
                "expected_tail": float(n * (1.0 - level)),
                "alpha": mr.MCS_ALPHA,
                "bootstrap_reps": int(reps),
                "reason": None,
            }
            if len(models) < 2:
                rec["reason"] = "FEWER_THAN_TWO_MODELS"
                out.append(rec)
                continue
            if not contiguous:
                rec["reason"] = "NONCONTIGUOUS_ORIGINS"
                out.append(rec)
                continue
            if n < mr.MCS_MIN_N or n * (1.0 - level) < 5.0 - 1e-10:
                rec["reason"] = "INSUFFICIENT_SAMPLE_OR_EXPECTED_TAIL"
                out.append(rec)
                continue
            if any(not all(m in f["forecasts"] for m in models) for f in folds):
                rec["reason"] = "INCOMPLETE_COMMON_SEQUENCE"
                out.append(rec)
                continue
            matrix = []
            domain_ok = True
            for f in folds:
                row = []
                for m in models:
                    q = f["forecasts"][m][key]
                    p_val, fz_val = _safe_pinball_fz0(f["realized_loss"], q["var_loss"], q.get("es_loss"), level)
                    v = p_val if score_name == "PINBALL" else fz_val
                    if v is None or not math.isfinite(v):
                        domain_ok = False
                        break
                    row.append(v)
                if not domain_ok:
                    break
                matrix.append(row)
            if not domain_ok:
                rec["reason"] = "INVALID_COMMON_SCORE_DOMAIN"
                out.append(rec)
                continue
            res_list = [{"block_length": int(b), **mr.mcs_range(matrix, list(models), block=int(b), reps=reps)} for b in blocks]
            rec["results"] = res_list
            rec["status"] = "RESEARCH_ONLY" if all(x["status"] == "RESEARCH_ONLY" for x in res_list) else "PARTIAL_RESEARCH"
            out.append(rec)
    return out


def run_daily_ofat_walkforward(
    dates: Sequence[str],
    returns: Sequence[float],
    *,
    calendar_span_days: Sequence[int] | None = None,
    min_train: int = 500,
    window: int = 500,
    burn: int = daily_fhs.DEFAULT_BURN,
    models: Sequence[str] = innov.DAILY_MODELS,
    currency: str = "TWD",
    baseline_model: str = "GARCH11_NORMAL",
    research_innovation_candidates: bool = False,
    include_folds: bool = False,
) -> dict[str, Any]:
    """Chronological train-only daily OFAT innovation walk-forward with span stratification."""
    if research_innovation_candidates is not True:
        raise ValueError("RESEARCH_INNOVATION_FLAG_DISABLED")
    vals = daily_fhs._valid_finite_seq(returns, "returns")
    if len(dates) != len(vals):
        raise ValueError("dates and returns length mismatch")
    if min_train < daily_fhs.MIN_GARCH_OBS or window < min_train:
        raise ValueError("invalid min_train or window")
    if baseline_model not in models:
        raise ValueError("baseline_model must be included in models")
    parsed_dates = [date.fromisoformat(d) for d in dates]
    if any(b <= a for a, b in zip(parsed_dates, parsed_dates[1:])):
        raise ValueError("dates must be strictly increasing and unique")
    if calendar_span_days is not None:
        span_eval._validate_spans(dates, calendar_span_days)
        spans = list(calendar_span_days)
    else:
        spans = [1] + [(parsed_dates[i] - parsed_dates[i - 1]).days for i in range(1, len(parsed_dates))]

    n = len(vals)
    if n <= min_train:
        raise ValueError("insufficient data for walk-forward evaluation")

    protocol_spec = {
        "frequency": "daily",
        "horizon_steps": 1,
        "currency": currency,
        "min_train": min_train,
        "window": window,
        "burn": burn,
        "models": list(models),
        "baseline_model": baseline_model,
        "conditional_dynamics_id": "DAILY_GARCH11_QML_VT",
    }

    folds: list[dict[str, Any]] = []
    excluded_reasons: Counter[str] = Counter()
    for t in range(min_train - 1, n - 1):
        start_idx = max(0, t - window + 1)
        train = vals[start_idx : t + 1]
        realized_loss = -vals[t + 1]
        fc = innov.forecast_daily_ofat(
            train,
            models=models,
            burn=burn,
            research_innovation_candidates=True,
        )
        forecasts = {}
        failures = {}
        for m in models:
            rec = fc["models"][m]
            if rec["status"] == "RESEARCH_ONLY":
                forecasts[m] = rec["tail"]
            else:
                reason = rec.get("reason") or "MODEL_FORECAST_UNAVAILABLE"
                failures[m] = reason
                excluded_reasons[reason] += 1
        folds.append(
            {
                "origin_date": dates[t],
                "target_date": dates[t + 1],
                "calendar_span_days": spans[t + 1],
                "realized_loss": float(realized_loss),
                "forecasts": forecasts,
                "failures": failures,
            }
        )

    eq1_folds = [f for f in folds if f["calendar_span_days"] == 1]
    gt1_folds = [f for f in folds if f["calendar_span_days"] > 1]

    strata = {
        "all": summarize_ofat_folds(folds, models, contiguous=True),
        "span_eq_1": summarize_ofat_folds(eq1_folds, models, contiguous=False),
        "span_gt_1": summarize_ofat_folds(gt1_folds, models, contiguous=False),
    }
    matched_n = strata["all"]["matched_origins"]
    planned_n = len(folds)
    status = (
        "INCONCLUSIVE"
        if matched_n < MIN_SCORE_N
        else ("RESEARCH_ONLY" if matched_n == planned_n else "PARTIAL_RESEARCH")
    )
    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "winner_selected": False,
        "protocol_sha256": _digest(protocol_spec),
        "frequency": "daily",
        "horizon_steps": 1,
        "currency": currency,
        "loss_convention": "POSITIVE_FRACTIONAL_LOSS",
        "baseline_model": baseline_model,
        "comparator_axis": "INNOVATION_DISTRIBUTION_ONLY",
        "conditional_dynamics_id": "DAILY_GARCH11_QML_VT",
        "dependence_spec": "UNIVARIATE_PORTFOLIO_DAILY_PROXY",
        "levels": list(daily_fhs.LEVELS),
        "n_sims": 0,
        "seed_lineage": {"base_seed": None, "scheme": "ANALYTIC_EXACT_1D_ZERO_MC_ERROR"},
        "paired_crn": False,
        "pit_certified": False,
        "planned_origins": planned_n,
        "matched_origins": matched_n,
        "excluded_origins_by_reason": dict(sorted(excluded_reasons.items())),
        "per_model_completion": _completion_summary(folds, models),
        "strata": strata,
        "mcs": _ofat_mcs(folds, models, contiguous=True),
        "reason": "INSUFFICIENT_SCORE_SAMPLE" if matched_n < MIN_SCORE_N else None,
        "notes": [
            "OFAT innovation comparison holding canonical GARCH(1,1) QML conditional mean and variance fixed.",
            "Span-stratified evaluation separates weekday (span==1) from weekend/holiday (span>1); Markov tests forbidden on filtered strata.",
            "Descriptive offline research only; no model ranking, promotion, or trading permission.",
        ],
    }
    if include_folds:
        out["folds"] = folds
    return out


def run_weekly_ofat_walkforward(
    dates: Sequence[str],
    returns: Any,
    weights: Sequence[float],
    *,
    train_weeks: int = 104,
    horizon_weeks: int = 1,
    models: Sequence[str] = innov.WEEKLY_MODELS,
    n_sims: int = 5000,
    base_seed: int = 25100,
    cap: int = bt.MAX_ORIGINS,
    currency: str = "TWD",
    baseline_model: str = "GARCH_CONSTRAINED_NORMAL",
    research_innovation_candidates: bool = False,
    include_folds: bool = False,
) -> dict[str, Any]:
    """Chronological train-only weekly multivariate OFAT innovation walk-forward."""
    if research_innovation_candidates is not True:
        raise ValueError("RESEARCH_INNOVATION_FLAG_DISABLED")
    if horizon_weeks not in bt.HORIZONS or train_weeks != 104:
        raise ValueError("INVALID_WEEKLY_OFAT_CONFIG")
    if baseline_model not in models:
        raise ValueError("baseline_model must be included in models")

    r = np.asarray(returns, dtype=float)
    w = np.asarray(weights, dtype=float)
    origins = bt.origin_indices(len(dates), train_weeks, horizon_weeks, cap)
    if not origins:
        raise ValueError("INSUFFICIENT_TRAIN_AND_TARGET")

    protocol_spec = {
        "frequency": "weekly",
        "horizon_steps": horizon_weeks,
        "currency": currency,
        "train_weeks": train_weeks,
        "models": list(models),
        "baseline_model": baseline_model,
        "n_sims": n_sims,
        "base_seed": base_seed,
        "conditional_dynamics_id": "WEEKLY_GARCH_CONSTRAINED_NORMAL_CAP_0.995",
    }

    cache: dict = {}
    folds: list[dict[str, Any]] = []
    excluded_reasons: Counter[str] = Counter()
    for i in origins:
        start = i - train_weeks + 1
        td = dates[start : i + 1]
        tr = r[start : i + 1]
        realized_loss = float(1.0 - np.prod(1.0 + r[i + 1 : i + horizon_weeks + 1] @ w))
        seed = base_seed + i
        sim = innov.simulate_weekly_ofat(
            td,
            tr,
            w,
            td[-1],
            models=models,
            horizon=horizon_weeks,
            n_sims=n_sims,
            seed=seed,
            benchmark_cache=cache,
            research_innovation_candidates=True,
        )
        forecasts = {}
        failures = {}
        for m in models:
            rec = sim["models"][m]
            if rec["status"] == "RESEARCH_ONLY":
                forecasts[m] = rec["tail"]
            else:
                reason = rec.get("reason") or "MODEL_FORECAST_UNAVAILABLE"
                failures[m] = reason
                excluded_reasons[reason] += 1
        folds.append(
            {
                "origin_date": td[-1],
                "target_end": dates[i + horizon_weeks],
                "realized_loss": realized_loss,
                "seed": seed,
                "forecasts": forecasts,
                "failures": failures,
            }
        )

    strata = {"all": summarize_ofat_folds(folds, models, contiguous=True)}
    matched_n = strata["all"]["matched_origins"]
    planned_n = len(folds)
    status = (
        "INCONCLUSIVE"
        if matched_n < MIN_SCORE_N
        else ("RESEARCH_ONLY" if matched_n == planned_n else "PARTIAL_RESEARCH")
    )
    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "winner_selected": False,
        "protocol_sha256": _digest(protocol_spec),
        "frequency": "weekly",
        "horizon_steps": horizon_weeks,
        "currency": currency,
        "loss_convention": "POSITIVE_FRACTIONAL_LOSS",
        "baseline_model": baseline_model,
        "comparator_axis": "INNOVATION_DISTRIBUTION_ONLY",
        "conditional_dynamics_id": "WEEKLY_GARCH_CONSTRAINED_NORMAL_CAP_0.995",
        "dependence_spec": "GAUSSIAN_COPULA_SHRINK_0.2_AND_JOINT_BLOCK_4_FHS",
        "levels": list(daily_fhs.LEVELS),
        "n_sims": int(n_sims),
        "seed_lineage": {"base_seed": int(base_seed), "scheme": "SEED_SEQUENCE_BASE_PLUS_ORIGIN_IDX"},
        "paired_crn": True,
        "pit_certified": False,
        "planned_origins": planned_n,
        "matched_origins": matched_n,
        "excluded_origins_by_reason": dict(sorted(excluded_reasons.items())),
        "per_model_completion": _completion_summary(folds, models),
        "strata": strata,
        "mcs": _ofat_mcs(folds, models, contiguous=True),
        "reason": "INSUFFICIENT_SCORE_SAMPLE" if matched_n < MIN_SCORE_N else None,
        "notes": [
            "Weekly multivariate OFAT innovation comparison holding constrained Normal GARCH(1,1) dynamics fixed.",
            "Parametric copula models share paired CRN latent Gaussian draws; GARCH-FHS resamples jointly aligned residual vectors.",
            "Descriptive offline research only; retrospective uncertified PIT; no model promotion or trading authority.",
        ],
    }
    if include_folds:
        out["folds"] = folds
    return out
