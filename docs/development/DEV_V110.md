# DEV 1.0.10 — Architecture & Technical Debt

Status: CI_PASS; PR 264 merged. Release finalization remains pending. Baseline acc9edf483fb46ddcd6702366cb453e806a1507c.

1. Add architecture-review skill and registry entry (11 skills total).
2. Add reproducible read-only static inventory: tracked index files, workflow trigger/call/needs observations, literal references, Python import candidates and source duplicate groups.
3. Record technical debt priorities and review-only cleanup candidates.
4. Remove exactly two tracked Python bytecode files; existing ignore rules already cover them. Add CI cache guard based on Git index, not filesystem caches created by tests.
5. Run synthetic inventory/guard regressions and existing DEV suite in Validation Gate. Update handoff with verified PR 263 CI; keep this PR pending until evidence exists.
6. Prepare DEV 1.0 release checklist; do not create or move a tag in this PR.

See [technical debt](TECHNICAL_DEBT_V110.md), [release checklist](DEV_V100_RELEASE.md), [inventory](../../scripts/dev_architecture_v110.py) and [tests](../../tests/test_dev_architecture_v110.py).

Acceptance evidence: PR 264 runs [Validation Gate](https://github.com/uptonke/my-asset/actions/runs/49119625582) and [Validate Performance Attribution](https://github.com/uptonke/my-asset/actions/runs/49119625584) succeeded. Validation Gate executed the real-checkout inventory regression and cache guard. Merged tree matches candidate tree; independent Git tree inspection found no tracked cache. Full inventory JSON was not independently executed or reviewed outside CI. See the release checklist. Static parsing is intentionally incomplete and does not certify absence of callers or full architecture correctness. No change to financial engines, source/runtime JS, data, DB, SQL, provider, workflow permission, schedules, backup policy or frozen research protocol. No manual live pipeline needed. Revert PR if required; reverting restores the old tracked cache files.
