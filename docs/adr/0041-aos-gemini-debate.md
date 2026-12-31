# ADR 0041 — R-2 owner-only synthetic Gemini debate

Proposed against d584d4e0743acca713008b95da33a0aba4f16c0e. No hosted approval or model call.

## Decision

Keep the [Lite planner](0024-aos-gemini-lite.md) contract unchanged. The separate
[aos-gemini-debate](../../supabase/functions/aos-gemini-debate/gateway.mjs) candidate
shares its non-anonymous owner check, server key, response envelope and usage validation.
Pin the debate separately to `gemini-helium` for all three roles. Lite keeps `gemini-3.8-flash`.
The preview digest binds the model. Reject mismatched previews and provider responses without fallback.
Keep JWT verification enabled. No SQL, storage, tools, private inputs, free text from the caller or scheduling.
The server pins the [R-1 example](../../tests/fixtures/aos_debate_v1.json) topic and evidence.
Each turn receives the prior transcript as untrusted data. Only the server assigns role and reply indices.
Opinions and citations are unverified research, never financial or operational authority.

## Manual contract

With separate deployment and spending authorization, the owner can POST JSON with an owner bearer JWT.
Send only `{"action":"prepare"}`. Inspect the topic, rates, expiry, model, call count and reservation.
Only after confirmation send `{"action":"generate","payload_sha256":"<preview digest>"}`.
The digest binds configuration and topic, not consent, idempotency or future model output.
Each submission starts a fresh billable session. Never resend an ambiguous result automatically.
On success the response includes usage, estimated cost and a case object. Feed just that object to
`python -m aos.debate` for the [R-1 chair and replay](../development/AOS_DEBATE_V1.zh-TW.md).
R-1 reports zero new calls for replay. The originating gateway records its own attempts separately.

## Budget and stop conditions

Absent or invalid server configuration disables the new route. AOS_DEBATE_BUDGET is a JSON object
with exactly rounds (1–3), input_rate and output_rate (positive integer USD micros per million tokens),
max_usd_micros (positive integer per invocation), and expires_at (UTC ISO timestamp ending in Z).
Use reviewed standard rates including thinking at the output rate. No production price is assumed.
Reserve three calls per round, each estimated with 8192 input tokens and 512 output tokens, rounding up
to whole microdollars per call. Limit encoded request size separately to 8192 bytes. Neither bytes
nor the reservation prove the provider's tokenization, billing or an account-level cap.
The gateway stops on invalid evidence references, unverified usage, budget changes, timeouts or
provider errors. Already attempted calls may cost money. No partial transcript on failure.
A new session or concurrent invocation can incur the full cost again. No daily ledger or billing settlement.

## Validation and reversal

Validation Gate exercises the gateway with synthetic Auth and Gemini responses, R-1 cross-runtime replay,
Lite regressions, invalid credentials, cap boundaries, missing usage and revocation. Hosted timing,
model compatibility, pricing and billing remain unverified. Revert this change before deployment or
disable the debate function and remove its budget configuration after deployment. Keep the shared key.
