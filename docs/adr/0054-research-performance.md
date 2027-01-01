# R-7.9 — Owner research performance and settlement inbox

Proposed against ac2f2db5546ecbf2136aaefc666c12882b716132. Extends ADR 0053. No changes to task settlement, trading permissions, source publication, schedules, model prompts or prices.

## Decision

Use the authenticated weekly HQ shell for all-time descriptive statistics, the unread badge and in-app notifications. Read at sign-in, on opening the dashboard and every five minutes while visible with the dialog closed. Persist explicit acknowledgements by task UUID in the owner database. Acknowledging one page of up to 50 settled items cannot consume a concurrently settled item. Never mark on read. No push permission, external messages, browser storage or background worker. If offline, revoked or unavailable, clear the display. Reconnect to refresh.

Show a rolling morning digest keyed to the New York target date equal to yesterday's Taipei calendar date. Include unresolved and missing items. This captures yesterday's US session even when ingestion and checking occur today in Taiwan. Compute on read without a separate snapshot or scheduled write. The delivered HQ morning summary receives only the date and five nonnegative counts on the existing morning channel. The public Muse feed stays unchanged. Dates with no scheduled tasks remain distinct from failed reads.

## Measurement

Only registered relative ETF versus SPX tasks count. Include pre-upgrade rows and all horizons, independent of the history list limit. Count unique case hashes and tasks separately. Divide HIT by HIT + MISS + FLAT. Average the stored ETF minus SPX price return differences in percentage points without inverting short-direction hypotheses. MISSING and PENDING enter neither statistic. An empty denominator has no rate or mean. Group by sector, direction, horizon and first matching headline keyword class (trade, energy, FX, interest and inflation, other). These heuristic groups may misclassify events.

The service wrapper binds three final proposition votes and model IDs atomically to newly registered cases. Never reconstruct historical votes. Each model row describes its stance alongside the same CIO tasks. These are overlapping observations, with repeated sources, directions and horizons. No independent model score, causal attribution, confidence interval, trading return, strategy promotion or ECON protocol change follows.

## Operations and acceptance

After authorization install sql/aos_research_performance_v1.sql after ADR 0053, deploy JWT-verified aos-panel and publish the matching HQ shell. The SECTOR_SPX_V2 preview binds consent to vote storage. Refresh and prepare again after rollout. The v1 SQL remains available for rollback. Check owner isolation, replay, null results, ties, signed averages, calendar boundaries, unread acknowledgement and mobile layout on synthetic fixtures. Verify the first live settlement and cross-device readback separately. Roll back the shell and panel to #601 and revoke the two new RPC grants. Preserve votes and read receipts.
