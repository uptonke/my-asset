\set ON_ERROR_STOP on
\ir ../sql/aos_tw_close_v1.sql
set role aos_close_writer;
do $$
declare
  d date := (now() at time zone 'Asia/Taipei')::date;
  body text := '合成報告';
  m text := jsonb_build_object('day',d,'task','tw-market-close','status','PUBLISHED',
    'runs',jsonb_build_array(1,2,3,4,5),'report_sha256',encode(sha256(convert_to(body,'UTF8')),'hex'))::text;
  pin text := encode(sha256(convert_to(m,'UTF8')),'hex');
begin
  if has_table_privilege(current_user,'aos_close.reports','INSERT,UPDATE,DELETE,SELECT')
    or has_schema_privilege('authenticated','aos_close','USAGE')
    or has_function_privilege('anon','aos_close.today(date,text,text)','EXECUTE')
    or has_function_privilege('authenticated','aos_close.store(date,text,text,text,bytea)','EXECUTE')
    then raise exception 'ACL'; end if;
  if aos_close.today(d) <> 'MISSING' or aos_close.today(d-1) <> 'WRONG_DAY'
    then raise exception 'check'; end if;
  begin
    perform aos_close.store(d,m,pin,'replaced','x');
    raise exception 'tamper accepted';
  exception when raise_exception then
    if sqlerrm <> 'INVALID_BATCH' then raise; end if;
  end;
  begin
    perform aos_close.store(d-1,m,pin,body,'x');
    raise exception 'stale accepted';
  exception when raise_exception then
    if sqlerrm <> 'INVALID_BATCH' then raise; end if;
  end;
  if aos_close.store(d,m,pin,body,'x') <> 'STORED' then raise exception 'insert'; end if;
  if aos_close.store(d,m,pin,body,'y') <> 'PRESENT' then raise exception 'overwrite'; end if;
  if aos_close.today(d) <> 'PUBLISHED'
    or aos_close.today(d,pin,encode(sha256('x'::bytea),'hex')) <> 'PUBLISHED'
    or aos_close.today(d,pin,'wrong') <> 'DIGEST_MISMATCH'
    then raise exception 'readback'; end if;
end $$;
reset role;
do $$
begin
  if (select count(*) from aos_close.reports) <> 1 or
     (select replay_zip from aos_close.reports) <> 'x'::bytea then raise exception 'overwrite'; end if;
end $$;
