# BAYES 0.7 / 1.0 Offline Research & Governance Report

> **Status:** `OFFLINE_SYNTHETIC_REPORTING_ONLY` — **`research_only = true`**
> **Overall conclusion:** **`INSUFFICIENT_EVIDENCE`** (synthetic toy cohort only; zero real-world predictive claim)
> **Human independent review (`BAYES 0.1–0.7`):** `PENDING_HUMAN_REVIEW`
> **Version approval (`bayes-v1.0.0` tag):** `PENDING_OWNER_APPROVAL` (no tag created)
> **Production integration / live data:** `NOT_AUTHORIZED` (`auto_integrate_production = false`)

This report consolidates the offline, pure Python standard-library `BAYES 0.1–0.7 / 1.0` research line built on top of `STAT` `calibration.v1` and `forecast.v1`, anchored to base `main` commit `84725daf7b96c242fa75dba8a94894f4ca675e1a` (PR `#424` merged `2026-12-26T04:00:59Z`).

---

## 1. Scope & Non-Goals

- **In scope:**
  - Unified offline evaluator [`scripts/bayes_evaluation_report.py`](../../scripts/bayes_evaluation_report.py) running authoritative `STAT` `evaluate_forecast_v1_calibration` alongside `BAYES 0.2` (binned calibration), `BAYES 0.3` (exact Bernoulli BMA vs score-weighted combination), and `BAYES 0.6` (fixed walk-forward & robustness) on the exact same raw `forecast.v1` JSONL stream.
  - Sample and raw Brier parity verification (`PARITY_TOL = 1e-12`) between `STAT` and `BAYES 0.2`.
  - Verbatim retention of failed / worse-than-baseline trials (`failed_trials`).
  - Conservative classification (`INSUFFICIENT_EVIDENCE`, `NO_IMPROVEMENT_RETAIN_BASELINE`, or `OFFLINE_SCREENING_CANDIDATE_ONLY`) with strict separation of independent review, version approval, and production integration flags.
- **Standalone offline modules outside the `forecast.v1` orchestrator:**
  - `BAYES 0.1` (`scripts/bayes_event_rate.py`), `BAYES 0.4` (`scripts/bayes_regime_tail.py`), and `BAYES 0.5` (`scripts/bayes_tabpfn_challenger.py`) operate on distinct input contracts (event-rate cohorts, observation-time regime sequences, and TabPFN admission gates / matched tabular baselines). They are verified in the offline regression suite rather than inside `bayes_evaluation_report.py`.
- **Non-goals (strictly preserved):**
  - Zero new dependencies (pure stdlib only), zero network/API calls, zero DB/Supabase/Edge changes, zero frontend/bundle edits, zero `ECON_PROSPECTIVE_REGISTRY_V1713.md` mutations, zero `forecast.v1` or `STAT` formula changes, zero `PERF` ledger writes, zero `AOS` changes, zero real market data, zero auto-merge, and zero `bayes-v1.0.0` tag creation.

---

## 2. Lineage: Merged PRs & Verified CI Evidence

All PRs below passed attempt 1 in GitHub Actions before merge.

| Phase | PR | Branch | Head SHA | Merge SHA | Merged (UTC) | CI Run IDs (attempt 1 `success`) |
|---|---|---|---|---|---|---|
| `AGENT × STAT` review | `#412` | `docs/agent-stat-independent-review-202612` | `af768dca481d3471a297d5c79e4ccf0050e638eb` | `dabf034cc4f65277f0102cb1afa85bd4a0619725` | `2026-12-26T00:36:17Z` | VG `51871453580` |
| `AS-01`/`AS-02` + `ADR 0019` | `#413` | `fix/agent-stat-as01-as02-lift-pause` | `db159262ce89d4b116d57a449a47dd37abc38d79` | `fa80f903a7953c35962018ae97339698fddde8fb` | `2026-12-26T01:00:34Z` | VG `51871975178`, VPA `51871975186` |
| `BAYES 0.1` event rate | `#414` | `feat/bayes-event-rate-v010` | `3e6368d042fb91c04b99a9996b08da767cfd39b0` | `0024bec5b34aeea821dbb39bbe0b8e7a03330255` | `2026-12-26T01:04:14Z` | VG `51874636034`, VPA `51874636000` |
| `BAYES 0.2` protocol draft | `#415` | `docs/bayes-v020-protocol-draft` | `c17adc81798a3868ef88871ffe1fee18a72fa2d8` | `3f80b4512e64ed1cfba3423ce5387f5e7dbef7dd` | `2026-12-26T01:38:12Z` | VG `51874992519` |
| `BAYES 0.2` binned calibration | `#416` | `feat/bayes-binned-calibration-v020` | `ae77ab042b33783898dba4188eed1bd8dbbfdfd9` | `642203b40b607c39b45263efc75696117948219b` | `2026-12-26T01:45:24Z` | VG `51879027724`, VPA `51879027679` |
| `BAYES 0.3` BMA vs score comb. | `#418` | `feat/bayes-model-averaging-v030` | `0d1430d3df23ec212b3c930d3a48f60955ee07f0` | `262ef91c180a8a7b69024f4fcb8c04c1b2accc4b` | `2026-12-26T02:45:16Z` | VG `51879727914`, VPA `51879727892` |
| `BAYES 0.4` regime & rare tail | `#421` | `feat/bayes-regime-tail-v040` | `6e2d3f4e7bc166587e23487c6b2cfeeb43c9b6b9` | `773be865960ab0b4f897ceac53068795dd29c3c3` | `2026-12-26T02:51:20Z` | VG `51886187616`, VPA `51886187605` |
| `BAYES 0.5` TabPFN audit/gate | `#422` | `feat/bayes-tabpfn-challenger-v050` | `c5d60a1e14027b3750dabaef8a9b5c12a27d36fe` | `0602c7519448941ffb58886a8a6234e6786e581d` | `2026-12-26T03:05:58Z` | VG `51886800456`, VPA `51886800537` |
| `BAYES 0.6` walk-forward | `#424` | `feat/bayes-walk-forward-v060` | `6411d762d9361392665f1c1c160e59cab0a0f260` | `84725daf7b96c242fa75dba8a94894f4ca675e1a` | `2026-12-26T04:00:59Z` | VG `51893342756`, VPA `51893342786` |

