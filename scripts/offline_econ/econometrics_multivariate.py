"""Offline VAR, recursive responses and cointegration."""

import numpy as np
import pandas as pd
from statsmodels.tsa.api import VAR
from statsmodels.tsa.coint_tables import c_sja, c_sjt
from statsmodels.tsa.vector_ar.vecm import VECM

from offline_econ.econometrics_diagnostics_extended import test_stationarity
from offline_econ.econometrics_offline import full, integer, require, research, sample


def _select(data, lag, trend):
    require(isinstance(data, pd.DataFrame), "EXPECTED_FRAME")
    x = sample(data)
    n, k = x.shape
    require(k >= 2 and n >= 12, "INSUFFICIENT_DATA")
    full(x - x.mean(0))
    limit = (n - k - int(trend == "c")) // (k + 1)
    require(limit >= 1, "INSUFFICIENT_DATA")
    model = VAR(x)
    if isinstance(lag, str):
        require(lag in ("aic", "bic", "hqic"), "INVALID_CRITERION")
        top = min(12, limit)
        # All candidate likelihoods use exactly the same observation dates.
        scores = [
            getattr(VAR(x[top - p :]).fit(p, trend=trend), lag)
            for p in range(1, top + 1)
        ]
        require(np.isfinite(scores).all(), "INVALID_CRITERION_SCORE")
        lag = int(np.argmin(scores)) + 1
    else:
        integer(lag, 1, limit)
    return model.fit(lag, trend=trend)


def _stable(model):
    return bool(np.all(np.abs(model.roots) > 1))


def _white(model):
    h = min(model.nobs - 1, max(model.k_ar + 1, 10))
    result = model.test_whiteness(nlags=h)
    return {"lag": h, "statistic": result.test_statistic, "p_value": result.pvalue}


@research
def fit_var(data, *, lag="bic"):
    m = _select(data, lag, "c")
    return {
        "lag": m.k_ar,
        "intercept": m.intercept,
        "coefs": m.coefs,
        "sigma": m.sigma_u,
        "roots_abs": np.abs(m.roots),
        "stable": _stable(m),
        "whiteness": _white(m),
    }


@research
def impulse_response(data, *, order, lag="bic", horizon=20, draws=1000, seed=42):
    """All axes follow order. Residual bootstrap conditions on first p rows."""
    require(
        isinstance(data, pd.DataFrame)
        and len(order) == len(data.columns)
        and set(order) == set(data.columns),
        "INVALID_ORDER",
    )
    integer(horizon, 0, 10000)
    integer(draws, 1, 100000)
    x = data.loc[:, list(order)]
    m = _select(x, lag, "c")
    require(_stable(m), "UNSTABLE_VAR")
    p = m.k_ar

    def irf(fit):
        return np.stack([fit.ma_rep(horizon), fit.orth_ma_rep(horizon)])

    point = irf(m)
    rng = np.random.default_rng(seed)
    residual = m.resid - m.resid.mean(0)
    sim = x.to_numpy(dtype=float, copy=True)
    valid = []
    failed = unstable = 0
    for _ in range(draws):
        try:
            shocks = residual[rng.integers(m.nobs, size=m.nobs)]
            for t in range(p, len(sim)):
                sim[t] = (
                    m.intercept
                    + shocks[t - p]
                    + np.einsum("ijk,ik->j", m.coefs, sim[t - p : t][::-1])
                )
            fit = VAR(sim).fit(p)
            if not _stable(fit):
                unstable += 1
                continue
            response = irf(fit)
            require(np.isfinite(response).all(), "INVALID_RESPONSE")
            valid.append(response)
        except (ValueError, np.linalg.LinAlgError, ArithmeticError):
            failed += 1
    out = {
        "lag": p,
        "order": list(order),
        "ordinary": point[0],
        "orthogonal": point[1],
        "valid": len(valid),
        "failed": failed,
        "unstable": unstable,
        "intervals": None,
    }
    if len(valid) >= 0.95 * draws:
        low, high = np.percentile(valid, [2.5, 97.5], axis=0)
        out["intervals"] = {
            name: {"low": low[i], "high": high[i]}
            for i, name in enumerate(("ordinary", "orthogonal"))
        }
    else:
        out["warnings"] = ["Below 95% valid draws. Intervals withheld."]
    return out


def _rank(data, lag, deterministic):
    require(deterministic in ("n", "co"), "INVALID_DETERMINISTIC")
    constant = deterministic == "co"
    p = _select(data, lag, "c" if constant else "n").k_ar
    x = sample(data)
    k = x.shape[1]
    require(k <= 12, "NO_CRITICAL_VALUES")
    dx = np.diff(x, axis=0)
    # Residualize both delta y_t and y_(t-1) on the same lagged differences.
    # Explicit alignment also handles p=1 (no short-run regressors).
    levels = x[p - 1 : -1]
    changes = dx[p - 1 :]
    regressors = [dx[p - 1 - i : -i] for i in range(1, p)]
    if constant:
        regressors.append(np.ones((len(changes), 1)))
    if regressors:
        z = np.hstack(regressors)
        q = np.linalg.qr(full(z))[0]
        changes = changes - q @ (q.T @ changes)
        levels = levels - q @ (q.T @ levels)
    cross = np.linalg.qr(full(levels))[0].T @ np.linalg.qr(full(changes))[0]
    eig = np.linalg.svd(cross, compute_uv=False) ** 2
    require(np.max(eig) < 1, "DEGENERATE_SYSTEM")
    maximum = -len(levels) * np.log1p(-eig)
    trace = maximum[::-1].cumsum()[::-1]

    def test(stat, table):
        cv = np.array([table(k - i, 0 if constant else -1) for i in range(k)])
        rank = next((i for i in range(k) if stat[i] <= cv[i, 1]), k)
        return {"statistic": stat, "critical_values": cv, "rank": rank}

    tr = test(trace, c_sjt)
    mx = test(maximum, c_sja)
    notes = (
        [] if tr["rank"] == mx["rank"] else ["Trace and max-eigenvalue ranks disagree."]
    )
    diagnostics = []
    for col in data:
        level = data[col]
        diff = level.diff().iloc[1:]
        checks = [
            test_stationarity(s, deterministic=d)
            for s, d in ((level, "c"), (level, "ct"), (diff, "c"))
        ]
        diagnostics.append(
            {"column": str(col), "level": checks[:2], "difference": checks[2]}
        )
        if any(
            c.get("decision") != want
            for c, want in zip(checks, ["NONSTATIONARY", "NONSTATIONARY", "STATIONARY"])
        ):
            notes.append(f"{col}: I(1) evidence is incomplete or conflicting.")
    return {
        "lag": p,
        "deterministic": deterministic,
        "rank": tr["rank"],
        "eigenvalues": eig,
        "trace": tr,
        "max_eigen": mx,
        "stationarity": diagnostics,
        "warnings": notes,
    }


@research
def johansen_rank(data, *, lag="bic", deterministic="n"):
    return _rank(data, lag, deterministic)


@research
def fit_vecm(data, *, lag="bic", deterministic="n"):
    out = _rank(data, lag, deterministic)
    rank = out["rank"]
    if rank in (0, data.shape[1]):
        return dict(
            **out,
            status="UNAVAILABLE",
            reason="USE_DIFFERENCED_VAR" if not rank else "USE_LEVEL_VAR",
        )
    fit = VECM(
        sample(data), k_ar_diff=out["lag"] - 1, coint_rank=rank, deterministic=deterministic
    ).fit()
    return dict(
        **out, alpha=fit.alpha, beta=fit.beta, gamma=fit.gamma, whiteness=_white(fit)
    )
