# BAYES 0.2.1 Offline Synthetic Frozen Protocol (`BAYES_V021_BINNED_CALIBRATION`)

> **Status:** `FROZEN_OFFLINE_SYNTHETIC` — **`research_only = true`**
> **Supersedes:** [`BAYES_V020_PROTOCOL_FROZEN.md`](BAYES_V020_PROTOCOL_FROZEN.md) (`92877a28534904576fd1e6e0401404090f0b9968423a4f91c63c4b70311d5e95`, retained immutable for historical provenance)
> **New `PROTOCOL_HASH` (SHA-256):** `66ee013a67618f94255ce06a62371f6c11e3ddbb40a784baee2bd4518eb175a9`
> **Canonical implementation:** [`scripts/bayes_binned_calibration.py`](../../scripts/bayes_binned_calibration.py)
> **Real data / production:** `NOT_AUTHORIZED`

## Reason for Version Bump (Audit Remediation `BY-02`, `BY-08`)

Following the read-only independent offline audit (`BAYES_INDEPENDENT_AUDIT_202612.md`), the original `BAYES 0.2` protocol hash was preserved untouched and superseded by `BAYES_V021_BINNED_CALIBRATION` to record these explicit behavioral and descriptive tightening changes:

1. **`BY-02` — Sensitivity sign-consistency stop rule (`stop_checks_sensitivity_sign = true`):**
   - After computing `sensitivity_kappas`, if **any** sensitivity `kappa` yields `delta_brier_vs_raw is None` or `>= 0.0`, `"SENSITIVITY_SIGN_INCONSISTENT"` is appended to `stop_evaluation.reasons` and `stop_evaluation.decision` is forced to `"RETAIN_RAW_P"`.
2. **`BY-08` — Explicit descriptive bootstrap metadata & empty-kappa guard:**
   - `block_bootstrap.block_basis = "OBSERVED_CUTOFF_DATE_INDEX"` documents that block slicing operates on sorted unique observed cutoff dates by index, not calendar-day gaps.
   - `block_bootstrap.p_value_basis = "UNCENTERED_SIGN_TAIL_DESCRIPTIVE"` clarifies that `two_sided_p_value` is an uncentered descriptive sign-tail diagnostic (`statistical_inference = false`).
   - Passing an empty `sensitivity_kappas = []` now raises `ValueError("SENSITIVITY_KAPPAS_EMPTY")`.

## Unchanged Boundaries

- Prior family (`MIDPOINT_CENTERED_BETA`), bin edges (10 equal bins), `primary_kappa = 10.0`, `sensitivity_kappas = [2.0, 10.0, 50.0]`, `min_effective_sample = 200`, `min_improvement_delta_brier = -0.005`, strict overlap purge (`observed_at < cutoff` and `target_at < cutoff`), and `research_only = true` remain identical to `BAYES 0.2`.
- No real market data, network calls, `ECON` registry changes, or production integration permissions are granted.
