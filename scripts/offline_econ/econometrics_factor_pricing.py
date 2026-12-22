"""Fixed-exposure, balanced-panel pricing of decimal excess returns."""

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import chi2

from offline_econ.econometrics_offline import full, integer, require, research, sample


def _ols(returns, factors, unit):
    r, f = sample(returns), sample(factors)
    require(
        unit == "decimal"
        and all(x.attrs.get("unit", unit) == unit for x in (returns, factors)),
        "EXPECTED_DECIMALS",
    )
    t, k = f.shape
    require(t > k + 1 and r.shape[1] >= k, "UNDERIDENTIFIED")
    x = full(np.column_stack((np.ones(t), f)))
    coef = np.linalg.lstsq(x, r, rcond=None)[0]
    return r, f, coef[0], full(coef[1:].T)


def _cov(x):
    return np.atleast_2d(np.cov(x.T, ddof=1))


def _shanken(p, f, intercept):
    t, k = f.shape
    require(
        type(intercept) is bool and p.shape[1] == k + intercept and t > k,
        "INVALID_DIMENSIONS",
    )
    sf = full(_cov(f))
    mean = p.mean(0)
    slopes = mean[int(intercept) :]
    c = slopes @ np.linalg.solve(sf, slopes)
    base = _cov(p)
    corrected = ((1 + c) * base - c * np.pad(sf, ((int(intercept), 0),) * 2)) / t
    require(
        np.linalg.eigvalsh(corrected).min() >= -1e-14, "INVALID_CORRECTED_COVARIANCE"
    )

    def stats(cov):
        se = np.sqrt(np.maximum(0, np.diag(cov)))
        return se, [v / s if s else None for v, s in zip(mean, se)]

    se, ts = stats(corrected)
    raw_se, raw_t = stats(base / t)
    return {
        "premium": mean,
        "c": c,
        "cov": corrected,
        "se": se,
        "t_stat": ts,
        "raw_cov": base / t,
        "raw_se": raw_se,
        "raw_t": raw_t,
        "warnings": [
            "Fixed betas, classical non-overlapping observations. No serial correction."
        ],
    }


@research
def shanken_covariance(premiums, factors, *, intercept=False):
    """First premium column is the intercept when requested."""
    return _shanken(sample(premiums), sample(factors), intercept)


@research
def fit_two_pass(returns, factors, *, intercept=False, unit="decimal"):
    r, f, alpha, beta = _ols(returns, factors, unit)
    design = np.column_stack((np.ones(len(beta)), beta)) if intercept else beta
    require(len(beta) >= design.shape[1], "UNDERIDENTIFIED")
    p = np.linalg.lstsq(full(design), r.T, rcond=None)[0].T
    return dict(
        alpha=alpha,
        beta=beta,
        period_premiums=p,
        pricing_error=r.mean(0) - design @ p.mean(0),
        **_shanken(p, f, intercept),
    )


@research
def fit_factor_gmm(returns, factors, *, hac_lag=4, unit="decimal"):
    """Restricted intercept alpha=B delta. Stack asset-major [e, e*f], then f-mu."""
    r, f, _, b = _ols(returns, factors, unit)
    t, k = f.shape
    n = r.shape[1]
    q = n * (1 + k) + k
    require(t > q, "INSUFFICIENT_DATA")
    integer(hac_lag, 0, t - 1)
    mu = f.mean(0)
    z = np.column_stack((np.ones(t), f))

    def unpack(theta):
        return theta[: -2 * k].reshape(n, k), theta[-2 * k : -k], theta[-k:]

    def moments(theta):
        beta, delta, m = unpack(theta)
        e = r - (f + delta) @ beta.T
        return np.column_stack(((e[:, :, None] * z[:, None, :]).reshape(t, -1), f - m))

    # Exact derivative of mean moments avoids scale-dependent numerical differencing.
    def derivative(theta):
        beta, delta, _ = unpack(theta)
        d = np.zeros((q, len(theta)))
        d[:-k, : -2 * k] = -np.kron(np.eye(n), z.T @ (f + delta) / t)
        d[:-k, -2 * k : -k] = -np.kron(beta, z.mean(0)[:, None])
        d[-k:, -k:] = -np.eye(k)
        return full(d)

    def solve(start, L):
        res = least_squares(
            lambda x: L @ moments(x).mean(0),
            start,
            jac=lambda x: L @ derivative(x),
            x_scale="jac",
            gtol=1e-14,
            ftol=1e-13,
            xtol=1e-13,
            max_nfev=2000,
        )
        require(res.success, "NOT_CONVERGED")
        return res

    start = np.r_[b.ravel(), np.linalg.lstsq(b, r.mean(0), rcond=None)[0] - mu, mu]
    first = solve(start, np.eye(q))
    m = moments(first.x)
    # Uncentered Bartlett long-run second moment, denominator T at every lag.
    s = m.T @ m / t
    for h in range(1, hac_lag + 1):
        cross = m[h:].T @ m[:-h] / t
        s += (1 - h / (hac_lag + 1)) * (cross + cross.T)
    L = np.linalg.solve(np.linalg.cholesky(full(s)), np.eye(q))
    second = solve(first.x, L)
    beta, delta, mean = unpack(second.x)
    d = second.jac
    cov = np.linalg.inv(full(d.T @ d)) / t
    # Delta method for the premium delta+mu and restricted intercepts.
    transform = np.zeros((n + k, len(start)))
    transform[:n, : -2 * k] = np.kron(np.eye(n), delta)
    transform[:n, -2 * k : -k] = beta
    transform[n:, -2 * k :] = np.tile(np.eye(k), 2)
    se = np.sqrt(np.diag(transform @ cov @ transform.T))
    df = q - len(start)
    j = 2 * t * second.cost
    return {
        "alpha": beta @ delta,
        "beta": beta,
        "premium": mean + delta,
        "pricing_error": r.mean(0) - beta @ (mean + delta),
        "parameters": second.x,
        "cov": cov,
        "se": np.sqrt(np.diag(cov)),
        "alpha_se": se[:n],
        "premium_se": se[n:],
        "weight": L.T @ L,
        "steps": 2,
        "evaluations": [first.nfev, second.nfev],
        "converged": True,
        "j": j,
        "df": df,
        "p_value": chi2.sf(j, df) if df else None,
    }
