# ADR 0040: Cloud TWSE Public Close Status Projection for HQ

- Status: Proposed (SQL installation requires separate owner authorization)
- Date: 2026-12-29

## Context

The cloud TWSE public market close job (`aos_close.reports`, ADR 0032) already runs daily and persists verified close batches (`PUBLISHED` / `NO_PUBLICATION`). However, `public.aos_tw_close_v1(target)` returns the full hex-encoded `replay_zip` (up to 12 MB) for research verification, so HQ's public monitor card (1F Sofia Diaz) previously supported only local `hq.json` file selection.

## Decision

1. Add a read-only owner-scoped RPC `public.aos_tw_close_status_v1()` (`sql/aos_tw_close_status_v1.sql`) mirroring `public.morning_status_v1()` (ADR 0030):
   - Reads only `aos_close.reports`; never returns `replay_zip`, `brief`, raw `manifest`, or any private portfolio fields.
   - Returns strictly `{ version: 'AOS_TW_CLOSE_STATUS_V1', day, status, at, pin }` for today's Taipei record, `{ expired: '<last_day>' }` when only an earlier day exists, or `null` when empty.
   - Enforces `public.price_reader_owner_v105` owner check (`auth.uid()`) under `SECURITY DEFINER set search_path = ''`, granting `EXECUTE` strictly to `authenticated`.
2. Project this status from the signed-in Portfolio Terminal to offline HQ (`connect-src 'none'`) over an independent `BroadcastChannel` (`twclose-<uuid4>`), included automatically in the unified `enterHQ` launch hash alongside `morning`, `quant`, and `cloud-tasks`.
3. Preserve local `hq.json` and single-file replay in HQ with local file priority when explicitly connected, and fail closed on missing SQL (`PGRST202`), tampered payloads, timeout, Taipei midnight rollover, logout, or account switch.

## Rollback

- Before live SQL install: `git revert` the PR.
- After live SQL install: `REVOKE EXECUTE ON FUNCTION public.aos_tw_close_status_v1() FROM authenticated;` (or drop the read-only function without touching `aos_close.reports`).
