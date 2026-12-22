"""Boundary for standalone, regular-grid research estimators."""

import json
from functools import wraps
from inspect import signature

import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import InfeasibleTestError


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, "INVALID_INTEGER")
    return value


def full(x):
    require(np.linalg.matrix_rank(x) == min(x.shape), "SINGULAR")
    return x


def sample(obj):
    require(isinstance(obj, (pd.Series, pd.DataFrame)), "EXPECTED_INDEXED_DATA")
    df = obj.to_frame() if isinstance(obj, pd.Series) else obj
    idx = df.index
    require(len(idx) >= 3 and df.shape[1] > 0, "INSUFFICIENT_DATA")
    require(
        idx.is_unique and idx.is_monotonic_increasing and df.columns.is_unique,
        "INVALID_LABELS",
    )
    if isinstance(idx, pd.DatetimeIndex):
        require(
            idx.freq is not None or idx.inferred_freq is not None, "IRREGULAR_DATES"
        )
    elif isinstance(idx, pd.PeriodIndex):
        require(
            idx.equals(pd.period_range(idx[0], periods=len(idx), freq=idx.freq)),
            "IRREGULAR_DATES",
        )
    else:
        require(
            pd.api.types.is_integer_dtype(idx) and np.all(np.diff(idx) == 1),
            "IRREGULAR_DATES",
        )
    require(all(d.kind in "iuf" for d in df.dtypes), "NON_NUMERIC")
    x = df.to_numpy(dtype=float)
    require(np.isfinite(x).all(), "MISSING_OR_NONFINITE")
    require((np.ptp(x, axis=0) > 0).all(), "CONSTANT")
    return x


def native(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    raise TypeError("UNSERIALIZABLE")


def research(fn):
    sig = signature(fn)

    @wraps(fn)
    def run(*args, **kwargs):
        bound = sig.bind(*args, **kwargs)
        bound.apply_defaults()
        out = {
            "method": fn.__name__,
            "version": 1,
            "research_only": True,
            "status": "UNAVAILABLE",
        }
        try:
            settings = {}
            sources = {}
            index = None
            for name, value in bound.arguments.items():
                if isinstance(value, (pd.DataFrame, pd.Series)):
                    sample(value)
                    if index is None:
                        index = value.index
                    require(index.equals(value.index), "MISALIGNED")
                    sources[name] = {
                        "source": str(value.attrs.get("source", "caller")),
                        "columns": list(map(str, value.columns))
                        if value.ndim == 2
                        else [str(value.name)],
                    }
                else:
                    settings[name] = value
            require(index is not None, "EXPECTED_INDEXED_DATA")
            out.update(
                settings=settings,
                sources=sources,
                n=len(index),
                start=str(index[0]),
                end=str(index[-1]),
            )
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                result = fn(*args, **kwargs)
            return json.loads(
                json.dumps(
                    {**out, "status": "OK", "warnings": [], **result},
                    default=native,
                    allow_nan=False,
                )
            )
        except (
            ValueError,
            TypeError,
            np.linalg.LinAlgError,
            ArithmeticError,
            InfeasibleTestError,
        ) as exc:
            out.pop("settings", None)
            return {**out, "reason": str(exc)}

    return run
