begin;
create function aos_close.us_dispatch() returns void language plpgsql security invoker set search_path='' as $$
declare credential text; result int;
begin
  select decrypted_secret into strict credential from vault.decrypted_secrets where name='AOS_GITHUB_DISPATCH_TOKEN';
  if nullif(credential,'') is null then raise exception 'NO_DISPATCH_TOKEN'; end if;
  begin
    select status into strict result from price_sync_private.http((
      'POST','https://api.github.com/repos/uptonke/my-asset/actions/workflows/aos-us-close.yml/dispatches',
      array[price_sync_private.http_header('Authorization','Bearer '||credential),
            price_sync_private.http_header('User-Agent','my-asset-aos'),
            price_sync_private.http_header('Accept','application/vnd.github+json')],
      'application/json','{"ref":"main"}')::price_sync_private.http_request);
  exception when others then
    raise exception 'DISPATCH_TRANSPORT_FAILED';
  end;
  if result not in (200,204) or result is null then raise exception 'DISPATCH_HTTP_%',result; end if;
end $$;
revoke all on function aos_close.us_dispatch() from public,anon,authenticated,service_role,aos_close_writer;
do $$ begin
  if not exists(select from vault.secrets where name='AOS_GITHUB_DISPATCH_TOKEN')
    or current_setting('cron.timezone') not in ('GMT','UTC') then raise exception 'CRON_NOT_READY'; end if;
end $$;
select cron.schedule('aos-us-close-v1','20 22,23 * * 1-5','select aos_close.us_dispatch()');
select cron.schedule('aos-us-settle-v1','10,40 0-5,21-23 * * *','select aos_close.us_settle()');
commit;