Pre-existing baseline evidence audited during PR `#412`:
- PR `#393` (`f99a30abe6b913d5b3ee0073305b2db86bfa8990` → merge `a7dbe8c80ab1eb9d4f705186333892792aca72fb`): VG `51489643242`, VPA `51489643236`.
- PR `#400` (`480022f69224295c1dae9ea25338b48e11c10fbd` → merge `607fb9bfdde6028b1772016c5f2c6089e4ed8d63`): VG `51493750351`, VPA `51493750324`.

Note on TabPFN (`BAYES 0.5`): see [`docs/development/BAYES_V050_TABPFN_AUDIT.md`](BAYES_V050_TABPFN_AUDIT.md). Verified 2026-12-26 primary sources show `tabpfn==10.5.0` code is Apache 2.0 while weights (`TabPFN-3.5`/`3`/`2.6`/`2.5`) are non-commercial/non-production and `TabPFN-4` is hosted API only. Decision remains `DEFER_INSTALLATION / ADMISSION_GATE_ONLY`.

---

## 3. Frozen `PROTOCOL_HASH` Digests

| Module | File | `PROTOCOL_HASH` (SHA-256) |
|---|---|---|
| `BAYES 0.2` | `scripts/bayes_binned_calibration.py` | `92877a28534904576fd1e6e0401404090f0b9968423a4f91c63c4b70311d5e95` |
| `BAYES 0.3` | `scripts/bayes_model_averaging.py` | `736c895eafc4efa2d63b1fb3b85497627dd7ffd859602a91fcbf51c7913419f6` |
| `BAYES 0.4` | `scripts/bayes_regime_tail.py` | `ecc17a0b890dcfc3fa6f32c5496b98d25c7043e1217df78766519981269123ed` |
| `BAYES 0.5` | `scripts/bayes_tabpfn_challenger.py` | `df0d5d0d2d2a960ab5c869c6072f5ba2586d5d25077a1471e4d7f22d1b856cc6` |
| `BAYES 0.6` | `scripts/bayes_walk_forward.py` | `e69a4d157912381b4d102f2779facc505806a7089921b1993c8e9d36781dd29c` |
| `BAYES 0.7 / 1.0` | `scripts/bayes_evaluation_report.py` | `7a0df6d3d0b1e5686606a0f0bda7473fb27a89938591c1ddc1d84c0a3ea686ff` |

---

## 4. BAYES 0.7 Unified Evaluation Checklist (Synthetic Toy Benchmark)

Reproduced deterministically via `build_bayes_evaluation_report()` on `tests.test_bayes_evaluation_report._build_multi_model_stream()` (`10` non-overlapping synthetic weekly events `E01..E10`, `n_dev=6`, `n_holdout=4`, `ROLLING` window `4`, `refit_every=2`, `primary_kappa=10.0`, `sensitivity_kappas=[2.0, 10.0, 50.0]`, `model_priors={"M1": 0.5, "M2": 0.5}`, `baseline_p_fixed=0.5` → `reference_brier=0.25`, `bootstrap_resamples=2000`, `seed=20261226`).

### 4.1 Per-Model Authoritative `STAT`, `BAYES 0.2`, and `BAYES 0.6` Results

