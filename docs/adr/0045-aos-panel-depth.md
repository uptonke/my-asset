# ADR 0045 — Bound panel thinking to the confirmed quote

Proposed against 03ae5001. Extends [ADR 0044](0044-aos-panel.md) for aos-panel only. Both prepare and generate accept the same optional depth string, in Google-OpenAI-Anthropic order. Omission selects low-none-off. The client cannot set token limits, prices, models or the cap.

| Provider | Effort and maximum output tokens per call |
|---|---|
| [Gemini](https://ai.google.dev/gemini-api/docs/thinking) | low 512, medium 768, high 1024 |
| [OpenAI](https://developers.openai.com/api/docs/models/gpt-6-luna) | none 512, low 1024, medium 1536, high 2048 |
| [Anthropic](https://platform.claude.com/docs/en/build-with-claude/effort) | off 512, adaptive low 1024, medium 1280, high 1536 |

These are application policy limits. Reserve input and output per step at server rates, rounding up to whole microdollars before summing. The preview digest includes the selected levels, limits and reservations. Block any excess over the lower of policy and USD 0.05. HQ independently checks the quote and result. Count Gemini total minus prompt, Responses output and Messages output, including reasoning. Discard reasoning blocks. Only the validated final answer enters later turns. No new provider, private data, storage or retry. Higher effort can exhaust limits before a complete answer.

Deploy only aos-panel with JWT after separate authorization. The new UI requires the new gateway for three-model previews. Refresh HQ and re-prepare after deployment. The previous UI can request default quick mode. Roll back UI and gateway together to the previous release. No changes to secrets, database or scheduling.
