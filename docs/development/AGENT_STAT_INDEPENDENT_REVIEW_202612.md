# AGENT × STAT Offline Independent Review (2026-12-26, Asia/Taipei)

- **Reviewer disclosure:** AI-assisted independent offline code audit performed in a separate session from the PR #393 / PR #400 implementation turns. This is **not** a human third-party sign-off, **not** production acceptance, and **not** authorization for real data, ranking, promotion, execution, or ledger writes.
- **Inspected `main` baseline:** `8157d96fb686ab80195f039969f2a0adcc549a90` (`Auto-update holdings: 2026-12-25`)
- **Audited targets:**
  - **PR #393 (`STAT-PROBABILITY-CALIBRATION`):** head `f99a30abe6b913d5b3ee0073305b2db86bfa8990` → merged `a7dbe8c80ab1eb9d4f705186333892792aca72fb` (`2026-12-24T02:17:23Z`)
  - **PR #400 (`AGENT-STAT-INTEGRATION`):** head `480022f69224295c1dae9ea25338b48e11c10fbd` → merged `607fb9bfdde6028b1772016c5f2c6089e4ed8d63` (`2026-12-24T03:08:46Z`)
  - **Producer context:** [scripts/agent_forecast_registry.py](../../scripts/agent_forecast_registry.py) (`forecast.v1`), [scripts/agent_forecast_attribution.py](../../scripts/agent_forecast_attribution.py) (`forecast.attribution.v1`)
  - **Consumer:** [scripts/stat_probability_calibration.py](../../scripts/stat_probability_calibration.py) (`calibration.v1`)
  - **Cross-module suite:** [tests/test_agent_stat_integration.py](../../tests/test_agent_stat_integration.py)
  - **Contract:** [ADR 0018](../adr/0018-agent-forecast-calibration-handoff.md)
- **Overall verdict:** `CONDITIONAL_GO_OFFLINE_ONLY` (0 `BLOCKER`, 0 `HIGH`, 2 `MEDIUM`, 5 `LOW`). All core ADR 0018 offline synthetic invariants hold; `STAT` feature expansion **remains PAUSED** pending explicit owner decision (see Section 5).

---

## 1. Scope and non-goals

- Scope: read-only audit of PR #393 and PR #400 diffs, full-file review of producer/consumer contracts, verification of GitHub Actions CI runs, deterministic synthetic edge-case probes, and backfilling verified CI evidence into [HANDOFF.json](HANDOFF.json).
- Non-goals: no runtime code changes, no test modifications, no ADR 0018 mutation, no database/Supabase/network/provider actions, no frontend/bundle changes, and **no unilateral lift of the `STAT` feature-expansion pause**.

---

## 2. CI and local verification evidence

### GitHub Actions (verified via `gh api`)

| PR | Head SHA | Workflow | Run ID | Attempt | Conclusion |
|---|---|---|---|---|---|
| #393 | `f99a30abe6b913d5b3ee0073305b2db86bfa8990` | Validation Gate | `51489643242` | 1 | `success` (`validate`, `aos-postgres (16)`, `aos-postgres (17)`; `publish` skipped) |
| #393 | `f99a30abe6b913d5b3ee0073305b2db86bfa8990` | Validate Performance Attribution | `51489643236` | 1 | `success` |
| #400 | `480022f69224295c1dae9ea25338b48e11c10fbd` | Validation Gate | `51493750351` | 1 | `success` (`validate`, `aos-postgres (16)`, `aos-postgres (17)`; `publish` skipped) |
| #400 | `480022f69224295c1dae9ea25338b48e11c10fbd` | Validate Performance Attribution | `51493750324` | 1 | `success` |

PR #393 and PR #400 both had zero GitHub PR reviews or comments at audit time (`reviews: []`, `reviewDecision: ""`).

### Fresh local offline runs (at `8157d96fb686ab80195f039969f2a0adcc549a90`, `PYTHONDONTWRITEBYTECODE=1`)

- `python3 -m unittest discover -s tests -p 'test_agent_forecast_registry.py'` → `Ran 9 tests in 0.213s — OK`
- `python3 -m unittest discover -s tests -p 'test_agent_forecast_attribution.py'` → `Ran 5 tests in 0.221s — OK`
- `python3 -m unittest discover -s tests -p 'test_stat_probability_calibration.py'` → `Ran 10 tests in 0.312s — OK`
- `python3 -m unittest discover -s tests -p 'test_agent_stat_integration.py'` → `Ran 5 tests in 0.025s — OK`
- `python3 -m unittest discover -s tests -p 'test_dev_governance_v109.py'` → `Ran 23 tests in 0.335s — OK`
- `python3 scripts/dev_governance_v109.py` → `DEV_GOVERNANCE_OK skills=12 workstreams=40 issues=6 preservation_bases=1`

---

## 3. Verified ADR 0018 invariants (PASS for offline synthetic scope)

