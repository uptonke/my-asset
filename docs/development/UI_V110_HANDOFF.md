# UI 1.1.0 — Information architecture candidate

Base `aa9ba6e685a52519d7693b6189c198667b89f637`. Previous #327 merged; candidate UI run 49700160195 and post-merge UI run 49700746125 succeeded; Pages run 49700740378 succeeded. These are not signed-in production acceptance. Active HANDOFF.json remains full (50), so preserve structured evidence and record this scoped checkpoint separately.

## Changes
- PORT: hero → shortcuts → historical results → NAV change; direct entry to both result blocks.
- HOLD: external quant-meta display inserts into a collapsed technical diagnostics host after inventory; existing read/refresh behavior unchanged. Label inventory sort.
- MON: explicit links to current decision, alert detail and MC/CRO governance; remove duplicate heading wording only, not distinct evidence or severity.
- PERF: move existing six shortcuts near heading; independent periods and report controls unchanged.
- ATTR: direct focus/scroll to all-reported-trades explorer, preserving selected period.
- RCTL/OPT: synthetic-risk/optimizer results before parallel MC OPT research details; same availability conditions. Existing optimizer summary precedes detailed candidate tickets.
- AGENT: existing evidence/legacy disclaimers before integrated controls in Review only; no new AI calls or mode changes.
- AUDT: move original-priority list above lower diagnostics; filters and original order unchanged.
- LEDG: direct entry to existing form and ledger; blank form gets instruction; submit guard unchanged.

## Evidence / remaining
New synthetic browser assertions and screenshots at existing desktop/mobile sizes. Static optimizer ordering assertion when synthetic risk fixture absent. No local browser, RED/GREEN or builder execution through connector; canonical app bundle unchanged, CI must verify. No private data, operational dispatch, SQL, new endpoints, calculations, policies or governance changes. Existing detailed alerts not merged; no full responsive or visual redesign. Review actual diff and checks, then separately inspect signed-in production. Revert scoped PR to roll back without touching data.

## CI remediation checkpoint
Initial candidate `c5e410055405e3542dcd402190a6215bc4826967`: Validate Performance Attribution runs 49702297859 (pull_request) and 49702248220 (push) failed at the presentation-only management dashboard suite. Both logs show identical outdated DOM/CSS order and stylesheet cache-key assertions; 21 tests ran, two failed. UI Acceptance 49702297661, Validation Gate 49702297808 and Quant & Risk Validation 49702297709 passed on that initial head only. Replace the obsolete layout expectations with exact new sibling sequence, direct parent, CSS order, unique focus targets and actual jump handlers. Retain all existing financial semantics, NAV display assertions, thresholds and other checks. New CSS version remains pinned. Fresh CI on corrected head required; no skipped gates or production claims.
