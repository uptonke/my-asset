# ADR 0017: DEV 1.1.0 partitioned handoff archive

- **Date:** 2026-12-24 (Asia/Taipei)
- **Status:** Proposed (documentation only; no schema migration or checker change implemented yet)
- **Baseline:** `10dc113db66b2e9eb5498b9380e2bb42e5cd2cf2` (PR #389 merge)
- **Affected modules:** Developer governance only — [HANDOFF.json](../development/HANDOFF.json), [HANDOFF_ARCHIVE.json](../development/HANDOFF_ARCHIVE.json), [dev_governance_v109.py](../../scripts/dev_governance_v109.py), [test_dev_governance_v109.py](../../tests/test_dev_governance_v109.py), [DEVELOPMENT_MEMORY.md](../development/DEVELOPMENT_MEMORY.md), and read-only `Validation Gate` ([validation-gate.yml.yml](../../.github/workflows/validation-gate.yml.yml)).

## Context

Under the active V2 handoff contract ([DEVELOPMENT_MEMORY.md](../development/DEVELOPMENT_MEMORY.md)), both `docs/development/HANDOFF.json` and `docs/development/HANDOFF_ARCHIVE.json` are capped at **50 workstream rows** and **65,536 bytes** each. Prior to PR #386 (`cee6b121`), `HANDOFF.json` reached **50 / 50 rows** (`46,717` bytes), which would have blocked the next PR adding a new workstream ID.

After PR #386 archived 15 finalized positive rows verbatim and PR #389 added 1 new workstream row, the baseline snapshot (`10dc113d`) stands at:

- [HANDOFF.json](../development/HANDOFF.json) (`version: 2`): **36 / 50 rows**, **36,159 / 65,536 bytes**, `6` known issues.
- [HANDOFF_ARCHIVE.json](../development/HANDOFF_ARCHIVE.json) (`version: 1`): **28 / 50 rows**, **18,977 / 65,536 bytes**, `0` known issues.

With parallel development across AOS, UI, MC, ECON, STAT, HQ, PERF, and PRICE, the single archive file has only **22 slots** remaining. The repository needs a bounded, append-only partitioned archive design that scales without weakening existing governance limits or deleting historical evidence.

## Decision (Proposed)

Introduce a **V3 partitioned handoff archive** through a future three-PR sequence (this ADR is **PR-1**, design only). No existing file threshold is relaxed and no historical record or evidence reference is deleted.

### 1. File layout

- **Active snapshot:** `docs/development/HANDOFF.json` (`version: 3`), adding `archive_index: "docs/development/HANDOFF_ARCHIVE_INDEX.json"` while keeping `baseline`, `workstreams`, and `known_issues`.
- **Archive index:** `docs/development/HANDOFF_ARCHIVE_INDEX.json` (`version: 1`, bounded `<= 65,536` bytes, `<= 100` shards), enumerating every archive shard in append order.
- **Frozen legacy shard (zero rewrite):** existing `docs/development/HANDOFF_ARCHIVE.json` stays untouched at its current path and `version: 1` format, registered as the first shard with `sealed: true`.
- **New archive shards:** `docs/development/handoff_archive/<partition>.json` (for example `2026-q4.json`, `2027-q1.json`), each following the existing `version: 1` archive row schema (`version`, `baseline`, `workstreams`, `known_issues: []`).

### 2. Proposed index schema (`HANDOFF_ARCHIVE_INDEX.json`)

```json
{
  "version": 1,
  "baseline": "<40-char lowercase hex SHA>",
  "shards": [
    {
      "path": "docs/development/HANDOFF_ARCHIVE.json",
      "sha256": "<64-char lowercase hex SHA-256 of exact UTF-8 raw bytes>",
      "count": 28,
      "sealed": true
    }
  ]
}
```

### 3. Hard invariants (no threshold relaxation)

1. **Per-file and per-field bounds preserved:** every shard, active snapshot, and index file remains `<= 65,536` bytes; every snapshot/shard remains `<= 50` workstream rows; text fields remain `<= 240` chars, single-line, no URLs (`://`), and screened by the existing narrow sensitive-token regex.
2. **Global uniqueness:** workstream `id` values must be strictly unique across `HANDOFF.json` and **all** shards listed in `HANDOFF_ARCHIVE_INDEX.json`.
3. **Path and symlink safety:** shard paths must be normalized relative POSIX paths limited to `docs/development/HANDOFF_ARCHIVE.json` or `docs/development/handoff_archive/[a-z0-9][a-z0-9-]{0,31}\.json`; reject symlinks, traversal (`..`), absolute paths, duplicate paths, and unindexed `*.json` files under `docs/development/handoff_archive/`.
4. **Active-only unresolved state:** `known_issues` and non-`POSITIVE` workstreams (`PLANNED`, `IMPLEMENTED`, `PENDING`, `BLOCKED`) remain strictly in `HANDOFF.json`; every shard must contain `known_issues: []` and only `POSITIVE` rows with nonempty target-bound `evidence`.
5. **Exact raw-byte SHA-256 & sealed immutability:** every shard entry records the SHA-256 of the exact raw file bytes (no whitespace normalization ambiguity) and row `count`. Once a shard has `sealed: true` at the PR base (or `MIGRATION_BASE`), its path, `sha256`, `count`, `sealed: true` flag, and raw bytes can never change or be removed (`HANDOFF_SEALED_SHARD_CHANGED` / `HANDOFF_SHARD_REMOVED`). Unsealed active shard(s) remain append-only relative to PR base (`archived[key] == row` for every existing row).
6. **Legacy retention anchor preserved:** fixed `MIGRATION_BASE` (`94ace2cfd9714204c96dc659a810fb9d4d874ee8`) and actual PR `base.sha` continue to be checked as ancestors in full-history CI (`fetch-depth: 0`). Because `docs/development/HANDOFF_ARCHIVE.json` is registered untouched as a sealed shard, its exact legacy rows and all cumulative IDs/evidence remain preserved.
7. **One-way upgrade only:** once `HANDOFF.json` moves to `version: 3`, downgrade back to `version: 2` or `version: 1` fails closed (`HANDOFF_DOWNGRADE`).

### 4. Exact-once shard sealing workflow

- A new open shard (for example `2027-q1.json`) starts with `sealed: false` and accepts verbatim moves of finalized `POSITIVE` rows from `HANDOFF.json`.
- When a shard approaches 50 rows / 64 KiB (or at a quarterly closeout), a reviewed PR flips that shard to `sealed: true` (locking its exact `sha256` and `count`) and may add the next unsealed shard.
- At most **one** shard should normally be `sealed: false` at a time to reduce merge contention and review surface.

## Alternatives considered

1. **No change (keep single V2 archive):** rejected as a long-term policy because `HANDOFF_ARCHIVE.json` already holds 28 / 50 rows and will hit the hard cap under current PR velocity.
2. **Raise the 50-row / 65,536-byte limit in `dev_governance_v109.py`:** rejected because it relaxes an existing reviewability and bounded-context guardrail instead of partitioning historical records.
3. **Delete or summarize older archived workstreams:** rejected because it destroys immutable target-bound audit references and violates V2 retention guarantees.
4. **Database / external memory store:** rejected because it introduces external dependencies, permissions, and weakens Git-verifiable public-safe handoff history.

## Constraints, risks, and limitations

- **Index finite capacity:** `<= 100` shards at `<= 50` rows/shard yields up to `5,000` archived workstreams within a `<= 65,536`-byte index (`~160` bytes/shard entry comfortably holds `~350+` entries before a future ADR is needed).
- **Structural vs semantic scope:** as with V2, offline CI verifies structure, byte integrity, uniqueness, and retention — not evidence authenticity, complete privacy coverage, or automatic client loading.
- **No operational authority:** this ADR grants no live SQL, Edge, scheduler, provider, branch-protection, merge, release, or trading permission.
- **Explicit non-goals:** does not modify existing financial modules, frozen protocols (`ECON`, `AGENT`), `HANDOFF.json` / `HANDOFF_ARCHIVE.json` contents, or `dev_governance_v109.py` in PR-1.

## Staged implementation & verification plan

1. **PR-1 (this ADR, docs-only):** add `docs/adr/0017-dev-partitioned-handoff-archive.md` and update [docs/adr/README.md](README.md). Verify relative links and existing `Validation Gate`.
2. **PR-2 (checker + negative controls, no live migration):** extend `scripts/dev_governance_v109.py` (preserving V2 compatibility for pre-migration history only via explicit migration handling) and add negative unit tests in `tests/test_dev_governance_v109.py` covering:
   - modified or deleted sealed shard / mismatched `sha256` or `count`,
   - unsealing a previously sealed shard (`true -> false`),
   - path traversal, symlink, duplicate shard path, or unindexed shard file,
   - duplicate workstream ID across two shards or active + shard,
   - non-`POSITIVE` row or non-empty `known_issues` in any shard,
   - deleted active evidence reference or removed ID across active + shards,
   - downgrade from `version: 3` back to `version: 2`,
   - exceeding 50 rows / 65,536 bytes in any single file or 100 shards in the index.
3. **PR-3 (one-way V2 → V3 migration):** add `HANDOFF_ARCHIVE_INDEX.json` registering untouched `HANDOFF_ARCHIVE.json` (`sealed: true`) and bump `HANDOFF.json` to `version: 3` with `archive_index`; verify both `MIGRATION_BASE` and strict PR-base retention in CI, and update [DEVELOPMENT_MEMORY.md](../development/DEVELOPMENT_MEMORY.md).

## Rollback and authorization

- **PR-1 & PR-2:** standard reviewed `git revert` (no historical handoff records moved or modified).
- **PR-3 and subsequent sealed shards:** **cannot directly revert or delete archived/sealed records** once merged, because V3 retention enforces append-only shard immutability relative to both `MIGRATION_BASE` and PR base. Any later correction must be recorded as a reviewed forward update without erasing historical evidence.
- **Authorization:** owner review and separate merge authorization are required for each PR.

## Supersedes / references

- Builds on [ADR 0001](0001-development-foundation.md), [DEV 1.0.8–1.0.9](../development/DEV_V108_V109.md), [DEVELOPMENT_MEMORY.md](../development/DEVELOPMENT_MEMORY.md), and [DEV_GIT_WORKFLOW.md](../development/DEV_GIT_WORKFLOW.md).
- Does **not** supersede [ADR 0001](0001-development-foundation.md) or alter any module ADR (`0002`–`0016`).
