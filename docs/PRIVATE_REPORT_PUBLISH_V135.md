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
