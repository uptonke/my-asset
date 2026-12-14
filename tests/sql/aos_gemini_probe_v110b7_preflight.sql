-- SELECT-only preflight, deliberately conservative. Run only against the verified
-- legacy schema as the intended migration actor. No role names or data returned.
-- Existing v110b2 readback is also required. Unknown hosted facts remain null.
select jsonb_build_object(
 'server_major',current_setting('server_version_num')::int/10000,
 'actor_non_superuser_createrole',(select not rolsuper and rolcreaterole from pg_roles where rolname=current_user),
 'actor_database_create',has_database_privilege(current_user,current_database(),'CREATE'),
 'actor_public_create',has_schema_privilege(current_user,'public','USAGE') and has_schema_privilege(current_user,'public','CREATE'),
 'actor_public_usage_grant_option',has_schema_privilege(current_user,'public','USAGE WITH GRANT OPTION'),
 'actor_direct_table_owner',(select relowner=(select oid from pg_roles where rolname=current_user) from pg_class where oid='public.aos_gemini_probe_v110b'::regclass),
 'actor_direct_routine_owner',(select count(*)=3 and bool_and(proowner=(select oid from pg_roles where rolname=current_user)) from pg_proc where oid in ('public.aos_gemini_claim_v110b(uuid,uuid,text,text)'::regprocedure,'public.aos_gemini_finish_v110b(uuid,uuid,jsonb)'::regprocedure,'public.aos_gemini_transition_guard_v110b1()'::regprocedure)),
 'empty_slot',not exists(select 1 from public.aos_gemini_probe_v110b),
 'executor_absent',not exists(select 1 from pg_roles where rolname='aos_probe_executor_v110b5'),
 'private_schema_absent',to_regnamespace('aos_probe_private_v110b5') is null,
 'bound_columns_absent',not exists(select 1 from pg_attribute where attrelid='public.aos_gemini_probe_v110b'::regclass and not attisdropped and attname in ('review_permit_sha256','execution_db_sha256')),
 'bound_wrappers_absent',to_regprocedure('public.aos_gemini_claim_v110b5(jsonb)') is null and to_regprocedure('public.aos_gemini_confirm_v110b5(jsonb)') is null and to_regprocedure('public.aos_gemini_finish_v110b5(uuid,uuid,jsonb,jsonb)') is null,
 'global_nonowner_default_acl_entries',(select count(*) from pg_default_acl d cross join lateral aclexplode(d.defaclacl) a where d.defaclrole=(select oid from pg_roles where rolname=current_user) and d.defaclnamespace=0 and a.grantee<>d.defaclrole),
 'public_nonowner_default_acl_entries',(select count(*) from pg_default_acl d cross join lateral aclexplode(d.defaclacl) a where d.defaclrole=(select oid from pg_roles where rolname=current_user) and d.defaclnamespace='public'::regnamespace and a.grantee<>d.defaclrole),
 'managed_exposure_verified',null::boolean,
 'future_migration_actor_verified',null::boolean,
 'migration_authorized',false
) as preflight;
