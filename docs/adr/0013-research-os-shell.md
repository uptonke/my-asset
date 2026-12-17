# ADR 0013 — Reversible Research OS shell

Date: 2026-12-17; status: Proposed. Owner authorized starting the 4.8.2 stage, not a merge, deployment, stable release or permission change. Base 1c975506d522b2c61d7bd3bfd5a6e18d6313cef5. See DESIGN.md and the UI Research OS handoff.

## Decision and alternatives

Build a session-only opt-in presentation seam inside the original Vue app. Keep legacy default, existing 14 destinations, existing HQ link, original forms/canvases/IDs and all financial/auth/operation handlers. Prefer a bounded controller in canonical source, existing markup and one scoped CSS layer over a second app, iframe, router or new dependency. The new route palette indexes only the fixed existing navigation list and calls the same goToTab/analytics submode seam; no search of private evidence or commands. Selecting the current destination is a no-op. Native dialog supplies modal focus behavior, with explicit Escape/focus restoration, no persistent preferences. The inspector/tray are honest scaffold states and never claim evidence or perform independent reads.

Single column by default; split on wide desktop (1800px+) and inline on narrower screens. Existing workspace content retains its own CSS and financial color conventions. No global Chart.js changes, layout-triggered fetch, form remount, model/security changes or data access. The entry button is the only intentional visible legacy-mode addition. One additional static stylesheet is requested at initial page load, not on mode switch.

## Risks and acceptance

CSS layering and viewport-dependent legacy layouts may clip in the narrower split column. Validate actual screenshots and nested scroll, all 14 routes, both analytics submodes, draft and period retention, identity of existing nodes, legacy fallback, search/keyboard and guest denial, observed mock requests and existing guards. The current app has existing anchor-based programmatic navigation rather than a new URL router; do not invent deep links or replace legacy behavior. A new full router would require separate approval. No claim of equivalent complete tasks, physical device, assistive technology, independent review or live authorization.

Open #339 touches both JS mirrors, so review overlap against latest main and rebuild from canonical source if a merge changes it. #347 touches HQ tests; this candidate does not edit HQ. See the candidate workstream checkpoint for exact evidence and pending tests. Rollback: choose legacy or refresh; revert the scoped PR if needed with no data migration.
