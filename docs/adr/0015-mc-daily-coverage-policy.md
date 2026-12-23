# ADR 0015 — Daily training coverage policy and span-stratified evaluation

Proposed · 2026-12-23 · MC 2.8.3 · RESEARCH_ONLY
Reviewed base `d6c3c633c7434a88fd49f7b60e6e177091202a62` (PR #361 merged). Extends ADR 0014 without superseding its chronology or exposure identities.

## Context and trade-off

ADR 0014 proposed a 730-calendar-day / 500-complete-day non-bridged feasibility screen (`CALENDAR_730_STRICT`).
Offline verification in PR #356 and PR #361 established that strict 1-calendar-day equity pairs yield at most
four pairs per week (Mon→Tue through Thu→Fri), so any equity or mixed TW/US portfolio fails the 500-row
threshold over 730 calendar days (`BLOCKED_INSUFFICIENT_COVERAGE`).

Two viable alternatives were compared in `scripts/monte_carlo_daily_coverage.py`:

| Policy | Coverage (1095 calendar days) | Interval spacing | Weekend / holiday gap risk |
| --- | --- | --- | --- |
| `CALENDAR_1095_STRICT` | ~560–600 single market; tight near 500 when TW/US holidays stack | Exact 24h (`span == 1`) | Excluded — systematically misses Fri→Mon and holiday gap losses |
| `COMMON_OPEN_SESSION_500` | ~680–750 sessions (comfortable margin) | Uneven (`span == 1` vs `span == 3` vs `span >= 4`) | Retained — captures overnight weekend/holiday jump tail |

## Proposed decision

1. Use **`COMMON_OPEN_SESSION_500`** as the **primary offline research policy** because omitting weekend and
   holiday jump losses creates a larger downside understatement risk than uneven session-interval spacing,
   and cross-market holiday stacking can push `CALENDAR_1095_STRICT` below 500 rows.
   - Missing open sessions and carried-forward closure marks remain strictly excluded and break the sequence
     (never bridged). Only scheduled closures may span multiple calendar days, tagged via `calendar_span_days`.
2. Retain **`CALENDAR_1095_STRICT`** as a **diagnostic control** (`strict_span1_only_control`) evaluated on
   identical `span == 1` target dates without relaxing `min_strict_train` (no look-ahead).
3. Require **span-stratified evaluation** via `scripts/monte_carlo_daily_span_eval.py`:
   - Report `all`, `span_eq_1` (single-day weekday), and `span_gt_1` (weekend/holiday) separately.
   - Never run Christoffersen Markov independence tests on non-contiguous filtered strata (`span_eq_1`, `span_gt_1`).
   - Surface `span_gt_1 - span_eq_1` exceedance-rate and pinball deltas via `summarize_span_risk_bias` so
     weekend under-coverage is visible instead of hidden inside pooled averages.

## Constraints, gaps and rollback

- Offline `RESEARCH_ONLY` modules; no live vendor data, timestamp precision check, storage budget, DB write,
  migration, scheduler change, deployment or weekly MC 2.6.16 / 2.7.12 modification.
- Unscaled session-interval GARCH(1,1)-FHS treats `span > 1` rows as single steps; explicit duration-aware
  variance scaling remains future research work once real timestamped coverage is verified.
- Roll back by closing this PR or reverting the isolated commits on `feat/mc-283-daily-span-eval`.
