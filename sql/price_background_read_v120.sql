-- PRICE 1.2.0 candidate: owner-bound read window for 120-minute background schedule.
-- Apply only after explicit production approval; preserve all existing grants and RPC.
begin;
alter policy price_snapshot_owner_read_v105 on public.price_snapshot_v100
using (
 exists(select 1 from public.price_reader_owner_v105 o where o.id=1 and o.owner_uid=(select auth.uid()))
 and fetched_at<=statement_timestamp()
 and fetched_at>=statement_timestamp()-interval '135 minutes'
 and exists(select 1 from public.portfolio_db p where p.id=1
   and price_snapshot_v100.source_sha256=encode(sha256(convert_to(p.settings->>'sheetUrl','UTF8')),'hex'))
);
commit;
