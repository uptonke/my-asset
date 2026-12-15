# STAT 0.0.0 — Statistical integrity and interpretation governance

Status: proposed, documentation-only foundation. Inspected main: 88fe21a33e8d3ff24dfeb9aa93cddc717c9ebee1 (2026-12-15). No runtime, financial calculation, schema, operational schedule, provider or authority changes. See [ADR 0007](../adr/0007-statistical-integrity.md).

## User-visible problem and scope

Correct numerical outputs can support an invalid comparison when cohort composition, metric definitions, weights, periods or coverage differ. A dashboard should distinguish actual portfolio outcomes from standardized research contrasts and restrict unsupported comparative or causal statements. No actual portfolio defect or reversal is established by this inventory. The example below is original synthetic data, not a live result.

## Scoped reuse inventory

Observed source and contract locations at the inspected SHA (not an exhaustive call graph or current production attestation):

| Area | Existing control / evidence | Candidate gap to verify before coding |
| --- | --- | --- |
| PERF | [Attribution builder](../../scripts/build_performance_attribution.py) (window_pnl, windows_for); [decision attribution](../DECISION_ATTRIBUTION_V45.md) uses Dietz denominator, matched BF weeks, Carino linking and explicit residuals. [Performance semantics test](../../tests/test_performance_semantics.mjs) covers denominator, XIRR and source compatibility. | Cross-card denominator, date, source, exclusion and metric semantics; never apply count-weighted pooling to linked or nonlinear metrics. |
| PERF research | [Matched engine](../../scripts/performance_matched_research.py#L283) checks same initial weights/start and contiguous common completed prefix; common calendar and partial risk coverage. | Diagnostic comparison of full versus common cohort; preserve original matched result and failure rows. |
| ECON | [Registry](../../scripts/econometrics_trial_registry_v1713.py) retains exported status, source and spec hashes; [frozen protocol](../ECON_PROSPECTIVE_REGISTRY_V1713.md) requires complete origins, archives, horizons and no retrospective tuning. Existing DSR/PBO/RC-SPA are distinct from aggregation reversal. | Evidence coverage and group composition across comparable reported metrics; no new frozen-protocol fields or fingerprint changes. |
| OPT | [Penalty robustness](../../scripts/mc_optimizer_penalty_robustness_v210.py) contains matched, stability and multiplicity diagnostics. | Report context, not replace existing paired tests, risk/return engine or ex-ante regime definitions. |
| AGENT | [Decision quality](../../scripts/agent_evidence_decision_quality_v198.py), [prospective cohorts](../../scripts/agent_evidence_prospective_v199.py) (fixed 26-week rolling view), [conditional release](../AGENT_V200_CONDITIONAL_RELEASE.md). | Verify outcome denominators and common eligibility, failure/hold/abstain semantics; prevent unsupported superiority/causality language. No release-gate change. |
| AOS | [Benchmark](../../aos/financial_benchmark.py#L171) scores all planned slots, reports family rates and paired same-task/repeat contrasts, separates missing accounting. | Reuse paired output; diagnostic raw vs standardized comparisons only when compatible. Never rank real providers from synthetic evidence. |
| UI / AUDT | [Canonical source](../../assets/js/src/app.bundle.source.js), [architecture index](ARCHITECTURE.md), existing private report publication/readback. | Actual chart axes, units, sample, tooltip and data-gap audit not yet performed. No new publisher, tables or public private-data artifacts. |

Historical verification: PR 276 merged (head cb25a65c42af02ad14b8a65d6657baef801a3047, merge 28eabf766723a8fc71a18d18b06528a33b278086); run 49192600574 validate job 151331070366 reported successful AOS financial benchmark and matched evaluation step. This is historical synthetic coverage, not STAT acceptance or current runtime evidence. Current main push-run query returned no runs; do not infer failure or pass. Remaining source consumers, MC, chart-specific code and test/CI coverage require targeted inspection. Full offline architecture inventory not executed in this connector session.

## Proposed diagnostic contract (not an implemented API)

A producer adapter supplies an existing immutable metric identifier/version, direction of improvement, unit, currency where applicable, return/cost/benchmark convention, horizon, as-of and availability dates, source identity, cohort and group definition/version, observation/pair IDs (private only), eligibility and missing/excluded/failed/held/abstained counts, metric numerator/denominator or explicitly supported sufficient statistics, weighting rule and provenance. No generic pooling of arbitrary scalar metrics.

Validate uniqueness, disjoint/exhaustive groups, common eligibility and time availability, metric compatibility, nonnegative finite weights, positive valid denominators, reconciled counts and totals. Unknown is not zero. Distinguish unavailable data from a planned failure scored as failure under an existing benchmark contract. Keep original numerator and denominator visible; preserve full and paired cohort counts and reasons for exclusions. No silent intersection-based claim. Report full and matched results as distinct estimands. Missing subgroup or no common support blocks a universal comparison rather than extrapolating. Group definitions and reference weights must be frozen before outcomes are inspected; exploratory groups explicitly labeled and never promoted by STAT.

Suggested statuses: NOT_APPLICABLE, INSUFFICIENT_EVIDENCE, INCOMPATIBLE, DESCRIPTIVE_NO_REVERSAL, DESCRIPTIVE_REVERSAL. Status is per claim; no global PASS or formal inference. A descriptive no-reversal result is not proof of absence of confounding. Warnings do not change published financial values. All outputs research_only=true; execution_permission=false; no ledger, policy, release, provider or model-promotion authority. Unknown/unrecognized schema or stale source fails closed for the comparative claim, not for unrelated financial reporting.

### Initial aggregation algorithm and independent witness

Limit first implementation to exact integer counts for a declared binary outcome and compatible eligibility. For arm a and group g with successes s and trials n, rate r=s/n. Raw rate = sum(s)/sum(n), standardized rate = sum(w_g*r_g), with common nonnegative weights summing to one, defined independently of observed outcome. Use exact rational arithmetic for direction and equality for count inputs. Require all declared groups to have positive denominators in both arms; ties are not strict reversals. Detect strict reversal only when all comparable group differences have the same nonzero sign and the raw pooled difference has the opposite sign. Mixed group directions or composition effects without strict reversal are distinct descriptive findings; report group and raw effects, standardized contrast and counts. No causal conclusion. Dependence, small samples and multiple testing remain limitations; formal inference out of scope.

Synthetic fixture: A=(90/100,2/20), B=(19/20,20/100); A pooled 92/120=76.6667%, B pooled 39/120=32.5%; B leads each group (5 and 10 pp). Equal reference weights yield A=50%, B=57.5%; raw B-minus-A=-44.1667 pp, standardized +7.5 pp. Assert exact fractions, arm-swap sign symmetry, group-order invariance, identical composition cannot reverse under strict within-group direction. Negative fixtures: missing arm/group, zero denominator, noninteger counts, successes > trials, duplicate IDs, mixed direction, ties, invalid weights, incompatible metric/time/source, missing/failed slots and post-outcome group definitions. No actual data.

TWR, XIRR/MWR, Sharpe, VaR, ES, volatility and regression alpha are not generally count-weighted averages of group metrics. Use canonical engine on compatible raw inputs only after separate review; until then NOT_APPLICABLE. Do not standardize actual portfolio returns to imply earned P&L. No change to existing metric formulas, training/test separation, frozen registry or release thresholds.

## Dependency-ordered roadmap and gates

Versions are proposed milestones, not mandatory PR count. Combine small compatible steps only with a bounded diff and explicit tests. Each implementation requires a synthetic independent expected result, failing regression where feasible (or labeled mutation witness), positive/boundary/negative tests, and reviewed exact-target CI. No runtime integration until adapters and claim semantics are reviewed.

| Version | Scope / expected acceptance |
| --- | --- |
| 0.0.0 | Scoped inventory, proposed ADR, roadmap, handoff. Documentation-only; existing Validation Gate and diff review. |
| 0.1.0 | Offline comparison input contract, source/time/units/coverage/denominator guards; reject mismatches, null vs zero, duplicate IDs, unsupported pooling. |
| 0.2.0 | Binary-count strict reversal and standardized contrast; exact independent fixture above, ties, invariance and missing-support negatives. |
| 0.3.0 | Predeclared window sensitivity and common-cohort coverage; no favorable subset, no future data, no post-hoc claims. |
| 0.4.0 | Descriptive distribution, median vs mean, uncertainty and structured claim boundaries; no automatic significance, causal inference or model ranking. |
| 0.5.0 | Audit actual UI charts: axes, units, truncated baselines disclosed, gaps, sample/date/denominator, accessible labels; no rule forcing all line axes to zero. Canonical JS + existing builder/parity only if changed. |
| 0.6.0 | Read-only PERF/ECON/MC/OPT adapters; exact original metrics unchanged; fixture parity, stale/missing handling, frozen-protocol fingerprints unchanged. |
| 0.7.0 | AGENT/AOS evidence/claim adapters; no authority or provider changes; unsupported comparative claims marked unavailable, preserve original evidence and release conditions. |
| 0.8.0 | Consolidated adversarial fixtures and cross-language parity if a second implementation is actually needed. Existing CI entry first; no added schedule. |
| 0.9.0 | Independent changed-scope review, exact-target CI, integration checks and separately authorized read-only runtime/UI evidence where applicable. |
| 1.0.0 | Explicit owner review and immutable release only after scoped gates; any missing evidence stays pending, no automatic production activation. |

Implementation candidate seam: offline Python diagnostic library, synthetic tests under tests/, existing Validation Gate; JS presentation consumes versioned results rather than duplicating the math. No new runtime imports or API in this phase. Reassess actual files, contracts, required test runners and open PRs before each next implementation. Public outputs restricted to synthetic data; any eventual real diagnostics use existing private boundaries and separate approved integration. Rollback for this phase: reviewed revert of documentation/hand-off changes. Later adapter rollback must remove diagnostic display/attachment without changing source metrics or frozen evidence.

## Acceptance and next action

Required for this candidate: exact diff limited to docs and handoff; links and references reviewed; existing Validation Gate including handoff schema; independent review where feasible (implementer self-review disclosed otherwise). No financial runtime or production integration gates for docs-only changes. No test result or live evidence is asserted for this candidate before actual readback. Next: inspect and implement 0.1.0 + 0.2.0 only after foundation review; keep the current AOS pilot boundaries intact.
