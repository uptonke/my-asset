# DB 1.4.3a/b — exact TOAST space and rewrite decision gate

The operator-only pgstattuple audit distinguishes live tuples, dead tuples,
page free space, overhead and indexes. The extension installation script records
the diagnostic already deployed in production; it is not an automatic migration.
The audit does not expose private data or grant API access. Do not publish actual
production measurements to public repository logs.

## Interpretation
- Ordinary VACUUM may make pages reusable without shrinking allocated bytes.
- Exact free space is not an exact prediction of bytes returned by a rewrite.
- Database logical size is different from host disk free space, including WAL.
- Never infer host disk headroom from remaining Free Plan database quota.

## Options and gate
1. Prefer continued reuse of pages and bounded archive/verified release while
   capacity is stable. Measure periodically with db_toast_exact_audit_v143a.sql.
2. Ordinary VACUUM with TRUNCATE may return contiguous empty tail pages, but
   truncation can acquire an exclusive lock. Use only a coordinated quiet window.
3. VACUUM FULL needs a replacement relation plus rebuilt indexes and WAL/temporary
   headroom. It holds an ACCESS EXCLUSIVE lock; do not execute on a live system
   without verified backup/recovery, actual disk headroom, writer/read coordination,
   and a separately approved maintenance window.
4. pg_repack requires CLI and database extension, suitable unique index, and
   approximately twice the target table+index size in free disk according to
   Supabase documentation. It also requires lock coordination; do not install
   or run it merely because free space exists.
5. Before rewrite, document actual disk metrics, quota behavior, backup, and
   dependency review. After rewrite verify all seals/chunks, current manifest,
   ledger/history fingerprints, archive restore and physical sizes. Run AGENT,
   ECON and MC source audits. No physical rewrite or deletion occurs in this PR.

Refs:
- https://supabase.com/docs/guides/platform/database-size
- https://supabase.com/docs/guides/database/extensions/pg_repack
- https://www.postgresql.org/docs/current/pgstattuple.html
- https://www.postgresql.org/docs/current/sql-vacuum.html
