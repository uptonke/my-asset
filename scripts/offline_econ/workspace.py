"""Small read-only projection for the private ECON detail, never the public bundle."""

import numpy as np
import pandas as pd

from . import (
    diagnose_dependence,
    fit_factor_gmm,
    fit_two_pass,
    fit_var,
    fit_vecm,
    impulse_response,
    johansen_rank,
    test_stationarity,
)
from .econometrics_offline import require

KEYS = ["global_equity", "taiwan_equity", "gold", "crypto", "cash"]
PAIR = KEYS[:2]


def compact(result, *fields):
    return {k: result[k] for k in ("status", "reason", *fields) if k in result}


def project(panel):
    out = {
        "version": 1,
        "status": "UNAVAILABLE",
        "research_only": True,
        "execution_permission": False,
    }
    if (
        panel.get("research_only") is not True
        or panel.get("execution_permission") is not False
    ):
        return out
    dates = panel["timestamps"][-104:]
    if len(dates) < 52:
        return out
    grid = pd.DatetimeIndex(dates)
    require(
        grid.equals(pd.date_range(grid[0], periods=len(grid), freq="W-SAT")), "GRID"
    )
    columns = panel["columns"]
    data = pd.DataFrame(panel["rows"], columns=columns)
    data = data[data.timestamp.isin(dates)]

    def matrix(field):
        df = data.pivot(index="timestamp", columns="asset_id", values=field)
        df = df.reindex(index=dates, columns=["benchmark:" + k for k in KEYS]).astype(
            float
        )
        df.index = grid
        df.columns = KEYS
        return df

    returns = matrix("twd_total_return_proxy")
    prices = matrix("adjusted_price")[PAIR] * matrix("fx_rate")[PAIR]
    levels = np.log(prices.where(prices > 0))
    excess = returns.sub(returns.cash, axis=0)
    assets = excess[KEYS[1:4]]
    market = excess.global_equity
    pair = returns[PAIR]
    series = []
    for key in PAIR:
        series.append(
            {
                "tests": compact(
                    test_stationarity(pair[key]), "adf", "kpss", "decision"
                ),
                "dependence": [
                    compact(
                        diagnose_dependence(pair[key], kind=kind),
                        "acf",
                        "pacf",
                        "ljung_box",
                    )
                    for kind in ("returns", "squared_returns")
                ],
            }
        )
    vec = fit_vecm(levels, deterministic="co")
    baseline = johansen_rank(levels)
    return {
        **out,
        "status": "OK",
        "start": dates[0],
        "end": dates[-1],
        "n": len(grid),
        "gmm": compact(
            fit_factor_gmm(assets, market),
            "premium",
            "premium_se",
            "j",
            "df",
            "p_value",
            "pricing_error",
        ),
        "two_pass": [
            compact(
                fit_two_pass(assets, market, intercept=i),
                "premium",
                "raw_se",
                "se",
                "raw_t",
                "t_stat",
                "c",
            )
            for i in (False, True)
        ],
        "series": series,
        "var": compact(fit_var(pair), "stable", "lag", "whiteness", "coefs"),
        "baseline": compact(baseline, "rank", "lag"),
        "vecm": compact(
            vec, "deterministic", "lag", "trace", "max_eigen", "rank", "alpha", "beta", "warnings"
        ),
        "irf": compact(
            impulse_response(pair, order=PAIR),
            "orthogonal",
            "intervals",
            "valid",
            "unstable",
            "failed",
        ),
    }
