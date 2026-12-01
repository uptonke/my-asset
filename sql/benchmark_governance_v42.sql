-- Optional one-time migration. No policy is approved by installing this function.
-- The existing policy column and v2.7 report invalidation/CAS are unchanged.
begin;
create or replace function public.append_benchmark_policy_v42(
    p_row_id bigint, p_expected_policy jsonb, p_weights jsonb,
    p_effective_date date, p_confirm boolean
) returns boolean
language plpgsql security invoker set search_path = ''
as $$
declare
    v_old jsonb;
    v_versions jsonb;
    v_last jsonb;
    v_total numeric;
    v_count integer;
    v_now timestamptz := clock_timestamp();
    v_today date := (v_now at time zone 'Asia/Taipei')::date;
    v_record jsonb;
begin
    if p_confirm is distinct from true or p_effective_date is null
       or p_effective_date <= v_today or not isfinite(p_effective_date)
       or jsonb_typeof(p_weights) is distinct from 'object' then
        raise exception 'Explicit approval and future effective date required';
    end if;
    if (select count(*) from jsonb_each(p_weights)) <> 5
       or not (p_weights ?& array['global_equity','taiwan_equity','cash','gold','crypto'])
       or exists(select 1 from jsonb_each(p_weights) e where jsonb_typeof(e.value) <> 'number') then
        raise exception 'Exactly five numeric weights required';
    end if;
    if exists(select 1 from jsonb_each_text(p_weights) e where e.value::numeric < 0 or e.value::numeric > 1) then
        raise exception 'Invalid weight';
    end if;
    select sum(e.value::numeric) into v_total from jsonb_each_text(p_weights) e;
    if abs(v_total-1)>0.000000001 then raise exception 'Weights must sum to one'; end if;

    select attribution_benchmark_policy into strict v_old
    from public.portfolio_db where id=p_row_id for update;
    if v_old is distinct from p_expected_policy then return false; end if;
    if v_old is null then
        v_versions := '[]'::jsonb;
    elsif jsonb_typeof(v_old) = 'object' and v_old ? 'versions' then
        if v_old->>'schema_version' is distinct from '1'
           or jsonb_typeof(v_old->'versions') is distinct from 'array' then
            raise exception 'Invalid existing policy timeline';
        end if;
        v_versions := v_old->'versions';
        if jsonb_array_length(v_versions)=0 and not (v_old ? 'allocation_versions') then raise exception 'Empty existing timeline'; end if;
    elsif jsonb_typeof(v_old)='object' and v_old->'approved'='true'::jsonb then
        -- Preserve the original approved legacy record exactly.
        v_versions := jsonb_build_array(v_old);
    else
        raise exception 'Existing policy needs manual validation';
    end if;
    if jsonb_array_length(v_versions)>0 then
        v_last := v_versions->(jsonb_array_length(v_versions)-1);
        if v_last->'approved' is distinct from 'true'::jsonb
           or v_last->>'effective_date' is null
           or v_last->>'approved_at' is null
           or p_effective_date <= (v_last->>'effective_date')::date
           or v_now < (v_last->>'approved_at')::timestamptz then
            raise exception 'New policy must follow existing approval/effective date';
        end if;
    end if;
    v_record := jsonb_build_object(
        'version_id','policy-'||to_char(p_effective_date,'YYYY-MM-DD'),
        'approved',true,'approved_at',v_now,'effective_date',p_effective_date,
        'weights',p_weights,
        'proxies','{"global_equity":"VT","taiwan_equity":"0050.TW","cash":"BOXX","gold":"GLDM","crypto":"BTC-USD"}'::jsonb,
        'currency','{"global_equity":"USD","taiwan_equity":"TWD","cash":"USD","gold":"USD","crypto":"USD"}'::jsonb,
        'return_basis','provider_distribution_adjusted_proxy','rebalance','observed_NAV_boundaries'
    );
    update public.portfolio_db
    set attribution_benchmark_policy=(case when v_old ? 'versions' then v_old else '{}'::jsonb end) || jsonb_build_object('schema_version',1,'versions',v_versions||jsonb_build_array(v_record))
    where id=p_row_id and attribution_benchmark_policy is not distinct from p_expected_policy;
    get diagnostics v_count=row_count;
    return v_count=1;
end;
$$;
revoke all on function public.append_benchmark_policy_v42(bigint,jsonb,jsonb,date,boolean) from public,anon,authenticated;
grant execute on function public.append_benchmark_policy_v42(bigint,jsonb,jsonb,date,boolean) to service_role;
commit;
notify pgrst,'reload schema';
