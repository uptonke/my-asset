# Report Storage v1.3.3 (chunked publishing)

This storage revision is separate from Econometrics phase 1.3.3. It follows a production PUBLISH_RPC APIError with no recognized SQLSTATE after 45 seconds. The exact transport/database cause is unconfirmed. Model calculations and validation succeeded; the prior payload was about 14.26 MB, of which 12.51 MB was detail.

## Deploy

1. Run sql/attribution_report_chunked_v133.sql in the Supabase SQL Editor AFTER the installed v1.3.2 migration. Installation does not rewrite existing portfolio data or existing reports.
2. Merge only after CI passes. Run Update Private Performance Attribution.
3. Verify STAGE_DETAIL_CHUNKS, PUBLISH_RPC, READBACK_VERIFY, DETAIL_READBACK_VERIFY and PERFORMANCE_ATTRIBUTION_OK. Check the authenticated Financial Econometrics view.
4. If publication fails, inspect the stage and allowlisted error code. No raw report contents should be printed.

## Contract

The publisher retains the complete detail JSON, serializes compact UTF-8, stages immutable chunks of at most 1,000,000 bytes (maximum 128 chunks, 64,000,000 total bytes). Per-chunk SHA-256 checked before insert, same index/content safe to retry once. The final transaction locks the parent and checks exact chunk coverage, total UTF-8 byte count and SHA-256, parses the original JSON, validates the research boundary, and updates only the parent manifest under ledger/history/policy and previous generated_at compare-and-swap. Old published detail remains current until successful atomic switch. Failed or incomplete stages are not visible to authenticated readers. No changes to source records, existing RLS policies, financial models, optimizer or execution flags.

SPLIT_V1 manifest gains CHUNKED_JSON_V1 detail_format. Existing get_econometrics_detail_v132 RPC supports both legacy JSONB and chunked detail, omits raw panel rows as before, respects parent RLS. Keep private schema out of the exposed PostgREST schemas. Full detail is read back in bounded pieces, byte-for-byte checked then Decimal-verified, and parent identity checked again. On an ambiguous finalize response, recover only if exact new parent is readable; never blindly retry the final CAS. No guarantee that an ambiguous failed response means a rollback.

Inactive chunk batches older than 24 hours are cleaned only after a verified publication, serialized by the parent row lock. Current chunks are excluded. Previous legacy detail table is retained. Cleanup errors are logged safely and do not negate a verified report.

## Limits and rollback

The total bytes transferred and number of round trips may increase; chunk requests limit per-request detail upload/readback size, not compute time. Finalization still reconstructs, hashes and parses the full detail, and the UI reader still reconstructs the display detail in one response. Neither elapsed-time reduction nor immunity to gateway errors is guaranteed. If the browser RPC becomes a bottleneck, separate module reads are the next step. No extra workflow or dependency.

Rollback: deploy the preceding publisher and rerun the private workflow to write a legacy SPLIT_V1 JSONB report. Retain the updated dual-format readers until the current manifest is legacy. Do not rerun the old v132 migration over a current chunked manifest or drop the chunks table while it is referenced. Derived reports are not source backups; the existing source backup contract remains unchanged.
