# R-7.5.2 FRED timeout recovery

Proposed against 3294e2ee. Run 53084964355 timed out on all three 45-second FRED requests. Five sessions had only the fourteen market closes. Increasing the timeout again risks exhausting the capture job.

On FRED timeout only, use the latest stored public FRED CSV for the same series from the Taiwan context collector. The writer can obtain only DGS2, DGS10 and DTWEXBGS dated rows from the last 21 NY dates (seven-day backfill plus fourteen-day observation window) and the digest of the full source response. No direct table access. Use the original parser and session cutoff. Log cache use and preserve the actual observation date, even if an earlier vintage is frozen. Never substitute an index or score a forecast from these context factors. Missing or expired coverage still fails completeness.

After merge and separate approval install sql/aos_us_fred_cache_v1.sql once after #594. Until installed, timeouts remain missing. Run AOS US close on main and verify 17 fields per eligible day and the actual factor dates. No Edge, secret or Cron changes. Roll back by reverting the collector and revoking writer execution on aos_close.us_fred_cache(text), retaining existing evidence.
