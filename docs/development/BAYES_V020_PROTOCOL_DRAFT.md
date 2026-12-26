# BAYES 0.2 Protocol Draft — Binned Bayesian Calibration & Point-in-Time Replay

- **Status:** `PROPOSED / NOT_FROZEN_YET` (drafted for owner review; **no numeric threshold below is frozen or approved yet**, and no `BAYES 0.2` runtime code is authorized until frozen)
- **Date:** 2026-12-26 (Asia/Taipei)
- **Base commit (`main`):** `0024bec5b34aeea821dbb39bbe0b8e7a03330255` (post-PR #414 `BAYES 0.1` merge)
- **Predecessor records:**
  - `BAYES 0.1`: [scripts/bayes_event_rate.py](../../scripts/bayes_event_rate.py), [tests/test_bayes_event_rate.py](../../tests/test_bayes_event_rate.py) (PR `#414`, CI runs `51874636034`, `51874636000`)
  - Pause lift: [ADR 0019](../adr/0019-lift-stat-expansion-pause.md) (lifts offline `STAT` pause only; no live/ranking/execution/ledger authority)
  - Handoff boundary: [ADR 0018](../adr/0018-agent-forecast-calibration-handoff.md)
  - `ECON` prospective registry: [ECON_PROSPECTIVE_REGISTRY_V1713.md](../ECON_PROSPECTIVE_REGISTRY_V1713.md) (**strictly untouched; no backdating or protocol mutation**)

---

## 1. Research question & scope

**Question:** Given a model's raw probability forecast $p \in [0, 1]$ for a fixed binary event definition, horizon, and currency, does sequential **binned Beta–Bernoulli calibration** (updating each fixed probability bin strictly from *prior resolved events* whose outcomes were known before `cutoff`) improve next-event probability accuracy relative to:
1. Raw model probability $p$ (primary baseline for calibration delta),
2. Pre-cutoff historical base rate (`compute_historical_baseline` from [stat_probability_calibration.py](../../scripts/stat_probability_calibration.py)),
3. Simple online/rolling logistic recalibration (`estimate_calibration_slope` / Platt-style logistic map when estimable; otherwise explicitly `NOT_ESTIMABLE`).

**Non-goals:**
- Does NOT mutate `forecast.v1`, `STAT` `calibration.v1` scoring formulas, `PERF` ledgers, `AOS` decisions, or `ECON` prospective registries.
- Does NOT authorize live/private data, automated scheduling, model ranking/promotion, or trading decisions.
- Does NOT treat single-horizon probability scores as net portfolio returns (transaction costs and turnover are `NOT_APPLICABLE` for probability-only scoring).
- Note: `BAYES 0.2` must separate **raw baseline rate estimation** (`BAYES 0.1`, no model `p`) from **calibration** (`BAYES 0.2`, conditioned on raw model `p`).

---

## 2. Canonical input & fixed binning contract

- **Input stream:** Full raw `forecast.v1` JSONL (`UNIVERSE`, `EVENT`, `FORECAST`, `DECISION`, `OUTCOME`). Never substitute pre-filtered `calibration_handoff_rows`.
- **Cohort isolation:** Group strictly by `(protocol_hash, semantic_event_definition_hash, horizon, currency, calendar, source_id)` (note: tighter than `AS-04` in current `STAT` grouping).
- **Eligibility:**
  - Include valid `FORECAST` rows regardless of policy action (`action=REJECT` stays eligible).
  - Exclude `ABSTAIN`, `NO_DATA`, `ERROR`, and derived `MISSING` (never impute `0.5`); report counts and coverage explicitly using both materialized and declared universe slots (`AS-01`).
  - Exclude `PENDING` and `UNRESOLVED` outcomes (`y=null`).
  - **De-duplication rule for base rate:** Each unique `event_id` enters a group's historical count **at most once** per model/bin (never double-count an event because multiple models forecasted it).
- **Bin edges:** Reuse [stat_probability_calibration.py](../../scripts/stat_probability_calibration.py) `BIN_SPEC` (`10` equal-width bins `[0.0, 0.1), [0.1, 0.2), ..., [0.9, 1.0]`, exact `Decimal(str(p)) * 10` assignment).
- **Per-bin update rule:**
  - Reuse [`estimate_event_rate`](../../scripts/bayes_event_rate.py) strictly with bin-scoped `(successes, trials)` and pre-specified `(alpha_b, beta_b)` prior.
  - **Empty-bin fallback (`trials == 0`):** Return raw probability $p$ (do **not** substitute `0.5` or bin midpoint!) and tag `calibration_source = "FALLBACK_RAW_P_EMPTY_BIN"`; report empty-bin fallback count and metrics separately from updated bins.
  - **Updated bin (`trials > 0`):** Return `(alpha_b + s_b) / (alpha_b + beta_b + n_b)` and tag `calibration_source = "BAYES_BIN_UPDATED"`.
- **Prior specification (NO silent `Beta(5, 5)` default):**
  - `Beta(5, 5)` is only a synthetic test fixture. For real cohorts, priors must be pre-specified per bin (e.g., centered at the bin midpoint $m_b$ with pre-fixed effective strength $\kappa$: $\alpha_b = \kappa m_b$, $\beta_b = \kappa (1 - m_b)$), with sensitivity checks across at least 3 strengths.

---

## 3. Point-in-time replay & anti-leakage controls

1. **Five distinct timestamps:** Distinguish `available_at`, `issued_at`, `decided_at`, `cutoff`, `target_at`, and `observed_at` (all timezone-aware ISO 8601 UTC-normalized).
2. **Predict-then-update order:** At each event cutoff $t_i$, generate the calibrated prediction $\hat{p}_i$ using **only** resolved outcomes with `observed_at < t_i` AND `observed_at <= as_of`. Equal to cutoff (`observed_at == t_i`), late, duplicate-conflicting ID, mismatched `source_id`, or unprovable availability → fail closed / exclude with explicit reason code and count.
3. **Overlap purge:** If a historical event's horizon overlaps the current evaluation start (`target_at >= eval_cutoff`), exclude it from the training state for that prediction (do not peek across overlapping horizons).
4. **No random splits:** Strictly chronological walk-forward replay. Any hyperparameter choice (e.g. bin strength $\kappa$, logistic regularization) occurs strictly inside an inner chronological window.
5. **Adversarial perturbation invariance (mandatory test):**
   - Mutating future labels (`y`) or inserting late-arriving `OUTCOME` records after cutoff $t_i$ must leave **all** predictions and diagnostics at or before $t_i$ bit-for-bit identical.
   - Conflicting duplicate `forecast_id` / `event_id` / `outcome_version` fails closed.

---

## 4. Matched comparison, metrics & uncertainty

- **Authoritative scorer:** Reuse [`score_binary_predictions`](../../scripts/stat_probability_calibration.py) from `calibration.v1` on the exact common resolved event intersection (and separately report each method's full eligible sample and fallback coverage).
- **Primary metric delta:**
  $$\Delta \text{Brier} = \text{Brier}(\text{candidate}) - \text{Brier}(\text{raw } p)$$
  Negative $\Delta \text{Brier}$ indicates improvement over raw $p$.
- **Secondary metrics (reported together, never cherry-picked):**
  - `BSS` relative to pre-fixed `HISTORICAL_PRE_CUTOFF` (or explicitly declared `FIXED_CONSTANT` in synthetic tests) — kept strictly separate from $\Delta \text{Brier}$ and never labeled economic value of information.
  - Exact `Log Loss` (retaining `status="INFINITE"`, `value=null`, `infinite_error_count` with zero epsilon clipping).
  - 10-bin reliability diagram, `ECE`, logistic calibration intercept/slope (`NOT_ESTIMABLE` when guarded).
  - Coverage rate (materialized & declared-universe), empty-bin fallback rate, abstention rate.
- **Dependence & uncertainty (multi-asset / overlapping horizons):**
  - Cluster co-dated events by `cutoff` date.
  - Use deterministic **time-block bootstrap** on date blocks (record `block_length_days`, `n_resamples`, `seed`, confidence interval level, and multiplicity correction across candidate models/priors).
  - Keep `statistical_inference=false` until formal sample-size and dependence assumptions are verified.
- **Preserved negative results:** Every failed/worse-than-baseline trial and sensitivity configuration stays in the output report.

---

## 5. Proposed parameters awaiting explicit owner freeze

> **Not frozen yet.** Reply to approve or adjust each value below; once confirmed, a follow-up freeze commit will replace `PROPOSED` with `FROZEN`, compute a canonical SHA-256 `protocol_hash`, and authorize `BAYES 0.2` implementation.

| Parameter | Proposed default (for review) | Rationale / trade-off | Status |
|---|---|---|---|
| `event_definition` / `horizon` / `currency` | Synthetic `TOTAL_RETURN_GT_ZERO`, `5TD`, `TWD` first (real cohort requires separate approval) | Keeps `0.2` strictly offline synthetic before real data | `OWNER_DECISION_REQUIRED` |
| `bin_edges` | Fixed 10 equal-width bins `[0.0, 0.1), ..., [0.9, 1.0]` (reusing `STAT` `BIN_SPEC`) | Exact parity with `calibration.v1` | `OWNER_DECISION_REQUIRED` |
| `prior_family` & `strength_kappa` | Midpoint-centered $\text{Beta}(\kappa m_b, \kappa(1 - m_b))$, primary $\kappa = 10$, sensitivity $\kappa \in \{2, 10, 50\}$ | Avoids universal `0.5` assumption while bounding low-count shrinkage | `OWNER_DECISION_REQUIRED` |
| `min_bin_trials_for_update` | `1` (use `FALLBACK_RAW_P_EMPTY_BIN` when `n_b == 0`; report `n_b < 10` stratum separately) | Preserves continuity with `0.1` while exposing sparse bins | `OWNER_DECISION_REQUIRED` |
| `min_improvement_delta_brier` | `-0.005` (candidate must beat raw $p$ by at least `0.005` Brier points) | Prevents declaring noise as meaningful improvement | `OWNER_DECISION_REQUIRED` |
| `min_effective_sample` | `200` resolved non-overlapping event blocks (synthetic tests may use smaller fixtures flagged `SYNTHETIC_TOY_SAMPLE`) | Avoids over-interpreting small samples | `OWNER_DECISION_REQUIRED` |
| `block_bootstrap` | `block_length_days = 5` (aligned to `5TD`), `n_resamples = 2000`, `seed = 20261226`, `95%` two-sided CI, Holm–Bonferroni across compared priors | Handles cross-asset co-dating and horizon overlap | `OWNER_DECISION_REQUIRED` |
| `stop_rules` | Stop / retain raw $p$ if: (a) CI upper bound of $\Delta \text{Brier} \ge 0$, (b) point estimate worse than `min_improvement_delta_brier`, (c) improvement disappears across sensitivity $\kappa$, or (d) effective sample below threshold | Conservative fail-safe favoring the baseline | `OWNER_DECISION_REQUIRED` |
| `multi_model_dedup` | Key historical bin updates by `(cohort_key, model_version, event_id)`; key baseline rate by `(cohort_key, event_id)` | Prevents double-counting shared events | `OWNER_DECISION_REQUIRED` |
| `protocol_hash` | Compute `sha256` after above rows become `FROZEN` | Locks exact protocol fingerprint before first comparison | `PENDING_FREEZE` |

---

## 6. Acceptance gates for future `BAYES 0.2` PR (after freeze)

1. Pure stdlib module (e.g., `scripts/bayes_binned_calibration.py`) reusing `estimate_event_rate`, `BIN_SPEC`, and `score_binary_predictions`.
2. RED → GREEN tests covering:
   - Exact hand-calculated sequential bin update (`predict-then-update`).
   - Empty-bin fallback preserving raw `p` with separate reporting.
   - Strict `observed_at < cutoff` boundary (`observed_at == cutoff` rejected/excluded and counted).
   - Overlap purge when prior `target_at >= eval_cutoff`.
   - Future-label mutation and late-record insertion invariance.
   - Multi-model shared `event_id` not double-counted in base rate.
   - Matched common-sample comparison vs raw `p`, `HISTORICAL_PRE_CUTOFF`, and logistic calibration (`NOT_ESTIMABLE` handled cleanly).
   - Mutation witness proving a leaking `update-then-predict` bug fails tests.
3. No changes to `ECON` prospective registry, `forecast.v1`, `PERF`, `AOS`, frontend, DB, or real data.
4. Rollback: revert the docs PR if rejected; zero runtime/schema/data impact.
