-- Disposable PostgreSQL only. Test actual grants and immutable first receipt.
begin;
do $$
declare p jsonb; s text; h text; a jsonb; b jsonb; f text; 
begin
  if has_table_privilege('anon','public.econ_forward_protocol_v1713','SELECT')
     or has_table_privilege('authenticated','public.econ_forward_protocol_v1713','SELECT')
     or has_table_privilege('service_role','public.econ_forward_protocol_v1713','INSERT')
     or has_table_privilege('service_role','public.econ_forward_protocol_v1713','UPDATE')
     or has_table_privilege('service_role','public.econ_forward_protocol_v1713','DELETE')
     or has_table_privilege('service_role','public.econ_forward_protocol_v1713','TRUNCATE')
     or has_function_privilege('anon','public.register_econ_forward_v1713(text,text)','EXECUTE')
     or has_function_privilege('authenticated','public.register_econ_forward_v1713(text,text)','EXECUTE')
     or not has_function_privilege('service_role','public.register_econ_forward_v1713(text,text)','EXECUTE')
     or not has_table_privilege('service_role','public.econ_forward_protocol_v1713','SELECT') then
    raise exception 'Registry privileges';
  end if;
  f:=repeat('a',64);
  insert into public.econometrics_prospective_v1520(origin,observed_at,payload_sha256,payload)
    values('2026-12-05','2020-01-01',f,jsonb_build_object('freeze_sha256',f,'freeze',
      jsonb_build_object('first_origin','2026-12-05','signal_weeks',52,'followup_weeks',12))::text);
  p:=jsonb_build_object('protocol','ECON_PANEL_FORWARD_48_V1','start','2026-12-19','signal_weeks',48,
    'followup_weeks',12,'models',jsonb_build_array('ZERO','TRAIN_MEAN','POOLED_OLS','ENTITY_FE','FAMA_MACBETH'),
    'horizons',jsonb_build_array(1,4,12),'baseline','TRAIN_MEAN','loss','MSE','min_assets',10,
    'missing_policy','NO_BACKFILL_NO_FAVORABLE_SUBSET','freeze_sha256',f,'implementation_sha256',repeat('b',64),
    'research_only',true,'inference_permission',false);
  s:=p::text;h:=encode(sha256(convert_to(s,'UTF8')),'hex');
  begin
    perform public.register_econ_forward_v1713(s,repeat('0',64));
    raise exception 'Digest was accepted';
  exception when others then
    if sqlerrm<>'Invalid registration digest' then raise;end if;
  end;
  if clock_timestamp()<timestamptz '2026-12-19 00:00:00+08' then
    a:=public.register_econ_forward_v1713(s,h);
    b:=public.register_econ_forward_v1713(s,h);
    if a->>'status'<>'REGISTERED' or b->>'status'<>'ALREADY_REGISTERED'
       or a->'registration' is distinct from b->'registration' then raise exception 'Registration idempotence';end if;
    s:=jsonb_set(p,'{implementation_sha256}',to_jsonb(repeat('c',64)))::text;
    b:=public.register_econ_forward_v1713(s,encode(sha256(convert_to(s,'UTF8')),'hex'));
    if b->>'status'<>'IMMUTABLE_PROTOCOL_CONFLICT' then raise exception 'Protocol mutation accepted';end if;
  else
    a:=public.register_econ_forward_v1713(s,h);
    if a->>'status'<>'REGISTRATION_DEADLINE_MISSED' then raise exception 'Late registration accepted';end if;
  end if;
end $$;
rollback;
