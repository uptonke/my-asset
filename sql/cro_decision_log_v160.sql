-- AGENT 1.6.0 optional; execute after CRO history migration.
-- Human-reported decisions are not orders. No backdating or update/delete grant.
begin;
create table if not exists public.cro_decision_log_v160 (
 user_id uuid not null references auth.users(id) on delete cascade,
 review_client_generated_at timestamptz not null,
 recorded_at timestamptz not null default clock_timestamp(),
 decision text not null check (decision in ('NO_ACTION','DEFER','EXECUTION_REPORTED','REVIEW_ONLY')),
 note text not null default '' check (char_length(note)<=2000),
 primary key (user_id,review_client_generated_at,recorded_at),
 foreign key (user_id,review_client_generated_at) references public.cro_review_history_v140(user_id,client_generated_at) on delete cascade
);
alter table public.cro_decision_log_v160 enable row level security;
revoke all on public.cro_decision_log_v160 from public,anon,authenticated;
grant select on public.cro_decision_log_v160 to authenticated;
-- Only these columns can be supplied by clients; recorded_at always comes from server default.
grant insert(user_id,review_client_generated_at,decision,note) on public.cro_decision_log_v160 to authenticated;
drop policy if exists cro_decision_read_own on public.cro_decision_log_v160;
create policy cro_decision_read_own on public.cro_decision_log_v160 for select to authenticated using (auth.uid()=user_id);
drop policy if exists cro_decision_append_own on public.cro_decision_log_v160;
create policy cro_decision_append_own on public.cro_decision_log_v160 for insert to authenticated with check (
 auth.uid()=user_id and exists (
  select 1 from public.cro_review_history_v140 r where r.user_id=auth.uid()
  and r.client_generated_at=review_client_generated_at and r.recorded_at<=cro_decision_log_v160.recorded_at
 )
);
commit;
notify pgrst,'reload schema';
