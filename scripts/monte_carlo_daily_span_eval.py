"""Offline MC 2.8.3 span-stratified daily VaR/ES evaluation (RESEARCH_ONLY).

Separates single-day weekday intervals (calendar_span_days == 1) from
weekend/holiday closure intervals (calendar_span_days > 1) when evaluating
COMMON_OPEN_SESSION_500 forecasts, without running Markov independence tests
across non-contiguous filtered strata. Includes an optional strict span=1-only
diagnostic control matched on identical span=1 target dates.

Pure Python stdlib. No live fetching, DB writes, scheduling or weekly changes.
"""
from datetime import date, timedelta
from typing import Sequence

from monte_carlo_daily_garch_fhs import (
    DEFAULT_BURN,
    LEVELS,
    MIN_GARCH_OBS,
    MIN_SCORE_N,
    MODEL_HS,
    MODELS,
    _chi2_df2_sf,
    christoffersen_independence,
    forecast_garch11_fhs,
    forecast_historical_simulation,
    kupiec_pof,
    score_forecast,
    walk_forward_backtest,
)


def _validate_spans(dates: Sequence[str], calendar_span_days: Sequence[int]) -> list[date]:
    if len(dates) != len(calendar_span_days):
        raise ValueError("dates and calendar_span_days length mismatch")
    if not dates:
        raise ValueError("dates must not be empty")
    parsed = [date.fromisoformat(d) for d in dates]
    for i, span in enumerate(calendar_span_days):
        if isinstance(span, bool) or not isinstance(span, int) or span < 1:
            raise ValueError(f"invalid calendar_span_days at index {i}: {span!r}")
        if i >= 1:
            expected = (parsed[i] - parsed[i - 1]).days
            if expected <= 0:
                raise ValueError("dates must be strictly increasing and unique")
            if span != expected:
                raise ValueError(
                    f"calendar_span_days mismatch at {dates[i]}: supplied {span}, expected {expected}"
                )
    return parsed


