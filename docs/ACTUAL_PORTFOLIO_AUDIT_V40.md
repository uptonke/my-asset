# Actual Portfolio Management v4.0 — Data & Attribution Audit

This is the **private attribution engine** version, distinct from the repository's architecture consolidation release v4.8. Existing v3.10.6a research remains unchanged.

## Source audit and roadmap

- v4.1: Existing actual P&L (recorded NAV change less external flows), Modified Dietz, cash bridge, captured NAV validation, split normalization and quarantine already exist. Do not rebuild these. Audit independently recomputes recorded-flow/P&L and Dietz identities, detects material residual, missing securities, endpoint-only decomposition, invalid captured NAV, unknown transaction type and unclassified cash flow. Arithmetic identity is not a broker reconciliation. Independent cash/broker statements and exact quote times are not available to this engine. Next: actual return chaining and money-weighted reconciliation with explicit provenance.
- v4.2: Existing historical and captured Brinson-Fachler, Carino, adjusted benchmark proxy, prospective policy approval and CAS already exist. Audit separates approved effective-date scope from missing data within scope and checks period identities. Illustrative weights are not an approved policy. Next: benchmark version history, policy transitions, comparable actual return basis.
- v4.3: Existing retrospective factor OLS/HAC, rolling factor attribution and absolute Euler risk are not active risk. Audit factor coverage/lag and linked contribution arithmetic. Next: common dates, exact same return basis, tracking error, information ratio and active contribution identity.
- v4.4: Existing exposure, absolute risk, ETF look-through and optimizer research are not approved policy. Audit model NAV, weight mass, Euler and look-through coverage. Next: separately approved actual portfolio targets and tolerance monitoring.
- v4.5: Existing explicit flow taxonomy and FX/P&L decomposition are not counterfactual trade decision attribution. Audit other flows, residual and decomposition coverage; do not infer unrecorded dividends or timing alpha.
- v4.6: Existing dashboard already exposes these modules. Add a compact decision-facing summary only after v4.1–5 evidence is available.

## Boundaries

No historical repair, SQL migration, policy approval, trading permission, optimizer change or public financial artifact. The audit is published only in existing private JSONB via existing CAS. Default diagnostic thresholds inherit existing engine (NT$10 or 0.1% opening NAV, factor lag >7 days, risk NAV gap >1%); arithmetic tolerances NT$0.02 and 1e-6 pp. Findings are engineering priorities, not investment recommendations. Production data have not been audited until the private workflow is regenerated. A pass is arithmetic only, not certification.
