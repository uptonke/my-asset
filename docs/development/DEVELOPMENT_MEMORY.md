# DEV development memory and handoff

The [handoff](HANDOFF.json) is a bounded public-safe snapshot maintained via reviewed changes. It supplements, not replaces, actual code, [ADRs](../adr/README.md), [AGENTS.md](../../AGENTS.md) and existing module policies.

## Session protocol

- Start: read current main SHA, open PRs, relevant handoff rows, actual run status and applicable skills. Compare snapshot baseline with current code; a changed main is normal, not proof of regression. Revalidate stale claims before acting.
- Checkpoint: record scope, current target, observed outcome, unresolved blocker and next action. Avoid duplicating full logs or historical context. Use a new ADR or test when a lesson changes a decision or behavior.
- End: update only meaningful public-safe milestones in a reviewed PR. Pending or unverified evidence stays explicit. No automated approval, release, deployment or private-data publication.

## Structured record

Version 1: baseline is the inspected 40-character commit; workstreams have id, status, scope, evidence and next; known issues have id, status, summary and next. Evidence is limited to target SHA and public GitHub run/PR numeric ID, not free-form URLs or private payloads. A positive status requires at least one reference, but existence, correctness and scope of those references must be reviewed independently. A past positive status describes that target only, not later main. No automatic global memory learning.

Text fields are intentionally short and must contain only public-safe engineering summaries. CI checks shape, limits, uniqueness, basic obvious credential patterns and positive-status evidence presence, not all possible sensitive content. Review remains necessary. Never store secrets, private financial data or full conversations here.

## Skill governance

[Registry](../../.agents/skills/registry.json) enumerates all project SKILL.md files. Each must have matching frontmatter name, nonempty description and an explicit AGENTS.md link. The offline checker verifies these rules, handoff schema and bounded text, with negative controls. It does not guarantee client loading, semantic adherence, evidence authenticity or branch protection.

Run `python scripts/dev_governance_v109.py` and `python -m unittest discover -s tests -p test_dev_governance_v109.py` from root. Existing Validation Gate runs both without adding a workflow or changing publication privileges.
