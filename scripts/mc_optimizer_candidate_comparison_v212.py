"""MC OPT 2.1.2–2.1.4: descriptive comparisons on verified v211 scenarios.

All quantities are fractions; positive ES delta means larger loss.
No probabilities across models, no allocation recommendation, no OOS claim.
"""
import math

VERSION = "MC OPT 2.1.2–2.1.4"
MODELS = ("NORMAL_SHRINK", "STUDENT_T_SHRINK", "JUMP_STRESS")
METRICS = ("median_return", "var95_loss", "es95_loss", "loss_probability", "p95_max_drawdown")


def finite(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError("INVALID_COMPARISON_METRIC")
    return float(value)


def frontier(points):
    """All dimensions minimized; ties at 10 decimal places remain tied."""
    vectors = {k: tuple(round(finite(x), 10) for x in v) for k, v in points.items()}
    if not vectors or len({len(v) for v in vectors.values()}) != 1:
        raise ValueError("INVALID_FRONTIER")
    return {
        k: [j for j, y in vectors.items() if j != k
            and all(b <= a for a, b in zip(x, y))
            and any(b < a for a, b in zip(x, y))]
        for k, x in vectors.items()
    }


def build(rows):
    # IDs are defined by v211, not inferred from row ordering.
    from mc_optimizer_turnover_v210 import NAMES, PENALTIES
    expected = {"CURRENT"} | {name + ":" + str(p) for name in NAMES for p in PENALTIES}
    by_id = {r["id"]: r for r in rows}
    if len(rows) != 9 or set(by_id) != expected:
        raise ValueError("INVALID_CANDIDATE_SET")
    base = by_id["CURRENT"]
    per_model = {m: {} for m in MODELS}
    robust_points = {}
    summaries = []
    for r in rows:
        key = r["id"]
        vol = finite(r["annualized_volatility"])
        turn = finite(r["turnover_oneway"])
        fee = finite(r["fee_fraction"])
        if vol < 0 or not 0 <= turn <= .10 + 1e-10 or not 0 <= fee < 1:
            raise ValueError("INVALID_COMPARISON_METRIC")
        if set(r["risk"]) != set(MODELS):
            raise ValueError("INVALID_COMPARISON_MODELS")
        model_rows = {}
        robust_vector = [turn, vol]
        for m in MODELS:
            v = {k: finite(r["risk"][m][k]) for k in METRICS}
            b = {k: finite(base["risk"][m][k]) for k in METRICS}
            if v["es95_loss"] < v["var95_loss"] - 1e-10 or not 0 <= v["loss_probability"] <= 1 or not 0 <= v["p95_max_drawdown"] <= 1:
                raise ValueError("INVALID_COMPARISON_METRIC")
            model_rows[m] = {**v, "delta_vs_current": {k: v[k] - b[k] for k in METRICS}}
            # Median is net of the one-off fee. Do not deduct fees twice.
            per_model[m][key] = (-v["median_return"], v["es95_loss"], turn, vol)
            robust_vector.extend((-v["median_return"], v["es95_loss"]))
        robust_points[key] = robust_vector
        worst_es = max(v["es95_loss"] for v in model_rows.values())
        lowest_median = min(v["median_return"] for v in model_rows.values())
        summaries.append({
            "id": key, "annualized_volatility": vol, "turnover_oneway": turn, "fee_fraction": fee,
            "volatility_delta_vs_current": vol - finite(base["annualized_volatility"]),
            "models": model_rows, "worst_es95_loss": worst_es,
            "worst_es_models": [m for m in MODELS if model_rows[m]["es95_loss"] == worst_es],
            "lowest_median_return": lowest_median,
            "lowest_median_models": [m for m in MODELS if model_rows[m]["median_return"] == lowest_median],
            "es95_improved_model_count": sum(v["delta_vs_current"]["es95_loss"] < -1e-10 for v in model_rows.values()),
            "median_improved_model_count": sum(v["delta_vs_current"]["median_return"] > 1e-10 for v in model_rows.values()),
        })
    fronts = {m: frontier(points) for m, points in per_model.items()}
    fronts["ALL_MODELS"] = frontier(robust_points)
    for r in summaries:
        r["dominated_by"] = {m: f[r["id"]] for m, f in fronts.items()}
        r["pareto_models"] = [m for m, f in fronts.items() if not f[r["id"]]]
    return {"version": VERSION, "status": "DESCRIPTIVE_ONLY", "research_only": True,
            "promotion": "BLOCKED", "execution_permission": False, "optimizer_permission": False,
            "trade_signal_enabled": False, "basis": "SAME_SCENARIOS_CURRENT_COHORT_NOT_OOS",
            "frontier_rule": "MAXIMIZE_NET_MEDIAN_MINIMIZE_ES_TURNOVER_VOLATILITY",
            "rounding_decimals": 10, "rows": summaries,
            "frontiers": {m: [k for k, d in f.items() if not d] for m, f in fronts.items()}}
