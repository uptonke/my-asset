# ADR 0003 — Isolated synthetic workflow state

Status: Proposed. Base 10dfbf9b0c2577c83552952a7bf7dc9aabb01cf3. Extends ADR 0002 without changing AGENT or production permissions.

Use a standard-library local SQLite ledger for AOS 0.3.2–0.3.4, restricted to disposable synthetic fixtures in a caller-owned private POSIX directory. No Supabase or cloud persistence. Prefer atomic claim plus conservative interruption quarantine over automatic retries: a missing completion is not proof of no work. Bound execution waves, revisions, resource reservations and logical history size. Retain previous failure records and require the same original evidence and source context on replan. Checkpoint hashes are integrity references, not authentication. A reviewed separate private-storage and role/retention design plus live acceptance is required before actual data use.

Alternatives: memory-only cannot exercise reopen and atomic claims; production DB now would expand authorization and operational scope. SQLite permits isolated concurrent connection and resume tests, but no distributed leases, live tenant isolation, authenticated audit or recovery guarantee. No new dependency. Revert isolated modules via PR; no production data migration. See [runtime contract](../development/AOS_RUNTIME_V034.md).
