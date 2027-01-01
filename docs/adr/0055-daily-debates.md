# R-8.1 through R-8.3 — Daily US panel, shared budget and owner replay

Proposed against 0c80495271cc8e33f6ace0029e301b88840f88cb. Builds on ADRs 0052–0054. No production writes, provider calls or automatic spending are authorized by merge.

## Daily panel

Install the schedule disabled. After separate activation check at 08:35 Taipei on weekdays and every 15 minutes through 11:50. Require today's published Muse V2 with all 1–23 items, latest eligible US close with SPX, IXIC and a sector, and today's date as the next frozen US session. Limited-source briefs must also contain all listed items. Missing or holiday inputs do not issue tickets. Late delivery after the window waits for another day. Each date gets one dispatch with a random, three-minute ticket. A server-only RPC validates the configured owner and ticket. The request cannot supply instructions, holdings, model choices, prices or an owner. Consume the ticket atomically before paid work. No automatic retry after dispatch, even after transport failure. A dispatch does not prove provider execution.

Automatic and HQ panel defaults use standard (medium-medium-low), six calls, public US evidence and the existing forecast policy. The manual API retains its legacy implicit profile for clients omitting depth. Existing price expiry, per-call constraints and single-session ceiling still apply. No increased permissions for settlement, portfolios, trades, publication or provider secrets.

## Accounting

A transaction advisory lock serializes reservations for both debate gateways. Before generating, reserve integer microdollars for all remaining calls. Per owner Taipei day cap 200000 and calendar month cap 5000000. Include manual single-model, manual panels, continuations, synthetic and automatic debates. Unrelated API usage and provider billing adjustments are outside this ledger. The period is assigned at admission. Check the date before each call. Charge verified use at per-call rounded estimates. Keep failed panel calls at their upper bound. A continuation reserves only remaining work and subtracts already recorded usage. Unknown outcomes including lost final writes and incomplete single-model streams retain the full request reservation. No automatic refund or payment reconciliation. Intentional manual confirmations remain separate requests.

## Replay and privacy

Persist successful snapshots and verified turns with public or synthetic evidence, sources, models, forecasts, usage and estimates in owner-scoped RLS storage. No provider envelopes, user tokens, private reports or hidden reasoning. Permanent until separately authorized removal. No retrospective import. Cursor pages show 20 attempts. Fetch one archive on demand and check original preview at admission time, case hash, citations and costs before playback. No generation, forecast submission or evidence write during replay. Incomplete records cannot be replayed. Logout or disconnect clears the dialog.

## Operations

After merge and separate authorization install sql/aos_debate_runs_v1.sql after #602 and sql/aos_debate_schedule_v1.sql with pg_cron in UTC. Deploy JWT-verified aos-gemini-debate and aos-panel together with their shared spend.mjs, gateway and public modules. Publish matching HQ. Confirm grants, budget settings, expiry and inactive cron. Before separate paid activation verify pg_net, Vault AOS_PANEL_ANON_JWT (legacy project anon JWT only), the configured owner and both gateways. Only then enable aos-debate-daily-v1. Keep credentials out of logs. Confirm first authorized execution against the receipt, registered tasks and cost history.

Disable cron first for rollback. Invalidate unspent tickets and allow outstanding calls to finish. Keep generation disabled if reverting either gateway to #602 without cross-session controls. Restore the matching HQ client and retain receipts and history. Synthetic PostgreSQL, gateway and Chromium tests cover contracts locally. Real dispatch, provider billing and scheduled generation require separate acceptance.
