// Authenticated result read only. The raw v103 market archive stays private.
const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const key=(review,decision,h)=>review+'|'+decision+'|'+h;
const day=86400000;
const policy='RECORDED_ANCHOR_REBASE_V2';
function anchorDetails(z,spec){
 if(spec?.anchor_policy!==policy)return {anchor_drift_bps:null,anchor_weights:null,cash_annual_bps:null};
 const c=z.cash_return;
 if(z.anchor_policy!==policy||c?.status!=='PREDECLARED_ASSUMPTION_ONLY'||c.actual_cash_return_certified!==false||c.day_count!=='52_WEEK_EFFECTIVE'||!Number.isInteger(spec.cash_annual_bps)||spec.cash_annual_bps< -1000||spec.cash_annual_bps>1000||c.annual_bps!==spec.cash_annual_bps||!finite(c.weekly_return)||Math.abs(c.weekly_return-Math.expm1(Math.log1p(c.annual_bps/10000)/52))>1e-12)throw Error('INVALID_CASH_ASSUMPTION');
 const a=z.anchor,actual=a?.actual_weights;
 if(!actual&&z.status==='UNAVAILABLE')return {anchor_drift_bps:null,anchor_weights:null,cash_annual_bps:c.annual_bps};
 if(!Array.isArray(actual)||!Array.isArray(a.registered_weights)||actual.length!==spec.assets.length||a.registered_weights.length!==spec.assets.length||a.drift_limit_bps!==500||!finite(a.one_way_drift_bps)||a.one_way_drift_bps<0)throw Error('INVALID_ANCHOR_WEIGHTS');
 const refs=new Map(spec.assets.map(x=>[x.id,x.baseline_bps])),seen=new Set();let sum=0,drift=0;
 const weights=actual.map((w,i)=>{
  const b=a.registered_weights[i];
  if(!refs.has(w?.id)||seen.has(w.id)||b?.id!==w.id||b.bps!==refs.get(w.id)||!finite(w.weight)||w.weight<0||w.weight>1||w.id!=='CASH_TWD'&&((w.weight>0)!==(b.bps>0)))throw Error('INVALID_ANCHOR_WEIGHTS');
  seen.add(w.id);sum+=w.weight;drift+=Math.abs(w.weight*10000-b.bps);
  return {id:w.id,weight:w.weight,registered_bps:b.bps};
 });
 if(Math.abs(sum-1)>1e-10||Math.abs(drift/2-a.one_way_drift_bps)>1e-7||z.status==='ARCHIVED_PROXY_RESEARCH_ONLY'&&drift/2>500+1e-8)throw Error('INVALID_ANCHOR_WEIGHTS');
 return {anchor_drift_bps:a.one_way_drift_bps,anchor_weights:weights,cash_annual_bps:c.annual_bps};
}
export function attachArchivedResults(rows,records,uid){
 if(!Array.isArray(records)||records.some(r=>r?.user_id!==uid))throw Error('RESULT_SCOPE');
 const map=new Map();
 for(const r of records){
  const k=key(r.review_client_generated_at,r.decision_recorded_at,r.horizon_weeks);
  if(map.has(k))throw Error('DUPLICATE_RESULT');
  map.set(k,r);
 }
 return rows.map(r=>({...r,horizons:r.horizons.map(o=>{
  const x=map.get(key(r.review_client_generated_at,r.decision_recorded_at,o.horizon_weeks));
  if(!x)return {...o,reason:o.status==='PENDING'?'HORIZON_NOT_MATURED':'AWAITING_PRIVATE_ARCHIVE_RESULT'};
  const z=x.result,valid=z?.version==='1.7.10'&&z.protocol==='FIRST_WEEK_VINTAGE_V1'&&z.research_only===true&&z.execution_permission===false&&z.causal_attribution===false&&z.actual_cost_certified===false&&z.actual_baseline_certified===false&&z.horizon_weeks===o.horizon_weeks&&z.anchor_date===o.anchor_date&&z.end_date===o.end_date&&stamp(x.published_at)&&Date.parse(x.published_at)>=Date.parse(o.end_date)+8*day-8*3600000;
  if(!valid||Boolean(z.anchor_policy)!==Boolean(r.spec?.anchor_policy)||z.anchor_policy&&z.anchor_policy!==r.spec?.anchor_policy)throw Error('INVALID_ARCHIVED_RESULT');
  const details=anchorDetails(z,r.spec);
  if(z.status==='UNAVAILABLE'&&typeof z.reason==='string'&&/^[A-Z0-9_]+$/.test(z.reason))return {...o,...details,status:'UNAVAILABLE',reason:z.reason,published_at:x.published_at,missing_week:z.missing_week??null,anchor_status:z.anchor?.status??null,cost_status:z.cost_status??null};
  if(z.status!=='ARCHIVED_PROXY_RESEARCH_ONLY'||z.input_class!=='UNVERIFIED_PROXY'||z.cost_status!=='ASSUMED_ONLY'||z.anchor?.status!==(r.spec?.anchor_policy===policy?'RECORDED_ANCHOR_REBASED':'RECORDED_ANCHOR_MATCH_WITHIN_1BP')||!Array.isArray(z.receipts)||z.receipts.length!==o.horizon_weeks||
   z.receipts.some((v,i)=>v.end!==new Date(Date.parse(o.anchor_date)+(i+1)*7*day).toISOString().slice(0,10)||!stamp(v.observed_at)||!stamp(v.recorded_at)||Date.parse(v.observed_at)>Date.parse(v.recorded_at)||!(/^[a-f0-9]{64}$/).test(v.payload_sha256))||
   !['baseline_return_pct','alternative_return_pct','incremental_return_pp','baseline_weekly_drawdown_pct','alternative_weekly_drawdown_pct','assumed_initial_cost_pct','one_way_turnover_pct'].every(k=>finite(z[k]))||
   Math.abs(z.alternative_return_pct-z.baseline_return_pct-z.incremental_return_pp)>1e-8||z.assumed_initial_cost_pct<0)throw Error('INVALID_ARCHIVED_RESULT');
  return {...o,...details,status:z.status,reason:'ASSUMED_COST_PROXY_NOT_CAUSAL_VALUE',published_at:x.published_at,baseline_return_pct:z.baseline_return_pct,alternative_return_pct:z.alternative_return_pct,incremental_return_pp:z.incremental_return_pp,baseline_weekly_drawdown_pct:z.baseline_weekly_drawdown_pct,alternative_weekly_drawdown_pct:z.alternative_weekly_drawdown_pct,assumed_initial_cost_pct:z.assumed_initial_cost_pct,one_way_turnover_pct:z.one_way_turnover_pct,anchor_status:z.anchor.status,receipt_count:z.receipts.length,cost_status:z.cost_status};
 })}));
}
export async function readArchivedResults(db,rows,uid){
 if(!rows.length)return rows;
 try{
  const r=await db.from('cro_counterfactual_result_v1710').select('user_id,review_client_generated_at,decision_recorded_at,horizon_weeks,published_at,result').eq('user_id',uid).in('decision_recorded_at',rows.map(x=>x.decision_recorded_at)).limit(101);
  if(r.error)throw Error(['42P01','PGRST205'].includes(r.error.code)?'RESULT_MIGRATION_REQUIRED':'RESULT_READ_FAILED');
  if(!Array.isArray(r.data)||r.data.length>100)throw Error('RESULT_READ_TRUNCATED');
  return attachArchivedResults(rows,r.data,uid);
 }catch(e){
  const reason=e.message==='RESULT_MIGRATION_REQUIRED'?'RESULT_MIGRATION_REQUIRED':'RESULT_READ_UNVERIFIED';
  return rows.map(r=>({...r,horizons:r.horizons.map(o=>({...o,reason:o.status==='PENDING'?'HORIZON_NOT_MATURED':reason}))}));
 }
}
