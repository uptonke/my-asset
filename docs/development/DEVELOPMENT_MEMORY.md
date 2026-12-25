# DEV development memory and handoff

The [handoff](HANDOFF.json) is a bounded public-safe snapshot maintained via reviewed changes. It supplements, not replaces, actual code, [ADRs](../adr/README.md), [AGENTS.md](../../AGENTS.md) and existing module policies.

## Session protocol

- Start: read current main SHA, open PRs, relevant handoff rows, actual run status and applicable skills. Compare snapshot baseline with current code; a changed main is normal, not proof of regression. Revalidate stale claims before acting.
- Checkpoint: record scope, current target, observed outcome, unresolved blocker and next action. Avoid duplicating full logs or historical context. Use a new ADR or test when a lesson changes a decision or behavior.
- End: update only meaningful public-safe milestones in a reviewed PR. Pending or unverified evidence stays explicit. No automated approval, release, deployment or private-data publication.

## Structured record

Version 1 (legacy), version 2 (legacy single-archive snapshot), and version 3 (active partitioned archive snapshot): baseline is the inspected 40-character commit; workstreams have id, status, scope, evidence and next; known issues have id, status, summary and next. Evidence is limited to target SHA and public GitHub run/PR numeric ID, not free-form URLs or private payloads. A positive status requires at least one reference, but existence, correctness and scope of those references must be reviewed independently. A past positive status describes that target only, not later main. No automatic global memory learning.

Text fields are intentionally short and must contain only public-safe engineering summaries. CI checks shape, limits, uniqueness, basic obvious credential patterns and positive-status evidence presence, not all possible sensitive content. Review remains necessary. Never store secrets, private financial data or full conversations here.

## Skill governance

[Registry](../../.agents/skills/registry.json) enumerates all project SKILL.md files. Each must have matching frontmatter name, nonempty description and an explicit AGENTS.md link. The offline checker verifies these rules, handoff schema and bounded text, with negative controls. It does not guarantee client loading, semantic adherence, evidence authenticity or branch protection.

Run `python scripts/dev_governance_v109.py` and `python -m unittest discover -s tests -p test_dev_governance_v109.py` from root. Existing Validation Gate runs both without adding a workflow or changing publication privileges.

## Bounded archive (version 2 — historical, now frozen legacy shard)

Read [HANDOFF_ARCHIVE.json](HANDOFF_ARCHIVE.json) when historical workstream context is relevant. Under V2, reviewed completed milestones with positive target-bound evidence were moved unchanged into that single file while keeping unresolved work and all known issues in `HANDOFF.json`, with 50-row and 64 KiB bounds, evidence and public-text checks, and unique IDs across both files. That file is now frozen untouched as a `sealed: true` legacy shard under the active V3 partitioned archive below. No automatic promotion or archival of pending work.

## Retention gate (STAT V095 candidate; extended for V3)

The checker accepts V2 pre-migration history and active V3 snapshots; once the base is V3, downgrade to V2 or V1 fails closed (`HANDOFF_DOWNGRADE`). Explicit `allow_legacy=True` is limited to historical structural inspection, never the CLI or CI. The CLI checks immutable migration baseline `94ace2cfd9714204c96dc659a810fb9d4d874ee8` and, for pull requests, the GitHub event base SHA using existing full-history checkout. Both must be ancestors; unavailable history fails closed. Existing archived rows must stay unchanged in their shard; active and known-issue IDs must remain; existing active evidence references must be retained. A move to the archive must preserve the previously positive row exactly relative to the actual PR base. The fixed migration baseline checks cumulative ID/evidence retention and original archive immutability, not the historical active status of a row later legitimately promoted. New records and active status updates are allowed. No deletion exception, new permissions or automatic promotion. Manual/local CLI checks the migration baseline only; the PR transition check is required for subsequent changes. Structural helper alone is not transition acceptance. Evidence list and file bounds remain; future capacity changes require reviewed migration.

## Partitioned archive (version 3 — ADR 0017)

Following [ADR 0017](../adr/0017-dev-partitioned-handoff-archive.md), `HANDOFF.json` (`version: 3`) points via `archive_index` to [HANDOFF_ARCHIVE_INDEX.json](HANDOFF_ARCHIVE_INDEX.json) (`version: 1`, `<= 100` shards, `<= 65,536` bytes). Existing [HANDOFF_ARCHIVE.json](HANDOFF_ARCHIVE.json) stays untouched as the frozen legacy shard (`sealed: true`, exact raw-byte SHA-256 recorded in the index). New finalized `POSITIVE` rows are archived into `docs/development/handoff_archive/<partition>.json` (each `<= 50` rows and `<= 65,536` bytes, `known_issues: []`, no unindexed files or symlinks).

Once a shard is marked `sealed: true`, its index entry (`path`, `sha256`, `count`, `sealed`) and raw bytes are immutable (`HANDOFF_SEALED_SHARD_CHANGED` / `HANDOFF_SHARD_REMOVED`). Unsealed shards are append-only without cross-shard relocation (`HANDOFF_ARCHIVE_CHANGED`). Downgrade from `version: 3` to `version: 2` or `version: 1` fails closed (`HANDOFF_DOWNGRADE`). Once merged, sealed/archived records cannot be directly reverted or deleted; record later corrections only as reviewed forward updates.
