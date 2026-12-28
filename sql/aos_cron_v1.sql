begin;
select cron.schedule('aos-morning-check-v1','15 1 * * *',$job$
  select morning_private.deliver('check',null::jsonb,gen_random_uuid())
  where not exists (select from morning_private.attempts where operation='check'
    and outcome in ('PRESENT','MISSING') and attempted_at >=
    (date_trunc('day',now() at time zone 'Asia/Taipei') at time zone 'Asia/Taipei') + interval '9 hours 15 minutes')
$job$);

create or replace function aos_close.dispatch_v1(task text,slot text) returns void
language plpgsql security invoker set search_path='' as $$
declare
  workflow text;
  payload jsonb := '{"ref":"main"}';
  credential text;
  result int;
begin
  if slot is null or slot not in ('primary','retry') then raise exception 'INVALID_SLOT'; end if;
  if task='close' then
    workflow := 'aos-tw-close-daily.yml';
    payload := payload || jsonb_build_object('inputs',jsonb_build_object('slot',slot));
  elsif task='daily' then
    if to_regclass('aos_daily.runs') is null then return; end if;
    workflow := 'aos-cloud-daily.yml';
  else
    raise exception 'INVALID_TASK';
  end if;
  select decrypted_secret into strict credential from vault.decrypted_secrets where name='AOS_GITHUB_DISPATCH_TOKEN';
  if nullif(credential,'') is null then raise exception 'NO_DISPATCH_TOKEN'; end if;
  begin
    select status into strict result from price_sync_private.http((
      'POST','https://api.github.com/repos/uptonke/my-asset/actions/workflows/'||workflow||'/dispatches',
      array[price_sync_private.http_header('Authorization','Bearer '||credential),
            price_sync_private.http_header('User-Agent','my-asset-aos'),
            price_sync_private.http_header('Accept','application/vnd.github+json')],
      'application/json',payload::text)::price_sync_private.http_request);
  exception when others then
    raise exception 'DISPATCH_TRANSPORT_FAILED';
  end;
  if result not in (200,204) or result is null then raise exception 'DISPATCH_HTTP_%',result; end if;
end $$;
revoke all on function aos_close.dispatch_v1(text,text) from public,anon,authenticated,service_role,aos_close_writer;

do $$
begin
  if not exists(select from vault.secrets where name='AOS_GITHUB_DISPATCH_TOKEN')
    or current_setting('cron.timezone') not in ('GMT','UTC') then raise exception 'CRON_NOT_READY'; end if;
end $$;
select cron.schedule('aos-close-primary-v1','30 8 * * *',$job$select aos_close.dispatch_v1('close','primary')$job$);
select cron.schedule('aos-close-retry-v1','0 10 * * *',$job$select aos_close.dispatch_v1('close','retry')$job$);
select cron.schedule('aos-daily-primary-v1','5 9 * * *',$job$select aos_close.dispatch_v1('daily','primary')$job$);
select cron.schedule('aos-daily-retry-v1','35 10 * * *',$job$select aos_close.dispatch_v1('daily','retry')$job$);
commit;
