"""Opt-in research-only MC innovation candidate engine (daily univariate & weekly multivariate).

Reuses canonical conditional volatility and data-preparation modules:
  - Daily: monte_carlo_daily_garch_fhs.fit_garch11_qml / forecast_garch11_fhs / forecast_historical_simulation
  - Weekly: monte_carlo_research.prepare / covariance / factor / benchmark_fit / risk_metrics
            and monte_carlo_garch_benchmarks.conditional_variance

No silent fallback to Normal. No trading, ledger, SQL, or promotion authority.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Sequence

import numpy as np
from scipy.special import ndtr

import monte_carlo_daily_garch_fhs as daily_fhs
import monte_carlo_innovation_diagnostics as diag
import monte_carlo_research as mc
from monte_carlo_garch_benchmarks import conditional_variance

DAILY_MODELS = (
    "HISTORICAL_SIMULATION",
    "GARCH11_NORMAL",
    "GARCH11_T",
    "GARCH11_SKEWT",
    "GARCH11_GED",
    "GARCH11_EVT",
    "GARCH11_FHS",
)
DAILY_MODEL_TO_FAMILY = {
    "GARCH11_NORMAL": "NORMAL",
    "GARCH11_T": "STUDENT_T",
    "GARCH11_SKEWT": "SKEWED_T",
    "GARCH11_GED": "GED",
    "GARCH11_EVT": "GPD_TAIL",
}

WEEKLY_MODELS = (
    "GARCH_CONSTRAINED_NORMAL",
    "GARCH_CONSTRAINED_T_COPULA_GAUSS",
    "GARCH_CONSTRAINED_SKEWT_COPULA_GAUSS",
    "GARCH_CONSTRAINED_GED_COPULA_GAUSS",
    "GARCH_CONSTRAINED_FHS_BLOCK",
)
WEEKLY_MODEL_TO_FAMILY = {
    "GARCH_CONSTRAINED_NORMAL": "NORMAL",
    "GARCH_CONSTRAINED_T_COPULA_GAUSS": "STUDENT_T",
    "GARCH_CONSTRAINED_SKEWT_COPULA_GAUSS": "SKEWED_T",
    "GARCH_CONSTRAINED_GED_COPULA_GAUSS": "GED",
}


def _require_opt_in(flag: bool) -> None:
    if flag is not True:
        raise ValueError("RESEARCH_INNOVATION_FLAG_DISABLED")


def _parametric_tail_to_return_loss(
    mu: float,
    sigma: float,
    z_tail: dict[str, Any],
) -> dict[str, dict[str, float | None]]:
    """Convert standardized-loss quantiles z_var, z_es into portfolio fractional loss."""
    out: dict[str, dict[str, float | None]] = {}
    for level in daily_fhs.LEVELS:
        key = str(level)
        row = z_tail[key]
        z_var = row.get("var_z_loss")
        z_es = row.get("es_z_loss")
        if z_var is None or not math.isfinite(float(z_var)):
            raise ValueError("INVALID_TAIL_QUANTILE")
        var_loss = float(-mu + sigma * float(z_var))
        if z_es is None:
            es_loss = None
        else:
            if not math.isfinite(float(z_es)):
                raise ValueError("INVALID_TAIL_QUANTILE")
            es_loss = float(-mu + sigma * float(z_es))
            if es_loss < var_loss - 1e-12:
                raise ValueError("ES_BELOW_VAR_INVARIANT_VIOLATION")
        out[key] = {
            "var_loss": var_loss,
            "es_loss": es_loss,
            "expected_tail_count": None,
        }
    return out


def forecast_daily_ofat(
    returns: Sequence[float],
    *,
    models: Sequence[str] = DAILY_MODELS,
    persistence_cap: float = daily_fhs.GARCH_CAP,
    burn: int = daily_fhs.DEFAULT_BURN,
    gpd_tail_fraction: float = diag.DEFAULT_GPD_TAIL_FRACTION,
    gpd_min_exceedances: int = diag.MIN_GPD_EXCEEDANCES,
    research_innovation_candidates: bool = False,
) -> dict[str, Any]:
    """One-day OFAT forecast holding canonical GARCH(1,1) QML (mu, sigma_next) fixed."""
    _require_opt_in(research_innovation_candidates)
    if not models or len(set(models)) != len(models) or any(m not in DAILY_MODELS for m in models):
        raise ValueError("INVALID_DAILY_MODELS")

    out: dict[str, Any] = {
        "status": "BLOCKED",
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "conditional_dynamics_id": "DAILY_GARCH11_QML_VT",
        "models": {},
        "conditional_fit": None,
        "residual_dependence": None,
    }

    need_garch = any(m != "HISTORICAL_SIMULATION" for m in models)
    garch_fit = None
    garch_error = None
    z_arr = None
    if need_garch:
        try:
            garch_fit = daily_fhs.fit_garch11_qml(returns, persistence_cap=persistence_cap, burn=burn)
            z_arr = np.asarray(garch_fit["standardized_residuals"], dtype=float)
            out["conditional_fit"] = {
                "mu": garch_fit["mu"],
                "omega": garch_fit["omega"],
                "alpha": garch_fit["alpha"],
                "beta": garch_fit["beta"],
                "persistence": garch_fit["persistence"],
                "at_cap": garch_fit["at_cap"],
                "next_sigma": math.sqrt(garch_fit["next_variance"]),
                "training_count": garch_fit["training_count"],
                "residual_count": garch_fit["residual_count"],
            }
            out["residual_dependence"] = diag.residual_dependence_diagnostics(z_arr)
        except ValueError as exc:
            garch_error = str(exc)

    for name in models:
        if name == "HISTORICAL_SIMULATION":
            try:
                hs = daily_fhs.forecast_historical_simulation(returns)
                out["models"][name] = {
                    "status": "RESEARCH_ONLY",
                    "tail": hs["tail"],
                    "method": "RAW_HISTORICAL_SIMULATION",
                    "mc_error": 0.0,
                }
            except ValueError as exc:
                out["models"][name] = {"status": "UNAVAILABLE", "reason": str(exc)}
            continue

        if garch_fit is None:
            out["models"][name] = {"status": "UNAVAILABLE", "reason": garch_error or "GARCH_FIT_FAILED"}
            continue

        mu = float(garch_fit["mu"])
        sigma_next = math.sqrt(float(garch_fit["next_variance"]))

        if name == "GARCH11_FHS":
            try:
                fhs = daily_fhs.forecast_garch11_fhs(returns, persistence_cap=persistence_cap, burn=burn)
                out["models"][name] = {
                    "status": "RESEARCH_ONLY",
                    "tail": fhs["tail"],
                    "method": "STANDARDIZED_RESIDUAL_FHS_REPLAY",
                    "conditional_mu": mu,
                    "conditional_next_sigma": sigma_next,
                    "mc_error": 0.0,
                }
            except ValueError as exc:
                out["models"][name] = {"status": "UNAVAILABLE", "reason": str(exc)}
            continue

        fam = DAILY_MODEL_TO_FAMILY[name]
        fit_rec = diag.fit_candidate_family(
            z_arr,
            fam,
            gpd_tail_fraction=gpd_tail_fraction,
            gpd_min_exceedances=gpd_min_exceedances,
            calibrate_bootstrap=False,
        )
        if fit_rec["fit_status"] != "FIT_OK":
            out["models"][name] = {
                "status": "UNAVAILABLE",
                "reason": fit_rec["failure_code"] or "INNOVATION_FIT_FAILED",
                "conditional_mu": mu,
                "conditional_next_sigma": sigma_next,
            }
            continue
        try:
            tail = _parametric_tail_to_return_loss(mu, sigma_next, fit_rec["tail_quantiles"])
            out["models"][name] = {
                "status": "RESEARCH_ONLY",
                "tail": tail,
                "method": fit_rec["parameterization"],
                "params": fit_rec["params"],
                "log_likelihood": fit_rec["log_likelihood"],
                "aic": fit_rec["aic"],
                "bic": fit_rec["bic"],
                "conditional_mu": mu,
                "conditional_next_sigma": sigma_next,
                "mc_error": 0.0,
            }
        except ValueError as exc:
            out["models"][name] = {
                "status": "UNAVAILABLE",
                "reason": str(exc),
                "conditional_mu": mu,
                "conditional_next_sigma": sigma_next,
            }

    statuses = [v["status"] for v in out["models"].values()]
    out["status"] = (
        "RESEARCH_ONLY"
        if statuses and all(s == "RESEARCH_ONLY" for s in statuses)
        else ("PARTIAL_RESEARCH" if any(s == "RESEARCH_ONLY" for s in statuses) else "BLOCKED")
    )
    return out


def _mc_split_se(terminal: np.ndarray, n_blocks: int = 10) -> tuple[float, float]:
    """Batch-means Monte Carlo SE for 95% VaR and ES on simulated terminal returns."""
    n = len(terminal)
    k = min(n_blocks, max(2, n // 200))
    usable = (n // k) * k
    chunks = terminal[:usable].reshape(k, -1)
    v95 = []
    e95 = []
    for c in chunks:
        m = mc.risk_metrics(c, np.zeros(len(c)))["tail"]["0.95"]
        v95.append(m["var_loss"])
        e95.append(m["es_loss"])
    return float(np.std(v95, ddof=1) / math.sqrt(k)), float(np.std(e95, ddof=1) / math.sqrt(k))


def simulate_weekly_ofat(
    dates: Sequence[str],
    returns: Any,
    weights: Sequence[float],
    as_of: str,
    *,
    models: Sequence[str] = WEEKLY_MODELS,
    horizon: int = 13,
    n_sims: int = 5000,
    seed: int = 42,
    shrink: float = 0.2,
    block: int = 4,
    persistence_cap: float = 0.995,
    benchmark_cache: dict | None = None,
    research_innovation_candidates: bool = False,
) -> dict[str, Any]:
    """Weekly multivariate OFAT path simulation holding constrained Normal GARCH dynamics fixed.

    - Parametric copula models share identical constrained Normal GARCH(1,1) marginals,
      identical shrinkage correlation Cholesky factor (no eigenvalue flooring), and paired
      common random numbers (CRN) through identical latent Gaussian draws.
    - GARCH_CONSTRAINED_FHS_BLOCK resamples jointly aligned standardized residual vectors
      (circular moving-block) to preserve empirical cross-asset dependence.
    """
    _require_opt_in(research_innovation_candidates)
    if (
        not isinstance(horizon, int)
        or not 1 <= horizon <= 52
        or not isinstance(n_sims, int)
        or not 1000 <= n_sims <= 100000
        or not isinstance(seed, int)
        or seed < 0
        or not isinstance(block, int)
        or not 1 <= block <= 26
        or not 0.0 <= shrink <= 1.0
    ):
        raise ValueError("INVALID_SIMULATION_CONFIG")
    if not models or len(set(models)) != len(models) or any(m not in WEEKLY_MODELS for m in models):
        raise ValueError("INVALID_WEEKLY_MODELS")

    x, w, cash = mc.prepare(dates, returns, weights, as_of, minimum=mc.MIN_WEEKS)
    mu = x.mean(axis=0)
    y = x - mu
    n_assets = len(w)

    input_sha = hashlib.sha256(
        json.dumps(
            {
                "dates": list(map(str, dates)),
                "as_of": str(as_of),
                "returns": np.asarray(returns, dtype=float).tolist(),
                "weights": w.tolist(),
            },
            sort_keys=True,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()

    out: dict[str, Any] = {
        "status": "BLOCKED",
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "input_sha256": input_sha,
        "as_of": str(as_of),
        "sample_weeks": len(x),
        "asset_count": n_assets,
        "cash_weight": cash,
        "horizon_weeks": horizon,
        "simulation_count": n_sims,
        "seed": seed,
        "paired_crn": True,
        "conditional_dynamics_id": "WEEKLY_GARCH_CONSTRAINED_NORMAL_CAP_" + str(persistence_cap),
        "dependence_spec": f"GAUSSIAN_COPULA_SHRINK_{shrink}_AND_JOINT_BLOCK_{block}_FHS",
        "residual_diagnostics": None,
        "models": {},
    }

    # Fit shared constrained Normal GARCH(1,1) marginals ONCE
    try:
        (initial, omega, alpha, beta, _), ev = mc.benchmark_fit(
            y, "GARCH_CONSTRAINED_NORMAL", cache=benchmark_cache, persistence_cap=persistence_cap
        )
        v_hist = []
        for i in range(n_assets):
            vv, nxt = conditional_variance(y[:, i], omega[i], alpha[i], beta[i])
            if not np.isclose(nxt, initial[i], rtol=1e-8, atol=1e-15):
                raise ValueError("MARGINAL_FILTER_MISMATCH")
            v_hist.append(vv)
        z_raw = y[mc.BURN :] / np.sqrt(np.column_stack(v_hist)[mc.BURN :])
        if not np.isfinite(z_raw).all():
            raise ValueError("INVALID_FILTER_RESIDUALS")
        z_sd = z_raw.std(axis=0, ddof=0)
        if np.any(z_sd <= 1e-12):
            raise ValueError("INVALID_FILTER_RESIDUALS")
        z_pool = (z_raw - z_raw.mean(axis=0)) / z_sd
        if n_assets > 1:
            rcorr = np.corrcoef(z_pool, rowvar=False)
            off = rcorr[~np.eye(n_assets, dtype=bool)]
            mean_off = float(np.mean(off)) if off.size else 0.0
        else:
            mean_off = 0.0
        out["residual_diagnostics"] = {
            "residual_weeks": int(len(z_pool)),
            "mean_offdiag_residual_corr": mean_off,
            "marginal_at_cap": int(sum(item["at_cap"] for item in ev)),
        }
    except (mc.GarchFitFailure, ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        reason = "GARCH_MARGINAL_FIT_FAILED" if isinstance(exc, mc.GarchFitFailure) else str(exc)[:120]
        for m in models:
            out["models"][m] = {"status": "UNAVAILABLE", "reason": reason}
        return out

    # Shared PSD correlation check (no eigenvalue flooring)
    cov_shrunk = mc.covariance(x, shrink)
    sig = np.sqrt(np.diag(cov_shrunk))
    corr = cov_shrunk / np.outer(sig, sig)
    chol = None
    cov_error = None
    try:
        chol = mc.factor(corr)
    except (ValueError, np.linalg.LinAlgError) as exc:
        cov_error = str(exc) if isinstance(exc, ValueError) else "LINEAR_ALGEBRA_ERROR"

    # Pre-generate paired CRN standard normal draws so every copula comparator sees identical latent paths
    crn_draws = None
    if chol is not None and any(m != "GARCH_CONSTRAINED_FHS_BLOCK" for m in models):
        crn_rng = np.random.default_rng(np.random.SeedSequence([seed, 101]))
        crn_draws = crn_rng.normal(size=(horizon, n_sims, n_assets))

    # Cache marginal innovation fits per family so OFAT comparison is consistent
    marginal_fits: dict[str, list[dict[str, Any]]] = {}

    for name in models:
        try:
            wealth = np.ones(n_sims, dtype=float)
            peak = wealth.copy()
            dd = np.zeros(n_sims, dtype=float)
            v = np.broadcast_to(initial, (n_sims, n_assets)).copy()

            if name == "GARCH_CONSTRAINED_FHS_BLOCK":
                fhs_rng = np.random.default_rng(np.random.SeedSequence([seed, 202]))
                start = None
                for h in range(horizon):
                    if h % block == 0:
                        start = fhs_rng.integers(0, len(z_pool), size=n_sims)
                    z = z_pool[(start + (h % block)) % len(z_pool)]
                    shock = np.sqrt(v) * z
                    v = omega + alpha * (shock ** 2) + beta * v
                    with np.errstate(over="raise", invalid="raise"):
                        wealth *= cash + np.exp(mu + shock) @ w
                        peak = np.maximum(peak, wealth)
                        dd = np.maximum(dd, 1.0 - wealth / peak)
                    if not np.isfinite(wealth).all() or np.any(wealth <= 0.0):
                        raise ValueError("UNREPRESENTABLE_WEALTH")
                    if not np.isfinite(v).all() or np.any(v <= 0.0):
                        raise ValueError("INVALID_PATH_VARIANCE")
                term = wealth - 1.0
                se_v, se_e = _mc_split_se(term)
                out["models"][name] = {
                    "status": "RESEARCH_ONLY",
                    **mc.risk_metrics(term, dd),
                    "mc_se_var95": se_v,
                    "mc_se_es95": se_e,
                    "method": "JOINT_ALIGNED_GARCH_CONSTRAINED_FHS_BLOCK",
                }
                continue

            if chol is None:
                raise ValueError(cov_error or "INVALID_OR_ILL_CONDITIONED_COVARIANCE")

            fam = WEEKLY_MODEL_TO_FAMILY[name]
            if fam not in marginal_fits:
                fits = [diag.fit_candidate_family(z_raw[:, i], fam, calibrate_bootstrap=False) for i in range(n_assets)]
                marginal_fits[fam] = fits
            fits = marginal_fits[fam]
            bad = [
                {"asset_index": i, "reason": f["failure_code"] or "INNOVATION_FIT_FAILED"}
                for i, f in enumerate(fits)
                if f["fit_status"] != "FIT_OK"
            ]
            if bad:
                out["models"][name] = {
                    "status": "UNAVAILABLE",
                    "reason": "MARGINAL_INNOVATION_FIT_FAILED",
                    "marginal_failures": bad,
                }
                continue

            for h in range(horizon):
                g = crn_draws[h] @ chol.T
                if fam == "NORMAL":
                    z = g
                else:
                    u = ndtr(g)
                    if np.any((u <= 0.0) | (u >= 1.0)):
                        raise ValueError("UNREPRESENTABLE_COPULA_PROBABILITY")
                    z = np.empty_like(g)
                    for i in range(n_assets):
                        z[:, i] = diag.candidate_ppf(fam, u[:, i], fits[i]["params"])
                shock = np.sqrt(v) * z
                v = omega + alpha * (shock ** 2) + beta * v
                with np.errstate(over="raise", invalid="raise"):
                    wealth *= cash + np.exp(mu + shock) @ w
                    peak = np.maximum(peak, wealth)
                    dd = np.maximum(dd, 1.0 - wealth / peak)
                if not np.isfinite(wealth).all() or np.any(wealth <= 0.0):
                    raise ValueError("UNREPRESENTABLE_WEALTH")
                if not np.isfinite(v).all() or np.any(v <= 0.0):
                    raise ValueError("INVALID_PATH_VARIANCE")

            term = wealth - 1.0
            se_v, se_e = _mc_split_se(term)
            out["models"][name] = {
                "status": "RESEARCH_ONLY",
                **mc.risk_metrics(term, dd),
                "mc_se_var95": se_v,
                "mc_se_es95": se_e,
                "marginal_params": [f["params"] for f in fits],
                "method": f"GAUSSIAN_COPULA_{fam}_MARGINS_CRN",
            }
        except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
            reason = (
                "LINEAR_ALGEBRA_ERROR"
                if isinstance(exc, np.linalg.LinAlgError)
                else ("NUMERICAL_PATH_ERROR" if isinstance(exc, ArithmeticError) else str(exc)[:160])
            )
            out["models"][name] = {"status": "UNAVAILABLE", "reason": reason}

    statuses = [v["status"] for v in out["models"].values()]
    out["status"] = (
        "RESEARCH_ONLY"
        if statuses and all(s == "RESEARCH_ONLY" for s in statuses)
        else ("PARTIAL_RESEARCH" if any(s == "RESEARCH_ONLY" for s in statuses) else "BLOCKED")
    )
    return out
