"""Shared legacy CRO asset-level jump stress; preserves main.py numerical semantics."""
import math
import numpy as np
import pandas as pd

HARD_BUFFER_TICKERS={"SHY","BOXX"}

def is_hard_buffer_ticker(ticker):
    return str(ticker or "").strip().upper() in HARD_BUFFER_TICKERS

def get_jump_params_for_ticker(ticker, meta):
    t = str(ticker or "").strip().upper()
    category = str(meta.get("category", ""))

    is_crypto = t.endswith("-USD") or "加密" in category or "BTC" in t or "ETH" in t
    is_leveraged = t in {"SSO", "00631L", "00675L"}
    is_defensive = t in {"USMV"}

    if is_hard_buffer_ticker(t):
        return {"lambda": 0.4, "mean": -0.03, "std": 0.02}

    if is_defensive:
        return {"lambda": 0.7, "mean": -0.05, "std": 0.03}

    if is_crypto or is_leveraged:
        return {"lambda": 2.0, "mean": -0.18, "std": 0.08}

    return {"lambda": 1.2, "mean": -0.10, "std": 0.05}


def simulate_jump_diffusion_tail(port_returns, active_tickers, asset_values, stock_meta, horizon_weeks=13, n_sims=20000, seed=42, *, audit_sink=None):
    """
    Asset-level heuristic jump stress scenario.

    Jump parameters are policy assumptions by asset class, not parameters fitted
    from the portfolio's historical return series. Each asset receives its own
    Poisson jump process and its weighted jump is aggregated at portfolio level.
    The diffusion drift is compensated for the assumed expected jump drag so the
    historical weekly mean is not counted once in the diffusion and again in the
    jump overlay.
    """
    crash_threshold = -0.10
    base = {
        "jd_var95": None,
        "jd_es95": None,
        "jd_crash_prob": None,
        "jd_tail_loss": None,
        "jd_horizon_weeks": int(horizon_weeks),
        "jd_effective_lambda": None,
        "jd_effective_jump_mean": None,
        "jd_effective_jump_std": None,
        "jd_crash_threshold_pct": round(crash_threshold * 100, 2),
        "jd_model_type": "asset_level_heuristic_jump_stress",
        "jd_parameter_source": "asset_class_policy_assumptions_not_historically_fitted",
        "jd_jump_aggregation": "independent_asset_level_poisson_weighted_to_portfolio",
        "jd_drift_compensated": True,
        "jd_expected_jump_drag_weekly_pct": None,
        "jd_simulation_count": int(n_sims)
    }

    try:
        s = pd.Series(port_returns).dropna().astype(float)
        if len(s) < 12:
            return base

        total_value = sum(float(asset_values.get(t, 0.0) or 0.0) for t in active_tickers)
        if total_value <= 0:
            return base

        jump_specs = []
        eff_lambda = 0.0
        eff_jump_mean = 0.0
        eff_jump_var = 0.0
        expected_jump_drag_weekly = 0.0

        for t in active_tickers:
            w = float(asset_values.get(t, 0.0) or 0.0) / total_value
            if w <= 0:
                continue
            jp = get_jump_params_for_ticker(t, stock_meta.get(t, {}))
            lambda_annual = max(0.0, float(jp["lambda"]))
            jump_mean = float(jp["mean"])
            jump_std = max(0.0, float(jp["std"]))
            lambda_week = lambda_annual / 52.0

            jump_specs.append({
                "weight": w,
                "lambda_week": lambda_week,
                "mean": jump_mean,
                "std": jump_std
            })
            eff_lambda += w * lambda_annual
            eff_jump_mean += w * jump_mean
            eff_jump_var += (w * jump_std) ** 2
            expected_jump_drag_weekly += w * lambda_week * jump_mean

        if not jump_specs:
            return base

        mu_w = float(s.mean())
        sigma_w = float(s.std())
        if not np.isfinite(sigma_w) or sigma_w <= 0:
            sigma_w = 0.01

        # Preserve the observed unconditional weekly mean after adding the
        # negative jump overlay. This avoids counting historical crash drag twice.
        diffusion_mu_w = mu_w - expected_jump_drag_weekly

        rng = np.random.default_rng(seed)
        wealth = np.ones(int(n_sims), dtype=float)

        audit_steps=[] if audit_sink is not None else None
        for _ in range(int(horizon_weeks)):
            jump_component = np.zeros(int(n_sims), dtype=float)

            for spec in jump_specs:
                jump_counts = rng.poisson(spec["lambda_week"], int(n_sims))
                has_jump = jump_counts > 0
                if not np.any(has_jump):
                    continue
                k = jump_counts[has_jump].astype(float)
                asset_jump = (
                    k * spec["mean"]
                    + np.sqrt(k) * spec["std"] * rng.normal(0.0, 1.0, has_jump.sum())
                )
                jump_component[has_jump] += spec["weight"] * asset_jump

            z = rng.normal(0.0, 1.0, int(n_sims))
            if audit_steps is not None:
                audit_steps.append({"z":z.tolist(),"jump":jump_component.tolist()})
            step_ret = diffusion_mu_w + sigma_w * z + jump_component
            step_ret = np.clip(step_ret, -0.95, 3.0)
            wealth *= (1.0 + step_ret)

        horizon_ret = wealth - 1.0
        q05 = float(np.quantile(horizon_ret, 0.05))
        tail = horizon_ret[horizon_ret <= q05]
        es05 = float(np.mean(tail)) if len(tail) else q05
        crash_prob = float(np.mean(horizon_ret <= crash_threshold) * 100)

        base.update({
            "jd_var95": round(q05 * 100, 2),
            "jd_es95": round(es05 * 100, 2),
            # Backward-compatible absolute ES field; not an independent metric.
            "jd_tail_loss": round(abs(es05) * 100, 2),
            "jd_crash_prob": round(crash_prob, 2),
            "jd_effective_lambda": round(eff_lambda, 4),
            "jd_effective_jump_mean": round(eff_jump_mean, 4),
            "jd_effective_jump_std": round(math.sqrt(max(0.0, eff_jump_var)), 4),
            "jd_expected_jump_drag_weekly_pct": round(expected_jump_drag_weekly * 100, 4)
        })
        if audit_sink is not None:
            # Observational audit only; RNG draw order and existing numerical result unchanged.
            try:
                audit_sink({"drift":diffusion_mu_w,"sigma":sigma_w,"steps":audit_steps},
                           horizon_ret.tolist(),{"var":q05,"es":es05,"crash":crash_prob})
            except Exception:
                pass
        return base
    except Exception as e:
        print(f"⚠️ simulate_jump_diffusion_tail 失敗: {e}", flush=True)
        return base



