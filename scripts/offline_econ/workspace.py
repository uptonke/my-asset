"""Small read-only projection for the private ECON detail, never the public bundle."""

import numpy as np
import pandas as pd
from performance_calendar import benchmark_calendar, required_session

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


def global_alignment(assets, frame, grid):
    key = "benchmark:global_equity"
    asset = next((a for a in assets if a["asset_id"] == key), None)
    if not asset or asset["currency"] != "USD":
        return {"status": "UNAVAILABLE"}
    symbol = asset["ticker"]
    calendar = benchmark_calendar(
        {"proxies": {"global_equity": symbol}}, "global_equity"
    )
    if calendar != "XNYS":
        return {"status": "UNAVAILABLE"}
    dates = grid.insert(0, grid[0] - pd.Timedelta(days=7))
    rows = (
        frame.loc[frame.asset_id == key]
        .set_index("timestamp")
        .reindex(dates.strftime("%Y-%m-%d"))
    )
    rows.index = dates
    cutoff = dates - pd.Timedelta(days=1)
    try:
        expected = pd.DatetimeIndex([required_session(calendar, day) for day in cutoff])
    except ValueError:
        return {"status": "UNAVAILABLE"}
    price_date = pd.to_datetime(rows.price_date, errors="coerce")
    fx_date = pd.to_datetime(rows.fx_date, errors="coerce")
    age = (cutoff - fx_date).dt.days
    price = rows.adjusted_price.astype(float)
    fx = rows.fx_rate.astype(float)
    valid = (price_date == expected) & age.between(0, 4) & (price > 0) & (fx > 0)
    twd = (price * fx).pct_change(fill_method=None)
    matches = np.isclose(
        twd, rows.twd_total_return_proxy.astype(float), rtol=1e-10, atol=1e-12
    )
    checked = (valid & valid.shift(fill_value=False) & matches).iloc[1:]
    result = {
        "symbol": symbol,
        "verified": int(checked.sum()),
        "status": "OK" if checked.all() else "CHECK",
        "holiday_sessions": int(((expected < cutoff) & valid).sum()),
        "different_dates": int(((price_date != fx_date) & valid).sum()),
        "marks": len(dates),
        "issues": checked.index[~checked].strftime("%Y-%m-%d").tolist(),
    }
    if checked.all():
        for name, values in (("usd", price), ("fx", fx), ("twd", price * fx)):
            diagnostics = diagnose_dependence(
                values.pct_change(fill_method=None).iloc[1:], lags=[1, 4]
            )
            result[name + "_acf"] = [
                r["coefficient"] for r in diagnostics.get("acf", [])
            ]
    return result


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
    alignment = global_alignment(panel.get("assets", []), data, grid)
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
                "pricing_error",
                "raw_se",
                "se",
                "raw_t",
                "t_stat",
                "c",
            )
            for i in (False, True)
        ],
        "series": series,
        "global_alignment": alignment,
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