1. **Ownership separation:** `scripts/agent_forecast_attribution.py:550-551` emits `scoring_authority: "STAT_CALIBRATION_V1"` and `stat_input_requirement: "FULL_FORECAST_V1_JSONL"`. Pre-filtered `calibration_handoff_rows` are rejected by `evaluate_forecast_v1_calibration` with `CONTRACT_UNSUPPORTED`.
2. **Digest and universe binding:** `universe_hash` and `expected_contract_hash` are verified fail-closed in both modules; `reproducible_digest` is checked on attribution replay input.
3. **Point-in-time ordering:** `frozen_at <= issued_at`, `available_at <= issued_at <= cutoff < target_at`, `issued_at <= decided_at <= cutoff`, `observed_at >= target_at` for non-`PENDING` outcomes, and strict outcome revision monotonicity (`supersedes == version - 1`, `obs_dt >= prior_dt`) are enforced. Post-`as_of` outcomes fail closed in strict mode and are masked to `PENDING` only under explicit `hide_post_as_of_outcomes=True`.
4. **No imputation / missingness ≠ zero:** `ABSTAIN`, `NO_DATA`, `ERROR`, and derived `MISSING` keep `p=null` (never `0.5`). `PENDING` and `UNRESOLVED` keep `y=null`. `DELISTED`, `MISSING_QUOTE`, and `UNVALUABLE` observations stay `total_return=null` and block spread calculation when present in either matched arm.
5. **Rejected forecasts remain scorable:** `action=REJECT` retains `p` and contributes to both `AGENT` `calibration_handoff_rows` and `STAT` `resolved_scorable_count` / Brier / BSS / Log Loss.
6. **Boundary probabilities and exact Log Loss:** `p ∈ {0, 1}` are scored in Brier; `AGENT` emits `BOUNDARY_P_CLIP_DISABLED` (`log_loss_term=null`) while `STAT` returns `0.0` for certain-correct and `status="INFINITE"` / `value=null` / `infinite_error_count` for certain-wrong with zero epsilon clipping.
7. **Pre-fixed baselines only:** `FORBIDDEN_BASELINE_METHODS` (`FULL_SAMPLE`, `IN_SAMPLE`, `EVAL_COHORT`, `EX_POST`, `REALIZED_BASE_RATE`) are rejected; `HISTORICAL_PRE_CUTOFF` enforces `observed_at < cohort_min_cutoff` and `<= as_of`.
8. **Authority flags & security:** Pure offline stdlib (no network, DB, secret, or provider calls); `research_only=true`, `performance_quality="NOT_MEASURED"` on producer records, and all mutation/ranking/execution/PIT flags `false`. `guard_json` bounds depth/nodes/size in `STAT`.
9. **BAYES 0.1 reference array check (read-only probe):** `score_binary_predictions([0.6, 0.6], [1, 0], reference_probability=0.5)` returned `brier=0.26`, `bss=-0.040000000000000036` (within `1e-12` of `-0.04`).

---

## 4. Findings (reproduced via read-only probes; no runtime edits in this PR)