| Check | `M1` | `M2` |
|---|---|---|
| Same-sample parity (`STAT` vs `BAYES 0.2`) | `matched = true` (`10 == 10`) | `matched = true` (`9 == 9`) |
| Coverage (`MATERIALIZED_EVENTS_ONLY`) | `1.0` (`resolved=10`, `rejected_scorable=1`, `abstain=0`) | `0.9` (`resolved=9`, `rejected_scorable=0`, `abstain=1`) |
| `STAT` raw Brier | `0.220860` (`DEFINED`) | `0.202500` (`DEFINED`) |
| `STAT` BSS (vs fixed `p=0.5`) | `0.116560` (`DEFINED`) | `0.190000` (`DEFINED`) |
| `STAT` Log Loss | `0.606698` (`DEFINED`, `infinite_error_count=0`) | `0.597837` (`DEFINED`, `infinite_error_count=0`) |
| `STAT` 10-bin ECE | `0.378000` (`DEFINED`) | `0.450000` (`DEFINED`) |
| `STAT` calibration slope | `NOT_ESTIMABLE` (`SEPARATION_DETECTED`, `n=10`) | `NOT_ESTIMABLE` (`SEPARATION_DETECTED`, `n=9`) |
| `BAYES 0.2` sample regime | `SYNTHETIC_TOY_SAMPLE` | `SYNTHETIC_TOY_SAMPLE` |
| `BAYES 0.2` calibrated Brier / BSS / Log Loss | `0.179825` / `0.280698` / `0.504307` | `0.148233` / `0.407067` / `0.484132` |
| `BAYES 0.2` `delta_brier_vs_raw` | `-0.041035` | `-0.054267` |
| Block bootstrap 95% CI (5-day blocks, descriptive only) | `[-0.068290, -0.013779]` (`p=0.0`, `statistical_inference=false`) | `[-0.080099, -0.028435]` (`p=0.0`, `statistical_inference=false`) |
| `BAYES 0.2` stop rule | `RETAIN_RAW_P` (`EFFECTIVE_SAMPLE_BELOW_THRESHOLD`, min `200`) | `RETAIN_RAW_P` (`EFFECTIVE_SAMPLE_BELOW_THRESHOLD`, min `200`) |
| `BAYES 0.6` dev / outer-holdout `delta_brier_vs_raw` | `-0.011863` (`n=6`) / `-0.031355` (`n=4`) | `-0.030593` (`n=5`) / `-0.058911` (`n=4`) |
| `BAYES 0.6` future perturbation (`E10`) | `PASS_INVARIANT` (`checked=9`, `max_abs_diff=0.0`) | `PASS_INVARIANT` (`checked=8`, `max_abs_diff=0.0`) |
| `BAYES 0.6` prior sensitivity (`kappa ∈ {2, 10, 50}`) | **`PRIOR_SENSITIVE`** (`sign_consistent=false`, `range=0.153541`) | `CONSISTENT_ACROSS_PRIORS` (`sign_consistent=true`, `range=0.126230`) |
| `BAYES 0.6` distribution drift (dev vs holdout) | `NO_MATERIAL_DRIFT_DETECTED` (`|Δrate|=0.1667`, `PSI=0.1155`) | **`DRIFT_DETECTED`** (`BASE_RATE_SHIFT`, `PSI_EXCEEDED`; `|Δrate|=0.3000`, `PSI=0.4159`) |

*Parity summary:* `sample_parity.all_matched = true` (`M1`: `0.22086 == 0.22086`, `M2`: `0.20249999999999999 == 0.20249999999999999`).

### 4.2 `BAYES 0.3` Common-Event Comparison (`matched_event_count = 9`, `E04` excluded: `M2=ABSTAIN`)

| Method | Brier | BSS (vs fixed `p=0.5`) | Log Loss | 10-bin ECE |
|---|---|---|---|---|
| `equal_weight` | **`0.174075`** | **`0.303700`** | **`0.530942`** | `0.395000` |
| `M1` (individual) | `0.187800` | `0.248800` | `0.532668` | `0.340000` |
| `bma` (exact Bernoulli posterior weights) | `0.189161` | `0.243356` | `0.560541` | `0.253501` |
| `score_combination` | `0.195092` | `0.219631` | `0.574311` | **`0.240600`** |
| `M2` (individual) | `0.202500` | `0.190000` | `0.597837` | `0.450000` |

### 4.3 Retained Negative / Failed Trials

| `trial_id` | Description | Brier | BSS | Outcome |
|---|---|---|---|---|
| `TRIAL_WORSE_THAN_BASELINE` | Synthetic constant `p=0.6` vs `y=[1, 0]`, ref `0.5` | `0.26` | `-0.04` | `FAILED_WORSE_THAN_BASELINE` |

