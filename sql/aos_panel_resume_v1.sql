begin;
create table aos_close.panel_resume(
  ticket uuid primary key default gen_random_uuid(),
  holder uuid not null,
  quote text not null check(quote ~ '^[a-f0-9]{64}$'),
  checkpoint jsonb not null check(jsonb_typeof(checkpoint)='object' and octet_length(checkpoint::text)<=32768),
  expires_at timestamptz not null default (statement_timestamp()+interval '15 minutes')
);
alter table aos_close.panel_resume enable row level security;
revoke all on aos_close.panel_resume from public,anon,authenticated,service_role,aos_close_writer;

create function public.aos_panel_resume_v1(holder_id uuid,quote_hash text,save_state jsonb,take_id uuid)
returns jsonb language plpgsql security definer set search_path='' as $$
declare result jsonb;
begin
  if (save_state is null)=(take_id is null) then raise invalid_parameter_value; end if;
  delete from aos_close.panel_resume where expires_at<=statement_timestamp();
  if save_state is null then
    delete from aos_close.panel_resume where ticket=take_id and holder=holder_id
      and quote=quote_hash and expires_at>clock_timestamp() returning checkpoint into result;
  else
    insert into aos_close.panel_resume(holder,quote,checkpoint) values(holder_id,quote_hash,save_state)
      returning jsonb_build_object('id',ticket,'expires_at',expires_at) into result;
  end if;
  return result;
end $$;
revoke all on function public.aos_panel_resume_v1(uuid,text,jsonb,uuid) from public,anon,authenticated,aos_close_writer;
grant execute on function public.aos_panel_resume_v1(uuid,text,jsonb,uuid) to service_role;
commit;
