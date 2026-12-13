# DEV 1.0.10 — Architecture & Technical Debt

Status: candidate; fresh CI and release review pending. Baseline acc9edf483fb46ddcd6702366cb453e806a1507c.

1. Add architecture-review skill and registry entry (11 skills total).
2. Add reproducible read-only static inventory: tracked index files, workflow trigger/call/needs observations, literal references, Python import candidates and source duplicate groups.
3. Record technical debt priorities and review-only cleanup candidates.
4. Remove exactly two tracked Python bytecode files; existing ignore rules already cover them. Add CI cache guard based on Git index, not filesystem caches created by tests.
5. Run synthetic inventory/guard regressions and existing DEV suite in Validation Gate. Update handoff with verified PR 263 CI; keep this PR pending until evidence exists.
6. Prepare DEV 1.0 release checklist; do not create or move a tag in this PR.

See [technical debt](TECHNICAL_DEBT_V110.md), [release checklist](DEV_V100_RELEASE.md), [inventory](../../scripts/dev_architecture_v110.py) and [tests](../../tests/test_dev_architecture_v110.py).

Acceptance: exact diff, links, no tracked Python cache, fresh relevant CI and actual inventory review. Static parsing is intentionally incomplete and does not certify absence of callers or full architecture correctness. No change to financial engines, source/runtime JS, data, DB, SQL, provider, workflow permission, schedules, backup policy or frozen research protocol. No manual live pipeline needed. Revert PR if required; reverting restores the old tracked cache files.
