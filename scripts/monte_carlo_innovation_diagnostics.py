"""Offline training-only standardized innovation distribution diagnostics (RESEARCH_ONLY).

Evaluates standardized conditional innovations z[t] = (r[t] - mu[t]) / sigma[t]
without modifying canonical return, volatility, covariance or prospective protocols.
Never uses in-sample fit metrics or uncalibrated p-values as model promotion rules.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Mapping, Sequence

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaincc, gammaln
from scipy.stats import gennorm, genpareto, norm, t as student_t
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch

SCHEMA_VERSION = "MC_INNOVATION_DIAGNOSTICS_V1"
MIN_DIAGNOSTIC_OBS = 50
MIN_BOOTSTRAP_REPS = 199
MIN_GPD_EXCEEDANCES = 20
DEFAULT_GPD_TAIL_FRACTION = 0.10
LEVELS = (0.95, 0.975, 0.99)
DEFAULT_LAGS = (1, 4, 8, 12)
QQ_GRID_PROBS = (0.005, 0.01, 0.025, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.975, 0.99, 0.995)
DEFAULT_CANDIDATES = ("NORMAL", "STUDENT_T", "SKEWED_T", "GED", "EMPIRICAL", "GPD_TAIL")
ALL_FAMILIES = frozenset(DEFAULT_CANDIDATES)

NU_BOUNDS = (2.05, 100.0)
LAM_BOUNDS = (-0.95, 0.95)
GED_BETA_BOUNDS = (0.50, 10.0)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CURR_RE = re.compile(r"^[A-Z]{3}$")


def _encode(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_encode(value).encode("utf-8")).hexdigest()


def _validate_student_params(params: Mapping[str, Any]) -> float:
    nu = params.get("nu")
    if isinstance(nu, bool) or not isinstance(nu, (int, float)) or not math.isfinite(nu) or nu <= 2.0:
        raise ValueError("INVALID_STUDENT_DF")
    return float(nu)


def _validate_skewt_params(params: Mapping[str, Any]) -> tuple[float, float]:
    nu = _validate_student_params(params)
    lam = params.get("lam")
    if isinstance(lam, bool) or not isinstance(lam, (int, float)) or not math.isfinite(lam) or abs(lam) >= 1.0:
        raise ValueError("INVALID_SKEW_PARAMETER")
    return nu, float(lam)


def _validate_ged_params(params: Mapping[str, Any]) -> float:
    beta = params.get("beta")
    if isinstance(beta, bool) or not isinstance(beta, (int, float)) or not math.isfinite(beta) or beta <= 0.0:
        raise ValueError("INVALID_GED_SHAPE")
    return float(beta)


def _hansen_constants(nu: float, lam: float) -> tuple[float, float, float]:
    c = math.exp(gammaln((nu + 1.0) / 2.0) - gammaln(nu / 2.0)) / math.sqrt(math.pi * (nu - 2.0))
    a = 4.0 * lam * c * ((nu - 2.0) / (nu - 1.0))
    b_sq = 1.0 + 3.0 * lam * lam - a * a
    if not math.isfinite(b_sq) or b_sq <= 0.0:
        raise ValueError("INVALID_SKEW_PARAMETER")
    return c, a, math.sqrt(b_sq)


def _ged_unit_scale(beta: float) -> float:
    val = math.exp(0.5 * (gammaln(1.0 / beta) - gammaln(3.0 / beta)))
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError("INVALID_GED_SHAPE")
    return val


def candidate_logpdf(family: str, z: np.ndarray, params: Mapping[str, Any]) -> np.ndarray:
    """Exact log-density of zero-mean, unit-variance standardized innovation family."""
    arr = np.asarray(z, dtype=float)
    if family == "NORMAL":
        return -0.5 * (math.log(2.0 * math.pi) + arr * arr)
    if family == "STUDENT_T":
        nu = _validate_student_params(params)
        return (
            gammaln((nu + 1.0) / 2.0)
            - gammaln(nu / 2.0)
            - 0.5 * math.log(math.pi * (nu - 2.0))
            - 0.5 * (nu + 1.0) * np.log1p((arr * arr) / (nu - 2.0))
        )
    if family == "SKEWED_T":
        nu, lam = _validate_skewt_params(params)
        c, a, b = _hansen_constants(nu, lam)
        thresh = -a / b
        denom = np.where(arr < thresh, 1.0 - lam, 1.0 + lam)
        arg = (b * arr + a) / denom
        return math.log(b * c) - 0.5 * (nu + 1.0) * np.log1p((arg * arg) / (nu - 2.0))
    if family == "GED":
        beta = _validate_ged_params(params)
        scale = _ged_unit_scale(beta)
        return math.log(beta) - math.log(2.0 * scale) - gammaln(1.0 / beta) - np.power(np.abs(arr) / scale, beta)
    raise ValueError(f"UNSUPPORTED_FAMILY:{family}")


def candidate_cdf(family: str, z: np.ndarray, params: Mapping[str, Any]) -> np.ndarray:
    """Exact CDF of zero-mean, unit-variance standardized innovation family."""
    arr = np.asarray(z, dtype=float)
    if family == "NORMAL":
        return np.asarray(norm.cdf(arr), dtype=float)
    if family == "STUDENT_T":
        nu = _validate_student_params(params)
        s = math.sqrt((nu - 2.0) / nu)
        return np.asarray(student_t.cdf(arr / s, df=nu), dtype=float)
    if family == "SKEWED_T":
        nu, lam = _validate_skewt_params(params)
        _, a, b = _hansen_constants(nu, lam)
        s = math.sqrt((nu - 2.0) / nu)
        thresh = -a / b
        left = (1.0 - lam) * student_t.cdf((b * arr + a) / ((1.0 - lam) * s), df=nu)
        right = -lam + (1.0 + lam) * student_t.cdf((b * arr + a) / ((1.0 + lam) * s), df=nu)
        return np.asarray(np.where(arr < thresh, left, right), dtype=float)
    if family == "GED":
        beta = _validate_ged_params(params)
        scale = _ged_unit_scale(beta)
        return np.asarray(gennorm.cdf(arr, beta=beta, loc=0.0, scale=scale), dtype=float)
    raise ValueError(f"UNSUPPORTED_FAMILY:{family}")


def candidate_ppf(family: str, probs: np.ndarray, params: Mapping[str, Any]) -> np.ndarray:
    """Exact inverse CDF (PPF) of zero-mean, unit-variance standardized innovation family."""
    p = np.asarray(probs, dtype=float)
    if np.any(~np.isfinite(p)) or np.any((p <= 0.0) | (p >= 1.0)):
        raise ValueError("INVALID_PROBABILITY_DOMAIN")
    if family == "NORMAL":
        return np.asarray(norm.ppf(p), dtype=float)
    if family == "STUDENT_T":
        nu = _validate_student_params(params)
        s = math.sqrt((nu - 2.0) / nu)
        return np.asarray(student_t.ppf(p, df=nu) * s, dtype=float)
    if family == "SKEWED_T":
        nu, lam = _validate_skewt_params(params)
        _, a, b = _hansen_constants(nu, lam)
        s = math.sqrt((nu - 2.0) / nu)
        cut = (1.0 - lam) / 2.0
        p_left = np.clip(p / (1.0 - lam), 1e-15, 0.5)
        p_right = np.clip((p + lam) / (1.0 + lam), 0.5, 1.0 - 1e-15)
        q_left = ((1.0 - lam) * s * student_t.ppf(p_left, df=nu) - a) / b
        q_right = ((1.0 + lam) * s * student_t.ppf(p_right, df=nu) - a) / b
        return np.asarray(np.where(p < cut, q_left, q_right), dtype=float)
    if family == "GED":
        beta = _validate_ged_params(params)
        scale = _ged_unit_scale(beta)
        return np.asarray(gennorm.ppf(p, beta=beta, loc=0.0, scale=scale), dtype=float)
    raise ValueError(f"UNSUPPORTED_FAMILY:{family}")


def candidate_lower_tail_expectation(family: str, tail_prob: float, params: Mapping[str, Any]) -> float:
    """Exact closed-form E[Z | Z <= F_Z^{-1}(tail_prob)] for standardized Z."""
    if not isinstance(tail_prob, (int, float)) or isinstance(tail_prob, bool) or not (0.0 < tail_prob < 1.0):
        raise ValueError("INVALID_PROBABILITY_DOMAIN")
    p = float(tail_prob)
    if family == "NORMAL":
        q = float(norm.ppf(p))
        return -float(norm.pdf(q)) / p
    if family == "STUDENT_T":
        nu = _validate_student_params(params)
        s = math.sqrt((nu - 2.0) / nu)
        t_q = float(student_t.ppf(p, df=nu))
        return -s * float(student_t.pdf(t_q, df=nu)) * (nu + t_q * t_q) / ((nu - 1.0) * p)
    if family == "SKEWED_T":
        nu, lam = _validate_skewt_params(params)
        _, a, b = _hansen_constants(nu, lam)
        s = math.sqrt((nu - 2.0) / nu)
        q = float(candidate_ppf("SKEWED_T", np.array([p]), params)[0])
        cut = (1.0 - lam) / 2.0
        if p <= cut:
            t1 = (b * q + a) / ((1.0 - lam) * s)
            int_t = -float(student_t.pdf(t1, df=nu)) * (nu + t1 * t1) / (nu - 1.0)
            cdf_t1 = float(student_t.cdf(t1, df=nu))
            integral = ((1.0 - lam) / b) * ((1.0 - lam) * s * int_t - a * cdf_t1)
        else:
            f0 = float(student_t.pdf(0.0, df=nu)) * nu / (nu - 1.0)
            left_int = ((1.0 - lam) / b) * (-(1.0 - lam) * s * f0 - 0.5 * a)
            t2 = (b * q + a) / ((1.0 + lam) * s)
            int_t_right = f0 - float(student_t.pdf(t2, df=nu)) * (nu + t2 * t2) / (nu - 1.0)
            cdf_t2 = float(student_t.cdf(t2, df=nu))
            right_int = ((1.0 + lam) / b) * ((1.0 + lam) * s * int_t_right - a * (cdf_t2 - 0.5))
            integral = left_int + right_int
        return float(integral / p)
    if family == "GED":
        beta = _validate_ged_params(params)
        scale = _ged_unit_scale(beta)
        q = float(candidate_ppf("GED", np.array([p]), params)[0])
        u = (abs(q) / scale) ** beta
        coeff = scale * math.exp(gammaln(2.0 / beta) - gammaln(1.0 / beta)) * 0.5
        integral = -coeff * float(gammaincc(2.0 / beta, u))
        return float(integral / p)
    raise ValueError(f"UNSUPPORTED_FAMILY:{family}")


def gpd_tail_from_params(
    *,
    threshold: float,
    fu: float,
    xi: float,
    beta: float,
    levels: Sequence[float] = LEVELS,
) -> dict[str, Any]:
    """POT/GPD upper-loss quantiles & ES on standardized losses y = -z."""
    if not all(math.isfinite(v) for v in (threshold, fu, xi, beta)) or beta <= 0.0 or not (0.0 < fu < 1.0):
        raise ValueError("INVALID_GPD_PARAMETERS")
    endpoint = float(threshold - beta / xi) if xi < 0.0 else None
    levels_out: dict[str, Any] = {}
    for level in levels:
        tail_prob = 1.0 - float(level)
        if tail_prob <= 0.0 or fu <= tail_prob:
            levels_out[str(level)] = {
                "var_z_loss": None,
                "es_z_loss": None,
                "es_status": "THRESHOLD_EXCEEDANCE_BELOW_TARGET_TAIL",
            }
            continue
        if abs(xi) < 1e-8:
            var_z = threshold + beta * math.log(fu / tail_prob)
        else:
            var_z = threshold + (beta / xi) * (((fu / tail_prob) ** xi) - 1.0)
        if not math.isfinite(var_z):
            levels_out[str(level)] = {
                "var_z_loss": None,
                "es_z_loss": None,
                "es_status": "NONFINITE_VAR",
            }
            continue
        if xi >= 1.0:
            es_z = None
            es_status = "INFINITE_MEAN_XI_GE_1"
        else:
            es_z = (var_z + beta - xi * threshold) / (1.0 - xi)
            if not math.isfinite(es_z) or es_z < var_z - 1e-12:
                es_z = None
                es_status = "INVALID_ES"
            else:
                es_z = float(es_z)
                es_status = "AVAILABLE"
        levels_out[str(level)] = {
            "var_z_loss": float(var_z),
            "es_z_loss": es_z,
            "es_status": es_status,
        }
    return {
        "threshold_z_loss": float(threshold),
        "exceedance_rate_fu": float(fu),
        "shape_xi": float(xi),
        "scale_beta": float(beta),
        "finite_upper_endpoint_z_loss": endpoint,
        "levels": levels_out,
    }


def _ks_ad_stats(u_sorted: np.ndarray) -> tuple[float, float]:
    n = len(u_sorted)
    u = np.clip(u_sorted, 1e-15, 1.0 - 1e-15)
    grid = np.arange(1, n + 1, dtype=float)
    d_plus = float(np.max(grid / n - u))
    d_minus = float(np.max(u - (grid - 1.0) / n))
    ks = max(d_plus, d_minus)
    ad = float(-n - np.mean((2.0 * grid - 1.0) * (np.log(u) + np.log1p(-u[::-1]))))
    return ks, max(0.0, ad)


def _fit_mle_params(z: np.ndarray, family: str) -> tuple[dict[str, float], float]:
    if family == "NORMAL":
        ll = float(np.sum(candidate_logpdf("NORMAL", z, {})))
        if not math.isfinite(ll):
            raise ValueError("INVALID_LIKELIHOOD")
        return {}, ll

    if family == "STUDENT_T":
        starts = ([5.0], [10.0], [25.0])
        bounds = [NU_BOUNDS]

        def obj(theta):
            try:
                val = -float(np.mean(candidate_logpdf("STUDENT_T", z, {"nu": float(theta[0])})))
                return val if math.isfinite(val) else 1e100
            except (ValueError, ArithmeticError):
                return 1e100

    elif family == "SKEWED_T":
        starts = ([6.0, -0.15], [6.0, 0.15], [12.0, 0.0])
        bounds = [NU_BOUNDS, LAM_BOUNDS]

        def obj(theta):
            try:
                val = -float(
                    np.mean(candidate_logpdf("SKEWED_T", z, {"nu": float(theta[0]), "lam": float(theta[1])}))
                )
                return val if math.isfinite(val) else 1e100
            except (ValueError, ArithmeticError):
                return 1e100

    elif family == "GED":
        starts = ([1.2], [2.0], [3.0])
        bounds = [GED_BETA_BOUNDS]

        def obj(theta):
            try:
                val = -float(np.mean(candidate_logpdf("GED", z, {"beta": float(theta[0])})))
                return val if math.isfinite(val) else 1e100
            except (ValueError, ArithmeticError):
                return 1e100
    else:
        raise ValueError(f"UNSUPPORTED_FAMILY:{family}")

    good = []
    for st in starts:
        res = minimize(obj, st, method="L-BFGS-B", bounds=bounds, options={"maxiter": 200, "ftol": 1e-11})
        if getattr(res, "success", False) and np.isfinite(res.x).all() and math.isfinite(res.fun) and res.fun < 1e99:
            good.append(res)
    if not good:
        raise ValueError("FIT_NOT_CONVERGED")
    best = min(good, key=lambda r: float(r.fun))
    if family == "STUDENT_T":
        params = {"nu": float(best.x[0])}
        _validate_student_params(params)
    elif family == "SKEWED_T":
        params = {"nu": float(best.x[0]), "lam": float(best.x[1])}
        _validate_skewt_params(params)
    else:
        params = {"beta": float(best.x[0])}
        _validate_ged_params(params)
    ll = float(np.sum(candidate_logpdf(family, z, params)))
    if not math.isfinite(ll):
        raise ValueError("INVALID_LIKELIHOOD")
    return params, ll


def _parametric_bootstrap_gof(
    family: str,
    params: Mapping[str, float],
    n: int,
    ks_obs: float,
    ad_obs: float,
    *,
    reps: int,
    seed: int,
) -> tuple[float | None, float | None, int]:
    rng = np.random.default_rng(int(seed))
    ks_ge = 0
    ad_ge = 0
    valid = 0
    for _ in range(reps):
        u = rng.uniform(1e-12, 1.0 - 1e-12, size=n)
        zb = candidate_ppf(family, u, params)
        try:
            pb, _ = _fit_mle_params(zb, family)
            ub = np.sort(candidate_cdf(family, zb, pb))
            ks_b, ad_b = _ks_ad_stats(ub)
            if math.isfinite(ks_b) and math.isfinite(ad_b):
                valid += 1
                if ks_b >= ks_obs:
                    ks_ge += 1
                if ad_b >= ad_obs:
                    ad_ge += 1
        except (ValueError, ArithmeticError):
            continue
    if valid < MIN_BOOTSTRAP_REPS // 2:
        return None, None, valid
    return float((1 + ks_ge) / (valid + 1)), float((1 + ad_ge) / (valid + 1)), valid


def _failed_candidate(family: str, parameterization: str, param_count: int, likelihood_comparable: bool, code: str, *, status: str = "FIT_FAILED") -> dict[str, Any]:
    return {
        "family": family,
        "fit_status": status,
        "failure_code": code,
        "converged": False if status == "FIT_FAILED" else None,
        "parameterization": parameterization,
        "params": None,
        "param_count": param_count,
        "unit_variance_verified": False,
        "likelihood_comparable": likelihood_comparable,
        "log_likelihood": None,
        "aic": None,
        "bic": None,
        "gof": {
            "calibration_mode": "NOT_APPLICABLE",
            "ks_stat": None,
            "ks_p": None,
            "ad_stat": None,
            "ad_p": None,
            "bootstrap_reps": 0,
            "bootstrap_seed": None,
        },
        "qq_theoretical": None,
        "tail_quantiles": None,
    }


def _fit_candidate_family_impl(
    z: np.ndarray,
    family: str,
    *,
    qq_grid: Sequence[float] = QQ_GRID_PROBS,
    gpd_tail_fraction: float = DEFAULT_GPD_TAIL_FRACTION,
    gpd_min_exceedances: int = MIN_GPD_EXCEEDANCES,
    calibrate_bootstrap: bool = False,
    bootstrap_reps: int = 0,
    bootstrap_seed: int | None = None,
) -> dict[str, Any]:
    n = len(z)
    if family == "EMPIRICAL":
        qq = [float(np.quantile(z, q, method="inverted_cdf")) for q in qq_grid]
        losses = -z
        losses_desc = np.sort(losses)[::-1]
        tails = {}
        for lvl in LEVELS:
            mass = n * (1.0 - lvl)
            k = int(math.floor(mass))
            es_z = float((losses_desc[:k].sum() + (mass - k) * losses_desc[min(k, n - 1)]) / mass)
            var_z = float(np.quantile(losses, lvl, method="inverted_cdf"))
            tails[str(lvl)] = {
                "var_z_loss": var_z,
                "es_z_loss": es_z,
                "effective_tail_mass": float(mass),
            }
        return {
            "family": "EMPIRICAL",
            "fit_status": "FIT_OK",
            "failure_code": None,
            "converged": True,
            "parameterization": "NONPARAMETRIC_TRAINING_RESIDUAL_ECDF",
            "params": {"n_residuals": n},
            "param_count": 0,
            "unit_variance_verified": False,
            "likelihood_comparable": False,
            "log_likelihood": None,
            "aic": None,
            "bic": None,
            "gof": {
                "calibration_mode": "NOT_APPLICABLE",
                "ks_stat": None,
                "ks_p": None,
                "ad_stat": None,
                "ad_p": None,
                "bootstrap_reps": 0,
                "bootstrap_seed": None,
            },
            "qq_theoretical": qq,
            "tail_quantiles": tails,
        }

    if family == "GPD_TAIL":
        spec = "POT_GPD_LEFT_TAIL_STANDARDIZED_LOSS_FLOC_0"
        if not (0.0 < gpd_tail_fraction < 0.5):
            return _failed_candidate(family, spec, 2, False, "INVALID_GPD_THRESHOLD", status="UNSUPPORTED_DOMAIN")
        losses = -z
        threshold = float(np.quantile(losses, 1.0 - gpd_tail_fraction))
        exceed = losses[losses > threshold] - threshold
        nu_exc = int(len(exceed))
        if nu_exc < int(gpd_min_exceedances):
            return _failed_candidate(family, spec, 2, False, "INSUFFICIENT_GPD_EXCEEDANCES", status="INSUFFICIENT_SAMPLE")
        try:
            xi, _loc, beta = genpareto.fit(exceed, floc=0.0)
            xi, beta = float(xi), float(beta)
            if not (math.isfinite(xi) and math.isfinite(beta) and beta > 0.0):
                raise ValueError("INVALID_GPD_PARAMETERS")
            fu = nu_exc / n
            gpd_out = gpd_tail_from_params(threshold=threshold, fu=fu, xi=xi, beta=beta)
        except (ValueError, ArithmeticError, RuntimeError):
            return _failed_candidate(family, spec, 2, False, "GPD_FIT_FAILED")
        return {
            "family": "GPD_TAIL",
            "fit_status": "FIT_OK",
            "failure_code": None,
            "converged": True,
            "parameterization": spec,
            "params": {
                "tail_fraction": float(gpd_tail_fraction),
                "threshold_z_loss": gpd_out["threshold_z_loss"],
                "exceedance_count": nu_exc,
                "exceedance_rate_fu": gpd_out["exceedance_rate_fu"],
                "shape_xi": gpd_out["shape_xi"],
                "scale_beta": gpd_out["scale_beta"],
                "finite_upper_endpoint_z_loss": gpd_out["finite_upper_endpoint_z_loss"],
            },
            "param_count": 2,
            "unit_variance_verified": False,
            "likelihood_comparable": False,
            "log_likelihood": None,
            "aic": None,
            "bic": None,
            "gof": {
                "calibration_mode": "NOT_APPLICABLE",
                "ks_stat": None,
                "ks_p": None,
                "ad_stat": None,
                "ad_p": None,
                "bootstrap_reps": 0,
                "bootstrap_seed": None,
            },
            "qq_theoretical": None,
            "tail_quantiles": gpd_out["levels"],
        }

    meta_map = {
        "NORMAL": ("STANDARD_NORMAL_ZERO_MEAN_UNIT_VAR", 0),
        "STUDENT_T": ("UNIT_VARIANCE_STUDENT_T_SCALE_SQRT_NU_MINUS_2_OVER_NU", 1),
        "SKEWED_T": ("HANSEN_1994_UNIT_VARIANCE_SKEWED_STUDENT_T", 2),
        "GED": ("UNIT_VARIANCE_GENERALIZED_ERROR_SCIPY_GENNORM", 1),
    }
    if family not in meta_map:
        raise ValueError(f"UNSUPPORTED_FAMILY:{family}")
    spec, k_params = meta_map[family]
    try:
        params, ll = _fit_mle_params(z, family)
        u_sorted = np.sort(candidate_cdf(family, z, params))
        ks_stat, ad_stat = _ks_ad_stats(u_sorted)
        qq_theo = [float(v) for v in candidate_ppf(family, np.asarray(qq_grid, dtype=float), params)]
        tails = {}
        for lvl in LEVELS:
            p = 1.0 - float(lvl)
            q_low = float(candidate_ppf(family, np.array([p]), params)[0])
            e_low = candidate_lower_tail_expectation(family, p, params)
            tails[str(lvl)] = {
                "var_z_loss": float(-q_low),
                "es_z_loss": float(-e_low),
                "left_quantile_z": q_low,
                "right_quantile_z": float(candidate_ppf(family, np.array([lvl]), params)[0]),
            }
        aic = float(2.0 * k_params - 2.0 * ll)
        bic = float(k_params * math.log(n) - 2.0 * ll)
        if calibrate_bootstrap:
            if not isinstance(bootstrap_reps, int) or bootstrap_reps < MIN_BOOTSTRAP_REPS:
                raise ValueError("INVALID_BOOTSTRAP_REPS")
            b_seed = 42 if bootstrap_seed is None else int(bootstrap_seed)
            ks_p, ad_p, valid_b = _parametric_bootstrap_gof(
                family, params, n, ks_stat, ad_stat, reps=bootstrap_reps, seed=b_seed
            )
            gof = {
                "calibration_mode": "PARAMETRIC_BOOTSTRAP_CALIBRATED" if ks_p is not None else "DESCRIPTIVE_ONLY",
                "ks_stat": float(ks_stat),
                "ks_p": ks_p,
                "ad_stat": float(ad_stat),
                "ad_p": ad_p,
                "bootstrap_reps": int(valid_b),
                "bootstrap_seed": b_seed,
            }
        else:
            gof = {
                "calibration_mode": "DESCRIPTIVE_ONLY",
                "ks_stat": float(ks_stat),
                "ks_p": None,
                "ad_stat": float(ad_stat),
                "ad_p": None,
                "bootstrap_reps": 0,
                "bootstrap_seed": None,
            }
        return {
            "family": family,
            "fit_status": "FIT_OK",
            "failure_code": None,
            "converged": True,
            "parameterization": spec,
            "params": params,
            "param_count": k_params,
            "unit_variance_verified": True,
            "likelihood_comparable": True,
            "log_likelihood": float(ll),
            "aic": aic,
            "bic": bic,
            "gof": gof,
            "qq_theoretical": qq_theo,
            "tail_quantiles": tails,
        }
    except ValueError as exc:
        code = str(exc) if str(exc) in {
            "FIT_NOT_CONVERGED",
            "INVALID_STUDENT_DF",
            "INVALID_SKEW_PARAMETER",
            "INVALID_GED_SHAPE",
            "INVALID_LIKELIHOOD",
            "INVALID_BOOTSTRAP_REPS",
        } else "FIT_FAILED"
        return _failed_candidate(family, spec, k_params, True, code)
    except (ArithmeticError, RuntimeError, np.linalg.LinAlgError):
        return _failed_candidate(family, spec, k_params, True, "NUMERICAL_FIT_ERROR")


def fit_candidate_family(
    z: np.ndarray,
    family: str,
    **kwargs: Any,
) -> dict[str, Any]:
    """Fit one bounded candidate family to training-only standardized residuals."""
    return _fit_candidate_family_impl(z, family, **kwargs)


def residual_dependence_diagnostics(
    z: np.ndarray,
    *,
    lags: Sequence[int] = DEFAULT_LAGS,
    model_df: int = 0,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Check remaining autocorrelation and ARCH effects on standardized residuals."""
    n = len(z)
    limit = min(max(lags), n // 5, n // 2 - 1) if lags else 0
    eff = [int(l) for l in sorted(set(lags)) if 1 <= l <= limit]
    if not eff or n < 20:
        return {
            "status": "INSUFFICIENT_SAMPLE",
            "lags": eff,
            "model_df": int(model_df),
            "lb_z": [],
            "lb_z_sq": [],
            "arch_lm": [],
            "iid_assumption_warning": False,
            "warning_reasons": ["INSUFFICIENT_SAMPLE_FOR_DEPENDENCE_TESTS"],
        }
    try:
        lb_raw = acorr_ljungbox(z, lags=eff, model_df=model_df, return_df=True)
        lb_sq = acorr_ljungbox(z * z, lags=eff, model_df=model_df, return_df=True)
        lb_z_rows = []
        lb_sq_rows = []
        arch_rows = []
        warnings_list: list[str] = []
        for lag in eff:
            df = lag - model_df
            s1 = float(lb_raw.loc[lag, "lb_stat"])
            p1 = float(lb_raw.loc[lag, "lb_pvalue"]) if df > 0 else None
            lb_z_rows.append({"lag": lag, "df": df, "statistic": s1 if math.isfinite(s1) else None, "p_value": p1 if (p1 is not None and math.isfinite(p1)) else None})
            if p1 is not None and math.isfinite(p1) and p1 < alpha:
                warnings_list.append(f"LB_Z_LAG_{lag}_P_LT_{alpha}")

            s2 = float(lb_sq.loc[lag, "lb_stat"])
            p2 = float(lb_sq.loc[lag, "lb_pvalue"]) if df > 0 else None
            lb_sq_rows.append({"lag": lag, "df": df, "statistic": s2 if math.isfinite(s2) else None, "p_value": p2 if (p2 is not None and math.isfinite(p2)) else None})
            if p2 is not None and math.isfinite(p2) and p2 < alpha:
                warnings_list.append(f"LB_ZSQ_LAG_{lag}_P_LT_{alpha}")

            a_stat, a_p, _, _ = het_arch(z, nlags=lag, ddof=0)
            arch_rows.append({
                "lag": lag,
                "statistic": float(a_stat) if math.isfinite(a_stat) else None,
                "p_value": float(a_p) if math.isfinite(a_p) else None,
            })
            if math.isfinite(a_p) and a_p < alpha:
                warnings_list.append(f"ARCH_LM_LAG_{lag}_P_LT_{alpha}")

        return {
            "status": "RESEARCH_ONLY",
            "lags": eff,
            "model_df": int(model_df),
            "lb_z": lb_z_rows,
            "lb_z_sq": lb_sq_rows,
            "arch_lm": arch_rows,
            "iid_assumption_warning": bool(warnings_list),
            "warning_reasons": warnings_list,
        }
    except (ValueError, FloatingPointError, np.linalg.LinAlgError):
        return {
            "status": "DIAGNOSTIC_FAILED",
            "lags": eff,
            "model_df": int(model_df),
            "lb_z": [],
            "lb_z_sq": [],
            "arch_lm": [],
            "iid_assumption_warning": True,
            "warning_reasons": ["DEPENDENCE_TEST_FAILED"],
        }


def diagnose_innovations(
    residuals: Sequence[float] | np.ndarray,
    *,
    as_of: str,
    train_start: str,
    train_end: str,
    n_raw: int,
    source_identity: Mapping[str, Any],
    conditional_spec: Mapping[str, Any],
    candidates: Sequence[str] = DEFAULT_CANDIDATES,
    n_missing_excluded: int = 0,
    lags: Sequence[int] = DEFAULT_LAGS,
    model_df: int = 0,
    gpd_tail_fraction: float = DEFAULT_GPD_TAIL_FRACTION,
    gpd_min_exceedances: int = MIN_GPD_EXCEEDANCES,
    calibrate_bootstrap: bool = False,
    bootstrap_reps: int = 0,
    bootstrap_seed: int | None = None,
) -> dict[str, Any]:
    """Run training-only standardized innovation fit & residual diagnostics."""
    for d_str in (as_of, train_start, train_end):
        if not isinstance(d_str, str) or not _DATE_RE.fullmatch(d_str):
            raise ValueError("INVALID_DATE_FORMAT")
    if train_start > train_end or train_end > as_of:
        raise ValueError("INVALID_TRAIN_WINDOW_ORDER")
    if not candidates or len(set(candidates)) != len(candidates) or any(c not in ALL_FAMILIES for c in candidates):
        raise ValueError("INVALID_CANDIDATE_FAMILIES")

    raw_list = list(residuals)
    arr = np.asarray(raw_list, dtype=float)
    nonfinite = bool(arr.ndim != 1 or not np.isfinite(arr).all())
    src_in = dict(source_identity)
    if not _CURR_RE.fullmatch(str(src_in.get("currency", ""))):
        raise ValueError("INVALID_CURRENCY")
    input_hash = _digest({
        "as_of": as_of,
        "train_start": train_start,
        "train_end": train_end,
        "residuals": [None if not math.isfinite(float(x)) else float(x) for x in raw_list] if arr.ndim == 1 else [],
        "series_id": src_in.get("series_id"),
    })
    src_norm = {
        "series_id": str(src_in["series_id"]),
        "frequency": str(src_in["frequency"]),
        "currency": str(src_in["currency"]),
        "return_basis": str(src_in["return_basis"]),
        "input_sha256": str(src_in.get("input_sha256") or input_hash),
        "pit_certified": bool(src_in.get("pit_certified", False)),
    }
    cond_norm = {
        "mean_model": str(conditional_spec["mean_model"]),
        "variance_model": str(conditional_spec["variance_model"]),
        "burn_in": int(conditional_spec["burn_in"]),
        "variance_params": dict(conditional_spec.get("variance_params") or {}),
    }
    base = {
        "schema_version": SCHEMA_VERSION,
        "status": "BLOCKED",
        "research_only": True,
        "execution_permission": False,
        "trade_signal_enabled": False,
        "promotion_authorized": False,
        "as_of": as_of,
        "source_identity": src_norm,
        "conditional_spec": cond_norm,
        "sample": {
            "train_start": train_start,
            "train_end": train_end,
            "n_raw": int(n_raw),
            "n_residuals": int(len(arr)) if arr.ndim == 1 else 0,
            "n_missing_excluded": int(n_missing_excluded),
        },
        "moments": None,
        "residual_dependence": {
            "status": "INSUFFICIENT_SAMPLE",
            "lags": [],
            "model_df": int(model_df),
            "lb_z": [],
            "lb_z_sq": [],
            "arch_lm": [],
            "iid_assumption_warning": False,
            "warning_reasons": [],
        },
        "qq_grid_probs": list(QQ_GRID_PROBS),
        "empirical_qq": None,
        "reason": None,
        "candidates": {},
    }

    if nonfinite:
        base["reason"] = "NONFINITE_INPUT"
        return base
    if len(arr) < MIN_DIAGNOSTIC_OBS:
        base["reason"] = "INSUFFICIENT_SAMPLE"
        return base
    sd = float(np.std(arr, ddof=1))
    if not math.isfinite(sd) or sd <= 1e-12:
        base["reason"] = "ZERO_VARIANCE"
        return base

    mean = float(np.mean(arr))
    centered = arr - mean
    m2 = float(np.mean(centered ** 2))
    skew = float(np.mean(centered ** 3) / (m2 ** 1.5)) if m2 > 0.0 else None
    ex_kurt = float(np.mean(centered ** 4) / (m2 ** 2) - 3.0) if m2 > 0.0 else None
    base["moments"] = {
        "mean": mean,
        "sd": sd,
        "skewness": skew,
        "excess_kurtosis": ex_kurt,
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
    }
    base["residual_dependence"] = residual_dependence_diagnostics(arr, lags=lags, model_df=model_df)
    base["empirical_qq"] = [float(np.quantile(arr, q, method="inverted_cdf")) for q in QQ_GRID_PROBS]

    cand_out: dict[str, Any] = {}
    for idx, fam in enumerate(candidates):
        b_seed = None if bootstrap_seed is None else int(bootstrap_seed) + idx * 1009
        cand_out[fam] = fit_candidate_family(
            arr,
            fam,
            qq_grid=QQ_GRID_PROBS,
            gpd_tail_fraction=gpd_tail_fraction,
            gpd_min_exceedances=gpd_min_exceedances,
            calibrate_bootstrap=calibrate_bootstrap,
            bootstrap_reps=bootstrap_reps,
            bootstrap_seed=b_seed,
        )
    base["candidates"] = cand_out
    all_ok = all(v["fit_status"] == "FIT_OK" for v in cand_out.values())
    any_ok = any(v["fit_status"] == "FIT_OK" for v in cand_out.values())
    base["status"] = "RESEARCH_ONLY" if all_ok else ("PARTIAL_RESEARCH" if any_ok else "BLOCKED")
    if not all_ok:
        base["reason"] = "PARTIAL_CANDIDATE_FAILURES" if any_ok else "ALL_CANDIDATES_FAILED"
    return base
