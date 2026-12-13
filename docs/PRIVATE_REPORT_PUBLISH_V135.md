# PUB 1.3.4–1.3.6 / MC OPT 2.0.5a

## Incident 48465315274 (2026-12-10)
All unit tests and research build stages completed, 40 chunks (39,998,542 bytes) staged. Full report 43,655,308 bytes; parent 3,657,090 bytes. Finalize RPC returned ambiguous APIError after 62.90 seconds, then exact readback failed. Supabase edge log confirms HTTP 520; installed v133 function timeout 60s. Parent remains the previous generation; failed batch remains staged. No PostgreSQL cancellation log was observed in the queried window, so exact root cause is not proven. Read-only EXPLAIN ANALYZE on staged batch: ordered aggregate + digest 2.436s; aggregate + JSONB parse 14.041s (separate queries, not additive). 36 history rows, 3 protected; no evidence to justify disabling triggers.

## 1.3.4 diagnostics
Log stage duration only, without payloads or private identifiers. Separate SEAL_DETAIL and PUBLISH_RPC timing.

## 1.3.5
Install sql/attribution_report_sealed_v135.sql after v133. Full JSONB parse, manifest version/status/permission and complete hash validation occur in seal RPC. Finalize separately checks same manifest seal, recomputes exact digest under existing portfolio row lock, retains source and prior-generation CAS, and updates only performance_attribution. Existing chunk format, exact full readback, browser RPC, and v133 functions remain unchanged. Seal table service-role only, RLS enabled, no browser grants. Inactive seals older than 24h cleaned best-effort. No increases to global timeouts or changes to NAV triggers. Each RPC still has 60s timeout; improvement must be verified on real publication.

## 1.3.6
For transient transport/gateway errors only, bounded retry of identical seal or finalize arguments. Finalize first checks exact readback; retries once only if observed prior generation and manifest remain unchanged. Database CAS still checks ledger/history/policy. Exact already-committed report is idempotent. CAS refusal or nontransient errors are not retried. Does not replay failed old batches or persist confidential reports as Actions artifacts.

## 2.0.5a
Manual input mc_optimizer_research=true builds the parallel optimizer with monte_carlo_research=false. Full ECON build and enabled prospective/reference lanes still run. Legacy full MC opt-in still builds optimizer. This is not an optimizer-only database write; publication replaces the private report as before, so omitted optional full MC research will not be visible in that generation. No new optimizer model.

## Deployment
1. Merge after CI. Install SQL in the existing portfolio Supabase SQL Editor; verify functions are SECURITY INVOKER, service-only EXECUTE, seal table RLS.
2. Set Actions repository variable PUB_V135_ENABLED=true. Before activation, v133 remains active; set false for rollback (no data removal required).
3. Run Update Private Performance Attribution on main, mc_optimizer_research=true, monte_carlo_research=false; normal mode, workers 1, cache true, incremental false, origin budget 104 (unused by full retrospective lane).
4. Verify SEAL_DETAIL, PUBLISH_RPC, READBACK_VERIFY, DETAIL_READBACK_VERIFY and PERFORMANCE_ATTRIBUTION_OK. Verify actual candidate status in RCTL. Then separately test full MC opt-in on a large report; do not conclude large-report fix from optimizer-only acceptance.
No production migration/flag change performed by this PR.


## PUB 1.3.7a–d — readback retry and independent active report verification

Incident 49056993890 (2026-12-13): the 43,307,547-byte full report, including 40,081,668 bytes of ECON detail in 41 chunks, passed staging, v136 exact-manifest seal recovery after HTTP 520, finalize and parent readback. DETAIL_READBACK_VERIFY then failed with APIError 525. The parent and first MC OPT 2.2 frozen origin were separately confirmed present; subsequent CRO Source Audit passed. The exact origin of the TLS/gateway error is not established.

- Read-only retry classification includes 525 plus explicitly allowed gateway/transport codes. Certificate verification is not disabled; 526, permission/validation failures, successful responses with incorrect/missing bytes and user cancellation are not retried. No expansion of the seal/finalize write-retry policy for 525.
- Parent reads and exact chunk RPC reads during publication verification share a budget of eight extra requests; each individual read may retry at most twice, with 1s/2s backoff, identical arguments and no refetch of earlier successful chunks. Prior ECON detail reads use the same bounded helper. The original exact byte comparison, exact Decimal JSON comparison and final parent recheck remain mandatory. Exhaustion or mismatch still fails the workflow with PUBLISHED_READBACK_INCOMPLETE; no automatic republishing or CAS bypass.
- New main-only manual Workflow **Verify Private Report Readback** accepts the exact active report UUID. This is a storage integrity recovery, not a rerun of the original job. It validates the explicitly pinned current parent/manifest, reads every chunk through the existing active-report RPC, enforces sizes and SHA-256, parses strict JSON, validates detail version/status/research permissions, and rechecks the entire parent for exact semantic equality at the end. It refuses missing/replaced report IDs, invalid permissions, malformed manifests, missing or corrupted chunks, and concurrent parent replacement. It never stages, seals, finalizes, cleans up, updates archives, changes model results, or writes database rows. No production artifacts are uploaded.
- Recovery proves persisted detail matches the stored manifest and the selected parent remained consistent across the reads; it does not compare a lost original runner summary, guarantee future immutability, prove source freshness/economic performance, or turn the previous failed run green. A new recovery PASS is separate evidence. Exact UUID must be obtained from the interrupted report/active database manifest, not guessed from a later active report. It is an opaque ID provided as a workflow input; do not supply a secret. The script logs only fixed stage labels and counts.
- Regression tests inject 525 at chunk 18 of a 41-chunk synthetic ~40 MB payload, assert identical retry arguments/no repeated earlier chunk, bounded total retries, terminal mismatches, parent ID and digest checks, and concurrent replacement refusal. These are synthetic transport doubles, not live gateway stress tests.
- No new SQL, secrets, repository variables or report-engine version change. Merge after CI; manually run the recovery workflow for the already-published report only if it remains active; do not rerun the full attribution or reinsert the frozen research origin just to recover a readback error. Verify PUB_V137_ACTIVE_REPORT_INTEGRITY PASS. Future normal publication must still pass full readback, and live transient recovery remains to be observed.
