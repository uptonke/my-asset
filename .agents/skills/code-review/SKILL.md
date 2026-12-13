---
name: code-review
description: Review actual PR diffs against requirements, financial semantics, tests and release boundaries before recommending merge.
---

# Code review

Read the approved scope and base/head SHAs, then inspect the actual diff and affected callers. Use [financial research validation](../financial-research-validation/SKILL.md) and [verification before completion](../verification-before-completion/SKILL.md).

Check correctness and regression risk, data/time/currency conventions, authorization and privacy, failure modes, compatibility, missing tests, source/runtime parity, operational impact and rollback. Check whether tests would detect the defect, not just whether a test file exists.

Report findings with severity (BLOCKER, HIGH, MEDIUM, LOW), file/line, violated invariant, evidence, plausible impact and a specific correction. Mark uncertain findings as hypotheses. Review should be independent where feasible; if the implementer self-reviews, disclose it.

Block merge recommendations for unresolved correctness/security blockers, failed required gates, or unapproved scope expansion. Do not label unexecuted checks as passing. Report exact reviewed commit, residual risks and evidence gaps. Owner authorization remains necessary for merging and separately for production operations.

Design reference: [Superpowers](https://github.com/obra/superpowers).
