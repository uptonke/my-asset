// Authenticated result read only. The raw v103 market archive stays private.
const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const key=(review,decision,h)=>review+'|'+decision+'|'+h;
const day=86400000;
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
  if(!valid)throw Error('INVALID_ARCHIVED_RESULT');
  if(z.status==='UNAVAILABLE'&&typeof z.reason==='string'&&/^[A-Z0-9_]+$/.test(z.reason))return {...o,status:'UNAVAILABLE',reason:z.reason,published_at:x.published_at,missing_week:z.missing_week??null,anchor_status:z.anchor?.status??null,cost_status:z.cost_status??null};
  if(z.status!=='ARCHIVED_PROXY_RESEARCH_ONLY'||z.input_class!=='UNVERIFIED_PROXY'||z.cost_status!=='ASSUMED_ONLY'||z.anchor?.status!=='RECORDED_ANCHOR_MATCH_WITHIN_1BP'||!Array.isArray(z.receipts)||z.receipts.length!==o.horizon_weeks||
   z.receipts.some((v,i)=>v.end!==new Date(Date.parse(o.anchor_date)+(i+1)*7*day).toISOString().slice(0,10)||!stamp(v.observed_at)||!stamp(v.recorded_at)||Date.parse(v.observed_at)>Date.parse(v.recorded_at)||!(/^[a-f0-9]{64}$/).test(v.payload_sha256))||
   !['baseline_return_pct','alternative_return_pct','incremental_return_pp','baseline_weekly_drawdown_pct','alternative_weekly_drawdown_pct','assumed_initial_cost_pct','one_way_turnover_pct'].every(k=>finite(z[k]))||
   Math.abs(z.alternative_return_pct-z.baseline_return_pct-z.incremental_return_pp)>1e-8||z.assumed_initial_cost_pct<0)throw Error('INVALID_ARCHIVED_RESULT');
  return {...o,status:z.status,reason:'ASSUMED_COST_PROXY_NOT_CAUSAL_VALUE',published_at:x.published_at,baseline_return_pct:z.baseline_return_pct,alternative_return_pct:z.alternative_return_pct,incremental_return_pp:z.incremental_return_pp,baseline_weekly_drawdown_pct:z.baseline_weekly_drawdown_pct,alternative_weekly_drawdown_pct:z.alternative_weekly_drawdown_pct,assumed_initial_cost_pct:z.assumed_initial_cost_pct,one_way_turnover_pct:z.one_way_turnover_pct,anchor_status:z.anchor.status,receipt_count:z.receipts.length,cost_status:z.cost_status};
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