def _summarize_folds(folds: Sequence[dict], models: Sequence[str], *, contiguous: bool) -> dict:
    matched = [f for f in folds if all(m in f["forecasts"] for m in models)]
    models_out = {}
    for name in models:
        own = [f for f in folds if name in f["forecasts"]]
        levels_out = {}
        for level in LEVELS:
            key = str(level)
            info = {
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
                info["exceptions"] = sum(hits)
                info["exception_rate"] = sum(hits) / len(hits)
                cov = kupiec_pof(hits, level)
                info["kupiec"] = cov
                if contiguous and len(own) == len(folds):
                    ind = christoffersen_independence(hits)
                    info["independence"] = ind
                    info["independence_status"] = ind["independence_status"]
                    if cov["kupiec_p"] is not None and ind["independence_p"] is not None:
                        info["conditional_coverage_p"] = _chi2_df2_sf(cov["kupiec_lr"] + ind["independence_lr"])
            if matched:
                scored = [
                    score_forecast(
                        f["realized_loss"],
                        f["forecasts"][name][key]["var_loss"],
                        f["forecasts"][name][key]["es_loss"],
                        level,
                    )
                    for f in matched
                ]
                info["matched_pinball"] = sum(p for p, _ in scored) / len(scored)
                joint_ok = all(f["forecasts"][m][key]["es_loss"] > 0.0 for f in matched for m in models)
                if joint_ok and all(fz is not None for _, fz in scored):
                    info["fz0_domain_valid"] = True
                    info["matched_fz0"] = sum(fz for _, fz in scored) / len(scored)
            levels_out[key] = info
        models_out[name] = {
            "valid_origins": len(own),
            "failed_origins": len(folds) - len(own),
            "levels": levels_out,
        }

    return {
        "planned_origins": len(folds),
        "matched_origins": len(matched),
        "status": "DESCRIPTIVE_ONLY" if len(matched) >= MIN_SCORE_N else "INSUFFICIENT_SCORE_SAMPLE",
        "contiguous": contiguous,
        "models": models_out,
        "folds": list(folds),
    }


def evaluate_span_stratified(
    dates: Sequence[str],
    returns: Sequence[float],
    calendar_span_days: Sequence[int],
    *,
    min_train: int = 500,
    window: int = 500,
    burn: int = DEFAULT_BURN,
    models: Sequence[str] = MODELS,
    min_strict_train: int = 500,
    strict_lookback_calendar_days: int = 1095,
) -> dict:
    """Evaluate rolling daily forecasts stratified by target calendar_span_days."""
    if len(dates) != len(returns):
        raise ValueError("dates and returns length mismatch")
    if min_strict_train < MIN_GARCH_OBS or strict_lookback_calendar_days < 2:
        raise ValueError("invalid strict control parameters")
    parsed_dates = _validate_spans(dates, calendar_span_days)

    primary = walk_forward_backtest(
        dates,
        returns,
        min_train=min_train,
        window=window,
        burn=burn,
        models=models,
    )

    date_to_idx = {d: i for i, d in enumerate(dates)}
    all_folds = []
    eq1_folds = []
    gt1_folds = []
    for f in primary["folds"]:
        t_idx = date_to_idx[f["target_date"]]
        enriched = {**f, "calendar_span_days": calendar_span_days[t_idx]}
        all_folds.append(enriched)
        if calendar_span_days[t_idx] == 1:
            eq1_folds.append(enriched)
        else:
            gt1_folds.append(enriched)

    # Diagnostic strict span=1-only control evaluated on identical span=1 targets (no look-ahead).
    ctrl_folds = []
    for f in eq1_folds:
        o_idx = date_to_idx[f["origin_date"]]
        o_date = parsed_dates[o_idx]
        cutoff_start = o_date - timedelta(days=strict_lookback_calendar_days - 1)
        strict_train = [
            float(returns[i])
            for i in range(o_idx + 1)
            if parsed_dates[i] >= cutoff_start and calendar_span_days[i] == 1
        ]
        if len(strict_train) < min_strict_train:
            continue
        train_slice = strict_train[-min_strict_train:]
        forecasts = {}
        failures = {}
        for name in models:
            try:
                if name == MODEL_HS:
                    fc = forecast_historical_simulation(train_slice)
                else:
                    fc = forecast_garch11_fhs(train_slice, burn=burn)
                forecasts[name] = fc["tail"]
            except ValueError as exc:
                failures[name] = str(exc)
        ctrl_folds.append(
            {
                "origin_date": f["origin_date"],
                "target_date": f["target_date"],
                "realized_loss": f["realized_loss"],
                "calendar_span_days": 1,
                "strict_training_count": len(train_slice),
                "forecasts": forecasts,
                "failures": failures,
            }
        )

    if ctrl_folds:
        ctrl_summary = _summarize_folds(ctrl_folds, models, contiguous=False)
        ctrl_summary.update(
            min_strict_train=min_strict_train,
            strict_lookback_calendar_days=strict_lookback_calendar_days,
            threshold_relaxed=False,
        )
    else:
        ctrl_summary = {
            "planned_origins": 0,
            "matched_origins": 0,
            "status": "INSUFFICIENT_STRICT_CONTROL_HISTORY",
            "contiguous": False,
            "min_strict_train": min_strict_train,
            "strict_lookback_calendar_days": strict_lookback_calendar_days,
            "threshold_relaxed": False,
            "models": {},
            "folds": [],
        }

    return {
        "strata": {
            "all": _summarize_folds(all_folds, models, contiguous=True),
            "span_eq_1": _summarize_folds(eq1_folds, models, contiguous=False),
            "span_gt_1": _summarize_folds(gt1_folds, models, contiguous=False),
        },
        "strict_span1_only_control": ctrl_summary,
        "variance_scaling_note": (
            "Unscaled session-interval GARCH(1,1)-FHS treats span>1 weekend/holiday returns "
            "as single steps. Compare span_eq_1 vs span_gt_1 exception rates and pinball scores."
        ),
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
    }


def summarize_span_risk_bias(eval_result: dict) -> dict:
    """Compute span>1 minus span=1 exceedance-rate and pinball deltas per model/level."""
    s_eq1 = eval_result["strata"]["span_eq_1"]["models"]
    s_gt1 = eval_result["strata"]["span_gt_1"]["models"]
    out = {}
    for model_name in sorted(set(s_eq1) & set(s_gt1)):
        levels_out = {}
        for level in LEVELS:
            key = str(level)
            a = s_eq1[model_name]["levels"][key]
            b = s_gt1[model_name]["levels"][key]
            exc_diff = (
                b["exception_rate"] - a["exception_rate"]
                if (a["exception_rate"] is not None and b["exception_rate"] is not None)
                else None
            )
            pin_diff = (
                b["matched_pinball"] - a["matched_pinball"]
                if (a["matched_pinball"] is not None and b["matched_pinball"] is not None)
                else None
            )
            levels_out[key] = {
                "span_eq_1_exception_rate": a["exception_rate"],
                "span_gt_1_exception_rate": b["exception_rate"],
                "exception_rate_diff_gt1_minus_eq1": exc_diff,
                "span_eq_1_pinball": a["matched_pinball"],
                "span_gt_1_pinball": b["matched_pinball"],
                "pinball_diff_gt1_minus_eq1": pin_diff,
            }
        out[model_name] = levels_out
    return {
        "models": out,
        "research_only": True,
    }
