# DB 1.1 / 1.4 — Private archive and retention pilot

This is a staged pilot, not an automatic retention rollout. Existing v133/v135 publish, cleanup, and UI read paths are unchanged. No production migration, Storage write or deletion is performed by merging this PR. Existing cleanup can remove inactive batches after 24 hours; until a coordinated publisher/cleanup cutover is implemented, the archive is best effort and historical completeness is NOT guaranteed.

## Runbook (private authorized environment only)
1. Review current consumers, active manifest and existing cleanup dependencies. Stop or coordinate competing publish/cleanup jobs during a pilot if the selected report is nearing expiry. Never pause unrelated production operations without approval.
2. Inspect existing Storage RLS policies, including broad policies covering multiple buckets. Create a dedicated **private** bucket named `econometrics-private-archive` using Storage dashboard/API, with no anonymous/authenticated reads/writes, no public URL or signed URL sharing, sufficient quota, and per-object limit >= 1,004,096 bytes. Verify denial using non-service roles before exporting private data. Bucket private flag alone is not a complete RLS audit.
3. Review and install `sql/db_archive_read_v110.sql` via the established authorized SQL deployment path. It adds only two service-only SECURITY INVOKER functions; verify grants and that anon/authenticated cannot execute them. Never expose the private schema or service key to browsers. Run `sql/db_retention_plan_v140.sql` privately to select ONE sealed report. Shape matching is not a cryptographic integrity check.
4. Use a trusted private machine with existing repo requirements and server credentials from a secret store. Do not print identifiers/credentials or upload archives to GitHub, CI artifacts, or public buckets. Use the actual private row/report IDs locally:
   ```sh
   python scripts/archive_econometrics_v110.py --row-id ROW --report-id UUID --mode plan
   python scripts/archive_econometrics_v110.py --row-id ROW --report-id UUID --mode archive
   python scripts/archive_econometrics_v110.py --row-id ROW --report-id UUID --mode verify
   ```
   Default mode only reads seal metadata. Archive mode reads bounded immutable parts, verifies full byte count, SHA-256 and research-only flags, gzip-compresses each part, uploads without overwrite, downloads to verify each, then publishes the manifest last. Verify mode reconstructs exact original UTF-8 bytes without republishing. It does not restore the parent CAS, ledger, seals or execution rights. Partial uploads without a manifest must not be treated as successful; rerun only if same bytes remain available. Never use destructive cleanup on a partial result.
5. Review actual storage growth, egress and current consumer health. Source export and readback consume egress; do not batch all reports by default. Quota headroom must be verified independently.

## DB 1.4 acceptance gates (future cutover)
- Keep active, recent/in-progress, unsealed and dependency-referenced reports protected; the inventory returns candidate status, never deletion authorization.
- Existing 24-hour cleanup is not archive-aware. Design archive registration plus a transactional lock/recheck under the same portfolio row lock as stage/finalize. A verified independent copy, exact seal identity, consumer audit, explicit deletion policy, and restore rehearsal are mandatory. Until that rollout, do not claim automatic archive-before-delete or 100% historical preservation. If existing cleanup could erase desired reports, coordinate before running new publishers.
- Track database size, live body bytes, TOAST and dashboard quota. Proposed 70/85/95% alerts; dashboard is billing source of truth. Verify retention under repeated runs before automated cleanup/alert deployment.
- Normal vacuum can reuse dead space, not necessarily shrink disk. Do not execute VACUUM FULL from an automated job. Assess lock, temporary free disk, TOAST, backup/restore and maintenance window before separately approved physical reclaim. Avoid VACUUM FULL when remaining headroom is insufficient. No destructive statement is included.
- Future production acceptance: active manifest digest unchanged; UI, AGENT and MC readers unchanged; exact report reconstruction from private Storage; restricted roles denied; rollback and capacity/egress measured. Full restore/republication needs existing CAS and manifest validation, not just byte reconstruction.

## Tests
`python -m unittest discover -s tests -p test_db_archive_v110.py`
Synthetic tests require no credentials. No live Storage roundtrip is claimed until the pilot is run and verified.
