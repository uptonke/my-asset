---
name: release-governance
description: Prepare evidence-bound PRs, merges, releases, deployment and rollback without conflating authorization or validation levels.
---

# Release governance

Read [verification before completion](../verification-before-completion/SKILL.md), [code review](../code-review/SKILL.md) and the [PR template](../../../.github/pull_request_template.md).

Identify exact base and head, scope, required gates, evidence and remaining risks. Review diff and fresh checks for the candidate; a passing workflow is not evidence of live deployment. Owner approval to implement is distinct from approval to merge, deploy, migrate, publish a tag, spend or modify data.

For a release, bind approvals and exceptions to exact immutable target and gate; preserve stricter module-specific rules. No automatic promotion or trade authority. Do not retag or overwrite historical releases. Describe rollback that preserves immutable records; never delete evidence to simulate failure.

After an authorized merge, verify actual main SHA, relevant post-merge checks and separately authorized deployment evidence. Report missing checks as pending. Use the existing [AGENT conditional release](../../../docs/AGENT_V200_CONDITIONAL_RELEASE.md) as an example of narrow exception handling, not permission to broaden it.

Design reference: [Superpowers](https://github.com/obra/superpowers).
