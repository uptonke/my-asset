# UI 1.2.0 — Responsive and accessibility candidate

Base 411f5a73fa7b2fa1383338cf12b157b231ebf9a3. PR #328 merged. Main UI 49704331360, PERF 49704331401, Quant 49704331494, Agent 49704331461 and Pages 49704331294 all completed successfully. No signed-in production acceptance. Active HANDOFF.json remains at its 50-row bound; this separate checkpoint preserves existing evidence.

## Scope and acceptance
- HOLD: fixed layout for the two existing 23-column tables using their common 2954px column widths, horizontal scroll synchronization preserved, desktop sticky anchor instead of the short inner wrapper, remove clipping on desktop shell. Focusable named scroll region and column scopes. Long reason text wraps; no financial column removed. Split header architecture remains; full assistive technology review and populated-portfolio sticky behavior pending.
- LEDG: 1-column phone, 2-column tablet/medium desktop (ledger spans both), 3-column >=1600px; local table scrolling and focusable named region. All existing actions/guards remain.
- Keyboard: visible-on-focus skip link targeting main, named previously unlabeled charts, focusable table regions; existing mobile nav unchanged. Targeted 44px mobile controls. No WCAG certification claim.
- Wide desktop: bounded chart height and horizontal workspace padding; small-phone chart height reduced. No chart series, scales or calculation changes.
- Existing CI unchanged; extend static management tests, maintain exact CSS cache version; extend synthetic UI acceptance with all 14 routes at 1920x1080 and 2560x1440 and four priority routes at 1024x768, 768x1024, 430x932, 320x700. Screenshots in responsive subdirectory; existing paired comparison unchanged. No filled holdings test; synthetic empty ledger checks header sync, keyboard focus and sticky CSS, not scroll persistence on long populated lists.

No new JS bundle logic, database, provider, permission or operational changes. Candidate RED/GREEN not executable locally via connector; fresh candidate CI, review responsive screenshots, then separately inspect actual signed-in production. Self-review only. Rollback via revert. Full visual language and chart design in UI 1.3.0.
