-- DB 1.0: read-only capacity and retention audit. Run in a privileged SQL session.
-- No report bodies, row IDs, or financial data are returned.
WITH reports AS (
  SELECT c.row_id, c.report_id, count(*) AS chunks,
         sum(pg_column_size(c.body))::bigint AS body_bytes,
         max(c.created_at) AS last_chunk_at,
         p.id IS NOT NULL AS parent_exists,
         (c.report_id::text = p.performance_attribution->'financial_econometrics'->>'report_id') IS TRUE AS active
  FROM attribution_detail_private.econometrics_chunks c
  LEFT JOIN public.portfolio_db p ON p.id=c.row_id
  GROUP BY c.row_id,c.report_id,p.id,p.performance_attribution->'financial_econometrics'->>'report_id'
), relation AS (
  SELECT pg_total_relation_size(c.oid) AS total_bytes,
         pg_relation_size(c.oid) AS heap_bytes,
         pg_indexes_size(c.oid) AS index_bytes,
         CASE WHEN c.reltoastrelid=0 THEN 0 ELSE pg_total_relation_size(c.reltoastrelid) END AS toast_bytes
  FROM pg_class c WHERE c.oid='attribution_detail_private.econometrics_chunks'::regclass
), top_tables AS (
  SELECT schemaname,relname,pg_total_relation_size(relid) AS bytes,n_live_tup,n_dead_tup
  FROM pg_stat_user_tables ORDER BY bytes DESC LIMIT 15
)
SELECT jsonb_build_object(
  'database_bytes',pg_database_size(current_database()),
  'relation',(SELECT to_jsonb(r) FROM relation r),
  'reports',(SELECT jsonb_build_object(
    'count',count(*),'chunks',coalesce(sum(chunks),0),
    'live_body_bytes',coalesce(sum(body_bytes),0),
    'active_count',count(*) FILTER (WHERE active),
    'active_body_bytes',coalesce(sum(body_bytes) FILTER (WHERE active),0),
    'expired_inactive_count',count(*) FILTER (WHERE parent_exists AND NOT active AND last_chunk_at<now()-interval '24 hours'),
    'expired_inactive_body_bytes',coalesce(sum(body_bytes) FILTER (WHERE parent_exists AND NOT active AND last_chunk_at<now()-interval '24 hours'),0),
    'orphan_count',count(*) FILTER (WHERE NOT parent_exists)
  ) FROM reports),
  'cleanup_v133_present',to_regprocedure('public.cleanup_econometrics_chunks_v133(bigint)') IS NOT NULL,
  'cleanup_v135_present',to_regprocedure('public.cleanup_econometrics_seals_v135(bigint)') IS NOT NULL,
  'top_tables',(SELECT jsonb_agg(to_jsonb(t) ORDER BY t.bytes DESC) FROM top_tables t)
) AS db_storage_audit;
