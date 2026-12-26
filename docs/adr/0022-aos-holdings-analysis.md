# ADR 0022 — Three-role local holdings analysis

2026-12-26 · Proposed · Base 3c966ec7c456cbb93cb614e987cef18cf488422c

## Context and decision

Extend ADR 0021 with one explicit HQ action. Three separate portfolio queries could observe different valuations. Require all three original grant IDs for positions and personal research in the same owner session and SQLite transaction before authentication or source access. The existing guard serializes local revocation with an admitted operation. An in-flight operation can finish first.

The trusted validator still uses the ledger and valuation history. Only the verified positions projection enters the deterministic coordinator. The synthetic planning and provider routes remain separate. Use every position once. Reject empty, duplicate, unsupported or invalid observations. No trading, forecast, paid provider or scheduling decision.

CIO reports the sum of position market values in TWD and each instrument and quote currency share of that sum. Cash is excluded. Currency weights describe denomination only. CRO ranks by market value with ticker ascending for ties, reports the largest position, the top three combined share (all positions if fewer) and HHI as the sum of squared fractional weights. The auditor independently recomputes every result from the same projection using decimal amounts and a relative tolerance of 1e-12 before display rounding. This catches arithmetic differences. Upstream pricing is not independently corroborated.

## Evidence and reversal

Output is restricted to the controlling terminal after audit. A missing terminal prevents delivery. HQ receives status and grant IDs only. This avoids financial content in browser files, at the cost of requiring a private interactive session. See [operation and verification](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) for CI scope and rollback. No hosted changes. Real account acceptance remains pending.
