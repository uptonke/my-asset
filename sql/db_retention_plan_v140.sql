-- DB 1.4 pilot: private, read-only retention inventory. No DELETE/VACUUM/DDL.
-- Output includes private report identifiers; never publish to a public repository.
WITH batches AS (
 SELECT row_id,report_id,count(*) AS part_count,min(part_no) AS first_part,
        max(part_no) AS last_part,sum(octet_length(body)) AS raw_bytes,
        max(created_at) AS last_chunk_at
 FROM attribution_detail_private.econometrics_chunks GROUP BY row_id,report_id
)
SELECT b.row_id,b.report_id,b.part_count,b.raw_bytes,b.last_chunk_at,
 CASE
 WHEN p.id IS NULL THEN 'BLOCK_ORPHAN'
 WHEN p.performance_attribution->'financial_econometrics'->>'report_id' IS NULL THEN 'BLOCK_NO_ACTIVE_POINTER'
 WHEN b.report_id::text=p.performance_attribution->'financial_econometrics'->>'report_id' THEN 'PROTECT_ACTIVE'
 WHEN s.report_id IS NULL THEN 'BLOCK_UNSEALED'
 WHEN s.part_count<>b.part_count OR s.detail_bytes<>b.raw_bytes
      OR b.first_part<>0 OR b.last_part<>b.part_count-1 THEN 'BLOCK_SHAPE_MISMATCH'
 WHEN greatest(b.last_chunk_at,s.sealed_at)>=now()-interval '24 hours' THEN 'PROTECT_RECENT'
 ELSE 'ARCHIVE_CANDIDATE_NOT_DELETE_AUTHORIZED'
 END AS retention_status
FROM batches b
LEFT JOIN public.portfolio_db p ON p.id=b.row_id
LEFT JOIN attribution_detail_private.econometrics_seals_v135 s USING(row_id,report_id)
ORDER BY b.last_chunk_at DESC;
