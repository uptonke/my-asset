---
name: requirements-review
description: Review consequential or ambiguous my-asset changes before implementation; identify scope, constraints, assumptions and acceptance.
---

# Requirements review

Read [repository instructions](../../../AGENTS.md), [architecture](../../../docs/development/ARCHITECTURE.md) and relevant contracts. Inspect current code, tests, main SHA and existing work first.

1. State the user-visible problem and intended behavior, not just a version number.
2. Identify affected modules, canonical sources, data contracts, units, dates, side effects and non-goals.
3. Resolve questions from code and prior decisions first. For unresolved material tradeoffs, ask focused questions with options, a reasoned recommendation and downside. Do not repeatedly interview the owner for routine or already approved work.
4. Separate authorization to implement, merge, deploy, migrate, spend or change production policy. Do not interpret research results as approval.
5. State acceptance criteria, missing evidence, risks and rollback. For consequential architecture decisions record a proposed ADR; do not fabricate approval.
6. Hand off to [writing-plans](../writing-plans/SKILL.md). For small unambiguous fixes, a short plan in the PR is sufficient.

Design reference: [Matt Pocock skills](https://github.com/mattpocock/skills), adapted to this repository. This file is not an automatically installed runtime plugin.
