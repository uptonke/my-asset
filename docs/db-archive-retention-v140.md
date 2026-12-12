# DB 1.4 — staged archive retention and capacity control

## Status and scope

DB 1.1 pilot verified one exact byte roundtrip. This PR adds archive maintenance,
private receipts, reviewed single-report release and capacity safeguards. It does
NOT execute a migration, release data, reclaim disk, or enable the schedule on merge.
It does not change AGENT, ECON, MC, the current manifest, or reader contracts.
Historical reports already removed by the old policy cannot be recovered by this code.

## Rollout (explicit maintenance approval required)

1. Confirm current Database/Storage/Egress usage in the dashboard and enough headroom
   for the backlog. Pause/coordinate publishers and other cleanup writers. Run
   the existing capacity and retention inventories privately. Verify archive bucket
   access control and no competing broad policies.
2. Review and deploy `sql/db_archive_retention_v140.sql` after v133/v135 and v110.
   It atomically suspends the two existing 24h cleanup RPCs (returns zero), and
   installs a service-only registry and reviewed-release RPC. Do NOT deploy while
   repeated large publications are expected: the temporary suspension preserves
   unsealed/recent/inactive batches but will increase database usage until reviewed
   releases occur. Never reapply the old migration blindly; that reinstates unsafe
   age-only deletion. Do not switch off preservation just to clear a capacity alarm.
3. Run **DB Archive Maintenance**, mode `plan`. Require a capacity status and
   PLAN_ONLY or NO_CANDIDATE. Then mode `archive` for one sealed report. Require
   ARCHIVE_REGISTERED. Existing complete pilot archives are independently read back
   without reupload. The worker checks the archive seal against the source and
   registers only after a fresh byte/hash verification. The database verifies
   the source digest again under its parent lock and checks object metadata.
   Metadata and the trusted worker receipt are not a cryptographic proof that
   Storage bytes cannot change after the verification; coordinate other service
   writers and forbid archive object mutation/deletion during review and release.
4. Before any release, review the EXACT inactive report's consumers, including
   retained research lineage and historical references (a generic code search
   cannot prove absence). Confirm backup and restore rehearsal and quota.
   The private operator may then invoke the following ONLY with explicit approval:
   ```sh
   python -m scripts.db_archive_maintenance_v140 --row-id ROW --report-id UUID --mode release --dependency-reviewed
   ```
   This re-verifies the archive and renews the receipt before the RPC. Release
   checks the same parent-row lock as the publisher, noncurrent pointer, seal
   and chunks older than 24h, fresh receipt (15 min), exact manifest/source digest,
   complete object metadata and exact delete count. Any failure blocks or rolls back.
   There is no scheduled delete, no public CI release, and no automatic Storage
   eviction. The boolean confirms a human review; it does not itself discover
   references or grant authorization to delete.
5. Compare SQL audit snapshots before/after reviewed release. Normal vacuum may
   reuse heap/TOAST pages without reducing physical disk allocation. Measure
   `pg_total_relation_size` and dashboard size separately. If still high, plan
   separately approved maintenance with backup, disk headroom and lock window.
   No automatic VACUUM FULL, table rewrite, or concurrent compaction. A physical
   rewrite can temporarily require substantial additional disk.
6. Only after these gates and cross-module regression, opt in to daily **archive**
   by setting repository variable `DB_ARCHIVE_MAINTENANCE_ENABLED=true`.
   Same concurrency group as attribution; verify all other writers separately.
   One report per run bounds traffic. It is not guaranteed to drain a backlog
   faster than publishers produce reports. Keep the schedule disabled until
   production acceptance. At high/critical capacity or cap block, pause unnecessary
   publications and review usage rather than bypassing checks.

## Proposed thresholds (local policy, not contractual billing limits)

- Database: 350/425/475 decimal MB = WATCH/HIGH/CRITICAL, using pg_database_size.
- Storage: conservative 800 decimal MB of project object metadata, with room
  reserved for the worst-case size of all new objects for one report. Unknown
  object sizes block new exports. Other projects/org usage and concurrent writers
  are not accounted for; dashboard is the billing source of truth.
- No fixed time-based Storage deletion until an explicit historical retention
  policy is agreed. At cap, stop new exports and notify via failed workflow.
- Raw reports, identifiers, object paths and byte counts must not appear in public
  CI output; only fixed status tokens. Do not upload report artifacts to GitHub.

## Acceptance matrix

- Synthetic Python tests: 9 archive tests + 10 maintenance tests.
- Private SQL: verify table RLS, service-only grants, and no direct grants to
  anon/authenticated. Verify legacy cleanup calls return 0 after cutover.
- Active report release must return 0, even with review flag; no-review release
  must return 0. Use isolated synthetic data for destructive-path tests before
  the first reviewed production release; never fabricate a receipt for live data.
- Test archive failure, stale receipts, seal mismatch, missing archive objects,
  recent and active reports, and rollback on count mismatch.
- Record original current manifest hash and compare before/after the maintenance
  window. Recheck get_econometrics_detail_v132, AGENT shadow/CRO consumers, MC
  source audit, and normal attribution publication; no execution permission changes.
- Verify byte restoration from Storage, not just metadata. Republish/restore to
  the database is a separate CAS-governed recovery procedure, not automated here.
- SQL deployment and negative/positive database integration tests, live
  maintenance, actual reviewed release, measured space recovery and cross-module
  acceptance remain pending.
