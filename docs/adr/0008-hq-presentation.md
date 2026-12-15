# ADR 0008 — Standalone synthetic headquarters

Proposed on 2026-12-15 against main `94ace2cfd9714204c96dc659a810fb9d4d874ee8`. Supersedes no prior decision.

## Context

The dashboard loads Vue, private account integrations and a generated JavaScript bundle. Research and statistical contracts remain authoritative. Users need a way to explore the roles and movement of a fictional research office without starting the dashboard or any AOS execution.

## Decision

Serve [hq.html](../../hq.html) as an independent static page with scoped assets. Load Three.js only after a desktop WebGL 2 check. Keep transforms and procedural art local, reuse geometry and materials, and cache the office colour and depth while the camera is still. Keep a keyboard-accessible status view available with no WebGL. Allow no network connections through the document CSP. Serve pinned dependencies from this checkout.

The display consumes an immutable, bounded projection of local fixture time. Roles do not name providers. Buttons change the view or simulation only. A future read-only projection would need a separately accepted AOS contract, authenticated owner scoping, reviewed data minimization and clear provenance and missingness. See [ADR 0002](0002-aos-architecture-foundation.md), [ADR 0006](0006-aos-signed-permit-and-executor.md) and [ADR 0007](0007-statistical-integrity.md). This decision grants no execution or integration authority.

## Alternatives and costs

Leaving the application unchanged would provide no interactive office. An embedded dashboard pane would couple the prototype to session state, routing, global styles and ongoing redesign. React Three Fiber would require another UI framework. Plain WebGL would require custom scene management and more shader infrastructure. Three.js adds vendored bytes, a dependency review obligation and GPU memory use. Caching trades additional render targets for fewer repeated draws. Camera changes require a fresh room pass. Small screens and some graphics drivers need the 2D path.

## Verification and reversal

See [HQ 0.1.0](../development/HQ_V010.md) for tests, performance limits and rollback. Require exact-candidate checks and separate physical acceptance. Revert the focused PR through review, preserving historical evidence. The dashboard build, financial data, live permissions and production services have no migration dependency.
