# AOS 0.1.2 — OpenAI and Anthropic Adapters

Base: a0d7f0c3f9eff4075b712b286934a33490758854; PR 268 merged. Validation Gate 49122754670 (AOS Gemini and legacy regressions passed) and Performance Attribution 49122754628 passed. Existing AGENT runtime and Gemini remain unchanged.

## Intent and scope

[aos/external_adapters.py](../../aos/external_adapters.py) adds inert request mapping and captured-response replay for OpenAI Responses API and Anthropic Messages API. No SDK, secrets, credential acquisition, HTTP transport, DB, retries, automatic tool execution or provider spending. No model is enabled for production. Future transport must enforce owner authorization, private-data policy, allowlist, cumulative budgets, and exact independently bound capture context. ID equality is not authentication. Never publish request/response content or reasoning.

Official API references reviewed 2026-12-13:
- [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create), [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [migration](https://developers.openai.com/api/docs/guides/migrate-to-responses).
- [Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create), [API primer](https://platform.claude.com/docs/en/claude_api_primer), [stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons).
Only documented wire shapes are mapped. No external implementation imported, no live API/SDK compatibility claim.

## Mapping and conservative limitations

| Field | OpenAI | Anthropic |
| --- | --- | --- |
| Request | input, max_output_tokens, text.format JSON schema, function tools; store=false, stream=false, background=false | separate system, messages, max_tokens, output_config.format JSON schema, client tools; stream=false |
| Strict schemas | Common object-root subset, all object fields required recursively; reject unsupported optional schemas without mutation | same conservative subset |
| Response | completed assistant output_text or completed function_call; refusal or explicit incomplete handled separately | end_turn text or tool_use blocks; explicit refusal/max_tokens handled separately |
| Model | observed response model as served id; separate version unknown | same |
| Usage | input/output/total and nested cached/reasoning counters, if available | input = uncached + cache_creation + cache_read only if all three explicitly present; cache_read mapped to cached input; output preserved; reasoning/total unknown |
| Costs | unknown, no rate card | unknown |
| Errors | normalized HTTP/status/refusal/truncation, no raw error strings | normalized HTTP/stop reason, no raw error strings |

No pinned separate model version until verified mapping exists. Model ID does not imply an allowlist or model capability. Mixed text and tool proposals, server tools, nonempty citations/annotations, unrecognized content/status, pending responses, unsupported continuation and invalid arguments reject rather than silently dropping meaning. Reasoning/thinking blocks are not exposed or persisted. Tool calls are only schema-validated proposals. No tool-result continuation yet. Transport failure may have incurred billing; never retry automatically. Failed or malformed successful payloads cannot carry usable output. Latency is unknown unless supplied by the trusted caller as measured milliseconds. Cached creation vs reading costs need a separate provider accounting contract before real cost comparisons; no inferred provider totals. Store=false is not a retention guarantee. Request, response and receipt authenticity, live capabilities, model version resolution, pricing and authorization are future gates.

## Acceptance

Synthetic tests cover both payload shapes and outputs, tool proposals, response identity, usage semantics, unsupported schemas and pins, mixed/unknown content, refusal/truncation, malformed JSON, error and replay binding. Existing V010, Gemini and legacy gateway tests retained. Add a read-only Validation Gate step; no trigger/permission/publish/production changes. No historical RED claim for new module; local full checkout/inventory and independent review not established. Exact candidate CI required. No financial formulas, statistics, deployment, secret, SQL, scheduler or UI changes. Rollback by reviewed revert of isolated new module/tests/docs/CI additions. No live integration/production acceptance claimed.
