# BAYES 0.2 Frozen Protocol — Offline Synthetic Binned Calibration

- **Protocol ID:** `BAYES_V020_BINNED_CALIBRATION`
- **Status:** `FROZEN_OFFLINE_SYNTHETIC` (frozen `2026-12-26`, Asia/Taipei, following PR `#415` merge at `3f80b4512e64ed1cfba3423ce5387f5e7dbef7dd` and owner directive to proceed)
- **Canonical `PROTOCOL_HASH` (SHA-256):** `92877a28534904576fd1e6e0401404090f0b9968423a4f91c63c4b70311d5e95`
- **Draft snapshot (preserved unchanged):** [BAYES_V020_PROTOCOL_DRAFT.md](BAYES_V020_PROTOCOL_DRAFT.md)
- **Authoritative code binding:** [scripts/bayes_binned_calibration.py](../../scripts/bayes_binned_calibration.py) (`PROTOCOL_CORE` / `PROTOCOL_HASH`)
- **`ECON` prospective registry:** [ECON_PROSPECTIVE_REGISTRY_V1713.md](../ECON_PROSPECTIVE_REGISTRY_V1713.md) (**strictly untouched; no backdating or protocol mutation**)

> **Scope boundary:** `real_data_authorized: false`. This freeze locks the **offline synthetic** `BAYES 0.2` protocol parameters before the first synthetic comparison run. Any real/private cohort, model ranking, promotion, execution, `PERF` ledger write, or `AOS` change requires separate explicit owner authorization and a new incremented protocol record (never mutate `PROTOCOL_CORE` in place).

---

## Frozen parameters (exact match to `PROTOCOL_CORE`)

| Field | Frozen value |
|---|---|
| `protocol_id` | `BAYES_V020_BINNED_CALIBRATION` |
| `status` | `FROZEN_OFFLINE_SYNTHETIC` |
| `frozen_date_taipei` | `2026-12-26` |
| `scope` | `OFFLINE_SYNTHETIC_ONLY` |
| `event_definition_default` | `TOTAL_RETURN_GT_ZERO` |
| `horizon_default` | `5TD` |
| `currency_default` | `TWD` |
| `bin_spec` | Fixed 10 equal-width bins `[0.0, 0.1), ..., [0.9, 1.0]` (`STAT` `BIN_SPEC`, `Decimal(str(p)) * 10`) |
| `prior_family` | `MIDPOINT_CENTERED_BETA` (`alpha_b = kappa * m_b`, `beta_b = kappa * (1 - m_b)`, `m_b = (b + 0.5) / 10`) |
| `primary_kappa` | `10.0` |
| `sensitivity_kappas` | `[2.0, 10.0, 50.0]` |
| `min_bin_trials_for_update` | `1` |
| `sparse_bin_threshold` | `10` |
| `empty_bin_fallback` | `FALLBACK_RAW_P_EMPTY_BIN` (retain raw `p`, never `0.5` or midpoint) |
| `min_improvement_delta_brier` | `-0.005` ($\text{Brier}(\text{candidate}) - \text{Brier}(\text{raw } p)$) |
| `min_effective_sample` | `200` non-overlapping cutoff-date blocks (smaller synthetic sets labeled `SYNTHETIC_TOY_SAMPLE`) |
| `block_bootstrap` | `block_length_days=5`, `n_resamples=2000`, `seed=20261226`, `confidence_level=0.95`, `multiplicity_correction="HOLM_BONFERRONI"` |
| `multi_model_dedup` | Bin calibration: `["cohort_key", "model_version", "event_id"]`; Base rate: `["cohort_key", "event_id"]` |
| `real_data_authorized` | `false` |

---

## Mandatory anti-leakage & governance invariants

1. Cohort key isolates `(protocol_hash, semantic_event_definition_hash, horizon, currency, calendar, source_id)`.
2. Strict `observed_at < cutoff` and `target_at < cutoff` overlap purge; `observed_at == cutoff` excluded and counted (`EQUAL_TO_CUTOFF`).
3. Outcome-version-aware point-in-time lookup prevents late `outcome_version >= 2` revisions from leaking backwards into earlier cutoffs.
4. Full raw `forecast.v1` JSONL input only; pre-filtered `calibration_handoff_rows` rejected (`CONTRACT_UNSUPPORTED`).
5. Scoring delegates to `STAT` [`score_binary_predictions`](../../scripts/stat_probability_calibration.py) (`INFINITE` log-loss retained with zero epsilon clipping).
6. Transaction costs and turnover are `NOT_APPLICABLE` (`false`); `statistical_inference=false`; `research_only=true`.

## Rollback

Revert the implementing PR via a reviewed revert PR. To change any parameter later, issue a **new** protocol ID/hash; never edit this frozen digest in place.
