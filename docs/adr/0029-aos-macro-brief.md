# ADR 0029 — Local macro briefing projection

Proposed · Base d1508169f857eeb9a2946e8b8e045583cc1b3534

The morning briefing exists outside the repository. Its schedule has no delivery path into HQ. Keep the schedule and HQ network policy unchanged. Convert a completed local result to a replaceable AOS_MACRO_BRIEF_V1 file with Taipei date, completion epoch milliseconds, item count, first headline and coverage limitation flag. No transcript or private task identifier enters the repository.

Only a connected file for the current Taipei day can light the room. Single-file imports are replays. File selection conveys no authority to run a model or approve an action. No individual activity is inferred. See [stage M](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) for operation, limitations, verification and rollback.
