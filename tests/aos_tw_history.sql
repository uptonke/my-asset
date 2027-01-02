do $$
declare d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date; k text; v jsonb; s jsonb;
begin
  if has_function_privilege('authenticated','aos_close.tw_history_store(date,text,jsonb,text)','execute')
    or has_table_privilege('aos_close_writer','aos_close.tw_history','insert')
    or has_function_privilege('anon','public.aos_debate_close_v4()','execute') then raise exception 'history acl'; end if;
  foreach k in array array['TWSE','CBC','DGS10','DGS2','DCOILWTICO'] loop
    select jsonb_object_agg(sessions.d::text,case k when 'DGS10' then (4+i%2*0.1)::text
      when 'DGS2' then '0' when 'CBC' then case when i%2=1 then '11.000' else '10.000' end
      else (100+i%2*10)::text end) into v from sessions;
    if aos_close.tw_history_store(d,k,v,repeat('a',64))<>32 then raise exception 'insert'; end if;
    if aos_close.tw_history_store(d,k,v,repeat('a',64))<>0 then raise exception 'replay'; end if;
  end loop;
  foreach v in array array[jsonb_build_object(d::text,'1'),jsonb_build_object((d-91)::text,'1'),
    jsonb_build_object((d-1)::text,'0'),jsonb_build_object((d-1)::text,'NaN')] loop
    begin
      perform aos_close.tw_history_store(d,'TWSE',v,repeat('b',64));
      raise exception 'bad price';
    exception when invalid_parameter_value then null; end;
  end loop;
  s:=public.aos_debate_close_v4();
  if s-'recovered' is distinct from public.aos_debate_close_v3() or s#>>'{recovered,CBC,n}' is distinct from '30'
    or s#>'{recovered,CBC,beta}' is distinct from '-1'::jsonb or s#>'{recovered,DCOILWTICO,beta}' is distinct from '-1'::jsonb
    or s#>'{recovered,DGS10,beta}' is distinct from '-9.5455'::jsonb
    or s#>'{recovered,DGS2,beta}' is distinct from 'null'::jsonb then raise exception 'recovered slope'; end if;
  delete from aos_close.tw_history where day=(select sessions.d from sessions where i=12) and source='TWSE';
  s:=public.aos_debate_close_v4();
  if s#>>'{recovered,CBC,n}' is distinct from '27' or s#>'{recovered,CBC,beta}' is distinct from 'null'::jsonb then raise exception 'gap'; end if;
end $$;
