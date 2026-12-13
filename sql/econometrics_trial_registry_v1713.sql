-- Service-only registration; no client-supplied timestamp or update/delete path.
begin;
create table if not exists public.econ_forward_protocol_v1713 (
  protocol text primary key check (protocol='ECON_PANEL_FORWARD_48_V1'),
  protocol_sha256 text not null check (protocol_sha256 ~ '^[a-f0-9]{64}$'),
  spec text not null check (octet_length(spec)<=16384),
  registered_at timestamptz not null,
  check (registered_at < timestamptz '2026-12-19 00:00:00+08')
);
alter table public.econ_forward_protocol_v1713 enable row level security;
revoke all on public.econ_forward_protocol_v1713 from public,anon,authenticated,service_role;
grant select on public.econ_forward_protocol_v1713 to service_role;
create or replace function public.register_econ_forward_v1713(p_spec text,p_sha256 text)
returns jsonb language plpgsql security definer set search_path=''
as $$
declare
  p jsonb; f jsonb; existing public.econ_forward_protocol_v1713%rowtype;
  now_at timestamptz;
  expected jsonb;
  result_status text;
begin
  if p_spec is null or octet_length(p_spec)>16384 or p_sha256 is null
     or encode(sha256(convert_to(p_spec,'UTF8')),'hex') is distinct from p_sha256 then
    raise exception 'Invalid registration digest';
  end if;
  p:=p_spec::jsonb;
  perform pg_advisory_xact_lock(1713001);
  now_at:=clock_timestamp();
  select payload::jsonb into f from public.econometrics_prospective_v1520 order by origin limit 1;
  if not found then return jsonb_build_object('status','NO_EXISTING_FREEZE'); end if;
  if coalesce(p->>'implementation_sha256','') !~ '^[a-f0-9]{64}$'
     or coalesce(f->>'freeze_sha256','') !~ '^[a-f0-9]{64}$'
     or f->'freeze'->>'first_origin' is distinct from '2026-12-05'
     or f->'freeze'->>'signal_weeks' is distinct from '52'
     or f->'freeze'->>'followup_weeks' is distinct from '12' then
    raise exception 'Invalid freeze or implementation identity';
  end if;
  expected:=jsonb_build_object('protocol','ECON_PANEL_FORWARD_48_V1','start','2026-12-19',
    'signal_weeks',48,'followup_weeks',12,'models',jsonb_build_array('ZERO','TRAIN_MEAN','POOLED_OLS','ENTITY_FE','FAMA_MACBETH'),
    'horizons',jsonb_build_array(1,4,12),'baseline','TRAIN_MEAN','loss','MSE','min_assets',10,
    'missing_policy','NO_BACKFILL_NO_FAVORABLE_SUBSET','freeze_sha256',f->>'freeze_sha256',
    'implementation_sha256',p->>'implementation_sha256','research_only',true,'inference_permission',false);
  if p is distinct from expected then raise exception 'Invalid preregistered specification'; end if;
  select * into existing from public.econ_forward_protocol_v1713 where protocol='ECON_PANEL_FORWARD_48_V1';
  if found then
    if existing.spec is distinct from p_spec or existing.protocol_sha256 is distinct from p_sha256 then
      return jsonb_build_object('status','IMMUTABLE_PROTOCOL_CONFLICT');
    end if;
    result_status:='ALREADY_REGISTERED';
  else
    if now_at>=timestamptz '2026-12-19 00:00:00+08' then
      return jsonb_build_object('status','REGISTRATION_DEADLINE_MISSED');
    end if;
    if exists(select 1 from public.econometrics_prospective_v1520 where origin>=date '2026-12-19') then
      return jsonb_build_object('status','PREEXISTING_HOLDOUT_RECORD');
    end if;
    insert into public.econ_forward_protocol_v1713(protocol,protocol_sha256,spec,registered_at)
      values('ECON_PANEL_FORWARD_48_V1',p_sha256,p_spec,now_at) returning * into existing;
    result_status:='REGISTERED';
  end if;
  return jsonb_build_object('status',result_status,'as_of',now_at,
      'registration',jsonb_build_object('protocol_sha256',existing.protocol_sha256,
          'spec',existing.spec::jsonb,'registered_at',existing.registered_at));
end;
$$;
revoke all on function public.register_econ_forward_v1713(text,text) from public,anon,authenticated,service_role;
grant execute on function public.register_econ_forward_v1713(text,text) to service_role;
commit;
notify pgrst,'reload schema';
