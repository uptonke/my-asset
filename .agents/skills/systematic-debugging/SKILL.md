---
name: systematic-debugging
description: Investigate reproducible failures and unexpected my-asset behavior before changing code or data.
---

# Systematic debugging

Read [repository instructions](../../../AGENTS.md), the [case template](../../../docs/development/DEBUG_CASE_TEMPLATE.md) and the [Git workflow & bisect SOP](../../../docs/development/DEV_GIT_WORKFLOW.md).

1. Capture exact symptom, commit, workflow/run/attempt, environment, expected/actual values and error class. Reproduce with a minimal synthetic or read-only case where possible. If reproduction is unavailable, mark the root cause unconfirmed.
2. Trace upstream to downstream: provider and publication time, source identity/anchor, calculation and unit, storage/readback, browser rendering. Compare with a known-good case under identical inputs; locate the first divergent boundary (use offline `git bisect` in a detached worktree with an external classifier script when isolating a deterministic historical regression). Never print secrets or private rows.
3. Form one falsifiable hypothesis and test it independently. Distinguish symptoms, contributing factors and confirmed root cause. Do not tune thresholds, suppress errors, delete records, retry blindly or treat stale cached results as a repair.
4. Add a regression or fault witness using [financial TDD](../financial-tdd/SKILL.md); implement the minimal fix, rerun original symptom and relevant regressions, inspect actual diff and record remaining limits. If repeated hypotheses fail, reassess the architecture and evidence rather than accumulating speculative fixes.

Use disposable environments for injected failures and rollback exercises. Live operations require separate authorization. A historical NAV repair, migration or provider retry is not automatically authorized by a diagnosis.

Design reference: [Superpowers](https://github.com/obra/superpowers), adapted to portfolio data and research workflows.
