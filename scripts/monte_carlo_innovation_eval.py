"""Offline OFAT walk-forward evaluation & schema validator for MC innovation research.

Reuses canonical scoring, coverage, span-stratification, and MCS primitives:
  - Daily: monte_carlo_daily_garch_fhs (score_forecast, kupiec_pof, christoffersen_independence)
           and monte_carlo_daily_span_eval (_validate_spans, summarize_span_risk_bias)
  - Weekly: monte_carlo_backtest (origin_indices) and monte_carlo_model_risk (mcs_range)

RESEARCH_ONLY. Never selects a winner, promotes a model, or mutates production state.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import jsonschema
import numpy as np

import monte_carlo_backtest as bt
import monte_carlo_daily_garch_fhs as daily_fhs
import monte_carlo_daily_span_eval as span_eval
from monte_carlo_garch_benchmarks import conditional_variance
import monte_carlo_innovation_diagnostics as diag
import monte_carlo_innovation_models as innov
import monte_carlo_model_risk as mr
import monte_carlo_research as mc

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


BUNDLE_SCHEMA_VERSION = "MC_INNOVATION_DIAGNOSTICS_BUNDLE_V1"


def _write_private_json(path: str, payload: Mapping[str, Any]) -> None:
    """Create a new mode-0600 JSON file; refuse to overwrite existing files."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, allow_nan=False)
        f.write("\n")


