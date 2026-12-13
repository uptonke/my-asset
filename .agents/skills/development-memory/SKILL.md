---
name: development-memory
description: Resume or hand off my-asset development using reviewed public-safe records, without assuming previous chat context or approval.
---

# Development memory

At session start or after a major phase, inspect current main, open PRs, [handoff](../../../docs/development/HANDOFF.json), [memory protocol](../../../docs/development/DEVELOPMENT_MEMORY.md), relevant ADRs and module contracts. Treat the handoff as a dated snapshot, never as current authorization or authenticated evidence. Resolve drift from actual Git and workflow results.

Before handing off, record the exact inspected baseline, bounded scope, actual status, target-bound public run IDs, unresolved issues and next action. Update through a reviewed PR when useful; do not create a new commit for every chat turn. Do not mark a candidate as merged or production-verified before inspecting those events.

Capture lessons only as sanitized, reviewable proposals tied to a reproducible defect or explicit decision. Never automatically promote observations into instructions, weaken tests, or change permissions. No raw transcripts, private financial rows, credentials, private receipts or screenshots in the public repository. Use authorized private storage separately when necessary.

At context compaction, retain only scope, decision references, current branch/SHA, verified evidence and unresolved blockers. Recheck before acting. No hidden background process, external hooks or automatic memory harvesting is installed.

Design reference: [ECC](https://github.com/affaan-m/ECC), adapted to explicit repository handoff.
