# R-7.4.3–4 Public evidence tasks and registered close checks

Proposed 2027-01-01 against 974e80b5. A public panel can identify a missing observation or offer a counterexample. The direction of a price or flow cannot be inferred from a vote on causation. The portfolio task queue requires unrelated private access. Keep a separate owner register and use the existing public market deliveries. No new collector, model call, portfolio read, portfolio worker dispatch, trading permission or change to the ECON protocol.

## Owner interaction

After a complete public three-model result passes the parent validator, its summary opens the cloud HQ dialog. The iframe retains its offline CSP and sends only open and clear signals. The authenticated parent derives choices from the verified turns. The owner selects an excerpt and explicitly confirms a manual research task or a directional check. Manual tasks can be closed by the owner without claiming a verified result. A check tests a single owner-selected implication. It cannot establish the event's cause, test an arbitrary sentence or recover intraday evidence.

The three RPCs authenticate the current owner. The RLS table stays inaccessible to client roles. Save the selected public excerpt including turn labels, case digest, timestamps and test terms. The digest is an owner-supplied reference, not proof of provider provenance. No transcript, arbitrary model instruction, credentials or private holdings are required. No draft survives session reset. The latest 100 tasks remain available after clearing a debate. The owner cannot edit registered terms or mark an automatic check complete.

## Measurement

Register before 09:00 Taipei on the chosen weekday up to seven calendar days ahead. The service checks the exact preview baseline again. For TAIEX points and CBC USD/TWD, freeze the most recent validated published session in the last 14 days plus today, including its date, value and source digest. The comparison can span multiple sessions. Missing CBC on that session disables that choice. For TWSE BFI82U foreign and mainland net purchases excluding foreign dealers, compare field one in TWD with zero. Compare exact decimal levels without rounding.

Use the target day's verified report and corresponding same-day context. Missing inputs stay pending through late delivery. A recorded non-publication closes without a verdict. After midnight missing or invalid receipts become missing. Never roll a target, impute zero or replace a completed verdict. The result stores the actual value and source digest where available. Repeated checks are safe. This is descriptive case tracking with owner selection, unsuitable for statistical inference or strategy promotion.

## Installation and reversal

After CI, merge and separate operations approval, install `sql/aos_evidence_tasks_v1.sql` then `sql/aos_evidence_schedule_v1.sql` as the privileged scheduler owner with pg_cron in UTC. The new named job checks at :15 and :45 each hour from 16:15 through 00:45 Taipei. Same-day eligibility starts at 16:30, so the first check is 16:45. HQ may be closed. No Edge deployment is required for these two stages. Existing close publication stays independent. If the job stops, pending tasks wait for its next execution.

Disposable PostgreSQL tests cover owner isolation, frozen terms, timing, numerical outcomes, invalid receipts and repeat execution. The scheduler stub runs the installed command without a real clock tick. Chromium fixtures cover creation, history and manual closure. Production acceptance requires an owner-approved registration and matching receipt after an actual scheduled tick.

To reverse, unschedule `aos-evidence-close-v1`, revoke authenticated execution on the three public evidence RPCs and revert the frontend change. Preserve the private register and frozen results.
