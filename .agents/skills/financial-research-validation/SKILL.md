---
name: financial-research-validation
description: Review point-in-time, sample, cost, statistical inference and permission boundaries for my-asset research changes.
---

# Financial research validation

Use [financial TDD](../financial-tdd/SKILL.md) and relevant module contracts. Before drawing a comparison or inference, record:

| Control | Required evidence |
| --- | --- |
| Data availability | Distinguish observation/as-of time, recorded time and decision time; actual availability, source identity and common dates; reject future or mismatched observations. |
| Sample selection | Explicit universe, missingness, exclusions and failed/held trials; no favorable subset or survivorship assumption. |
| Train/test | Strict temporal order, no test-period feature fitting or tuning; future perturbation should not change earlier decisions; nested tuning when required. |
| Matched comparison | Same horizon, currency, initial conditions, baseline, dates, cash-flow and pricing conventions. |
| Costs and turnover | Self-financing trade identity, net returns, consistent one-way/gross convention and policy caps; no omitted cost in one comparator. |
| Statistics | Method assumptions, dependence, sample size, uncertainty, multiplicity and search scope; distinguish descriptive from formal inference. |
| Preregistration | Preserve exact frozen protocol and fingerprints; no retrospective registration, selective deletion or tuning on prospective results. |
| Permissions | No implicit promotion, execution, ledger mutation or new provider permission; missing evidence blocks the corresponding claim. |

Relevant existing evidence: [prospective protocol](../../../docs/ECON_PROSPECTIVE_REGISTRY_V1713.md), [DSR](../../../docs/ECON_RESEARCH_DSR_V179.md), [PBO](../../../docs/ECON_RESEARCH_PBO_V1710.md), [RC/SPA](../../../docs/ECON_RESEARCH_ROBUSTNESS_V177.md), [prospective registry tests](../../../tests/test_econometrics_research_governance_v1713.py), [optimizer tests](../../../tests/test_monte_carlo_optimizer_walkforward.py), [AGENT release](../../../docs/AGENT_V200_CONDITIONAL_RELEASE.md).

Use only controls relevant to the claim, explicitly justify non-applicability, and record blocked/inconclusive states. A green synthetic test cannot establish real statistical power, source coverage or investment performance. No change to the frozen protocol is authorized by this skill.
