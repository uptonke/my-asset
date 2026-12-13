-- DB 1.3.1: private operator baseline, logical JSON size only, not billed egress.
select octet_length(to_jsonb(p)::text) as full_bytes,
 octet_length(jsonb_build_object('ledger_data',p.ledger_data)::text) as ledger_bytes,
 octet_length(jsonb_build_object('ledger_data',p.ledger_data,'history_data',p.history_data)::text) as ledger_history_bytes,
 octet_length(jsonb_build_object('ledger_data',p.ledger_data,'stock_meta',p.stock_meta,'settings',p.settings,'history_data',p.history_data,'chaos_meta',p.chaos_meta)::text) as holdings_bytes,
 (p.performance_attribution->'financial_econometrics'->>'detail_bytes')::bigint as econ_detail_bytes,
 (p.performance_attribution->'financial_econometrics'->>'part_count')::int as parts
from public.portfolio_db p where p.id=1;
