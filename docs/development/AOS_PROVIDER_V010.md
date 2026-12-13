# AOS 0.1.0 — Unified LLM Provider Contract

Base: 4fc513a0591a8708efe0c6990f0a0400122dea09 (merged Foundation PR #266). Candidate only; no runtime wiring.

## Purpose and boundary

Canonical implementation: [aos/provider_contract.py](../../aos/provider_contract.py).
This standard-library Python module defines a provider protocol and validates request/response envelopes without importing SDKs, reading environment variables, invoking tools, writing state or using the network. It is not a credential handler, authorization decision, financial validator, output provenance certificate, rate card or executable adapter. No existing AGENT files are changed.

The existing Gemini gateway `supabase/functions/agent-gemini-v1805/proxy.mjs` enforces owner authentication, model allowlist, quota reservations, group evidence validation and audit persistence. Its browser/private worker actions are not generic prompt or tool APIs. AOS 0.1.1 must characterize the existing gateway and must not bypass or replace those protections. Existing audit model_version and usage fields can be mapped only when actually available.

## Envelope V010

All fields are explicit; unknown measurements use JSON null rather than zero. Strict keys, version `AOS_PROVIDER_V010`, bounded JSON (256 KiB, 8,192 nodes, nesting 16), duplicate-key rejection at wire decode, finite numbers and portable safe integers. Validators return normally or raise a fixed ContractError code. The parsed envelopes are not modified. Never log their contents.

| Contract | Fields / semantics |
| --- | --- |
| Request | contract, request_id, model, messages, output_schema, tools, max_output_tokens |
| Model | provider (gemini/openai/anthropic), id, version (null if unknown/unpinned). These labels are not a model allowlist. |
| Messages | role (system first if present, user, assistant), content (nonempty text). No tool-result conversation support yet. |
| Output schema | null for text; otherwise restricted JSON Schema subset: object with explicit properties/required/additionalProperties=false, array/items, string with optional enum, integer, number, boolean, null. Unsupported keywords reject. No references, arbitrary code or implicit coercion. |
| Tools | name, description, object input_schema. Definitions and calls are proposals; not authorized tools. |
| Response | contract, request_id, requested_model (exact request echo), served_model (null if unknown), status, output, tool_calls, usage, cost, latency_ms, error. |
| OK | Exactly one text/structured output envelope (kind, value); no tool calls or error. Structured values validated against requested schema. |
| TOOL_CALLS | Nonempty unique id/name/arguments proposals; declared names and input schema checked. No final output or error. Actual registry permission and semantic argument checks deferred. |
| ERROR / REFUSAL / INCOMPLETE | No usable output or calls; normalized error code and billing_uncertain boolean or null. Partial outputs excluded, no automatic retry. Raw upstream error text excluded. |
| Usage | input_tokens, output_tokens, reasoning_tokens, cached_input_tokens, total_tokens, each nonnegative integer or null. Preserve provider semantics; do not add reasoning/cache tokens to totals or impute counts. |
| Cost | basis UNKNOWN/ESTIMATED/REPORTED, usd_micros integer (millionths of USD) or null, reference (versioned price/usage/billing identifier for known amount). UNKNOWN requires both null. Reported is not necessarily settled invoice; no estimation implemented. |
| Latency | nonnegative integer milliseconds or null. |
 
Requested provider must match any served provider; a pinned requested version must be confirmed on successful responses. Served model aliases are preserved separately and not silently invented. Unpinned version and actual served identity may remain null; this is not permission to benchmark unknown models as equivalent. Budget accounting and authorized allowlists are later gates; max_output_tokens is a requested limit only, not spend enforcement. Schema validity alone is not evidence accuracy. No authorization flags may enter the envelope.

## Acceptance and implementation plan

1. Reconfirm Foundation merge and its exact-head CI; run full DEV static inventory on the merged baseline in read-only PR CI, not just the cache check. Print only bounded counts and verify target identity; no raw inventory artifact. Full static inventory still cannot resolve dynamic dependencies or external callers.
2. New standalone contract, no changes to current callers; synthetic positive/negative tests for all statuses/providers, strict keys/schema, pinned model binding, undeclared tools, nullable accounting, invalid numbers and duplicate JSON. No historical defect/RED claim for new module; CI is required on exact candidate.
3. Add a dedicated step to existing Validation Gate, no trigger, publish job, permission, scheduler or runtime changes. Check actual diff and candidate CI; no production or integration gate applies until adapters exist.

## Assumptions and non-goals

Use a small JSON subset and synchronous Protocol as initial seam (not a promise of SDK compatibility). SDKs, rate cards, credentials, transport, actual model identity mapping, streaming, cancellation, tool-result messages, mixed output, live provider benchmarks and durable state are deliberately deferred. No third-party dependencies or copied external source. Provider-specific capabilities must be characterized in later PRs; revise contract explicitly instead of silently dropping unsupported semantics. Full external source/methodology review remains pending before adoption. No financial formula, statistical comparison or market data here.

Rollback: revert the new package, synthetic tests, docs, CI steps and handoff through reviewed PR. No deployment, migration, rebuild, credential changes, scheduler changes or data rollback required.
