# ADR 0030 — Owner-only cloud briefing delivery

Superseded by [ADR 0031](0031-muse-summary.md) before activation · Base 277cbc89b2fa85c61b7e9d142724ca006e7ebe26

Local file watching cannot deliver a remote scheduled result. Keep one completed briefing per Taipei day in Supabase and only replace it with a newer completion. Full text remains restricted to the privileged writer and database administration. RLS uses the existing owner binding and restricts authenticated reads to today's summary columns. No browser writes.

The signed-in Terminal opens a dedicated HQ tab over an ephemeral same-origin channel. The original HQ link and its network isolation remain unchanged. A missing or invalid result cannot light the room. The channel grants no database access. A scheduled writer requires separate authorization and a verified connection to both services. See [M-2](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) for verification and rollback.
