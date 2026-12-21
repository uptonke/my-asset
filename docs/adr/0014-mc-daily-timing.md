# ADR 0014 — Daily risk input availability

Proposed · 2026-12-21 · MC 2.8.1 · RESEARCH_ONLY
Reviewed base `b51026a161e647eec72b82feb16b8979c4da208b`. No supersession.

## Source review and decision

- `scripts/performance_market_data.py:yahoo_chart` checks symbol and exchange zone
  and maps daily epochs to local dates. A bar label cannot prove publication
  time. `scripts/performance_total_return.py` requests TWD=X. Preserve the FX
  direction and adjusted-price basis, but require separate availability evidence.
- `scripts/monte_carlo_research.py:prepare` requires seven-day spacing.
  `scripts/monte_carlo_dcc_prospective.py` freezes weights, identities, cash
  and training evidence. Reuse the concepts only. Weekly snapshots cannot
  establish daily holdings or authorize historical reconstruction.
- Prefer a common information cutoff for an offline proxy. Local closes are
  asynchronous and may dampen measured dependence. Synchronized intraday marks
  would reduce timing differences but require verified timestamped coverage,
  corporate actions, cost and retention estimates. Retain weekly-only operation
  until those gaps and the daily proxy policy are reviewed.

## Proposed contract for owner review

Every calendar day in Asia/Taipei, freeze inputs by 07:30. Decide and archive
before 08:00 for [08:00, next 08:00). Require actual observable time ≤
acquisition ≤ durable input record ≤ cutoff ≤ decision ≤ durable forecast
record < start. Store instants in UTC and retain exchange zone, local session,
calendar version, vendor, instrument, currency, adjustment basis and snapshot
identity. A delayed run misses the origin permanently. For scoring only,
use marks as of 08:00 at both boundaries, with independent acquisition and
record timestamps. Neither mark may enter the earlier forecast. Record the
outcome after end. Missing boundary evidence blocks scoring. This remains
an asynchronous valuation proxy even with identical cutoff times.

Use exchange calendars with DST and early closes. Require the latest expected
completed session per asset and FX pair. Tag scheduled closures separately,
allow prior marks only for explicit closure valuation, and exclude carried
marks from training. Require weekend crypto marks. Reject missing open-session
marks, duplicates, stale or revised-after-cutoff inputs. No implicit filling.
Freeze all positions and explicit TWD cash, with weights summing to one.
Missing exposure or unsupported holdings block the origin. Cash earns zero.
Use positive adjusted total-return proxy prices P and TWD per local unit F
(1 for TWD). Simple return = (P1 F1)/(P0 F0) − 1. Hypothetical fractional
loss = negative weighted sum of returns. No NAV, ledger or trading effects.

Proposed feasibility screen: last 730 calendar days, at least 500 complete
one-day rows shared by every holding, no bridging gaps. Count every eligible
date and report exclusions by reason, instrument and session. Compare only
identical origins, targets, input snapshots and units. Weekend and holiday
exclusions may make this infeasible. Measure before freezing any policy.

## Acceptance and handoff

| Gate | Evidence required | Status |
| --- | --- | --- |
| Chronology | Cross-midnight, both DST transitions, missing zones, each inverted pair, exact deadline and horizon | Offline guard and fixtures added, CI pending |
| Calendar and availability | Holiday vs missing, FX, crypto weekends, duplicate and stale marks, future perturbation invariance | Pending |
| Financial identities | Independent TWD conversion, cash and fixed-weight loss examples, missing exposure rejection | Pending |
| Feasibility | Full coverage audit, vendor receipt precision and storage budget | Unmeasured |

The guard checks supplied instants only. No producer integration, daily model,
protocol registration, weekly changes, migration, deployment or scheduler change.
Next review cutoff and coverage with the owner before implementing remaining
gates. Run full synthetic MC acceptance in CI. Private evidence remains
unverified. Roll back by reverting this isolated change without touching archives.
