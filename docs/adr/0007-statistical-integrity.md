# ADR 0007 — Statistical integrity as a diagnostic boundary

Date: 2026-12-15. Status: Proposed. Reference main: 88fe21a33e8d3ff24dfeb9aa93cddc717c9ebee1.

## Context and decision

Existing PERF, ECON, OPT, AGENT and AOS controls already cover parts of matching, source identity, denominators and research governance. Cross-consumer interpretation remains a candidate gap, not a proven production defect. Propose STAT as a small offline deterministic diagnostic contract with explicit adapters, not another financial engine or authorization gate. Preserve original values and existing research-only boundaries. See [STAT foundation and roadmap](../development/STAT_V000.md).

## Alternatives and costs

No change avoids maintenance but leaves interpretation audit fragmented. Separate per-module implementations can diverge. A shared engine rewriting financial values would increase regression risk and is rejected. A shared diagnostic seam requires versioned metric semantics, provenance, coverage, careful adapter review and ongoing parity tests; keep unsupported metrics unavailable and avoid duplicating nonlinear calculations. A false warning may obscure legitimate results; a missing warning may create false confidence. Diagnostic status therefore never implies statistical validity or causal proof.

## Constraints and evidence

No new dependency, schedule, DB, provider, permission, frozen protocol change, private publication or execution in this phase. Use existing deterministic calculation and private-source authorities. Strict reversal first limited to compatible binary-count inputs, exact independent fixtures and predeclared groups/weights; no formal inference. AOS benchmark historical synthetic evidence and scoped source inspection are recorded in the foundation. Full inventory, current-target CI, independent review and later integration/runtime evidence remain pending as applicable. Owner authorization to start development is not approval of release or live integration.

## Reversal

Documentation-only revert for this ADR. Future adapter disable/revert must leave canonical metrics, source records and historical evidence intact. No supersession of existing ADRs or module policies.
