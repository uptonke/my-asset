-- DB 1.4.3: read-only physical allocation and vacuum activity snapshot.
-- Dead tuple counts are estimates; relation-minus-live is not reclaimable bytes.
with target as (
 select oid,reltoastrelid from pg_class where oid='attribution_detail_private.econometrics_chunks'::regclass
), stats as (
 select c.oid,n.nspname,c.relname,pg_total_relation_size(c.oid) total_bytes,
 pg_relation_size(c.oid) heap_bytes,pg_indexes_size(c.oid) index_bytes,
 s.n_live_tup,s.n_dead_tup,s.last_vacuum,s.last_autovacuum
 from pg_class c join pg_namespace n on n.oid=c.relnamespace
 left join pg_stat_all_tables s on s.relid=c.oid
 where c.oid in (select oid from target union all select reltoastrelid from target)
)
select jsonb_build_object(
 'database_bytes',pg_database_size(current_database()),
 'allocation',(select jsonb_agg(to_jsonb(stats) order by oid) from stats),
 'live_chunks',(select count(*) from attribution_detail_private.econometrics_chunks),
 'live_body_bytes',(select coalesce(sum(pg_column_size(body)),0) from attribution_detail_private.econometrics_chunks),
 'released_reports',(select count(*) from attribution_detail_private.archive_receipts_v140 where deleted_at is not null)
) as reclaim_snapshot;
