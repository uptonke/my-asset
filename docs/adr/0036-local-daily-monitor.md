# ADR 0036 — Opt-in local daily monitor

2026-12-28 · Proposed · Base 153669636aac01314981c76daebcb0990e701e68

ADR 0035 reports contain private holdings. Keep the report at the interactive terminal and schedule only within an explicitly launched owner session. Hosted runners and browser timers cannot provide this terminal boundary. A manual grant never authorizes scheduling. At startup bind all six existing monitor grants. Check original IDs at schedule admission, before reads and before display. Regranting requires a new session. No token refresh, credential storage, model or third-party notifications.

Use Taipei 17:05 and 18:35 to leave 35 minutes after each public delivery slot. Claim the current slot before work in the private SQLite database. Only missing batches or transport timeouts permit a second automatic attempt. A late start at or after 18:35 has one attempt. The journal records portfolio alias, day, slot and outcome. An interrupted claim cannot prove output, so suppress automatic redisplay. This favors avoiding duplicates over guaranteed delivery. Calendar closures need no network.

The existing live department heartbeat gates a separate AOS_DAILY_MONITOR_V1 projection. Only stream, Taipei day, status code and version enter daily.json. No report content enters HQ. No notification is possible while the service is stopped. Startup, verification and rollback are described in [the report guide](../development/AOS_PERSONAL_DAILY.zh-TW.md#p).
