# UI 4.8.8 Closeout — RWD, Accessibility, and Performance Convergence

- **Base commit (`origin/main`)**: `fce6b49b5b9d00e3eeed8a365b6e8a048b92525` (includes UI 4.8.7 PR #388 and F02/F03 a11y PR #399)
- **Scope**: Opt-in Research OS shell (`rosActive` / `.ros-active`). Legacy UI 2.0 RC1 remains default and visually unchanged.
- **Authorization boundary**: Candidate documentation and frontend polish only. Does not authorize merge, release, deployment, or UI 5.0.0 promotion.

## Changes in UI 4.8.8

1. **Compact single-column `#ros-inspector` (UI 4.8.7 note #1)**
   - In non-split mode (`:not(.ros-split)`), `#ros-inspector` is capped at `max-height: 44vh; overflow-y: auto` with compact horizontal `dt`/`dd` rows at `>=640px`, keeping the active workspace visible above the fold.
   - At `>=1800px` with `.ros-split`, the inspector remains a full vertical right rail.
2. **`AUDT` `findings` and `remediation.open_by_priority` side-by-side (UI 4.8.7 note #2)**
   - Added read-only `rosAudtSummary(report)` using `rosFinite` (missing values render `—`, never coerced to `0`; valid `0` is preserved).
   - Both `#ros-inspector` (`governance` route: `原始 findings` / `待辦案件（未結案）`) and `#ros-tray` (`AUDT-CHK`: `findings ... · 待辦案件 ...`) distinguish raw findings from open remediation cases.
3. **Accessibility convergence (opt-in `.ros-active` + WAI-ARIA tablist)**
   - `#ros-tray` `[role="tablist"]` now implements roving `tabindex` (`0` / `-1`) and `ArrowLeft` / `ArrowRight` / `Home` / `End` keyboard navigation (`onResearchTrayTabKey`).
   - **F05** opt-in readability: `.port-axis-text`, `.ui-axis`, and `.ui-axis span` raised to `11px` under `.ros-active` (legacy unchanged for pixel parity).
   - Explicit `:focus-visible` ring on `.ros-active :is(a,button,input,select,summary,[tabindex]:not([tabindex="-1"]))`.
   - Mobile (`<=600px`) tray action button touch target raised to `min-height: 36px`.
   - Scoped `@media (prefers-reduced-motion: reduce)` guard under `.ros-active`.

## Phase A Findings Inventory (`F01`–`F07`)

| Finding | Status at UI 4.8.8 | Evidence / Boundary |
|---|---|---|
| `F01` | Mitigated opt-in | `LEDG` cash-flow semantic separation (teal-blue inflow / amber outflow + legend) under `.ros-active` since UI 4.8.3; legacy untouched. |
| `F02` | **Resolved** | PR #399 (`fce68b4`): all 10/10 `<canvas>` elements in `index.html` carry `role="img"` and non-empty `aria-label`. Verified by `tests/test_ui_a11y_f02_f03.mjs`. |
| `F03` | **Resolved** | PR #399 (`fce68b4`): login `<label for/id>`, `autocomplete="username"` / `"current-password"`, `loginError` `role="alert" aria-live="assertive"`. Verified by `tests/test_ui_a11y_f02_f03.mjs`. |
| `F04` | Bounded / unchanged | 24 stylesheet links total (exact tail `100/101/102?v=ui-v488`). Consolidation deferred to preserve legacy parity and avoid risky cascade shifts. |
| `F05` | Converged opt-in | `11px` under `.ros-active` in UI 4.8.8 (`98-port-overview.css` `9px` and `94-ui-consistency.css` `10px` left untouched in legacy). |
| `F06` | Documented / unchanged | SVG (`PORT` overview charts) and Chart.js Canvas coexist by design across distinct chart roles; no forced migration. |
| `F07` | Documented / unchanged | `DESIGN.md` and `financial-ui-design` skill provide `adapted_guidance` (no third-party design runtime installed). |

## Static Performance Footprint

Measured on the UI 4.8.8 candidate (no new JS dependencies, no new stylesheets, zero added network requests or writes in synthetic probes):

| File | Bytes | Notes |
|---|---:|---|
| `index.html` | 1,402,540 | 24 stylesheet links, 10 `<canvas>` with `role="img"` |
| `assets/js/app.bundle.js` | 637,078 | Byte-identical to `assets/js/src/app.bundle.source.js` |
| `assets/css/102-research-os-shell.css` | 18,386 | Opt-in shell + UI 4.8.3–4.8.8 convergence rules |

## Known Limitations / Not Claimed Verified

- **Physical hardware**: iOS Safari / Android Chrome touch, dynamic viewport, and safe-area behavior have not been tested on physical devices.
- **OS/browser zoom**: `125%`, `150%`, and `200%` text/page zoom matrices have not been run in CI.
- **Assistive technology**: Real screen readers (VoiceOver / NVDA / TalkBack) have not been tested; verification covers ARIA markup, Playwright snapshots, and keyboard focus tests.
- **Production network latency**: Synthetic probes intercept network calls locally (`requests: 70`, `writes: 0`); live Supabase/network timing and large-portfolio rendering are not benchmarked here.
- **Local `bs4` / Playwright gap**: `tests/test_management_dashboard_v46.py` and full Vue/Chart.js Chromium rendering are executed in CI (`Validate Performance Attribution`, `UI Acceptance`), not locally.

## Rollback

- Switch off in UI via `切回舊版`, or `git revert` the UI 4.8.8 commit. No DB migrations, RPCs, Edge deploys, or scheduler changes.
