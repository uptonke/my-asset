# ADR 0045 — Bound panel thinking to the confirmed quote

Proposed against 03ae5001. Extends [ADR 0044](0044-aos-panel.md) for aos-panel only. Both prepare and generate accept the same optional depth string, in Google-OpenAI-Anthropic order. Omission selects low-none-off. The client cannot set token limits, prices, models or the cap.

| Provider | Effort and maximum output tokens per call |
|---|---|
| [Gemini](https://ai.google.dev/gemini-api/docs/thinking) | low 1024, medium 3584, high 4352 |
| [OpenAI](https://developers.openai.com/api/docs/models/gpt-6-luna) | none 512, low 1024, medium 1536, high 2048 |
| [Anthropic](https://platform.claude.com/docs/en/build-with-claude/effort) | off 512, adaptive low 1024, medium 1280, high 1536 |

These are application policy limits. Reserve input and output per step at server rates, rounding up to whole microdollars before summing. The preview digest includes the selected levels, limits and reservations. The optional AOS_PANEL_MAX_USD_MICROS sets a separate panel cap from 1 through 100000 microdollars. Absent this setting, use the lower of shared policy and USD 0.05. Reject invalid overrides and stop on changes between calls. HQ independently checks the quote and result. Count Gemini total minus prompt, Responses output and Messages output, including reasoning. Discard reasoning blocks. Only the validated final answer enters later turns. No new provider, private data, storage or retry. Higher effort can exhaust limits before a complete answer.

Deploy only aos-panel with JWT after separate authorization. The new UI requires the new gateway for three-model previews. Refresh HQ and re-prepare after deployment. The previous UI can request default quick mode. Roll back UI and gateway together to the previous release. Only the panel budget setting changes. No database or scheduling changes.
