-- DB 1.4.3a: run privately as database operator, not service_role.
-- Exact page scan, not a prediction of reclaimable physical allocation.
with target as (
 select oid,reltoastrelid from pg_class where oid='attribution_detail_private.econometrics_chunks'::regclass
), scan as (
 select c.oid,c.relname,s.*,pg_indexes_size(c.oid) as index_bytes
 from pg_class c cross join lateral attribution_detail_private.pgstattuple(c.oid::regclass) s
 where c.oid in (select oid from target union all select reltoastrelid from target)
)
select jsonb_agg(to_jsonb(scan)) as exact_scan,
 pg_database_size(current_database()) as database_bytes,
 (select count(*) from pg_proc p
 join pg_depend d on d.classid='pg_proc'::regclass and d.objid=p.oid and d.deptype='e'
 join pg_extension e on d.refclassid='pg_extension'::regclass and d.refobjid=e.oid
 where e.extname='pgstattuple' and (has_function_privilege('anon',p.oid,'execute')
 or has_function_privilege('authenticated',p.oid,'execute')
 or has_function_privilege('service_role',p.oid,'execute'))) as exposed_scan_functions
from scan;
