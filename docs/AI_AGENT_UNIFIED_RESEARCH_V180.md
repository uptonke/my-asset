# AGENT 1.8.0 Preview — unified interactive research

Status: RESEARCH_ONLY / INTERACTIVE_PREVIEW. One existing CRO request with a bounded schema for evidence IDs, a human decision draft (REVIEW_ONLY/DEFER/NO_ACTION), and a hypothesis choice (NONE/FIXED_TARGET). Rule mode works without Gemini. Neither generated draft is a user decision. No execution-reported AI choice. No trade or policy mutation capability.

User starts the run; existing authenticated CRO save and readback are reused. After a successful run refresh history, decisions, execution candidates, and scenarios. A proposal is only applicable to the exact archived report. Existing append operations remain explicit and immutable. Fixed-target scenario draft uses the existing holdings importer, identical registered weights, verified percentage spec, explicit user-entered costs and cash return; later anchor rebasing can cause a one-time hypothetical adjustment. This is not periodic rebalancing. No defaults inferred from existing registrations. No auto-link or automatic scenario writes. No provider key persisted; existing one-time prompt, bounded request and telemetry remain.

## Delivery map
- 1.8.1/2: interactive orchestrator + existing validated CRO context, bounded model choices.
- 1.8.4: human decision draft; explicit save remains.
- 1.8.5: refresh deterministic execution candidates, show candidate counts; no inferred broker fills or automatic link.
- 1.8.6: constrained fixed-target draft, not arbitrary model weights; explicit assumptions and confirmation.
- 1.8.8: reuses existing 4/13-week outcome readers and private counterfactual worker for human records.
- 1.8.9: integrated preview dashboard with original four tabs.
- 1.8.10: existing request limits, telemetry and save readback; full durable idempotency not implemented.
- 1.8.3/7: NOT IMPLEMENTED. Unattended weekly research requires a certified server-side context contract, server-only model credential and approved research budget/assumptions. Shadow registry must have separate identity, immutable timestamp, deduplication by verified source and policy version, separate outcome evaluation, RLS/read privileges. Do not reuse human decision rows. No scheduled task or SQL migration enabled by this PR.

CI: existing CRO ranking test exercises the new schema in production function with a mock provider and rejects execution-reported proposals before save. Browser UI test covers integrated panel and confirms no generation on navigation. No live model or private account test claimed.
