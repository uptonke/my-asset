-- AGENT 1.8.5.4–6. Apply only after review; requires v185 observation and v1805 usage.
begin;
create table if not exists public.cro_trade_research_v1856 (
 owner_id uuid not null,
 revision integer not null,
 candidate_id text not null check(candidate_id ~ '^[a-f0-9]{64}$'),
 run_id uuid not null default gen_random_uuid() unique,
 registered_at timestamptz not null default clock_timestamp(),
 candidate_sha256 text not null check(candidate_sha256 ~ '^[a-f0-9]{64}$'),
 evidence_rows jsonb not null check(jsonb_typeof(evidence_rows)='array' and jsonb_array_length(evidence_rows)<=64),
 scenario jsonb check(scenario is null or jsonb_typeof(scenario)='object'),
 model text check(model in ('gemini-2.5-flash','gemini-3.8-flash','gemini-4-hydrogen','gemini-4-neon')),
 ai_status text not null default 'NOT_REQUESTED' check(ai_status in ('NOT_REQUESTED','READY','CALLING','PASS','FAIL','UNCONFIRMED')),
 audit_request_id uuid unique references public.agent_gemini_usage_v1805(request_id),
 focus_ids jsonb check(focus_ids is null or jsonb_typeof(focus_ids)='array'),
 ai_reason text,
 primary key(owner_id,revision,candidate_id),
 foreign key(owner_id,revision) references public.cro_trade_observation_v185(owner_id,revision)
);
create table if not exists public.cro_trade_confirmation_v1855 (
 owner_id uuid not null,
 revision integer not null,
 candidate_id text not null,
 confirmed_at timestamptz not null default clock_timestamp(),
 response text not null check(response in ('ACKNOWLEDGED','DISAGREE','REASON_REPORTED')),
 note text not null default '' check(char_length(note)<=2000 and (response<>'REASON_REPORTED' or char_length(btrim(note))>0)),
 primary key(owner_id,revision,candidate_id),
 foreign key(owner_id,revision,candidate_id) references public.cro_trade_research_v1856(owner_id,revision,candidate_id)
);
create table if not exists public.cro_trade_outcome_v1856 (
 owner_id uuid not null,
 revision integer not null,
 candidate_id text not null,
 horizon_weeks integer not null check(horizon_weeks in (1,4,13,26,52)),
 published_at timestamptz not null default clock_timestamp(),
 result jsonb not null check(jsonb_typeof(result)='object'),
 primary key(owner_id,revision,candidate_id,horizon_weeks),
 foreign key(owner_id,revision,candidate_id) references public.cro_trade_research_v1856(owner_id,revision,candidate_id)
);
alter table public.cro_trade_research_v1856 enable row level security;
alter table public.cro_trade_confirmation_v1855 enable row level security;
alter table public.cro_trade_outcome_v1856 enable row level security;
revoke all on public.cro_trade_research_v1856,public.cro_trade_confirmation_v1855,public.cro_trade_outcome_v1856 from public,anon,authenticated,service_role;
grant select on public.cro_trade_research_v1856,public.cro_trade_confirmation_v1855,public.cro_trade_outcome_v1856 to authenticated;
grant insert(owner_id,revision,candidate_id,response,note) on public.cro_trade_confirmation_v1855 to authenticated;
grant select,insert on public.cro_trade_research_v1856,public.cro_trade_outcome_v1856 to service_role;
grant update(model,ai_status,audit_request_id,focus_ids,ai_reason) on public.cro_trade_research_v1856 to service_role;
grant select on public.cro_trade_confirmation_v1855 to service_role;
drop policy if exists trade_research_read_own on public.cro_trade_research_v1856;
create policy trade_research_read_own on public.cro_trade_research_v1856 for select to authenticated using((select auth.uid())=owner_id);
drop policy if exists trade_confirmation_read_own on public.cro_trade_confirmation_v1855;
create policy trade_confirmation_read_own on public.cro_trade_confirmation_v1855 for select to authenticated using((select auth.uid())=owner_id);
drop policy if exists trade_confirmation_append_own on public.cro_trade_confirmation_v1855;
create policy trade_confirmation_append_own on public.cro_trade_confirmation_v1855 for insert to authenticated with check(
 (select auth.uid())=owner_id and exists(select 1 from public.cro_trade_research_v1856 r where r.owner_id=cro_trade_confirmation_v1855.owner_id and r.revision=cro_trade_confirmation_v1855.revision and r.candidate_id=cro_trade_confirmation_v1855.candidate_id and r.registered_at<=cro_trade_confirmation_v1855.confirmed_at)
 and not exists(select 1 from public.cro_trade_observation_v185 o where o.owner_id=cro_trade_confirmation_v1855.owner_id and o.revision>cro_trade_confirmation_v1855.revision and o.counts->>cro_trade_confirmation_v1855.candidate_id is distinct from '1')
);
drop policy if exists trade_outcome_read_own on public.cro_trade_outcome_v1856;
create policy trade_outcome_read_own on public.cro_trade_outcome_v1856 for select to authenticated using((select auth.uid())=owner_id);
commit;
notify pgrst,'reload schema';
