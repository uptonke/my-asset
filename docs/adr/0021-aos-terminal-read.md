# ADR 0021 — Owner-scoped Portfolio Terminal reads

2026-12-26 · Proposed · Base 6f97e728ff20346a5a4390e9b334e8ea5aa6c33c

## Context

ADR 0020 established a local grant boundary. Portfolio Terminal reads portfolio_db row 1. Public backups may be stale. A privileged database client would bypass user access policy. Neither is used here.

## Decision

Opt into a separate local TerminalSession. Bind grants to a reserved alias derived from the configured owner UUID and fixed row. Trust the local OS account, configured owner, trusted HQ origin and worker code. The mailbox can request verification but receives no financial values. A grant authorizes one projected field for one Agent and purpose. The access token is short lived and independent of the grant. Its underlying Supabase privileges are those of the signed-in user. The adapter only performs HTTPS GET to the fixed Terminal project, verifies the authenticated non-anonymous owner on every read and relies on existing RLS. No token refresh, service key, redirect, persistence of source rows, external model, scheduler or browser network permission.

The trusted validator needs both history_data and ledger_data in a single response to reconcile the ledger fingerprint and all holdings. Only the requested projection crosses into trusted caller code. The four supported fields are positions (shares, native currency and TWD market value), cash (TWD), NAV (unrounded TWD), and normalized transactions (signed quantities and TWD flows). No raw notes, settings or unrelated reports. Reuse parse_inputs and validate_snapshot. Require the latest record to be verified v2 with no subsequent ledger entries. The weekly capture workflow runs on Saturdays in Taipei. The latest verified valuation must be dated on or after the last fully elapsed Taipei Saturday and must already have been captured. This replaces the initial 48-hour ceiling and allows a delayed Saturday run until Sunday midnight. Quote dates follow existing market calendars. The result is a captured valuation, not an intraday quote.

The SQLite guard serializes a read with revocation. A read already admitted can finish first. A concurrent mailbox command may require retry after nonce rotation. Each read needs its original grant ID. Private data must remain in trusted process memory. No downstream Agent execution or formal 1.2.0 acceptance is implied.

## Evidence and reversal

[Local operation, CI and rollback](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md). Live owner authentication, RLS and real snapshot availability remain unverified. No hosted SQL or deployment change. This extends ADR 0020.
