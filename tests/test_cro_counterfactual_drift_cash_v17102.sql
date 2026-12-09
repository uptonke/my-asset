-- Disposable CI DB only. No production writes.
do $$
declare
 legacy jsonb:='{"assets":[{"id":"AAA","currency":"USD","baseline_bps":10000,"alternative_bps":10000}],"cost_bps":0,"rationale":"legacy"}';
 modern jsonb:='{"assets":[{"id":"AAA","currency":"USD","baseline_bps":10000,"alternative_bps":10000},{"id":"CASH_TWD","currency":"TWD","baseline_bps":0,"alternative_bps":0}],"cost_bps":30,"rationale":"explicit","anchor_policy":"RECORDED_ANCHOR_REBASE_V2","cash_annual_bps":0}';
begin
 if public.cro_scenario_spec_valid_v172(legacy) is not true or public.cro_scenario_spec_valid_v172(modern) is not true then raise exception 'Valid legacy/modern rejected'; end if;
 if public.cro_scenario_spec_valid_v172(modern-'cash_annual_bps') is distinct from false
 or public.cro_scenario_spec_valid_v172(modern-'anchor_policy') is distinct from false
 or public.cro_scenario_spec_valid_v172(modern||'{"cash_annual_bps":null}') is distinct from false
 or public.cro_scenario_spec_valid_v172(modern||'{"cash_annual_bps":1001}') is distinct from false
 or public.cro_scenario_spec_valid_v172(modern||'{"cash_annual_bps":0.5}') is distinct from false
 or public.cro_scenario_spec_valid_v172(modern||'{"cash_annual_bps":"0"}') is distinct from false
 or public.cro_scenario_spec_valid_v172(modern||jsonb_build_object('assets',legacy->'assets')) is distinct from false
 or public.cro_scenario_spec_valid_v172(modern-'anchor_policy'-'cash_annual_bps') is distinct from false
 then raise exception 'Invalid registry spec accepted'; end if;
 if public.cro_scenario_spec_valid_v172(modern||'{"cash_annual_bps":-125}') is not true then raise exception 'Explicit negative rate rejected'; end if;
end;
$$;
