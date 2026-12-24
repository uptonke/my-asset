"""Offline series and fitted-residual diagnostics, separate from frozen outputs."""

import warnings

import numpy as np
from econometrics_diagnostics import DEFAULT_LAGS, holm
from scipy.stats import norm
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import acf, adfuller, kpss, pacf

from offline_econ.econometrics_offline import integer, require, research, sample


def _series(data):
    x = sample(data)
    require(x.shape[1] == 1, "EXPECTED_ONE_SERIES")
    return x[:, 0]


@research
def diagnose_dependence(data, *, kind="returns", lags=DEFAULT_LAGS, model_df=0):
    """Pass unsquared values, including for the two squared modes."""
    x = _series(data)
    require(
        kind in ("returns", "squared_returns", "residual", "squared_residual"),
        "INVALID_KIND",
    )
    if kind.startswith("squared"):
        x = x * x
    n = len(x)
    require(
        np.ptp(x) > 0 and len(lags) > 0 and len(set(lags)) == len(lags),
        "INVALID_SERIES_OR_LAGS",
    )
    integer(model_df, 0, n - 1)
    for h in lags:
        integer(h, 1, n // 2 - 1)
    a, ci = acf(
        x, adjusted=False, fft=False, nlags=max(lags), alpha=0.05, bartlett_confint=True
    )
    p = pacf(x, nlags=max(lags), method="ywm")
    lb = acorr_ljungbox(x, lags=list(lags), model_df=model_df, return_df=True)

    def rows(arr):
        return holm(
            [
                {
                    "lag": h,
                    "coefficient": arr[h],
                    "p_value": 2 * norm.sf(abs(arr[h]) * np.sqrt(n)),
                }
                for h in lags
            ]
        )

    ac = rows(a)
    for row in ac:
        h = row["lag"]
        row["bartlett_ci"] = ci[h]
        row["bartlett_band"] = ci[h] - a[h]
    tests = holm(
        [
            {
                "lag": h,
                "df": h - model_df,
                "statistic": lb.loc[h, "lb_stat"],
                "p_value": lb.loc[h, "lb_pvalue"] if h > model_df else None,
            }
            for h in lags
        ]
    )
    return {
        "acf": ac,
        "pacf": rows(p),
        "ljung_box": tests,
        "warnings": ["White-noise normal p-values, Holm within each family."],
    }


@research
def test_stationarity(data, *, deterministic="c", adf_lag="AIC", kpss_lag="auto"):
    x = _series(data)
    n = len(x)
    require(n >= 10 and deterministic in ("c", "ct"), "INVALID_SAMPLE_OR_TREND")
    auto = adf_lag in ("AIC", "BIC")
    cap = n // 2 - len(deterministic) - 1
    lag = min(12, n // 4, cap) if auto else integer(adf_lag, 0, cap)
    if kpss_lag != "auto":
        integer(kpss_lag, 0, n - 1)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        a = adfuller(
            x, maxlag=lag, regression=deterministic, autolag=adf_lag if auto else None
        )
        k = kpss(x, regression=deterministic, nlags=kpss_lag)
    decision = {
        (True, False): "STATIONARY",
        (False, True): "NONSTATIONARY",
        (True, True): "CONFLICT",
        (False, False): "INCONCLUSIVE",
    }
    return {
        "adf": {
            "statistic": a[0],
            "p_value": a[1],
            "lag": a[2],
            "effective_sample": a[3],
            "critical_values": a[4],
        },
        "kpss": {
            "statistic": k[0],
            "p_value": k[1],
            "lag": k[2],
            "effective_sample": n,
            "critical_values": k[3],
            "table_bound": k[1] in (0.01, 0.1),
        },
        "decision": decision[a[1] < 0.05, k[1] < 0.05],
        "warnings": [str(w.message).strip() for w in caught],
    }


test_stationarity.__test__ = False
