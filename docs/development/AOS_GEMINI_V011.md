# AOS 0.1.1 — Gemini Provider Adapter

Base: b531c0ca44f435fc874a612d413b9ece75278b27 (PR #267 merged, Validation Gate 49121983002 and Performance Attribution 49121983004 passed). Full Foundation static inventory step passed in 49121983002; external methodology review remains open.

## Scope

The existing [gateway](../../supabase/functions/agent-gemini-v1805/proxy.mjs) is not a generic Gemini prompt API. It accepts fixed evidence rows and actions, enforces owner/service authentication, model allowlist, quota, source/claim binding, output validation and inference audit. The Python [model resolver](../../scripts/agent_gemini_model_v1862.py) supplies the existing model allowlist; the [shadow worker](../../scripts/agent_shadow_v18.py) and trade worker use restricted requests and check binding. No production file or caller changes.

The new [adapter](../../aos/gemini_adapter.py) represents that fixed task via the V010 envelope, then normalizes an already-captured gateway response. GeminiReplayAdapter.complete is offline, request-bound, never calls a provider and never acquires credentials or audit records. It is intentionally not a live transport or generic Gemini adapter; no arbitrary messages, tools, pinned version request, or token-limit change. Future dynamic tasks need a separately approved gateway/transport contract, allowlist and budget policy, not a bypass of the existing endpoint.

## Observed mapping and trust

| Existing gateway | AOS |
| --- | --- |
| Fixed evidence selection and allowlist | build_request with exact synthetic task representation, no generic instructions or tools, 2048 token limit |
| candidates[0].content.parts[0].text / STOP | Parsed and validated structured selection, allowed IDs, distinct groups, correct count, decision/scenario enum |
| audit_request_id | Must match independently supplied expected audit UUID; no output on absent/mismatched receipt |
| Authorized audit record | Require matching model, candidate IDs, unified mode, contract, lane prompt version, PASS/VALID/RETAINED, token values and exact replay of retained grouped result under validator 1.8.0.12 |
| model_version | Only observed audit provider-reported version label used as served id and version; null if absent; never substitute requested alias |
| promptTokenCount/candidatesTokenCount/thoughtsTokenCount/totalTokenCount | Preserve independent nullable counts; require matching audit fields; cached input count unknown |
| Gateway status/code | Exact known pair mapped to normalized error; unknown pair/malformed JSON/invalid success -> INVALID_RESPONSE |
| FACT_VALIDATION | INVALID_RESPONSE, not guessed REFUSAL or INCOMPLETE (gateway collapses finish/validation failures) |
| Cost / latency | Cost unknown, latency unknown unless supplied as trusted measured milliseconds; no fabricated free/zero |

The caller must retrieve and bind the audit record under existing owner/service access and confirm source/run identity, freshness, and permission. Adapter checks consistency and replays the retained grouped archive in memory, comparing the exact returned selection. It does not authenticate receipts, verify the full prompt hash or independently prove the original evidence values or output provenance, or authorize a call. EVIDENCE covers the common grouped prompt used by generate/shadow; TRADE requires non-unified trade prompt version. Never infer execution/ledger write, financial correctness, or actual performance. Failed gateway errors have unknown accounting unless independently available later; upstream uncertainty flags possible billing, never auto retry. Only synthetic raw audit text is used in the public fixture. Real raw archive text must stay in authorized memory; never log or publish it.

## Acceptance

- Existing proxy and audit Node regression tests (authentication, quota, validation, no retry, redaction and replay) run unchanged.
- Cross-language synthetic fixture invokes actual JS proxy with injected mock fetcher, then exercises Python normalized output and receipt binding. No network. Negative tests cover malformed/duplicate JSON, wrong model/receipt/usage, unknown tool parts, invalid evidence selections, valid-shaped but changed archive selections, unsupported requests and normalized failures.
- Existing AOS V010 regression retained; Validation Gate is required, exact head. New adapter has no historical RED execution claim; local checkout availability not established. Full local inventory not rerun; baseline full static check reviewed. No live integration or production validation is claimed.
- Handoff records previous exact-target gates. No release, deployment, migration, scheduler, model configuration, provider spending, frontend rebuild or financial formula changes.

Rollback: reviewed revert of isolated adapter, tests, CI step, docs and handoff; existing gateway and data untouched.
