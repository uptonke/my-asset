# ADR 0056 — Owner visibility for automatic debates

Proposed on main 1459575ccb2fcd98f0721e33628d5278ec2ff65b for the four AOS requests in HQ 0.5.49 (#604). Extend ADR 0055 without changing the schedule, paid permissions, caps, evidence, or models.

## Owner contract

Use POST aos_debate_history_v1 with the existing p_before and p_id arguments. Detail responses remain unchanged. Summary responses add the following fields. HQ 0.5.49 accepts extra fields but needs separate wiring to display them.

- cron_active reflects the named job's active flag. It does not certify gateway health. missing_inputs lists MUSE_V2 and/or US_CLOSE from current eligibility checks, independent of past results. US_CLOSE includes stale sessions, missing sectors or unavailable horizons. Only infer a weekday holiday inside the stored session calendar. A missing calendar cannot prove a holiday.
- min_auto_reserve_usd_micros is the standard six-call threshold at the reviewed rates (58368 + 2560 + 3072 + 73728 + 3072 + 3584 = 144384). Update this display constant and the seat mapping with any rate, token policy or model revision. Edge and the serialized reservation remain authoritative for spending.
- auto_status takes today's AUTO receipt first (RUNNING, DONE, FAILED or UNCONFIRMED). Otherwise expect DISABLED, CLOSED, BUDGET_EXHAUSTED, UNCONFIRMED, MISSED, WAITING_DATA, WAITING or READY. auto_reason disambiguates WEEKEND, US_HOLIDAY, DAY, MONTH, CRON_INACTIVE, BEFORE_WINDOW, WINDOW_ENDED, missing inputs, DISPATCHED without a reservation, NO_RECEIPT after four minutes, or the failure code. Never initiate generation from these fields.
- For RUNNING, poll the owner summary and render current_step (1–6), current_role, current_model and updated_at on the AUTO row. Each accepted step means processing started, without implying a completed utterance. Null means no verified active speaker. Prefer auto_status over legacy RESERVED after timeout. The original reservation stays charged against the cap until reconciled.
- For INTERRUPTED use step, stage and reason when present. Only service_role can advance the owner's AUTO reservation in order. The progress RPC writes interruption codes and charge together. No provider body, credentials, ticket or exception text enters this interface. If progress cannot be confirmed the next paid call is blocked. Older rows and transport failures can lack details.
- For DONE, seen_at persists across devices. On explicit acknowledgement POST with p_seen_id equal to the row seq and p_id null. Repeating preserves the original timestamp. Reading, pagination and opening an archive do not mark anything. Update the HQ badge from server state after acknowledgement.

## Release and recovery

Install sql/aos_debate_status_v1.sql after the daily debate and Muse V2 migrations, then deploy aos-panel with the updated shared spend.mjs and JWT verification. No need to redeploy the single-model gateway. Merge grants no production authorization. Validate owner summary and a scheduled receipt after authorized rollout. No paid acceptance is part of offline tests.

Use tests/aos_close_read.sql on disposable PostgreSQL 16 and 17 and tests/test_aos_panel.mjs with synthetic providers. Verify owner isolation, ACL, explicit idempotent reads, threshold equality, holidays, stale progress, step order, failure codes and denied progress before calls.

To roll back, restore the prior panel bundle first. The extended history supports prior callers. If removing the contract, revert HQ consumers first, drop the three-argument history and restore only the previous two-argument definition and ACL from aos_debate_runs_v1.sql in one transaction. Revoke the progress RPC and retain receipt columns and archives.
