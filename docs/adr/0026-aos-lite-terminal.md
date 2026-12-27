# ADR 0026 — Owner-triggered Lite check in Portfolio Terminal

Proposed · Base ee95dca3eef32d058f25c6aca34fc47a731f32b1

Extend ADR 0024 to let the signed-in owner perform the fixed public check without copying a token. Limit browser CORS to https://uptonke.github.io, the origin shared by Pages paths on this host. Origin does not authenticate a caller. Keep platform JWT verification and the Supabase Auth owner check on both POST actions. OPTIONS does no work beyond preflight. Keep the existing CLI path.

Pin the model, request, payload and allowed synthetic plan in the browser. Require confirmation before one potentially billable request. No automatic retries, private data, prompt editor, model selection, billing assertion or execution authority. Existing AGENT proxy limits do not apply to Lite. A browser success only verifies the Lite response. See [operation and rollback](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md). CI and hosted acceptance pending.
