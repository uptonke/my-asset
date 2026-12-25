# UI 5.0.0 Release Record — Research OS Sole Mode

- **Owner authorization**: Explicitly authorized on 2026-12-25 (`UI 5.0.0` Option `B+C`: make Research OS the sole authenticated mode without legacy toggle, promote badge `UI 2.0.0 RC1` → `UI 5.0.0`, prepare release tag `ui-v5.0.0` after merge).
- **Base commit (`origin/main`)**: `a112842e986e2f9d7ea271c67e59f18ecc4a11a0`
- **Scope**: Presentation shell promotion only. No changes to financial calculations, units, data sources, database schemas, RLS, Auth enforcement, Edge Functions, scheduled workflows, or dependencies.

## Changes in UI 5.0.0

1. **Research OS promoted to sole authenticated mode**:
   - `assets/js/src/app.bundle.source.js`: removed `rosMode` ref, `setResearchOsMode`, and `toggleResearchOsMode`; `rosActive = computed(() => rosAllowed.value)`. Unauthenticated guest screens still expose zero shell controls.
   - `index.html`: removed `#ros-mode-toggle` (`切回舊版` / `Research OS 預覽`); updated workbar subtitle to `Research OS 5.0.0`.
   - `assets/css/102-research-os-shell.css`: removed obsolete `.ros-mode-toggle` rules; kept all `.ros-active` Graphite convergence, `F01` `LEDG` separation, `F05` `11px` axes, compact single-column inspector, restrained `#terminal-main` focus bar, widened `HOLD` `Beta`/`SD` inputs, and `prefers-reduced-motion` guard intact.
2. **Main version badge promoted**:
   - `index.html`: `UI 2.0.0 RC1` → **`UI 5.0.0`** (design-system version; does not imply model promotion or research approval).
   - Cache-bust tags: `102-research-os-shell.css?v=ui-v500`, `app.bundle.js?...-ui500-1`.
3. **Test & contract updates**:
   - `tests/ui/acceptance.mjs`: added `hasUi500` gate so `UI 5.0.0` verifies the promoted badge and Graphite tokens while preserving legacy `UI 2.0.0 RC1` checks when comparing against `BASE_SHA`.
   - `tests/test_management_dashboard_v46.py`, `tests/ui/research-os-v482/source-contract.mjs`, `v483`–`v489/source-contract.mjs`, `shell-probe.mjs`, `tray-search-probe.mjs`: updated for sole mode (`#ros-mode-toggle` absent, workbar mounted directly, reload resets session panel state).

## Prior Merged Milestones Leading to UI 5.0.0

| PR | Merge SHA (`main`) | Scope |
|---|---|---|
| #370 | `c0eb013d9a4d` | UI 4.8.1 prototype Light topbar hover contrast fix |
| #372 | `aceeeab51646` | UI 4.8.2 closeout & blank HOLD sort dropdown fix |
| #377 | `f61615b22eb5` | UI 4.8.3 phase 1: `PORT`/`HOLD`/`MON`/`LEDG` Graphite & inspector context (`LEDG` `F01`) |
| #380 | `eab1aab77316` | UI 4.8.4: `PERF`/`ATTR`/`ALOC`/`RISK`/`RCTL` (9/14 routes) |
| #383 | `0b9ece962e02` | UI 4.8.5: `MKT`/`ECON`/`OPT` (12/14 routes) |
| #387 | `af684c9149c3` | UI 4.8.6: `AGENT`/`AUDT` & remaining `ECON` accordions (14/14 routes) |
| #388 | `088b51fd4762` | UI 4.8.7: `#ros-tray` 3 tabs, holding search, stale-selection guard, dedicated probe |
| #399 | `fce68b49b5b9` | `F02` (10/10 canvas `role="img"`) & `F03` (login `for`/`id`/`autocomplete`/`role="alert"`) |
| #401 | `66c8dad7b7f6` | UI 4.8.8: compact single-column inspector, `AUDT` findings/remediation split, tablist keyboard nav, `F05` `11px` axes |
| #403 | `afad6ba97fb3` | UI 4.8.9: design freeze, consolidated gate, `AUDT` inspector probe |
| #405 | `4de96187abd7` | Real-device feedback fixes: focus destination labels & restrained top-edge bar, widened `HOLD` `Beta`/`SD` inputs, holding search ranking/NFKC/hint, zoom-equivalent viewport probe |

## Short-Ticker Search Verification Closure

Owner verified against actual loaded `HOLD` table tickers (without disclosing private symbols): 3-char ticker matched exact / 1-char / 2-char prefixes; 7-char ticker containing `-` matched exact / prefix / symbol fragment. Confirmed zero minimum-length bug; the previously unmatched short ticker was absent from the current `HOLD` table (`shares > 0.0001`). Closed without code change.

## Expected CI Visual Diff vs Base (`UI 2.0.0 RC1`)

Because this PR removes the legacy mode toggle and promotes Research OS Graphite as the sole mode + updates the badge to `UI 5.0.0`, **all 28 desktop/mobile and 44 responsive base-vs-head screenshot pairs are expected to show intentional diffs** (navy/gold `UI 2.0.0 RC1` → Graphite `UI 5.0.0` + workbar). Post-merge future PRs will return to zero-diff against the new `UI 5.0.0` baseline.

## Release Tag Preparation (After Merge to `main`)

Do **not** tag a draft or unmerged branch. Once this PR is merged to `main` and post-merge CI succeeds:

```bash
git fetch origin main
git tag -a ui-v5.0.0 <MERGED_MAIN_SHA> -m "UI 5.0.0: Research OS sole mode"
git push origin ui-v5.0.0
```

## Disclosed Manual Checks & Rollback

- Real browser zoom (`125%`/`150%`/`200%`) and physical mobile touch checks: owned directly by the repository owner (CI verifies equivalent CSS viewports `1536x864`, `1280x720`, `960x540`, `390x844`).
- Real screen-reader (VoiceOver/NVDA) testing and live Supabase latency benchmarking are not performed by synthetic CI.
- **Rollback**: `git revert <MERGED_MAIN_SHA>` on `main` (restores `UI 2.0.0 RC1` default + `#ros-mode-toggle` cleanly; zero DB/Auth/Edge/SQL side effects).
