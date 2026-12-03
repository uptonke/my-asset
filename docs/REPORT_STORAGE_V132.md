# Private report storage v1.3.2

## Scope

Move the full financial_econometrics object into a private latest-detail table; retain all other existing report components in portfolio_db.performance_attribution. The parent contains only the econometrics version/status and a UUID manifest. All historical panel rows, diagnostics, model results, governance flags and archive receipts are retained in the private detail. No new model or permission to forecast/trade. This is latest derived report storage, not a historical model archive. Existing weekly market vintage archive remains unchanged.

The UI downloads the ordinary parent report at hydration. Expanding Financial Econometrics requests the matching current detail; raw panel rows are omitted from the response because the UI does not consume them. Local caching is in-memory and cleared on report/auth changes. Older inline reports remain readable. On missing/mismatched detail the UI reports unavailable and can retry; it does not load a different version.

## Installation

1. Run sql/attribution_report_storage_v132.sql in Supabase SQL Editor before merging/deploying the new publisher. Installation is idempotent, and does not rewrite current portfolio rows. Requires the existing v27 attribution and source invalidation migrations and production portfolio_db SELECT RLS policies.
2. Merge only after CI passes; the existing publisher will explicitly fail if the new RPC has not been installed.
3. Run Update Private Performance Attribution. Verify PUBLISH_RPC, READBACK_VERIFY and DETAIL_READBACK_VERIFY all succeed.
4. Compare the FULL, SUMMARY and DETAIL compact JSON byte counts from the private action. Check an actual authenticated browser, including the initial payload, lazy open, retry, report invalidation and logout.

The publishing function is SECURITY INVOKER and executable only by service_role. Parent CAS checks ledger, history and policy under the same row update as before, and detail upsert is in the same database transaction. No write privileges are granted to authenticated users on the detail table. The reader uses SECURITY INVOKER, explicit report identity and existing parent RLS visibility; do not expose the private schema in the API configuration. The service-only verification reader returns exact full JSONB text. No anon grants. Old details are inaccessible via the authenticated reader after the parent manifest changes or is invalidated. The table retains one derived detail per portfolio row until replacement or parent deletion.

## Limitations / next step

This reduces the persistent parent report and ordinary browser hydration. It does **not** split the publisher request into separate smaller uploads: both summary and full detail are still sent in a single atomic RPC. It does not reduce model fitting time or guarantee lower total database storage. Measure real payloads before making claims about speed. Other large report components remain inline, and opening the econometrics module still loads all display diagnostics for the current report, not one asset at a time. Further modular/per-asset detail retrieval is a separate increment.

Encrypted source backup remains unchanged: it includes ledger, history, metadata and policy, not derived performance reports. Recompute report after recovery. Existing private weekly market archive is not changed. There is no historical detailed model-report retention guarantee.

Rollback: redeploy the previous code and run the previous v27 publisher to regenerate an inline report. Do not remove the private schema or new RPCs while a split manifest is current. The old publisher does not need the new table, and its inline replacement makes old split detail inaccessible. The existing 60-second v27 timeout remains unchanged.
