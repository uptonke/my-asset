\set ON_ERROR_STOP on
create role anon nologin;
create role authenticated nologin;
create role service_role nologin;
create table public.portfolio_db(id bigint primary key, ledger_data jsonb, history_data jsonb);
grant select,update on public.portfolio_db to authenticated,service_role;
\ir ../sql/automated_nav_capture.sql
\ir ../sql/nav_verified_capture_v241.sql
\ir ../sql/nav_verified_capture_v241.sql
insert into public.portfolio_db values(1,'[]','[]');
do $$ begin
 if has_function_privilege('authenticated','public.publish_verified_nav_v241(bigint,jsonb,jsonb,jsonb)','execute') or has_function_privilege('anon','public.publish_verified_nav_v241(bigint,jsonb,jsonb,jsonb)','execute') then raise exception 'Browser may publish fabricated v2';end if;
end $$;
set role authenticated;
do $$ begin
 begin
 update public.portfolio_db set history_data=jsonb_build_array(jsonb_build_object('date',(timezone('Asia/Taipei',now())::date)::text,'assets',100));
 raise exception 'Unverified current NAV accepted';
 exception when raise_exception then if sqlerrm<>'Current NAV requires server verified capture' then raise;end if;end;
 begin
 update public.portfolio_db set history_data='[{"date":"2000-01-01","assets":100,"valuation":{"version":"v1"}}]';
 raise exception 'New backdated v1 accepted';
 exception when raise_exception then if sqlerrm<>'Current NAV requires server verified capture' then raise;end if;end;
end $$;
reset role;
update public.portfolio_db set history_data=jsonb_build_array(jsonb_build_object('date',(timezone('Asia/Taipei',now())::date)::text,'assets',100,'valuation',jsonb_build_object('version','v1')));
set role service_role;
do $$
declare
 d text:=(timezone('Asia/Taipei',now())::date)::text;
 old jsonb; newrec jsonb; current_history jsonb;
begin
 select history_data into old from public.portfolio_db where id=1;
 newrec:=jsonb_build_object('date',d,'assets',110,'valuation',jsonb_build_object('version','v2','date',d,'capture_mode','automated_completed_daily_marks','quote_dates_verified',true),'superseded_legacy_snapshot',old->0);
 if public.publish_verified_nav_v241(1,'[]',old,newrec-'superseded_legacy_snapshot') is distinct from false then raise exception 'Missing original accepted';end if;
 if public.publish_verified_nav_v241(1,'[1]',old,newrec) is distinct from false then raise exception 'Stale ledger accepted';end if;
 if public.publish_verified_nav_v241(1,'[]',old,newrec) is distinct from true then raise exception 'Legacy replacement refused';end if;
 select history_data into current_history from public.portfolio_db where id=1;
 if current_history is distinct from jsonb_build_array(newrec) then raise exception 'Original not retained exactly';end if;
 if public.publish_verified_nav_v241(1,'[]',current_history,newrec) is distinct from false then raise exception 'Second replacement accepted';end if;
end $$;
reset role;

\ir ../sql/nav_capture_diagnostics_v246.sql
\ir ../sql/nav_capture_diagnostics_v246.sql
do $$ begin
 if has_table_privilege('authenticated','public.nav_capture_diagnostics_v246','select') or has_table_privilege('anon','public.nav_capture_diagnostics_v246','select') or has_table_privilege('authenticated','public.nav_capture_diagnostics_v246','insert') then raise exception 'Private diagnostics exposed';end if;
 if not has_table_privilege('service_role','public.nav_capture_diagnostics_v246','insert') or has_table_privilege('service_role','public.nav_capture_diagnostics_v246','delete') then raise exception 'Unexpected service diagnostic permissions';end if;
end $$;
set role service_role;
insert into public.nav_capture_diagnostics_v246(run_id,run_attempt,capture_date,result_code,details) values(1,1,current_date,'MISSING_SESSION_PRICE','{"missing_marks":[{"ticker":"PRIVATE_FIXTURE"}]}');
do $$ begin
 if (select count(*) from public.nav_capture_diagnostics_v246)<>1 then raise exception 'Service receipt missing';end if;
end $$;
reset role;
