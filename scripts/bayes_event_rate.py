#!/usr/bin/env python3
"""Offline fixed-group Beta-Bernoulli base-rate estimator (BAYES 0.1, research only).

Pure Python standard-library module for estimating the next-event probability
of a single pre-specified group under conditional i.i.d. Bernoulli assumptions:

    theta ~ Beta(alpha, beta)
    s | theta, n ~ Binomial(n, theta)
    theta | s, n ~ Beta(alpha + s, beta + n - s)
    P(y_next = 1 | s, n, alpha, beta) = (alpha + s) / (alpha + beta + n)

Important boundaries:
- Callers must supply counts that already passed point-in-time (as_of) and
  event-identity checks. This pure count function CANNOT detect future data,
  overlapping horizons, duplicate events, or cross-group leakage.
- No default prior is provided; callers must pre-specify (alpha, beta).
  Beta(5, 5) is only used in synthetic tests and must not be assumed universally
  for financial or rare events.
- Research-only: does not write forecast.v1, modify STAT calibration.v1 scoring,
  rank/promote models, mutate PERF ledgers, or trigger AOS decisions.
"""
from __future__ import annotations

import math
from typing import Any, Dict


def _require_non_negative_int(value: Any, label: str) -> int:
    """Require an exact non-negative Python int (rejects bool, float, str, None)."""
    if type(value) is not int or value < 0:
        raise ValueError(f"COUNT_INVALID:{label}")
    return value


def _require_positive_finite_float(value: Any, label: str) -> float:
    """Require an exact int/float that converts to a strictly positive finite float."""
    if type(value) not in (int, float):
        raise ValueError(f"PRIOR_INVALID:{label}")
    try:
        fval = float(value)
    except OverflowError as exc:
        raise ValueError(f"PRIOR_OVERFLOW:{label}") from exc
    if not math.isfinite(fval) or fval <= 0.0:
        raise ValueError(f"PRIOR_INVALID:{label}")
    return fval


def estimate_event_rate(
    *,
    successes: int,
    trials: int,
    alpha: float,
    beta: float,
) -> Dict[str, Any]:
    """Compute the Beta-Bernoulli posterior and next-event predictive probability.

    Raises ValueError on invalid types (including booleans, strings, None),
    negative counts, successes > trials, non-positive or non-finite priors,
    or IEEE-754 overflow. Never clamps or silently repairs inputs.
    """
    s = _require_non_negative_int(successes, "successes")
    n = _require_non_negative_int(trials, "trials")
    if s > n:
        raise ValueError("COUNT_INVALID:successes_exceeds_trials")

    prior_alpha = _require_positive_finite_float(alpha, "alpha")
    prior_beta = _require_positive_finite_float(beta, "beta")

    failures = n - s
    try:
        s_float = float(s)
        f_float = float(failures)
    except OverflowError as exc:
        raise ValueError("COUNT_OVERFLOW") from exc

    posterior_alpha = prior_alpha + s_float
    posterior_beta = prior_beta + f_float
    if not (math.isfinite(posterior_alpha) and math.isfinite(posterior_beta)):
        raise ValueError("POSTERIOR_OVERFLOW")

    total = posterior_alpha + posterior_beta
    if not math.isfinite(total) or total <= 0.0:
        raise ValueError("POSTERIOR_OVERFLOW")

    predictive_probability = posterior_alpha / total
    if not math.isfinite(predictive_probability) or not (0.0 <= predictive_probability <= 1.0):
        raise ValueError("PROBABILITY_OVERFLOW")

    if n == 0:
        status = "PRIOR_ONLY"
        has_observations = False
        note = "No observations provided; returning prior predictive probability."
    else:
        status = "UPDATED"
        has_observations = True
        note = "Updated posterior predictive probability under fixed-group Beta-Bernoulli assumptions."

    return {
        "prior_alpha": prior_alpha,
        "prior_beta": prior_beta,
        "successes": s,
        "trials": n,
        "posterior_alpha": posterior_alpha,
        "posterior_beta": posterior_beta,
        "predictive_probability": predictive_probability,
        "status": status,
        "has_observations": has_observations,
        "note": note,
        "research_only": True,
    }
