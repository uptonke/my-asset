"""Offline MC 2.8.2 daily VaR/ES + GARCH(1,1)-FHS prototype & walk-forward backtest.

Pure Python stdlib (deterministic, zero external dependencies). Mirrors existing
repo sign and scoring conventions from monte_carlo_research.py and
monte_carlo_backtest.py:
  - loss = -return (upper-loss quantiles, ES >= VaR)
  - LEVELS = (0.95, 0.975, 0.99)
  - var_loss = inverted_cdf quantile; es_loss = exact tail mass integral
  - FZ0 joint score requires strictly positive es_loss for all matched models

RESEARCH_ONLY. No DB writes, scheduling, trading or weekly protocol changes.
"""
from datetime import date
import math
from typing import Sequence

LEVELS = (0.95, 0.975, 0.99)
GARCH_CAP = 0.995
MIN_GARCH_OBS = 104
DEFAULT_BURN = 26
MIN_SCORE_N = 26
MODEL_HS = "HISTORICAL_SIMULATION"
MODEL_GARCH_FHS = "GARCH11_FHS"
MODELS = (MODEL_HS, MODEL_GARCH_FHS)


def _valid_finite_seq(values: Sequence[float], label: str) -> list[float]:
    if not values:
        raise ValueError(f"{label} must not be empty")
    out = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"non-finite value in {label}")
        out.append(float(v))
    return out


