begin;
create function aos_close.debate_dispatch_job() returns void language plpgsql set search_path='' as $$
declare d date:=(statement_timestamp() at time zone 'Asia/Taipei')::date; nonce uuid; jwt text;
begin
  if (statement_timestamp() at time zone 'Asia/Taipei')::time not between time '08:30' and time '12:00'
    or exists(select from aos_close.debate_runs where day=d and kind='AUTO')
    or aos_close.debate_inputs() is null then return; end if;
  select decrypted_secret into strict jwt from vault.decrypted_secrets where name='AOS_PANEL_ANON_JWT';
  if nullif(jwt,'') is null then raise exception 'MISSING_ANON_JWT'; end if;
  insert into aos_close.debate_dispatch(day) values(d) on conflict(day) do nothing returning ticket into nonce;
  if nonce is null then return; end if;
  perform net.http_post(url:='https://yrccanqxzrcoknzabifz.supabase.co/functions/v1/aos-panel',
    headers:=jsonb_build_object('Content-Type','application/json','Authorization','Bearer '||jwt,'x-aos-ticket',nonce),
    body:='{}'::jsonb,timeout_milliseconds:=140000);
end $$;
revoke all on function aos_close.debate_dispatch_job() from public,anon,authenticated,service_role,aos_close_writer;
do $$
declare job bigint;
begin
  if current_setting('cron.timezone') not in ('UTC','GMT') then raise exception 'CRON_TIMEZONE'; end if;
  job:=cron.schedule('aos-debate-daily-v1','5,20,35,50 0-3 * * 1-5','select aos_close.debate_dispatch_job()');
  perform cron.alter_job(job,active:=false);
end $$;
commit;
