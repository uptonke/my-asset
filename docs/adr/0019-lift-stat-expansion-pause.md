# ADR 0019 — Lift offline STAT feature-expansion pause

- **Date:** 2026-12-26 (Asia/Taipei)
- **Status:** Accepted (owner explicitly authorized on 2026-12-26 to lift the `STAT` offline feature-expansion pause after PR #412 review and merge)
- **Base commit (`origin/main`):** `dabf034cc4f65277f0102cb1afa85bd4a0619725` (post-PR #412 `AGENT × STAT` offline independent review)
- **Affected modules:**
  - `STAT` (`scripts/stat_probability_calibration.py`, `calibration.v1`)
  - `AGENT` handoff (`scripts/agent_forecast_attribution.py`, `forecast.attribution.v1`)
  - Future scoped offline research branches (e.g., `BAYES 0.1` once separately scoped/authorized)
- **Partially supersedes:** [ADR 0018](0018-agent-forecast-calibration-handoff.md) Decision item 1, bullet 5 (the pause clause only). All immutable handoff invariants, ownership boundaries, and authority flags of ADR 0018 remain in force.

## Context

[ADR 0018](0018-agent-forecast-calibration-handoff.md) paused `STAT` feature expansion after PR #400 pending independent review, sufficient sample size, or separate owner authorization.

On 2026-12-26 (Asia/Taipei), PR #412 (`dabf034cc4f65277f0102cb1afa85bd4a0619725`) merged:
- Backfilled verified PR #400 CI evidence (Validation Gate run `51493750351`, Validate Performance Attribution run `51493750324`, attempt 1 `success`).
- Recorded the AI-assisted offline independent review (`docs/development/AGENT_STAT_INDEPENDENT_REVIEW_202612.md`) with verdict `CONDITIONAL_GO_OFFLINE_ONLY` (0 `BLOCKER`, 0 `HIGH`, 2 `MEDIUM`, 5 `LOW`).

The owner explicitly directed:
1. Merge PR #412 (completed at `dabf034cc4f65277f0102cb1afa85bd4a0619725`).
2. Remediate `AS-01` and `AS-02`.
3. Formally lift the `STAT` feature-expansion pause.

## Decision

1. **Formal pause lift (offline research scope only):**
   - The `STAT` feature-expansion pause clause in ADR 0018 is formally **lifted** for scoped, deterministic, offline research changes reviewed via isolated branches/PRs with synthetic fixtures and full regression verification.
   - `AS-01` (materialized-vs-declared frozen-universe coverage denominator clarity) and `AS-02` (guarding the `TOTAL_RETURN_GT_ZERO` return-sign check on `event_definition["rule"]`) are remediated alongside this ADR.

2. **Boundaries that remain unchanged (no expanded authority):**
   - All ADR 0018 invariants remain mandatory: `STAT` (`calibration.v1`) owns formal probability scoring; `calibration_handoff_rows` is not a replacement for full raw `forecast.v1` JSONL; missingness ≠ zero; no `0.5` imputation; `REJECT` forecasts stay scorable; boundary Log Loss stays exact (`INFINITE` / `null` / `infinite_error_count`, zero epsilon clipping); digest bindings and PIT ordering remain fail-closed.
   - **No** authorization is granted for live/private data, prospective collection, model ranking or promotion, execution, `PERF` ledger writes, database migrations, scheduler changes, or provider spending.
   - All artifacts retain `research_only=true`, `performance_quality="NOT_MEASURED"` on producer records, and all mutation/ranking/execution/PIT flags `false`.
   - Each subsequent workstream PR (including any future `BAYES 0.1` PR) still requires explicit scope review, RED → GREEN tests, CI verification, and separate owner merge approval.

3. **Alternatives considered:**
   - *Keep `STAT` paused indefinitely:* Rejected because the owner explicitly authorized lifting the pause for offline research after the PR #412 review and `AS-01`/`AS-02` fixes.
   - *Silently bypass the pause by renaming a new module:* Rejected per repository governance; lifting the pause requires an explicit incremented ADR.
   - *Edit ADR 0018 in place:* Rejected per [ADR README](README.md); prior accepted records stay intact and supersession is recorded in a new incrementing ADR.

## Constraints, costs and downside risks

- Pure offline Python stdlib and documentation changes only; no runtime service, database, scheduler, provider, or frontend bundle impact.
- Synthetic test success does not establish real-world statistical power, calibration accuracy, or investment performance.
- Remaining `LOW` findings (`AS-03`–`AS-07`) from PR #412 remain tracked as follow-up items before multi-source or non-ASCII real-data cohorts.
- No human independent review has been performed.

## Verification evidence and outstanding gaps

- Predecessor evidence: PR #412 merged at `dabf034cc4f65277f0102cb1afa85bd4a0619725` (Validation Gate run `51871453580` attempt 1 `success`).
- `AS-01` and `AS-02` RED → GREEN verification recorded in the implementing PR.
- Outstanding: real/private data, multi-period rebalancing, prospective sample collection, `AS-03`–`AS-07`, and human independent review remain `PENDING` / unauthorized.

## Rollback / reversal

Revert the PR containing this ADR and the `AS-01`/`AS-02` fixes via a reviewed revert PR. Reverting restores the ADR 0018 pause posture without mutating historical records or data.
