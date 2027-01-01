# R-7.5.1 US close recovery

Proposed 2027-01-01 against b3913774. The day-only collector leaves a cold start or missed run empty until a later close. Keep the existing workflow, owner-only preview, explicit payment and settlement policy.

On each AOS US close dispatch, including holidays, inspect XNYS sessions from New York date minus seven days through today (today eligible from 17:00 ET). Skip complete dates. Fetch each series once per run and select exact dated Yahoo closes and FRED context dated no later than each session. A historical download can reflect revisions. Its digest identifies the download, not a vintage available at that close. Keep the original calendar and values, store late fields separately with the actual last addition time. Prefer the latest eligible SPX + IXIC pair. Existing preview age and Muse requirements still apply. Incomplete dates fail the run after saving available fields.

Use recovered quotes for current research and prospective registration only before the next open. Never settle past predictions using late fields. No index substitution, retroactive scoring, schedule changes, new token, frontend build or Edge deployment.

After merge and separate approval, apply sql/aos_us_backfill_v1.sql once after the US market schema. Until then the collector reports BACKFILL_NOT_INSTALLED and writes only eligible same-day data. For a manual run use Actions → AOS US close → Run workflow → main. Verify US_BACKFILL or US_CLOSE with the correct session and 17 fields, the dated preview and a subsequent skip. Offline fixtures cannot establish provider coverage or live delivery.

Rollback by reverting the collector and restoring the original us_store and us_latest function definitions with CREATE OR REPLACE from sql/aos_us_market_v1.sql. Revoke writer execution on us_complete_days. Retain recovered fields and all task records.