| ID | Severity | Location | Violated / risked invariant | Evidence & impact | Recommended fix (future PR) |
|---|---|---|---|---|---|
| `AS-01` | `MEDIUM` | [scripts/stat_probability_calibration.py](../../scripts/stat_probability_calibration.py#L1389), [L1446](../../scripts/stat_probability_calibration.py#L1446), [L1630-L1635](../../scripts/stat_probability_calibration.py#L1630-L1635) | Frozen-universe coverage denominator clarity | Probe with 2 universe `event_ids` (`E1`, `E2`) and only `E1` materialized returned `unmaterialized_universe_event_count=1`, while model `expected_count=1` and `coverage_rate=1.0`. Readers could mistake `coverage_rate` for full universe coverage if unmaterialized events are overlooked. | Document `coverage_rate` as materialized-only or expose a separate `materialized_coverage_rate` / `universe_expected_count` field in a versioned update before real-data reporting. |
| `AS-02` | `MEDIUM` | [scripts/agent_forecast_attribution.py](../../scripts/agent_forecast_attribution.py#L208-L212) | Event-rule generality vs hardcoded `TOTAL_RETURN_GT_ZERO` | Unlike `agent_forecast_registry.py:649` and `stat_probability_calibration.py:1173`, attribution unconditionally rejects `y==1` with `total_return <= 0` and `y==0` with `total_return > 0` without checking `event_definition["rule"]`. Latent today (all fixtures use `TOTAL_RETURN_GT_ZERO`), would break future non-zero-threshold rules. | Guard the sign check on `event_definition.get("rule") == "TOTAL_RETURN_GT_ZERO"`, matching registry and `STAT`. |
| `AS-03` | `LOW` | [scripts/agent_forecast_registry.py](../../scripts/agent_forecast_registry.py#L130) vs [scripts/stat_probability_calibration.py](../../scripts/stat_probability_calibration.py#L156) | Cross-module canonical JSON digest parity | `agent_forecast_registry.py` uses `ensure_ascii=False` while `stat_probability_calibration.py` uses `ensure_ascii=True`. Probe on `{"msg": "測試"}` produced `214d64290e861829b20a5ccedd54a942b45f669f58fd9626cc88da83f604899b` vs `815fa08f791bcf4b816d66225517651d23731a0e73e439155cf059c57d39d529`. Safe for current ASCII IDs/`UNIVERSE` fields, latent risk if non-ASCII text enters shared hashed objects (`event_definition`, `revision_reason`). | Standardize both `canonical_json` implementations to `ensure_ascii=True` (verify no existing pinned fixture hash changes) in a dedicated contract-alignment PR. |
| `AS-04` | `LOW` | [scripts/stat_probability_calibration.py](../../scripts/stat_probability_calibration.py#L1318) | Source/calendar isolation in cohort grouping | `gkey` uses `(protocol_hash, def_hash, horizon, currency, p_start, p_end)` and omits `source_id` and `calendar`. Probe with two events sharing `protocol_hash`/`event_definition`/`horizon`/`currency` but using `FEED_A`/`TWSE` vs `FEED_B`/`NYSE` pooled both into 1 cohort (`['E1', 'E2']`). | Either include `source_id`/`calendar` in `gkey` or explicitly assert they are pinned by `protocol_hash` in contract docs/validation before multi-source real data. |
| `AS-05` | `LOW` | [scripts/stat_probability_calibration.py](../../scripts/stat_probability_calibration.py#L1410-L1411), [scripts/agent_forecast_registry.py](../../scripts/agent_forecast_registry.py#L783-L785) | Denominator naming clarity | Probe with a `FORECAST` + `REJECT` + `PENDING` event returned `resolved_scorable_count=0`, `rejected_scorable_count=1`, `pending_count=1`. Both modules are mutually consistent (`scorable` = `status == "FORECAST"`), but `rejected_scorable_count` is a subset of `valid_forecast_count`, not `resolved_scorable_count`. | Document the subset relationship explicitly; optionally add `rejected_resolved_scorable_count` in a future schema version. |
| `AS-06` | `LOW` | [scripts/stat_probability_calibration.py](../../scripts/stat_probability_calibration.py#L1485-L1520) | Abstention fallback status accuracy | Probe passing a pre-saved fallback for a normal `FORECAST` event (not `ABSTAIN`) reported `abstention_scenario.status = "EVALUATED_SEPARATE_FALLBACK"` with `substituted_abstain_count = 0`. | Return `NOT_EVALUABLE_NO_ABSTAIN_SUBSTITUTED` (or reject unused fallbacks) when `substituted_abstain_count == 0`. |
| `AS-07` | `LOW` | [tests/test_agent_stat_integration.py](../../tests/test_agent_stat_integration.py), [scripts/agent_forecast_attribution.py](../../scripts/agent_forecast_attribution.py#L398-L403) | Integration test coverage & multi-label exclusion note | Cross-module tests cover `FIXED_CONSTANT` baseline only (no `HISTORICAL_PRE_CUTOFF` end-to-end test, no explicit `UNRESOLVED`/`DELISTED` parity assertion on `_build_synthetic_stream()`, no non-ASCII `event_definition` hash check). In `agent_forecast_attribution.py:398-403`, rows that are both non-`FORECAST` and non-`RESOLVED` increment both counters (`sum(excluded_counts.values())` may exceed `n_excluded_rows`). | Add targeted integration tests for `HISTORICAL_PRE_CUTOFF`, `UNRESOLVED`/`DELISTED`, and document multi-label `excluded_counts`. |

---

## 5. Pause status, residual risks, and owner decisions required

- **`STAT` feature expansion status:** **STILL PAUSED** (as recorded in [ADR 0018](../adr/0018-agent-forecast-calibration-handoff.md#L29), [HANDOFF.json](HANDOFF.json), and [OPEN_SOURCE_TOOLS_AUDIT_202612.md](OPEN_SOURCE_TOOLS_AUDIT_202612.md#L41)). This review record closes the *offline audit gap* for PR #393/#400 (`AGENT-STAT-INTEGRATION`) but **does not lift the pause**.
- **Residual risks / unverified items:**
  - No human independent review has been performed.
  - Real/private data, multi-period rebalancing, prospective sample accumulation, statistical power, calibration accuracy, and investment value remain unverified/unauthorized.
  - `AS-01` and `AS-02` should be resolved before any multi-source, unmaterialized-event, or custom-rule real-data cohort is evaluated.
- **Explicit owner decisions needed before proceeding:**
  1. Whether to remediate `AS-01`–`AS-07` before evaluating any real cohort (recommended for `AS-01`/`AS-02`).
  2. Whether to (a) formally lift the `STAT` pause, or (b) explicitly authorize `BAYES 0.1` (`scripts/bayes_event_rate.py` + `tests/test_bayes_event_rate.py`) as an isolated pure-stdlib research module that does not alter `STAT` `calibration.v1` or `AGENT` `forecast.v1`.

---

## 6. Rollback

Documentation-only change (`docs/development/AGENT_STAT_INDEPENDENT_REVIEW_202612.md` and `docs/development/HANDOFF.json`). Revert this PR commit via a reviewed PR; no runtime code, schema, workflow, or research evidence is mutated.
