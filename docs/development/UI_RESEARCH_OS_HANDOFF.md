# Research OS — design governance checkpoint

Planning milestone UI 4.8.0 (not a runtime version). Owner-approved direction: substantial presentation redesign; existing financial and security contracts remain protected. Implementation is staged. This checkpoint supplements the UI 2.0 RC1 workstream and does not replace or certify it.

## Current source baseline — 2026-12-16

- Main `e8dce06b464af0990132d3acdab6dfbdd368825d`, merged HQ PR #340. Existing UI 2.0.0 RC1 PR #332 merged as `b9c0fcf37574b37b115315cfb9125757d5b4b20b`; tested head `9f1f82b9c5c2abcd85eac966a45bd897b815704d`.
- PR #332 head: GitHub reports successful UI 49710744717, Validation 49710744725, PERF 49710744707, Quant 49710744724, Agent 49710744719, CRO Decision 49710744718 and CRO Observation 49710744728. Main push reports successful UI 49786874108, PERF 49786873943, Quant 49786874113, Agent 49786873919. These are historical baseline run conclusions, not candidate acceptance. Actual image artifacts and individual job logs not inspected in this checkpoint.
- [RC1 acceptance record](UI_V200_FINAL_ACCEPTANCE.md) retains human visual, signed-in read-only, accessibility and release authorization gates; no stable release implied. Existing V130/V140 CSS layers add restrained tokens and neutral annotations, not a multi-panel OS.
- Source/runtime JS identical blob `07c747501905820a0040b6ccda4e8d84da9b9c67` (604825 bytes). Canonical source is assets/js/src/app.bundle.source.js; generate served bundle with existing script. Existing index.html loads V130/V140 CSS last.
- Source inventory: 14 existing desktop/mobile navigation choices in index.html (PORT summary, HOLD holdings, MON monitor, LEDG ledger, PERF performance, ATTR decision-attribution, RISK risk-attribution, RCTL analytics:risk, MKT advanced, ECON econometrics, OPT analytics:optimizer, AGENT agent, ALOC allocation-policy, AUDT governance). HQ is a separate toolbar link to hq.html. Preserve goToTab, analyticsViewMode and existing handlers; deep-link and dynamic caller inventory still required before shell changes.
- Open PR #339 edits both canonical/runtime JS, HANDOFF.json, report control, SQL and workflows. Do not overlap those edits. Active HANDOFF.json has 50 workstreams, at its existing validated limit. Use this linked checkpoint instead of deleting or arbitrarily archiving existing evidence; preserve both structured handoff and archive unchanged.

## Source-level design audit (PARTIAL)

1. Existing PORT charts already share a supported observation cursor and accessible SVG names, and separate historical chart and actual P&L windows. Reuse this seam; avoid duplicate computations. Current layout remains a page-oriented shell.
2. Login labels in index.html have no explicit for/id association and login error has no explicit live-region role. Verify rendered accessible names and announcements before a presentation-only correction; no auth change.
3. PORT sign styles and generic status styles need an actual rendered semantic inventory; do not globally change gain/loss conventions. Current V130/V140 intentionally leave signed and status colors intact.
4. Layered legacy and current CSS still coexist. No bulk removal or new cascade override until ownership and callers are documented. Cross-engine chart and accessibility review remains outstanding.
5. Current navigation includes a skip link, mobile labeled selector, aria-current and explicit unavailable states. Preserve these. Full canvas naming/alternative, axis legibility and all-route rendered review remain pending.

No local checkout/full browser, fresh candidate screenshots, native detector, independent audit or numerical design score obtained. Phase A visual closeout remains PENDING. Existing source findings are hypotheses where rendering is necessary. Do not claim a confirmed financial or security defect from these observations.

## Design guidance and safety

The new financial-ui-design skill is a locally authored checklist informed by [Impeccable at 41a6f566f600a2519f80bb26ae4c17b4ce04693e](https://github.com/pbakaus/impeccable/tree/41a6f566f600a2519f80bb26ae4c17b4ce04693e), whose SKILL.md and Operate guidance were read. Integration mode: adapted guidance only; no upstream code copied, package installed, binary downloaded or native tool executed. Native provenance, dependencies, telemetry/network, licensing and complete playbook review remain separate prerequisites. Hallmark deferred. No external data transmission or production login.

## Staged implementation

| Stage | Scope and required evidence |
| --- | --- |
| A / 4.8.0 | This docs-only governance candidate; establish source baseline, independently review actual synthetic browser artifacts and record visual findings before runtime migration. |
| 4.8.1 | Standalone synthetic multi-panel prototype (no production connections), shared tokens, actual keyboard/date/layout interactions; owner visual review; use existing fixtures for baseline. |
| 4.8.2 | Presentation shell, existing destinations, read-only command palette, grid/inspector/tray scaffold; characterize routes, requests, draft retention, guards and fallback. |
| 4.8.3 | PORT/HOLD/MON/LEDG presentation; reuse existing date cursor, canonical series and source metadata; compare exact financial values and actions. |
| 4.8.4 | PERF/ATTR/ALOC/RISK/RCTL; preserve report readiness/control, actual periods, attribution, benchmark and risk methodology; coordinate with PR #339. |
| 4.8.5 | MKT/ECON/MC/OPT research views; retain frozen samples, uncertainty, model authority and existing operational boundaries. |
| 4.8.6 | AGENT/AUDT evidence and read-only context; preserve AOS/HQ isolation and execution denial. |
| 4.8.7–4.8.8 | Compatible chart/table consistency, accessibility, responsive and measured performance; optional non-sensitive presentation preferences only. |
| 4.8.9 | Full regressions, all-route visual review and financial/security equivalence; independent review where applicable. |
| 5.0.0 | Separate exact-target owner release authorization, actual merged SHA and applicable deployment/readback. |

Version numbers are planning labels, not permission to skip RC1 or change displayed versions. Combine bounded stages only when reviewable. No dependency migration, new calculations or production operations.

## Candidate acceptance and rollback

This PR changes documentation and skill governance only. Require Validation Gate and its registry/retention checks if triggered; verify the actual file list and unchanged runtime/SQL/workflow paths. No behavior RED test is applicable to documentation; structural validation and candidate CI are pending until observed. Full browser, finance and production checks remain required for runtime migration, not proof implied by docs. Revert this PR to roll back; no data changes. No merge or deployment in this checkpoint.

Next: inspect actual synthetic browser baseline artifacts (including RC1 matrix), complete current route/interaction inventory and implement isolated prototype only after the scoped design-governance review. Maintain follow-up evidence here or in reviewed workstream documents until structured handoff capacity is addressed without evidence loss.