### 4.4 Honest Diagnostic Findings (Why Conclusion Is `INSUFFICIENT_EVIDENCE`)

1. **Sample size below screening threshold:** Both `M1` (`n=10`) and `M2` (`n=9`) sit far below `min_effective_sample = 200`; `BAYES 0.2` stops at `RETAIN_RAW_P` despite negative toy bootstrap CIs.
2. **Prior sensitivity & drift visible even in synthetic data:** `M1` flips sign at `kappa = 50.0` (`PRIOR_SENSITIVE`, dev `delta_brier = +0.002998`, holdout `+0.009891`); `M2` triggers `DRIFT_DETECTED` (`|Δrate|=0.30`, `PSI=0.4159`).
3. **Simple baseline beat Bayesian combination:** On the 9 matched toy events, `equal_weight` (`0.174075`) beat `bma` (`0.189161`), `score_combination` (`0.195092`), `M1` (`0.187800`), and `M2` (`0.202500`).
4. **Separation prevents slope estimation:** Raw `M1` and `M2` both trigger `NOT_ESTIMABLE` (`SEPARATION_DETECTED`) for calibration slope.
5. **Descriptive only:** Bootstrap `p=0.0` is flagged `statistical_inference = false` and does not constitute hypothesis-test confirmation.

---

## 5. Separated Governance Status

| Gate | Status | Notes |
|---|---|---|
| **Offline unit & integration tests** | Executed locally & wired into VG CI | See candidate PR description for exact run/command output |
| **Independent review** | **`PENDING_HUMAN_REVIEW`** | PR `#412` was an AI-assisted review of `AGENT × STAT` (`#393`, `#400`) only. `BAYES 0.1–0.7` have been self-reviewed only; no human independent review has occurred. |
| **Version approval (`bayes-v1.0.0`)** | **`PENDING_OWNER_APPROVAL`** | No release tag created. Requires separate owner approval on an exact merged SHA. |
| **Real data evaluation** | **`NOT_AUTHORIZED`** | `real_data_evaluated = false`, `real_data_authorized = false`. |
| **Production / live integration** | **`NOT_AUTHORIZED`** | `production_integration_authorized = false`, `auto_integrate_production = false`, `promotion_authorized = false`, `execution_permission = false`, `ledger_write_permission = false`. |
| **TabPFN installation / API** | **`BLOCKED` (`DEFER_INSTALLATION`)** | Non-commercial weights / hosted API egress; see `BAYES_V050_TABPFN_AUDIT.md`. |
| **ECON prospective registry** | **`UNTOUCHED`** | `econ_registry_modified = false`. |

---

## 6. Residual Items & Follow-Ups

- **Open `LOW` findings from PR `#412` (non-blocking for offline synthetic work):**
  - `AS-03`: `ensure_ascii=False` in `agent_forecast_registry.py:130` vs `True` in `stat_probability_calibration.py:156`.
  - `AS-04`: `STAT` cohort grouping omits `source_id` / `calendar` (note: `BAYES 0.2`, `0.3`, and `0.6` include both).
  - `AS-05`: `rejected_scorable_count` includes `PENDING` `REJECT` records.
  - `AS-06`: `fallback_forecasts` on non-`ABSTAIN` records returns `EVALUATED_SEPARATE_FALLBACK` with `substituted_abstain_count=0`.
  - `AS-07`: Integration test coverage gaps and multi-label `excluded_counts`.
- **`HANDOFF.json` capacity:** Now at **`47 / 50`** workstreams (`<= 65536` bytes limit). Archive older sealed / `CI_PASS` rows into `HANDOFF_ARCHIVE.json` before adding more than 3 new workstreams.
- **Future gates before any real-data pilot:** Explicit owner authorization, point-in-time verified source identity and license clearance, human independent review of `BAYES 0.1–0.7`, frozen real-data protocol hash, and separate approval for any `bayes-v1.0.0` tag or TabPFN offline sandbox.

---

## 7. Rollback Plan

All `BAYES` modules are standalone offline scripts/tests with zero runtime, database, or deployment coupling. Each step is independently revertible via `git revert -m 1 <merge_sha>`:
- Revert `BAYES 0.7/1.0`: revert the candidate PR merge commit (removes `scripts/bayes_evaluation_report.py`, `tests/test_bayes_evaluation_report.py`, this report, its VG step, and reverts the `HANDOFF.json` row).
- Revert `BAYES 0.6` → `0.1`: revert merge commits `84725da` (`#424`), `0602c75` (`#422`), `773be86` (`#421`), `262ef91` (`#418`), `642203b` (`#416`), `3f80b45` (`#415`), `0024bec` (`#414`).
- No database migrations, schedulers, secrets, or live services require rollback.
