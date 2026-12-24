# ADR 0018 — AGENT forecast.v1 / forecast.attribution.v1 to STAT calibration.v1 handoff boundary

- **Date:** 2026-12-24 (Asia/Taipei)
- **Status:** Proposed (cross-module offline contract boundary; no live collection, model ranking, promotion, execution, ledger write, or deployment authority)
- **Base commit (`origin/main`):** `b1feba359ab2aab68cc0096b564374fc521e576c` (PR #396; post-PR #393 `a7dbe8c80ab1eb9d4f705186333892792aca72fb`, PR #391 `caa86b66520216026ed5cb6cb0d1392d98207267`, PR #389 `10dc113db66b2e9eb5498b9380e2bb42e5cd2cf2`)
- **Affected modules:**
  - Producer (merged, offline): `scripts/agent_forecast_registry.py` (`forecast.v1`), `scripts/agent_forecast_attribution.py` (`forecast.attribution.v1`), `tests/fixtures/agent_forecast_registry_v1.jsonl`, `tests/fixtures/agent_forecast_p1_attribution_v1.json`
  - Consumer (merged via PR #393, offline): `scripts/stat_probability_calibration.py` (`calibration.v1`), `tests/test_stat_probability_calibration.py`
- **Supersedes / Superseded by:** None (extends [ADR 0007](0007-statistical-integrity.md); preserves [AGENT 2.0 conditional release](../AGENT_V200_CONDITIONAL_RELEASE.md) and [AGENT release gate](../AGENT_V2_RELEASE_GATE.md); renumbered from draft 0017 because [ADR 0017](0017-dev-partitioned-handoff-archive.md) merged first via PR #396)

## Context

`AGENT` P0 (`forecast.v1`, PR #389) and P1 (`forecast.attribution.v1`, PR #391) establish a deterministic, offline, append-only flow from frozen candidate universe registration through settlement, `as_of` replay, and matched selected-vs-unselected attribution.

Downstream probability scoring and calibration diagnostics (`calibration.v1`) belong to the separate `STAT` workstream (merged via PR #393 at `a7dbe8c80ab1eb9d4f705186333892792aca72fb`, CI runs `51489643242` and `51489643236` attempt 1 `SUCCESS`).

Without an explicit cross-module boundary, consumer code could diverge from producer semantics—for example, by imputing `0.5` for abstentions, dropping rejected forecasts from scoring, treating missing/delisted returns as zero, or coupling counterfactual attribution back into `PERF` ledgers or `AGENT` release gates.

## Decision

Establish a **one-way, immutable, digest-bound offline handoff** between `AGENT` and `STAT`:

1. **Ownership separation**
   - `AGENT` owns `forecast.v1` (event/universe/forecast/decision/outcome recording and `as_of` replay) and `forecast.attribution.v1` (matched selected-vs-unselected comparison and 4-way separated report).
   - `STAT` owns `calibration.v1` (Brier, BSS against pre-fixed baselines only, exact log-loss without silent epsilon clipping, fixed-bin reliability, calibration slope `NOT_ESTIMABLE` guards, and abstention counterfactuals).
   - `PERF` remains a strictly read-only comparison reference (`ledger_mutated=false`).

2. **Immutable handoff invariants**
   - **Digest binding:** Downstream consumers must verify `protocol_hash`, `universe_hash`, and/or `reproducible_digest` (no silent acceptance of modified logs or replays).
   - **Frozen universe & `MISSING` derivation:** `UNIVERSE` is frozen before forecasts; `MISSING` is derived by comparing frozen `(event_id, expected_model_version)` slots against received records, never injected as an input forecast status.
   - **Point-in-time ordering:** All timestamps are timezone-aware ISO 8601. Enforce `frozen_at <= issued_at`, `available_at <= issued_at <= cutoff < target_at`, `issued_at <= decided_at <= cutoff`, and `observed_at >= target_at` for `RESOLVED` / `UNRESOLVED` settlements. Revisions require `supersedes == outcome_version - 1`, `revision_reason`, and monotonic `observed_at`.
   - **Missingness ≠ zero / no imputation:** `ABSTAIN`, `NO_DATA`, `ERROR`, and derived `MISSING` carry `p=null` (never imputed to `0.5`). `PENDING` and `UNRESOLVED` carry `y=null`. `DELISTED`, `MISSING_QUOTE`, and `UNVALUABLE` observations stay explicitly unvalued (`total_return=null`) and block spread calculation when present in either matched arm.
   - **Rejected forecasts remain scorable:** `action=REJECT` never deletes or mutates `p`; `FORECAST + RESOLVED` rows remain eligible for probability scoring in `calibration_handoff_rows` regardless of policy action.
   - **Boundary probabilities:** `p ∈ {0, 1}` are valid probabilities for Brier scoring; log-loss must NOT fabricate an arbitrary clipping epsilon (emit explicit status/null for boundary/certain-wrong handling per module contract).
   - **Four-way separation:** Probability error (`forecast_error`), conditional payoff error (`conditional_pnl_error`), policy exclusion effect (`policy_exclusion_effect`), and actual performance reference (`actual_performance_reference`) must remain separate blocks. Single-horizon counterfactuals are hypothetical observed scenarios, never ground truth for unobserved outcomes.
   - **Authority flags preserved:** Every artifact keeps `research_only=true`, `performance_quality="NOT_MEASURED"` on producer records, and `execution_permission`, `ranking_permission`, `ledger_write_permission`, `pit_permission`, `provider_permission`, and `automatic_retry_permission` all `false`.

3. **Alternatives considered**
   - *No ADR (implicit coupling):* Rejected due to cross-module schema drift risk already visible as PR #393 and PR #389/#391 evolved concurrently.
   - *Merge `STAT` calibration metrics directly into `agent_forecast_registry.py`:* Rejected to preserve clean module ownership and keep P0 recording independent of statistical inference policy.

## Constraints, costs and downside risks

- Pure offline Python stdlib contract only; no runtime service, database migration, scheduler, provider call, or frontend bundle impact.
- PR #393 consumes the `forecast.v1` JSONL format directly; keeping producer and consumer changes strictly schema-versioned avoids silent divergence.
- Passing synthetic fixture parity cannot establish real-world statistical power, calibration accuracy, or investment performance.

## Verification evidence and outstanding gaps

- **Merged producer and consumer evidence:**
  - PR #389 (`636b95f506ef8506d876ad0820077e1ce375574c` → merged `10dc113db66b2e9eb5498b9380e2bb42e5cd2cf2`): Validation Gate run `51487261560` attempt 1 `SUCCESS`; Validate Performance Attribution run `51487261459` attempt 1 `SUCCESS`.
  - PR #391 (`aad121bb3588b76d62b211b8801281d4578f9477` → merged `caa86b66520216026ed5cb6cb0d1392d98207267`): Validation Gate run `51488497758` attempt 1 `SUCCESS`; Validate Performance Attribution run `51488497751` attempt 1 `SUCCESS`.
  - PR #393 (`f99a30abe6b913d5b3ee0073305b2db86bfa8990` → merged `a7dbe8c80ab1eb9d4f705186333892792aca72fb`): Validation Gate run `51489643242` attempt 1 `SUCCESS`; Validate Performance Attribution run `51489643236` attempt 1 `SUCCESS`.
- **Outstanding gaps:**
  - End-to-end automated cross-module regression fixture pinning `agent_forecast_attribution.py` `calibration_handoff_rows` directly into `stat_probability_calibration.py` remains optional follow-up work.
  - Real/private data, multi-period rebalancing, formal prospective collection, and independent review remain `PENDING`.
  - Owner approval of this ADR itself remains `Proposed` until explicitly accepted.

## Rollback / reversal

Revert this documentation commit via a reviewed PR. No runtime code, schema, workflow, or research evidence is modified by this ADR.
