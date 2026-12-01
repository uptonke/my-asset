# Actual Portfolio Management v4.2 / v4.3

Engine release v4.3, independent of the old frontend architecture release numbering.

## v4.2 policy governance

Existing illustrative policy remains unapproved: VT 60%, 0050.TW 20%, BOXX 10%, GLDM 5%, BTC-USD 5%. No weights selected or approved for the user. TWD valuation, USD FX translation where relevant, provider distribution-adjusted ETF proxy returns (BTC spot), reset at observed NAV boundaries; USD BOXX is not TWD risk-free. These are existing engineering conventions, not a strategic allocation recommendation.

New report has separate illustrative and approved lanes. The approved lane starts only at the first observed NAV opening boundary on/after the first approved effective date. Changes within an observed interval are applied from the next opening boundary, never retroactive. Every period stores policy version and weights. Link only contiguous matched intervals; report gaps and policy-scope exclusions separately. Recorded NAV Modified Dietz (raw external ledger flows) is not exact TWR or broker-certified. Benchmark-only matching does not require holdings reconstruction; BF effects are attached only on the identical date/return basis. Old v2.5 remains a single-active-version diagnostic; old price BF stays illustrative. Do not use old v2.5 as a full approved policy timeline.

### Optional SQL installation, NOT approval

Install `sql/benchmark_governance_v42.sql` in Supabase SQL Editor once before approving a policy. No new columns; existing JSONB policy column, v2.7 invalidation/CAS and private backup are reused. The service-role-only append function checks explicit confirmation, exact old policy CAS, five numeric nonnegative weights summing to one, server-stamped approval, strictly future Taipei effective date and strictly increasing version dates. It preserves legacy approved record and prior versions. Fixed proxies/currency/reset/basis are frozen in every new record; changed methodology is rejected on read until supported by a later release. No direct policy rewrite via the app. A privileged SQL administrator can still bypass the append function; this is a controlled application workflow, not an immutable audit log or comprehensive database permission redesign.

Read the existing policy before any approval:
```sql
select attribution_benchmark_policy from public.portfolio_db where id=1;
```
When the user explicitly chooses weights/effective date, call append_benchmark_policy_v42 with the exact expected prior JSON (SQL NULL if absent), approved weights, future date, true. Do not invoke with example weights by default. Installing the RPC does not approve anything. No SQL installation needed for research-only evaluation of the current null policy. The v4.3 report uses existing private CAS. No raw ledger or NAV edits.

## v4.3 active risk

Use matched TWD portfolio/benchmark period returns. Group actual observed subperiods into exact nonoverlapping Saturday-to-Saturday 7-day blocks; compound subperiod portfolio and benchmark separately, then subtract. Missing anchors or invalid subperiods mean an excluded week, never interpolation. Extra intraweek snapshots do not double-weight a week. Different policy versions are assigned at each actual opening boundary. Sample may have gaps; TE uses the selected matched weeks and does not assume a continuous history for cumulative performance.

TE = sample sd(active weekly decimal returns) * sqrt(52). IR = mean weekly active return * 52 / TE, arithmetic annualization; no IR when TE is zero. Minimum 26 equal weeks for descriptive risk only. No claim of stationarity or significance. Show full benchmark-only sample, smaller BF-matched sample and narrower existing quality-screen-pass sample separately, with their own dates/count/TE/IR. No comparisons of TE contributions to a different sample.

Within each complete BF week link effects with existing Carino method. For each additive allocation/selection/interaction bucket and execution/other/NAV bridge component, TE contribution = Cov(component, active)/sd(active)*sqrt(52). Negative components may offset TE; contributions sum to BF-sample TE. Retain NAV bridge (measurement/method difference) and execution/other (not pure transaction costs). No causal skill attribution or security-level risk contribution. If matched/screened sample insufficient, withhold contributions rather than impute. All remain research-only; policy approval alone does not certify source valuation or broker reconciliation.

### Validation

Synthetic tests include timeline, prospective boundaries, no approval by default, zero-weight marks, BF return mismatch, missing Saturday, extra observation, distinct samples, negative contribution, zero TE and identity failure. Production data must be regenerated via Update Private Performance Attribution. Benchmark source fetch is separate from existing v2.5 diagnostic; no provider price fallback. Current exact weekly n and TE are unknown until run. Existing optimization models unchanged.
