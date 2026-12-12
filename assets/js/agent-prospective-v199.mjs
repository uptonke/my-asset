// Validate bounded prospective research receipts; observations are not engine P&L.
const DAY=86400000;
const day=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(Date.parse(s)).toISOString().slice(0,10)===s?Date.parse(s):NaN;
const local=t=>Math.floor((Date.parse(t)+8*3600000)/DAY)*DAY;
const iso=t=>new Date(t).toISOString().slice(0,10);
const ordered=x=>Array.isArray(x)?x.map(ordered):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,ordered(x[k])])):x;
const same=(a,b)=>JSON.stringify(ordered(a))===JSON.stringify(ordered(b));
const hash=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const allowed=['RULE_V3','CRO_V192','GEMINI'];
const focusOK=xs=>Array.isArray(xs)&&xs.length>=2&&xs.length<=3&&new Set(xs.map(x=>x.engine)).size===xs.length&&xs.every(x=>allowed.includes(x.engine)&&Array.isArray(x.focus_ids)&&x.focus_ids.length<=3&&new Set(x.focus_ids).size===x.focus_ids.length&&x.focus_ids.every(i=>typeof i==='string'&&/^[A-Z0-9_]{1,60}$/.test(i)));
export function validateProspective(v,q,d,r){
 try{
 if(!v||!q||v.version!=='CRO_PROSPECTIVE_V199'||v.run_id!==r.run_id||v.run_attempt!==r.run_attempt||v.nav_date!==d.nav_date||
 v.quality_trial_key!==q.trial_key||Date.parse(v.as_of)!==Date.parse(r.finished_at)||!Number.isFinite(local(v.as_of))||
 v.evaluation_basis!=='FIRST_AVAILABLE_CERTIFIED_ACTUAL_CONTEXT_NOT_ENGINE_RETURN'||v.engine_oos_performance!=='NOT_IDENTIFIED_NO_COMPARABLE_ACTIONS'||
 v.research_only!==true||['ranking_permission','execution_permission','ledger_write_permission','pit_permission'].some(k=>v[k]!==false)||
 v.rolling_weeks!==26||v.history_limit!==400||!Array.isArray(v.cohorts)||v.cohorts.length!==v.cohort_count||v.cohorts.length>27)return false;
 const now=local(v.as_of),by=new Map(),seen=new Set();
 for(const c of v.cohorts){
  const n=day(c.nav_date),t=local(c.registered_at);
  if(!finite(n)||new Date(n).getUTCDay()!==6||![0,1].includes((t-n)/DAY)||n<now-26*7*DAY||Date.parse(c.registered_at)>Date.parse(v.as_of)||
  by.has(c.nav_date)||!hash(c.trial_key)||!hash(c.input_sha256)||!focusOK(c.focus)||typeof c.run_id!=='string'||!Number.isSafeInteger(c.run_attempt))return false;
  by.set(c.nav_date,c);
 }
 if(v.registration!==null){
  const c=v.registration;
  if(c.nav_date!==v.nav_date||c.run_id!==r.run_id||c.run_attempt!==r.run_attempt||c.trial_key!==q.trial_key||c.input_sha256!==q.input_sha256||
  c.commit!==q.commit||c.registered_at!==v.as_of||!same(c.focus,q.scores.map(s=>({engine:s.engine,focus_ids:s.focus_ids})))||!same(c,by.get(c.nav_date)))return false;
 }
 if(!Array.isArray(v.windows)||v.windows.length!==2*v.cohorts.length||!Array.isArray(v.new_observations))return false;
 const latest=new Map((d.health.nav_research_lanes?.rows??[]).map(x=>[x[0],x[1]]));
 const newKeys=new Set();
 for(const z of v.new_observations){
  const k=z.cohort_nav_date+'|'+z.horizon_weeks;
  if(newKeys.has(k)||z.status!=='OBSERVED_CERTIFIED_CONTEXT'||z.observed_at!==v.as_of||z.observed_nav_date!==v.nav_date||!Array.isArray(z.weekly_returns))return false;
  newKeys.add(k);
  if(z.weekly_returns.some((x,i)=>x!==latest.get(iso(day(z.anchor_date)+(i+1)*7*DAY))))return false;
 }
 for(const z of v.windows){
  const c=by.get(z.cohort_nav_date),h=z.horizon_weeks,k=z.cohort_nav_date+'|'+h;
  if(!c||![4,13].includes(h)||seen.has(k)||z.cohort_run_id!==c.run_id||z.cohort_attempt!==c.run_attempt)return false;
  seen.add(k);const t=local(c.registered_at),a=t+(((6-new Date(t).getUTCDay()+7)%7)||7)*DAY,e=a+h*7*DAY;
  if(z.anchor_date!==iso(a)||z.end_date!==iso(e)||z.earliest_review!==iso(e+8*DAY))return false;
  if(z.status==='OBSERVED_CERTIFIED_CONTEXT'){
   if(!Array.isArray(z.weekly_returns)||z.weekly_returns.length!==h||z.weekly_returns.some(x=>!finite(x)||x<=-1)||!finite(z.actual_linked_dietz_pct)||
    Math.abs(100*Math.expm1(z.weekly_returns.reduce((s,x)=>s+Math.log1p(x),0))-z.actual_linked_dietz_pct)>1e-7||
    local(z.observed_at)<e+8*DAY||Date.parse(z.observed_at)>Date.parse(v.as_of)||day(z.observed_nav_date)<e)return false;
   if(newKeys.has(k)&&!v.new_observations.some(x=>x.cohort_nav_date===z.cohort_nav_date&&x.horizon_weeks===h&&Object.keys(x).every(p=>same(x[p],z[p]))))return false;
  }else if(z.actual_linked_dietz_pct!==null||z.status!==(now<e+8*DAY?'PENDING':'MATURE_WAITING_CERTIFIED_PANEL'))return false;
  const later=by.get(z.end_date),expected= later?c.focus.filter(x=>later.focus.some(y=>y.engine===x.engine)).map(x=>{const ids=later.focus.find(y=>y.engine===x.engine).focus_ids;return {engine:x.engine,original_count:x.focus_ids.length,future_count:ids.length,overlap:x.focus_ids.filter(i=>ids.includes(i)).length};}):[];
  if(!same(z.focus_stability,expected)||z.focus_stability_basis!=='EXACT_FUTURE_NAV_COHORT_ONLY')return false;
 }
 return [...newKeys].every(k=>seen.has(k))&&['READ_ONLY_ARCHIVED_PROXY','LIMIT_OR_READ_UNAVAILABLE'].includes(v.archived_proxy?.status)&&Array.isArray(v.archived_proxy.rows)&&v.archived_proxy.rows.length<=20&&v.archived_proxy.rows.every(x=>[4,13].includes(x.horizon_weeks)&&(['ARCHIVED_PROXY_RESEARCH_ONLY','UNAVAILABLE'].includes(x.status))&&(x.status==='UNAVAILABLE'?x.incremental_return_pp===null:finite(x.incremental_return_pp)));
 }catch{return false;}
}
