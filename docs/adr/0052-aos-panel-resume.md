# Round-specific panel limits and explicit continuation

Proposed 2027-01-01 against 9794f9bae4fb425ab9944ad46d2c2e4047b40db4. Supersedes ADR 0045 and 0051 output allowances only for expanded panels.

A reported step 4 Gemini truncation left three completed turns unusable. Raising the money cap alone leaves the output limit unchanged. Replaying the whole panel repeats paid work. Keep existing settings up to 100000 microdollars. Above that, up to 200000, use six limits by seat, depth and round. Standard changes from 6144/2048/3072 in round one to 8192/3072/4096 in round two, including reasoning. At fixture rates this reserves 144384 microdollars. Real rates may disable a profile. Longer generations may still truncate or time out.

After eligible interruptions the Edge function can save validated public or synthetic turns, usage and failed reservations in an RLS table through a service-only RPC. No raw provider envelopes, hidden reasoning, private holdings or credentials are stored. The owner must confirm another paid request in the same dialog. The server rechecks identity and the quote digest including Taipei day, evidence, rates and depth. Atomic consumption prevents replay. A ticket expires in 15 minutes. The next RPC purges expired rows, so physical retention can exceed 15 minutes. Cancellation, reload, lost responses and earlier runs have no recovery path. Missing storage disables continuation. There is no automatic retry.

Charge completed usage at estimated rates and reserve the full quoted amount of each attempted but unverified call. Block continuation if these plus the remaining quote exceed the cap. This bounds estimated reservations for this chain only. Actual invoices are unknown. Independent new runs have independent budgets.

Verify both sets of 48 profiles, truncation, replay and cumulative budget with synthetic panel tests, the weekly login fixture and disposable PostgreSQL ACL tests. Live acceptance remains pending. No change to single-model pricing, schedulers, trading or publication.

After separate authorization install sql/aos_panel_resume_v1.sql, deploy JWT-verified aos-panel including its shared gateway with the server-only Supabase service key available, publish matching HQ modules and set AOS_PANEL_MAX_USD_MICROS=200000 last. Roll back to 100000 first, restore prior Edge and HQ together and revoke service_role execution of public.aos_panel_resume_v1(uuid,text,jsonb,uuid). Preserve the table for separately authorized cleanup.
