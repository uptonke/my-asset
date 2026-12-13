---
name: writing-plans
description: Turn agreed requirements into bounded, evidence-oriented implementation tasks for my-asset.
---

# Writing plans

Use the [requirements review](../requirements-review/SKILL.md) and [repository instructions](../../../AGENTS.md).

Record base SHA, affected files, expected behavior, non-goals, dependencies, deployment boundary and rollback. Break the work into small independently testable steps; do not split versions just to increase PR count.

For each step specify:
- observable behavior and test fixture;
- expected failing test or reproduction, implementation and passing test;
- relevant workflow, acceptance output, and any separate live validation;
- whether source/runtime bundle regeneration is necessary.

For quantitative behavior, use [financial-tdd](../financial-tdd/SKILL.md) and [financial-research-validation](../financial-research-validation/SKILL.md). Never schedule production operations merely to prove an offline change.

Before PR creation compare actual diff against plan and report unexecuted checks. Keep unrelated existing work intact. Record policy exceptions separately from normal PASS.

Design reference: [Superpowers](https://github.com/obra/superpowers).