def _log_comb(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _exact_binomial_two_sided_p(k: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    pmfs = [math.exp(_log_comb(n, i) + i * log_p + (n - i) * log_q) for i in range(n + 1)]
    obs = pmfs[k]
    tol = obs * 1e-12
    return min(1.0, sum(prob for prob in pmfs if prob <= obs + tol))


def _chi2_df1_sf(x: float) -> float:
    if x <= 0.0:
        return 1.0
    return math.erfc(math.sqrt(x / 2.0))


def _chi2_df2_sf(x: float) -> float:
    if x <= 0.0:
        return 1.0
    return math.exp(-x / 2.0)


def _xlogy(x: float, y: float) -> float:
    if x == 0.0:
        return 0.0
    return x * math.log(y)


def empirical_tail_metrics(returns: Sequence[float]) -> dict:
    """Upper-loss VaR (inverted_cdf) and exact tail-mass ES matching repo convention."""
    vals = _valid_finite_seq(returns, "returns")
    losses_desc = sorted((-r for r in vals), reverse=True)
    losses_asc = list(reversed(losses_desc))
    n = len(losses_desc)
    out = {}
    for level in LEVELS:
        mass = n * (1.0 - level)
        k = int(math.floor(mass))
        es = (sum(losses_desc[:k]) + (mass - k) * losses_desc[min(k, n - 1)]) / mass
        var_idx = max(0, min(n - 1, math.ceil(level * n) - 1))
        var_loss = losses_asc[var_idx]
        if es < var_loss - 1e-12:
            raise ValueError("ES_BELOW_VAR_INVARIANT_VIOLATION")
        out[str(level)] = {
            "var_loss": float(var_loss),
            "es_loss": float(es),
            "expected_tail_count": float(mass),
        }
    return out


def score_forecast(loss: float, var_loss: float, es_loss: float, level: float) -> tuple[float, float | None]:
    """Upper-loss pinball score and FZ0 joint score (requires es_loss > 0)."""
    for v in (loss, var_loss, es_loss, level):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("INVALID_RISK_FORECAST")
    if not 0.0 < level < 1.0 or es_loss < var_loss - 1e-12:
        raise ValueError("INVALID_RISK_FORECAST")
    pin = (level - float(loss < var_loss)) * (loss - var_loss)
    if es_loss > 0.0:
        fz = max(loss - var_loss, 0.0) / ((1.0 - level) * es_loss) + var_loss / es_loss + math.log(es_loss) - 1.0
        fz_out = float(fz) if math.isfinite(fz) else None
    else:
        fz_out = None
    return float(pin), fz_out


def kupiec_pof(hits: Sequence[int], level: float) -> dict:
    """Kupiec proportion-of-failures test with exact binomial and asymptotic gates."""
    if not hits or not 0.0 < level < 1.0:
        raise ValueError("INVALID_HITS")
    h = []
    for x in hits:
        if isinstance(x, bool):
            h.append(1 if x else 0)
        elif x in (0, 1):
            h.append(int(x))
        else:
            raise ValueError("INVALID_HITS")
    n = len(h)
    k = sum(h)
    p = 1.0 - level
    lr = max(0.0, 2.0 * (_xlogy(k, k / n) + _xlogy(n - k, (n - k) / n) - (_xlogy(k, p) + _xlogy(n - k, 1.0 - p))))
    asymptotic = min(n * p, n * (1.0 - p)) >= 5.0 - 1e-10
    return {
        "n": n,
        "exceptions": k,
        "expected_exceptions": n * p,
        "exception_rate": k / n,
        "nominal_rate": p,
        "exact_binomial_p": _exact_binomial_two_sided_p(k, n, p),
        "kupiec_lr": lr,
        "kupiec_p": _chi2_df1_sf(lr) if asymptotic else None,
        "kupiec_status": "RESEARCH_ONLY" if asymptotic else "INSUFFICIENT_EXPECTED_TAIL",
    }


def christoffersen_independence(hits: Sequence[int]) -> dict:
    """Christoffersen first-order Markov independence test on contiguous hits."""
    if not hits:
        raise ValueError("INVALID_HITS")
    h = [1 if x else 0 for x in hits]
    cells = [[0, 0], [0, 0]]
    for a, b in zip(h[:-1], h[1:]):
        cells[a][b] += 1
    m = len(h) - 1
    out = {
        "transition_counts": cells,
        "independence_lr": None,
        "independence_p": None,
        "independence_status": "INSUFFICIENT_TRANSITIONS",
    }
    if m <= 0:
        return out
    rs = [cells[0][0] + cells[0][1], cells[1][0] + cells[1][1]]
    cs = [cells[0][0] + cells[1][0], cells[0][1] + cells[1][1]]
    expected = [[rs[i] * cs[j] / m for j in (0, 1)] for i in (0, 1)]
    if all(expected[i][j] >= 5.0 for i in (0, 1) for j in (0, 1)):
        pooled = cs[1] / m
        alt = sum(
            _xlogy(cells[i][1], cells[i][1] / rs[i]) + _xlogy(cells[i][0], cells[i][0] / rs[i])
            for i in (0, 1)
        )
        null = _xlogy(cs[1], pooled) + _xlogy(cs[0], 1.0 - pooled)
        li = max(0.0, 2.0 * (alt - null))
        out.update(
            independence_lr=li,
            independence_p=_chi2_df1_sf(li),
            independence_status="RESEARCH_ONLY",
        )
    return out


def _garch_nll(centered_scaled: Sequence[float], alpha: float, beta: float) -> tuple[float, float, list[float]]:
    """Normalized variance-targeted Gaussian QML negative log-likelihood."""
    omega = max(1e-8, 1.0 - alpha - beta)
    n = len(centered_scaled)
    h = sum(e * e for e in centered_scaled[: min(DEFAULT_BURN, n)]) / min(DEFAULT_BURN, n)
    if not math.isfinite(h) or h <= 0.0:
        return 1e100, 0.0, []
    hs = [0.0] * n
    nll_sum = 0.0
    log_2pi = math.log(2.0 * math.pi)
    for t in range(n):
        hs[t] = h
        e = centered_scaled[t]
        nll_sum += 0.5 * (log_2pi + math.log(h) + (e * e) / h)
        h = omega + alpha * e * e + beta * h
        if not math.isfinite(h) or h <= 0.0:
            return 1e100, 0.0, []
    return nll_sum / n, h, hs


def fit_garch11_qml(
    returns: Sequence[float],
    *,
    persistence_cap: float = GARCH_CAP,
    burn: int = DEFAULT_BURN,
) -> dict:
    """Deterministic stationary variance-targeted GARCH(1,1) Gaussian QML fit."""
    vals = _valid_finite_seq(returns, "returns")
    if len(vals) < MIN_GARCH_OBS:
        raise ValueError(f"insufficient sample for GARCH(1,1): {len(vals)} < {MIN_GARCH_OBS}")
    if not 0.90 <= persistence_cap < 1.0:
        raise ValueError("invalid persistence_cap")
    if burn < 1 or burn >= len(vals) - 20:
        raise ValueError("invalid burn-in length")

    n = len(vals)
    mu = sum(vals) / n
    centered = [r - mu for r in vals]
    var_y = sum(e * e for e in centered) / n
    if not math.isfinite(var_y) or var_y <= 1e-18:
        raise ValueError("ZERO_TRAINING_VARIANCE")
    scale = math.sqrt(var_y)
    scaled = [e / scale for e in centered]

    # Deterministic coarse grid over (persistence, share) followed by local pattern refinement.
    p_grid = [0.0, 0.25, 0.5, 0.7, 0.85, 0.92, 0.96, persistence_cap]
    s_grid = [0.0, 0.04, 0.08, 0.14, 0.22, 0.35, 0.5]
    best = (1e100, 0.0, 0.0)
    for p in p_grid:
        for s in s_grid:
            a = p * s
            b = p * (1.0 - s)
            nll, _, _ = _garch_nll(scaled, a, b)
            if nll < best[0]:
                best = (nll, p, s)

    _, bp, bs = best
    dp, ds = 0.08, 0.08
    for _ in range(10):
        improved = False
        for np_ in (bp - dp, bp, bp + dp):
            for ns_ in (bs - ds, bs, bs + ds):
                p = max(0.0, min(persistence_cap, np_))
                s = max(0.0, min(1.0, ns_))
                a = p * s
                b = p * (1.0 - s)
                nll, _, _ = _garch_nll(scaled, a, b)
                if nll < best[0] - 1e-12:
                    best = (nll, p, s)
                    bp, bs = p, s
                    improved = True
        if not improved:
            dp *= 0.5
            ds *= 0.5

    best_nll, p_opt, s_opt = best
    alpha = p_opt * s_opt
    beta = p_opt * (1.0 - s_opt)
    omega_norm = max(1e-8, 1.0 - alpha - beta)
    _, next_h_norm, h_norm_hist = _garch_nll(scaled, alpha, beta)
    if next_h_norm <= 0.0 or not h_norm_hist:
        raise ValueError("GARCH_FIT_INVALID_VARIANCE")

    residuals = [scaled[t] / math.sqrt(h_norm_hist[t]) for t in range(burn, n)]
    return {
        "mu": mu,
        "omega": omega_norm * var_y,
        "alpha": alpha,
        "beta": beta,
        "persistence": alpha + beta,
        "at_cap": abs((alpha + beta) - persistence_cap) <= 1e-6,
        "mean_nll": best_nll,
        "next_variance": next_h_norm * var_y,
        "burn": burn,
        "training_count": n,
        "residual_count": len(residuals),
        "standardized_residuals": residuals,
        "variance_targeting": True,
        "persistence_cap": persistence_cap,
    }


def forecast_historical_simulation(returns: Sequence[float]) -> dict:
    """Empirical one-day VaR/ES forecast from supplied training returns only."""
    return {
        "model": MODEL_HS,
        "tail": empirical_tail_metrics(returns),
        "training_count": len(returns),
        "research_only": True,
    }


def forecast_garch11_fhs(
    returns: Sequence[float],
    *,
    persistence_cap: float = GARCH_CAP,
    burn: int = DEFAULT_BURN,
) -> dict:
    """One-day GARCH(1,1) Filtered Historical Simulation VaR/ES forecast."""
    fit = fit_garch11_qml(returns, persistence_cap=persistence_cap, burn=burn)
    sigma_next = math.sqrt(fit["next_variance"])
    mu = fit["mu"]
    filtered_returns = [mu + sigma_next * z for z in fit["standardized_residuals"]]
    return {
        "model": MODEL_GARCH_FHS,
        "tail": empirical_tail_metrics(filtered_returns),
        "params": {
            "mu": fit["mu"],
            "omega": fit["omega"],
            "alpha": fit["alpha"],
            "beta": fit["beta"],
            "persistence": fit["persistence"],
            "at_cap": fit["at_cap"],
            "next_sigma": sigma_next,
            "mean_nll": fit["mean_nll"],
            "training_count": fit["training_count"],
            "residual_count": fit["residual_count"],
            "variance_targeting": fit["variance_targeting"],
        },
        "research_only": True,
    }


def walk_forward_backtest(
    dates: Sequence[str],
    returns: Sequence[float],
    *,
    min_train: int = 500,
    window: int = 500,
    burn: int = DEFAULT_BURN,
    models: Sequence[str] = MODELS,
) -> dict:
    """Train-only rolling one-day walk-forward backtest (no look-ahead)."""
    vals = _valid_finite_seq(returns, "returns")
    if len(dates) != len(vals):
        raise ValueError("dates and returns length mismatch")
    if min_train < MIN_GARCH_OBS or window < min_train:
        raise ValueError("invalid min_train or window")
    parsed_dates = [date.fromisoformat(d) for d in dates]
    if any(b <= a for a, b in zip(parsed_dates, parsed_dates[1:])):
        raise ValueError("dates must be strictly increasing and unique")
    if any(m not in MODELS for m in models):
        raise ValueError("unsupported model in backtest")
    n = len(vals)
    if n <= min_train:
        raise ValueError("insufficient data for walk-forward evaluation")

    folds = []
    for t in range(min_train - 1, n - 1):
        start_idx = max(0, t - window + 1)
        train = vals[start_idx : t + 1]
        realized_loss = -vals[t + 1]
        forecasts = {}
        failures = {}
        for name in models:
            try:
                if name == MODEL_HS:
                    fc = forecast_historical_simulation(train)
                else:
                    fc = forecast_garch11_fhs(train, burn=burn)
                forecasts[name] = fc["tail"]
            except ValueError as exc:
                failures[name] = str(exc)
        folds.append(
            {
                "origin_date": dates[t],
                "target_date": dates[t + 1],
                "realized_loss": realized_loss,
                "forecasts": forecasts,
                "failures": failures,
            }
        )

    matched = [f for f in folds if all(m in f["forecasts"] for m in models)]
    summary_models = {}
    for name in models:
        own = [f for f in folds if name in f["forecasts"]]
        levels_out = {}
        for level in LEVELS:
            key = str(level)
            info = {
                "coverage": None,
                "independence": None,
                "conditional_coverage_p": None,
                "matched_pinball": None,
                "matched_fz0": None,
                "fz0_domain_valid": False,
                "own_exception_count": None,
                "own_exception_rate": None,
            }
            if own:
                hits = [1 if f["realized_loss"] > f["forecasts"][name][key]["var_loss"] else 0 for f in own]
                info["own_exception_count"] = sum(hits)
                info["own_exception_rate"] = sum(hits) / len(hits)
                if len(own) == len(folds):
                    cov = kupiec_pof(hits, level)
                    ind = christoffersen_independence(hits)
                    info["coverage"] = cov
                    info["independence"] = ind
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
        summary_models[name] = {
            "valid_origins": len(own),
            "failed_origins": len(folds) - len(own),
            "levels": levels_out,
        }

    return {
        "planned_origins": len(folds),
        "matched_origins": len(matched),
        "matched_status": "DESCRIPTIVE_ONLY" if len(matched) >= MIN_SCORE_N else "INSUFFICIENT_SCORE_SAMPLE",
        "models": summary_models,
        "folds": folds,
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
    }
