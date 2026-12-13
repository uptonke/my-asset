# DB 1.4.2 / 1.4.3 — reviewed one-report release and reclaim evidence

This is a manual, main-only workflow; no deletion on merge or schedule. Install
`sql/db_reviewed_release_v142.sql` after v140. Verify service-only EXECUTE and
test the no-review and current-report rejection paths before live release.
The scanner searches UUID and source SHA-256 mentions in portfolio/ECON/AGENT/CRO/MC/NAV
tables and legacy detail, including new matching table names. It is not a proof
of no indirect dependency. The operator must review indirect identifiers, historical
lineage, external consumers and backups. The service role can read these tables but
cannot SHARE-lock all of them; no privilege expansion. Coordinate other research
writers, Storage writers, and publishers before release. The existing attribution
concurrency group only serializes cooperating workflows. The parent-row lock and
repeat direct-reference scan do not serialize unrelated writers.

Run DB Reviewed Release with mode=plan first. It requires exactly one registered,
inactive, older-than-24h candidate and zero direct references. PLAN_PASS is not
permission to delete. Do not register additional reports between review and release;
if the candidate changes or other writers are active, repeat private review.
After explicit approval of that candidate, dispatch mode=release with confirmation
RELEASE_ONE_REVIEWED_REPORT. It rechecks the candidate, verifies Storage bytes and
both hashes, refreshes the receipt, checks current manifest identity, releases
exactly one report, and verifies the original source and manifest hashes from
Storage again. A failure after deletion can be a committed release with a failed
postcheck: inspect private receipt state; never retry blindly. No report IDs, raw
records, byte counts, keys or archives are printed or uploaded to public Actions.
The existing private CLI is unchanged.

Run `sql/db_reclaim_audit_v143.sql` before and after release and after normal vacuum.
It reports physical heap/index/TOAST allocation, estimated dead tuples, vacuum
timestamps and logical stored payload. A decrease in live bytes is not proof
of a decrease in allocated disk. Prefer ordinary VACUUM (ANALYZE) of the target
table in a separately approved maintenance window via SQL Editor as a standalone
statement, then repeat the snapshot. Do not install extensions or execute VACUUM
FULL/pg_repack based solely on the difference between allocated and live bytes.
Check actual disk headroom, backup and locking before any physical rewrite.
Run the cross-module regression only after the release and integrity checks;
avoid unnecessary full publications during the capacity maintenance window.

Synthetic tests are added; deployment, real release, vacuum and physical reclaim
remain unverified. No production data changed by this PR.
