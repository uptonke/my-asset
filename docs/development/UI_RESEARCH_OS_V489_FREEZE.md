# UI 4.8.9 Design Freeze & Full-Route Regression

- **Base commit (`origin/main`)**: `66c8dad7b7f6a2f3e53e219857223a75dc71552d` (after merging UI 4.8.8 PR #401)
- **Status**: **Design-freeze candidate** (not a stable release, not `UI 5.0.0`, and not production acceptance).
- **Default mode**: Legacy `UI 2.0.0 RC1` remains default (`rosMode = ref('legacy')`); Research OS is strictly opt-in behind `rosActive` / `.ros-active`.
- **Changes in UI 4.8.9**: Zero CSS rule changes, zero JS logic changes, zero dependency changes. Updates stylesheet cache-bust tag to `?v=ui-v489` and workbar label to `Research OS 4.8.9 候選 · 設計凍結與全路由回歸`; adds consolidated freeze gate `tests/ui/research-os-v489/source-contract.mjs`; extends `tests/ui/research-os-v487/tray-search-probe.mjs` to capture and assert the `AUDT` route inspector (`原始 findings` + `待辦案件（未結案）`).

## Verified Merge Ledger (`4.8.1` → `4.8.8` + `F02/F03`)

| PR | Head SHA | Merge SHA (`main`) | Merged At (UTC) | Scope |
|---|---|---|---|---|
| #370 | `57b35aabe490` | `c0eb013d9a4d` | `2026-12-23T07:37:21Z` | UI 4.8.1 prototype Light topbar hover contrast fix |
| #372 | `20ece42b1460` | `aceeeab51646` | `2026-12-23T08:08:56Z` | UI 4.8.2 closeout & blank HOLD sort dropdown fix |
| #377 | `5f2d343db95d` | `f61615b22eb5` | `2026-12-23T08:22:51Z` | UI 4.8.3 phase 1: `PORT`/`HOLD`/`MON`/`LEDG` Graphite & inspector context (`LEDG` `F01` separation) |
| #380 | `105853bc9f1c` | `eab1aab77316` | `2026-12-23T09:09:27Z` | UI 4.8.4: `PERF`/`ATTR`/`ALOC`/`RISK`/`RCTL` (9/14 routes) |
| #383 | `70232e255118` | `0b9ece962e02` | `2026-12-23T13:57:47Z` | UI 4.8.5: `MKT`/`ECON`/`OPT` (12/14 routes) |
| #387 | `f0d4eb6a1c32` | `af684c9149c3` | `2026-12-24T01:39:38Z` | UI 4.8.6: `AGENT`/`AUDT` & remaining `ECON` accordions (**14/14 routes**) |
| #388 | `0f5d316ad7b3` | `088b51fd4762` | `2026-12-24T02:23:34Z` | UI 4.8.7: `#ros-tray` 3 tabs, holding search, stale-selection guard, dedicated probe |
| #399 | `d61af771573a` | `fce68b49b5b9` | `2026-12-24T02:39:23Z` | `F02` (10/10 canvas `role="img"`) & `F03` (login `for`/`id`/`autocomplete`/`role="alert"`) |
| #401 | `799aea3f6838` | `66c8dad7b7f6` | `2026-12-24T03:06:21Z` | UI 4.8.8: compact single-column inspector, `AUDT` findings/remediation split, tablist keyboard nav, `F05` opt-in `11px` axes, reduced-motion guard |

## Defect & Phase A Finding Freeze Status

| ID | Freeze Status | Notes |
|---|---|---|
| `F01` | Mitigated opt-in | `LEDG` cash-flow direction uses teal-blue (inflow) / amber (outflow) + legend under `.ros-active`; legacy untouched. |
| `F02` | **Closed** | PR #399 (`fce68b4`): 10/10 `<canvas>` elements carry `role="img"` and non-empty `aria-label`. |
| `F03` | **Closed** | PR #399 (`fce68b4`): login `<label for/id>`, `autocomplete`, `loginError` `role="alert" aria-live="assertive"`. |
| `F04` | Bounded / deferred | 24 stylesheet links total (`100/101/102?v=ui-v489`). No consolidation during freeze to preserve legacy pixel parity. |
| `F05` | Converged opt-in | `11px` under `.ros-active`; legacy `9px`/`10px` untouched. |
| `F06` | Accepted / documented | SVG (`PORT` overview) and Chart.js Canvas serve distinct chart roles. |
| `F07` | Documented | `DESIGN.md` and `financial-ui-design` skill (`adapted_guidance`; no third-party design runtime installed). |

### Non-Blocking Known Observations (Disclosed, Not Hidden)

1. **Standalone prototype Light `#search` focus outline**: `tests/ui/research-os-v481/index.html` Light theme topbar `:focus-visible` outline inherits `#2454d1` on `#111c2e` (prototype-only; does not affect main app `index.html`, whose `.ros-active` outline is `#9cbef5`).
2. **Async Chart.js / render timing variance in CI diff**: occasional single-frame variance between base and head in `desktop-AGENT.png` (3,170 px) or `2560x1440-MKT.png` (28,117 px, base captured before SML/CML finished drawing; head complete). Always inspect nonzero diff pairs visually rather than ignoring them.
3. **Physical / AT / live-environment gaps**: physical mobile/tablet hardware, OS/browser zoom (`125%`/`150%`/`200%`), real screen readers (VoiceOver/NVDA/TalkBack), and live Supabase/network latency are not covered by synthetic CI.
4. **Local tooling gaps**: `tests/test_management_dashboard_v46.py` (`bs4`) and full Vue/Chart.js Chromium renders run in GitHub Actions CI, not locally.

## UI 5.0.0 Entry Checklist (Owner Authorization Required)

Before declaring `UI 5.0.0` (or making Research OS the default mode):

- [ ] Merge UI 4.8.9 after all PR CI workflows pass and `synthetic-ui-acceptance` artifact (all 14 routes + tray/search/inspector + `AUDT` inspector + legacy parity) is reviewed.
- [ ] Independent human visual and UX review across desktop and mobile (including optional `125%–200%` zoom and real device spot-check).
- [ ] Explicit owner decision on whether `UI 5.0.0` keeps `Research OS` opt-in or promotes it as default (changing `rosMode` default requires separate PR + updated regression baseline).
- [ ] Separate exact-target owner authorization for release tagging / deployment / any production read-only smoke test.
- [ ] Confirmed rollback plan (`切回舊版` toggle if opt-in, or `git revert` of release commit; no DB/Auth/Edge/SQL side effects).

## Verification Baseline for UI 4.8.9

- Consolidated gate: `node tests/ui/research-os-v489/source-contract.mjs`
- Existing regressions: `test_ui_a11y_f02_f03.mjs`, `test_holdings_sort_contract.mjs`, `test_performance_semantics.mjs`, `test_pit_nav.mjs`, `build_frontend_bundle.py --check`
- CI acceptance: `UI Acceptance` (28 desktop/mobile pairs, 44 responsive pairs, 14-route `.ros-active` shell probe, `research-os-v487-tray-search` + `AUDT` inspector probe, HQ checks), `Validation Gate`, `Validate Performance Attribution`, `Quant & Risk Validation`, `Agent`, `CRO`.
- Static footprint (unchanged JS/CSS byte sizes from UI 4.8.8 except `index.html` label/query tag): `assets/js/app.bundle.js` 637,078 B · `assets/css/102-research-os-shell.css` 18,386 B.

## Rollback

- `git revert` the UI 4.8.9 commit (or use `切回舊版` in the UI). Zero DB, RPC, Edge, auth, or scheduler side effects.
