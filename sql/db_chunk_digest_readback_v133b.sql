-- DB 1.3.3b: optional bounded digest readback of the current report only.
-- Retain original raw-byte reader and permissions. No write or cache.
begin;
create or replace function public.verify_econometrics_chunk_digest_v133b(
 p_row_id bigint,p_report_id uuid,p_part_no integer
) returns jsonb language sql stable security invoker set search_path='' set statement_timeout='8s' as $$
 with body as materialized (
   select public.verify_econometrics_chunk_v133(p_row_id,p_report_id,p_part_no) as body_text
 )
 select case when body_text is null then null else jsonb_build_object(
   'part_no',p_part_no,'bytes',octet_length(body_text),
   'sha256',encode(sha256(convert_to(body_text,'UTF8')),'hex')) end
 from body
$$;
revoke all on function public.verify_econometrics_chunk_digest_v133b(bigint,uuid,integer) from public,anon,authenticated;
grant execute on function public.verify_econometrics_chunk_digest_v133b(bigint,uuid,integer) to service_role;
commit;
notify pgrst,'reload schema';
