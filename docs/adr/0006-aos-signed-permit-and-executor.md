# ADR 0006 — AOS signed one-shot permit and restricted database executor

Date: 2026-12-14. Status: Proposed (implementation candidate, not deployment authorization).

Context: independent changed-scope review of 42ec29066f5d956f3747b7684c9c8e094bacfecf identifies incomplete provider/price binding, irreversible claim mismatch and direct service-role writes. See [remediation](../development/AOS_GEMINI_AUDIT_REMEDIATION_V110B5.md).

Decision: default disabled-only entrypoint, separate bound candidate; externally signed permit with source-pinned review public key (unset), dedicated AOS provider secret, full immutable row compare at claim, private restricted executor and atomic private receipt sidecar. Preserve old public synthetic contract/receipt for historical evidence. No signing key or actual rates in repo. Alternatives: retain env-only checks (not independent), pre-claim SELECT alone (race), unrestricted service-role UPDATE (receipt bypass). Added operational complexity of a role/schema and permit lifecycle is justified only for controlled provider admission; if provider exposure cannot be bounded, keep disabled and do not provision.

Constraints: empty slot migration only, no reuse, no automatic provider spend or settlement, no private financial data. Actual managed database role policy, source/SQL readback, trusted reviewer provisioning and exact account/model/billing evidence required. Independent changed-scope review and separate owner authorizations. Rollback before deployment by reverting; after upgrade disable, preserve records and separately review privilege/schema changes. No changes to AGENT.

V110B51 refinement (proposed): signed actual Supabase URL digest and private unseeded execution boundary; temporary restricted-migrator SET grant removed after ownership transfer. Same-URL restore needs operational revocation and no approval reuse. See [follow-up](../development/AOS_GEMINI_AUDIT_REMEDIATION_V110B51.md).

V110B7 refinement (proposed): separate post-upgrade diagnostic-only entrypoint has no admission/transport selection even if configured flag changes; retain legacy diagnostic until separately coordinated SQL and diagnostic cutover. Require an independently retained, non-rollbackable consumed/revoked permit history and explicit restore quarantine/review before any future live provisioning. No claim of instantaneous cancellation after confirm; no live authorization. See [B7](../development/AOS_GEMINI_HARDENING_V110B7.md).

Proposed live admission refinement: synchronous independent durable consume before provider I/O, no retry on uncertain consumption, exact external generation binding and independently controlled signing custody; see [remaining controls](../development/AOS_LIVE_ADMISSION_CONTROLS.md). No vendor, provisioned registry or pinned key approved.

Offline implementation candidate: mandatory trusted external consumption seam before final SQL confirmation, default null adapter/generation and review key; source-level proof obligations and synthetic restore tests documented in [remaining controls](../development/AOS_LIVE_ADMISSION_CONTROLS.md). Actual external authority and generation binding are not provisioned or admitted.

Proposed registry service selection: Cloudflare Workers Free with SQLite Durable Objects, subject to enforceable external consumption history, authenticated adapter, exact generation binding and restoration/quarantine acceptance. The service itself supports PITR; no admission or provisioning approved. See [selection checkpoint](../development/AOS_LIVE_ADMISSION_CONTROLS.md#external-registry-service-selection--2026-12-14).

Cloudflare candidate implements a fixed authenticated Worker/SQLite Durable Object protocol with separate roles and default-disabled configuration. Persistent fixture includes the registry-self-restore residual witness; external non-rollbackable history and actual runtime remain required, no production adapter wiring or admission. See [candidate checkpoint](../development/AOS_LIVE_ADMISSION_CONTROLS.md#cloudflare-registry-candidate--2026-12-14).

Proposed independent witness refinement: separately administered conditional WORM terminal markers before Cloudflare consume, stable uniqueness across generations, exact versioned signed external identity and policy binding; explicit delete-marker, admin-policy and ambiguous-write boundaries. See [design](../development/AOS_INDEPENDENT_WITNESS_DESIGN.md). No service or paid admission approved.

Proposed personal paid manual profile: [policy](../development/AOS_PERSONAL_PAID_ADMISSION_POLICY.md). Separate versioned estimated-budget and explicit residual-risk contract for one manually authorized public synthetic attempt; no WORM prerequisite for this narrow claim, retain stricter profile and known self-restore witness. No existing gate bypass, exception attestation, key, spend or deployment authorized. Exact owner approval and review required before live pilot.
