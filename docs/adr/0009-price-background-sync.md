# ADR 0009 — Scheduled price snapshot and browser display

Status: Proposed (2026-12-16). Base `a1cddf488e16352ef1cfea85e6f1f41637f50ea7`.

Context: the existing browser demand-only contract and the owner-selected two-hour server cadence disagree. A browser switch is not a server switch.

Decision: adopt the scoped PRICE V120 contract in [price-background-sync-v120.md](../price-background-sync-v120.md) after review and staged rollout. Scheduled worker is unchanged; UI defaults ON after hydrated session, visible reads only, explicit owner demand refresh, 135-minute bounded display window. Preserve all other owner/source/coverage validation and manual price semantics.

Alternatives: keep demand-only (no background updates); schedule-only with no immediate owner refresh (less responsive); retain 15-minute expiry (display unavailable most of two-hour interval). Downside: permitted display marks may be older; explicit age/fallback and non-exchange-time label required. No research or execution permission changes.

Evidence: CI, disposable SQL role/boundary tests and hosted browser/schedule acceptance pending. Rollback restores frontend and prior age predicate; no deletion or schedule mutation. Supersedes V113 operating policy only upon accepted rollout.
