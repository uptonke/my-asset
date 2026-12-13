---
name: financial-tdd
description: Test changes to financial calculations, data contracts and research gates with deterministic fixtures and negative controls.
---

# Financial TDD

For behavior changes read the actual producer/consumer and existing tests. Define the formula, sign convention, units, denominator, source identity, valuation dates, sample and independent expected results before modifying code.

RED: create a failing regression against the old implementation, execute it, and record the expected failure. If the change is test-only and the current code is correct, a targeted in-memory negative control can demonstrate test sensitivity; label it as a mutation witness, not a historical bug reproduction. Do not count a syntax error or unrelated failure as a detected financial defect.

GREEN: implement the minimum behavior change and rerun the same test. Refactor only while the checks remain green. Do not weaken tolerance, remove unfavorable periods or replace missing values with zero to satisfy a test.

Test positive, boundary and adversarial cases: zero vs missing, nonfinite numbers, wrong units, cash-flow timing, currency conversion, exact accounting identities, invalid/stale/future evidence, cost and turnover constraints as relevant. Compare independent hand calculations, not a copy of the implementation. Specify absolute or relative tolerances and why they fit the units.

Use synthetic inputs and deterministic seeds; no network, secret, database mutation or provider invocation in unit tests. Add regressions to the relevant CI when possible. For quantitative research also read [financial-research-validation](../financial-research-validation/SKILL.md).

Reference checks: [performance semantics](../../../tests/test_performance_semantics.mjs), [cost walk-forward](../../../tests/test_cost_walk_forward.py), [optimizer walk-forward](../../../tests/test_monte_carlo_optimizer_walkforward.py), [DEV mutation witness](../../../tests/test_dev_financial_tdd.mjs).

Design references: [Matt Pocock skills](https://github.com/mattpocock/skills) and [Superpowers](https://github.com/obra/superpowers).