def _build_weekly_asset_diagnostics(
    dates: Sequence[str],
    returns: Any,
    weights: Sequence[float],
    asset_ids: Sequence[str],
    *,
    currency: str = "TWD",
    return_basis: str = "TWD_TOTAL_RETURN_PROXY_UNCERTIFIED_PIT",
    persistence_cap: float = 0.995,
    calibrate_bootstrap: bool = False,
    bootstrap_reps: int = 0,
    bootstrap_seed: int | None = None,
) -> tuple[dict[str, Any], str, str | None]:
    """Fit shared constrained Normal GARCH(1,1) marginals and diagnose each asset's residuals."""
    x, _, _ = mc.prepare(dates, returns, weights, dates[-1], minimum=mc.MIN_WEEKS)
    mu = x.mean(axis=0)
    y = x - mu
    cache: dict[Any, Any] = {}
    try:
        (initial, omega, alpha, beta, _), ev = mc.benchmark_fit(
            y, "GARCH_CONSTRAINED_NORMAL", cache=cache, persistence_cap=persistence_cap
        )
    except (mc.GarchFitFailure, ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        reason = "GARCH_MARGINAL_FIT_FAILED" if isinstance(exc, mc.GarchFitFailure) else str(exc)[:120]
        return {}, "UNAVAILABLE", reason

    out: dict[str, Any] = {}
    for i, aid in enumerate(asset_ids):
        vv, nxt = conditional_variance(y[:, i], omega[i], alpha[i], beta[i])
        if not np.isclose(nxt, initial[i], rtol=1e-8, atol=1e-15):
            return {}, "UNAVAILABLE", "MARGINAL_FILTER_MISMATCH"
        z_raw = y[mc.BURN :, i] / np.sqrt(vv[mc.BURN :])
        d_payload = diag.diagnose_innovations(
            z_raw,
            as_of=str(dates[-1]),
            train_start=str(dates[0]),
            train_end=str(dates[-1]),
            n_raw=int(len(dates)),
            source_identity={
                "series_id": str(aid),
                "frequency": "weekly",
                "currency": currency,
                "return_basis": return_basis,
                "pit_certified": False,
            },
            conditional_spec={
                "mean_model": "SAMPLE_LOG_MEAN",
                "variance_model": f"GARCH_CONSTRAINED_NORMAL_CAP_{persistence_cap}",
                "burn_in": int(mc.BURN),
                "variance_params": {
                    "omega": float(omega[i]),
                    "alpha": float(alpha[i]),
                    "beta": float(beta[i]),
                    "persistence": float(alpha[i] + beta[i]),
                    "at_cap": bool(ev[i]["at_cap"]),
                },
            },
            calibrate_bootstrap=calibrate_bootstrap,
            bootstrap_reps=bootstrap_reps if calibrate_bootstrap else 0,
            bootstrap_seed=None if not calibrate_bootstrap else (42 if bootstrap_seed is None else int(bootstrap_seed)) + i * 1009,
        )
        validate_diagnostics_payload(d_payload)
        out[str(aid)] = d_payload
    all_ok = bool(out) and all(v["status"] == "RESEARCH_ONLY" for v in out.values())
    any_ok = any(v["status"] in ("RESEARCH_ONLY", "PARTIAL_RESEARCH") for v in out.values())
    status = "RESEARCH_ONLY" if all_ok else ("PARTIAL_RESEARCH" if any_ok else "BLOCKED")
    return out, status, None


def build_private_panel_innovation_report(
    panel: Mapping[str, Any],
    inputs: Any,
    *,
    n_sims: int = 2000,
    cap: int = bt.MAX_ORIGINS,
    horizons: Sequence[int] = bt.HORIZONS,
    base_seed: int = 25100,
    currency: str = "TWD",
    calibrate_bootstrap: bool = False,
    bootstrap_reps: int = 0,
    bootstrap_seed: int | None = None,
) -> dict[str, Any]:
    """Read-only long-history cohort innovation diagnostics + OFAT walk-forward bundle."""
    ds, r, w, _, assets, excluded, frozen = bt.cohort(panel, inputs, mc.MIN_WEEKS)
    out: dict[str, Any] = {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "status": "BLOCKED",
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "winner_selected": False,
        "cohort": {
            "weeks": int(len(ds)),
            "assets": int(len(assets)),
            "invested_weight": float(sum(w)),
            "frozen_weight": float(frozen),
            "excluded_assets": list(excluded),
        },
        "asset_diagnostics_status": "UNAVAILABLE",
        "asset_diagnostics_reason": None,
        "asset_diagnostics": {},
        "walkforward": {},
        "reason": None,
    }
    if len(ds) < mc.MIN_WEEKS or not assets:
        out["reason"] = "INSUFFICIENT_COHORT_HISTORY"
        return out

    ids = [str(a["asset_id"]) for a in assets]
    asset_diag, diag_status, diag_reason = _build_weekly_asset_diagnostics(
        ds,
        r,
        w,
        ids,
        currency=currency,
        calibrate_bootstrap=calibrate_bootstrap,
        bootstrap_reps=bootstrap_reps,
        bootstrap_seed=bootstrap_seed,
    )
    out["asset_diagnostics"] = asset_diag
    out["asset_diagnostics_status"] = diag_status
    out["asset_diagnostics_reason"] = diag_reason

    wf_out: dict[str, Any] = {}
    for h in horizons:
        if len(ds) < mc.MIN_WEEKS + h:
            wf_out[str(h)] = {
                "status": "BLOCKED",
                "reason": "INSUFFICIENT_TRAIN_AND_TARGET",
                "horizon_steps": int(h),
            }
            continue
        wf = run_weekly_ofat_walkforward(
            ds,
            r,
            w,
            train_weeks=mc.MIN_WEEKS,
            horizon_weeks=int(h),
            n_sims=int(n_sims),
            base_seed=int(base_seed),
            cap=int(cap),
            currency=currency,
            research_innovation_candidates=True,
        )
        validate_walkforward_payload(wf)
        wf_out[str(h)] = wf
    out["walkforward"] = wf_out

    wf_statuses = [v["status"] for v in wf_out.values()]
    if diag_status == "RESEARCH_ONLY" and wf_statuses and all(s == "RESEARCH_ONLY" for s in wf_statuses):
        out["status"] = "RESEARCH_ONLY"
    elif diag_status in ("RESEARCH_ONLY", "PARTIAL_RESEARCH") or any(s in ("RESEARCH_ONLY", "PARTIAL_RESEARCH", "INCONCLUSIVE") for s in wf_statuses):
        out["status"] = "PARTIAL_RESEARCH"
    else:
        out["status"] = "BLOCKED"
        out["reason"] = diag_reason or "INNOVATION_EVAL_BLOCKED"
    return out


def _read_daily_csv(path: str) -> tuple[list[str], list[float], list[int] | None]:
    dates: list[str] = []
    returns: list[float] = []
    spans: list[int] = []
    has_span: bool | None = None
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "date" not in reader.fieldnames or "return" not in reader.fieldnames:
            raise ValueError("INVALID_DAILY_CSV_COLUMNS")
        has_span = "calendar_span_days" in reader.fieldnames
        for row in reader:
            dates.append(str(row["date"]).strip())
            returns.append(float(row["return"]))
            if has_span:
                spans.append(int(row["calendar_span_days"]))
    return dates, returns, (spans if has_span else None)


def _read_weekly_csv(path: str, asset_names: Sequence[str]) -> tuple[list[str], np.ndarray]:
    dates: list[str] = []
    rows: list[list[float]] = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "date" not in reader.fieldnames:
            raise ValueError("INVALID_WEEKLY_CSV_COLUMNS")
        missing = [a for a in asset_names if a not in reader.fieldnames]
        if missing:
            raise ValueError("MISSING_ASSET_COLUMNS")
        for row in reader:
            dates.append(str(row["date"]).strip())
            rows.append([float(row[a]) for a in asset_names])
    if not dates:
        raise ValueError("EMPTY_CSV")
    return dates, np.asarray(rows, dtype=float)


def build_local_daily_report(
    dates: Sequence[str],
    returns: Sequence[float],
    *,
    calendar_span_days: Sequence[int] | None = None,
    min_train: int = 500,
    window: int = 500,
    models: Sequence[str] = innov.DAILY_MODELS,
    currency: str = "TWD",
    calibrate_bootstrap: bool = False,
    bootstrap_reps: int = 0,
    bootstrap_seed: int | None = None,
    include_folds: bool = False,
) -> dict[str, Any]:
    """Build schema-validated offline daily diagnostics + OFAT walk-forward report."""
    train = list(returns)[-window:]
    train_start = str(dates[-len(train)])
    train_end = str(dates[-1])
    try:
        gfit = daily_fhs.fit_garch11_qml(train)
        d_payload = diag.diagnose_innovations(
            gfit["standardized_residuals"],
            as_of=train_end,
            train_start=train_start,
            train_end=train_end,
            n_raw=len(train),
            source_identity={
                "series_id": "LOCAL_DAILY_PORTFOLIO",
                "frequency": "daily",
                "currency": currency,
                "return_basis": "LOCAL_CSV_DECIMAL_RETURN",
                "pit_certified": False,
            },
            conditional_spec={
                "mean_model": "SAMPLE_MEAN",
                "variance_model": "GARCH11_QML_VT",
                "burn_in": int(gfit["burn"]),
                "variance_params": {
                    "omega": float(gfit["omega"]),
                    "alpha": float(gfit["alpha"]),
                    "beta": float(gfit["beta"]),
                    "persistence": float(gfit["persistence"]),
                    "at_cap": bool(gfit["at_cap"]),
                },
            },
            calibrate_bootstrap=calibrate_bootstrap,
            bootstrap_reps=bootstrap_reps if calibrate_bootstrap else 0,
            bootstrap_seed=None if not calibrate_bootstrap else bootstrap_seed,
        )
        validate_diagnostics_payload(d_payload)
    except ValueError as exc:
        d_payload = {
            "status": "BLOCKED",
            "research_only": True,
            "execution_permission": False,
            "promotion_authorized": False,
            "reason": str(exc)[:120],
        }

    wf = run_daily_ofat_walkforward(
        dates,
        returns,
        calendar_span_days=calendar_span_days,
        min_train=min_train,
        window=window,
        models=models,
        currency=currency,
        baseline_model="GARCH11_NORMAL" if "GARCH11_NORMAL" in models else models[0],
        research_innovation_candidates=True,
        include_folds=include_folds,
    )
    validate_walkforward_payload(wf)
    status = "RESEARCH_ONLY" if d_payload["status"] == "RESEARCH_ONLY" and wf["status"] == "RESEARCH_ONLY" else "PARTIAL_RESEARCH"
    return {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "mode": "daily",
        "status": status,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "winner_selected": False,
        "diagnostics": d_payload,
        "walkforward": wf,
    }


def build_local_weekly_report(
    dates: Sequence[str],
    returns: Any,
    weights: Sequence[float],
    asset_names: Sequence[str],
    *,
    horizon_weeks: int = 1,
    models: Sequence[str] = innov.WEEKLY_MODELS,
    n_sims: int = 5000,
    cap: int = bt.MAX_ORIGINS,
    base_seed: int = 25100,
    currency: str = "TWD",
    calibrate_bootstrap: bool = False,
    bootstrap_reps: int = 0,
    bootstrap_seed: int | None = None,
    include_folds: bool = False,
) -> dict[str, Any]:
    """Build schema-validated offline weekly diagnostics + OFAT walk-forward report."""
    asset_diag, diag_status, diag_reason = _build_weekly_asset_diagnostics(
        dates,
        returns,
        weights,
        asset_names,
        currency=currency,
        return_basis="LOCAL_CSV_DECIMAL_RETURN",
        calibrate_bootstrap=calibrate_bootstrap,
        bootstrap_reps=bootstrap_reps,
        bootstrap_seed=bootstrap_seed,
    )
    wf = run_weekly_ofat_walkforward(
        dates,
        returns,
        weights,
        train_weeks=mc.MIN_WEEKS,
        horizon_weeks=horizon_weeks,
        models=models,
        n_sims=n_sims,
        base_seed=base_seed,
        cap=cap,
        currency=currency,
        baseline_model="GARCH_CONSTRAINED_NORMAL" if "GARCH_CONSTRAINED_NORMAL" in models else models[0],
        research_innovation_candidates=True,
        include_folds=include_folds,
    )
    validate_walkforward_payload(wf)
    status = "RESEARCH_ONLY" if diag_status == "RESEARCH_ONLY" and wf["status"] == "RESEARCH_ONLY" else "PARTIAL_RESEARCH"
    return {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "mode": "weekly",
        "status": status,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "winner_selected": False,
        "asset_diagnostics_status": diag_status,
        "asset_diagnostics_reason": diag_reason,
        "asset_diagnostics": asset_diag,
        "walkforward": wf,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Offline local CLI writing mode-0600 JSON; prints only non-sensitive status codes."""
    p = argparse.ArgumentParser(description="Offline MC innovation distribution diagnostics and OFAT evaluation.")
    p.add_argument("--mode", required=True, choices=("daily", "weekly"))
    p.add_argument("--csv", required=True, help="Local CSV file (daily: date,return[,calendar_span_days]; weekly: date,<assets>)")
    p.add_argument("--weights", help="JSON object of strictly positive asset weights (required for weekly mode)")
    p.add_argument("--output", required=True, help="New local private JSON path (mode 0600; refuses overwrite)")
    p.add_argument("--currency", default="TWD")
    p.add_argument("--min-train", type=int, default=500)
    p.add_argument("--window", type=int, default=500)
    p.add_argument("--horizon", type=int, default=1, choices=bt.HORIZONS)
    p.add_argument("--n-sims", type=int, default=5000)
    p.add_argument("--cap", type=int, default=bt.MAX_ORIGINS)
    p.add_argument("--seed", type=int, default=25100)
    p.add_argument("--models", nargs="+", help="Explicit subset of models to evaluate")
    p.add_argument("--calibrate-bootstrap", action="store_true")
    p.add_argument("--bootstrap-reps", type=int, default=199)
    p.add_argument("--bootstrap-seed", type=int, default=42)
    p.add_argument("--include-folds", action="store_true")
    args = p.parse_args(argv)

    stage = "INPUT_READ_FAILED"
    try:
        if args.mode == "daily":
            dates, returns, spans = _read_daily_csv(args.csv)
            models = tuple(args.models) if args.models else innov.DAILY_MODELS
            stage = "EVALUATION_FAILED"
            report = build_local_daily_report(
                dates,
                returns,
                calendar_span_days=spans,
                min_train=args.min_train,
                window=args.window,
                models=models,
                currency=args.currency,
                calibrate_bootstrap=args.calibrate_bootstrap,
                bootstrap_reps=args.bootstrap_reps,
                bootstrap_seed=args.bootstrap_seed,
                include_folds=args.include_folds,
            )
        else:
            if not args.weights:
                raise ValueError("MISSING_WEIGHTS")
            weights_map = json.loads(args.weights)
            if not isinstance(weights_map, dict) or not weights_map:
                raise ValueError("INVALID_WEIGHTS")
            asset_names = list(weights_map.keys())
            weights = [float(weights_map[a]) for a in asset_names]
            dates, mat = _read_weekly_csv(args.csv, asset_names)
            models = tuple(args.models) if args.models else innov.WEEKLY_MODELS
            stage = "EVALUATION_FAILED"
            report = build_local_weekly_report(
                dates,
                mat,
                weights,
                asset_names,
                horizon_weeks=args.horizon,
                models=models,
                n_sims=args.n_sims,
                cap=args.cap,
                base_seed=args.seed,
                currency=args.currency,
                calibrate_bootstrap=args.calibrate_bootstrap,
                bootstrap_reps=args.bootstrap_reps,
                bootstrap_seed=args.bootstrap_seed,
                include_folds=args.include_folds,
            )
        stage = "OUTPUT_WRITE_FAILED"
        _write_private_json(args.output, report)
        print(f"MC_INNOVATION_EVAL_COMPLETE mode={args.mode} status={report['status']}", flush=True)
        return 0
    except FileExistsError:
        print("MC_INNOVATION_EVAL_FAILED reason=OUTPUT_WRITE_FAILED", flush=True)
        return 1
    except Exception:
        print(f"MC_INNOVATION_EVAL_FAILED reason={stage}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
