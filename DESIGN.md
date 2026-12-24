# My Asset — Financial Research OS

Status: proposed presentation architecture; not a production implementation or release. Existing financial, security and UI RC1 acceptance contracts take precedence. See [checkpoint and rollout](docs/development/UI_RESEARCH_OS_HANDOFF.md).

## Product task

Enable a single analyst to examine portfolio performance, risk, research and evidence without unnecessary page changes. Replace the page-oriented interaction model incrementally rather than recolor the current dashboard. Familiar analytical controls and density matter more than decoration. Reports are reading surfaces; workstations are task surfaces.

## Desktop workspace

```text
Global toolbar | read-only command search | existing permitted operations
Workspace tabs | compatible period | split/single | inspector toggle
Dense metric strip with explicit scope, date and unit
+-----------------------+-------------------+---------------------+
| performance/benchmark | drawdown          | Context inspector   |
|                       |                   | date, value, source |
+-----------------------+-------------------+ evidence, state     |
| period returns        | eligible volatility|                    |
+-----------------------+-------------------+---------------------+
Shared supported observation selector (opt-out per incompatible panel)
Evidence / holdings / research task tray (existing authorized records)
Research and system status, limitations and permission boundary
```

Panels consume existing eligible projections. No new model, benchmark, synthetic risk approximation or financial formula in production. Do not present unsupported panels as real data. Keep the current navigation available during migration. Use CSS Grid with deterministic presets first; no docking dependency by default. A layout operation must not trigger new fetches, writes or computation.

Portfolio includes PORT/HOLD/MON/LEDG. Performance includes PERF/ATTR/ALOC. Risk includes RISK/RCTL. Market and research includes MKT/ECON/OPT and existing MC subviews. Research includes AGENT/AUDT. HQ remains a separate existing destination; preserve its bidirectional link, simulation boundaries and existing access rules. These are workspace groupings, not new route or permission contracts.

## Interaction contract

- Global search: visible entry, Ctrl/Cmd+K, keyboard selection, Escape, focus restoration. Only allowlisted existing navigation and authorized read-only evidence. Do not index secrets, private payloads or action commands.
- Chart selection: use actual observation dates with matching currency, window and source eligibility. Exact date match only across compatible series; missing observations stay missing. No index alignment, interpolation, silent rebasing or recomputation. Independent windows stay labeled independent.
- Inspector: show selected authorized record, as-of date, source/vintage, unit, method, status, applicable evidence and limitations. No independent live requests. Evidence details are in-place, accessible and read-only.
- Tray: existing authorized evidence, positions or task states; no invented receipts, approvals, lineage or status. Collapse/resize without resetting analysis, report draft or authorization state.
- Phone: single-column default, reachable existing navigation, on-demand inspector, keyboard/touch-accessible controls and scrollable dense tables. No horizontal document overflow. Tablet may collapse inspector; do not compress desktop into a phone.

## Visual contract

Selected direction for the 4.8.1 closeout candidate: Graphite, with cold-white text, subtle steel-blue selection, flat panel dividers, compact toolbar and readable tables; no need to retain previous gold identity. The owner agreed to the Graphite recommendation and completing 4.8.1 before 4.8.2. No permanent second theme. Runtime migration remains gated. Tokens: canvas #0d1117, panel #0f141c, toolbar #171c24, divider #303640, primary #d6dce6, accent #9cbef5. Validate actual contrast before adoption. One readable UI family, tabular numerals, right-aligned numeric columns and stable precision. Data typically 12–14px and secondary 11–12px as starting points, not a reason to shrink at mobile or zoom. Explicit focus and meaningful reduced-motion behavior. Avoid nested decorative cards and animation.

Market direction, risk severity and system/authorization status are separate vocabularies. Preserve current Taiwan market convention where used; use explicit signs and text as well as color. Keep labels, methodology and availability visible. Missing/invalid/stale/insufficient, zero, loading and denied are distinct. No visual implication of verification or permission from a passing CI run.

## Protected semantics

NAV is not investment return; live ledger valuation is not the private historical report. Modified Dietz is not exact TWR. Preserve cash flows, full-history drawdown, display-only slicing, currency, benchmark, model/sample, uncertainty, horizon/confidence, as-of and source metadata, frozen protocols and all explicit report/approval states. Retain existing exports, actions, error and retry paths. Never change data access, calculations, SQL/RLS, security, providers, operational scheduling or research governance for design.

## Acceptance

Use the same synthetic inputs before and after, review actual per-route and responsive screenshots, preserve financial and authorization assertions and measure request counts. Test keyboard, focus, accessible names, chart alternatives, missing/zero states, differing calendars, date extremes, source mismatch, recovery, zoom and mobile. No new requests caused by layout, no private data publication, no stale evidence counted as current. Preserve existing UI 2.0 RC1 gates. Independently review applicable risks before release. No automatic promotion or deployment.
