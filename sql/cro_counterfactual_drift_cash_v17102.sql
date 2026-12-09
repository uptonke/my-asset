-- AGENT 1.7.10.1–1.7.10.2: extend existing v172 validator; no row updates or new privileges.
-- Apply after v172. Legacy specs remain valid and unchanged.
begin;
create or replace function public.cro_scenario_spec_valid_v172(p jsonb)
returns boolean language plpgsql immutable security invoker set search_path='' as $fn$
declare a jsonb; ids text[]:='{}'; b int:=0; c int:=0; x int; y int; ticker text; modern boolean;
begin
 modern:=p ? 'anchor_policy' or p ? 'cash_annual_bps';
 if jsonb_typeof(p) is distinct from 'object' or (p-array['assets','cost_bps','rationale','anchor_policy','cash_annual_bps'])<>'{}'::jsonb
 or jsonb_typeof(p->'assets') is distinct from 'array' or jsonb_typeof(p->'cost_bps') is distinct from 'number'
 or coalesce(p->>'cost_bps','') !~ '^[0-9]{1,4}$' or (p->>'cost_bps')::int>1000
 or jsonb_typeof(p->'rationale') is distinct from 'string' or char_length(btrim(p->>'rationale')) not between 1 and 2000
 or octet_length(p::text)>32768 then return false; end if;
 if modern then
  if p->>'anchor_policy' is distinct from 'RECORDED_ANCHOR_REBASE_V2'
   or jsonb_typeof(p->'cash_annual_bps') is distinct from 'number'
   or coalesce(p->>'cash_annual_bps','') !~ '^-?[0-9]{1,4}$' then return false; end if;
  if (p->>'cash_annual_bps')::int not between -1000 and 1000 then return false; end if;
 end if;
 if jsonb_array_length(p->'assets') not between 1 and 40 then return false; end if;
 for a in select value from jsonb_array_elements(p->'assets') loop
  if jsonb_typeof(a) is distinct from 'object' or (a-array['id','currency','baseline_bps','alternative_bps'])<>'{}'::jsonb
   or jsonb_typeof(a->'id') is distinct from 'string' or coalesce(a->>'id','') !~ '^[A-Z0-9][A-Z0-9._^=-]{0,39}$'
   or coalesce(a->>'currency','') not in ('TWD','USD')
   or (a->>'id'='CASH_TWD' and a->>'currency'<>'TWD')
   or jsonb_typeof(a->'baseline_bps') is distinct from 'number' or jsonb_typeof(a->'alternative_bps') is distinct from 'number'
   or coalesce(a->>'baseline_bps','') !~ '^[0-9]{1,5}$' or coalesce(a->>'alternative_bps','') !~ '^[0-9]{1,5}$'
  then return false; end if;
  ticker:=a->>'id';x:=(a->>'baseline_bps')::int;y:=(a->>'alternative_bps')::int;
  if ticker=any(ids) or x>10000 or y>10000 or (x+y=0 and not (modern and ticker='CASH_TWD')) then return false; end if;
  ids:=array_append(ids,ticker);b:=b+x;c:=c+y;
 end loop;
 return b=10000 and c=10000 and (not modern or 'CASH_TWD'=any(ids));
end;
$fn$;
revoke all on function public.cro_scenario_spec_valid_v172(jsonb) from public,anon,authenticated;
grant execute on function public.cro_scenario_spec_valid_v172(jsonb) to authenticated;
commit;
notify pgrst,'reload schema';
