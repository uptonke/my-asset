import {evaluateCroOutcome} from '../../scripts/cro_decision_outcome_v160.mjs';
export const DECISIONS=['NO_ACTION','DEFER','EXECUTION_REPORTED','REVIEW_ONLY'];
const day=86400000,week=7*day,iso=t=>new Date(t).toISOString().slice(0,10);
const date=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&iso(Date.parse(x))===x?Date.parse(x):null;
const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
const num=x=>typeof x==='number'&&Number.isFinite(x)?x:null;
export function taipeiDate(now=Date.now()){return iso(now+8*3600000);}
export function recordedWeeklyPanel(history,ledger,asOf=taipeiDate()){
 const bad=reason=>({status:'UNAVAILABLE',reason,returns:[],asOf:null});
 if(!Array.isArray(history)||!Array.isArray(ledger)||date(asOf)===null)return bad('INVALID_CLOUD_INPUT');
 const dates=new Map(),flows=[];
 for(const row of history){
  const t=date(row?.date),v=num(row?.assets);
  if(t===null||dates.has(t))return bad('INVALID_OR_DUPLICATE_NAV_DATE');
  dates.set(t,v);
 }
 for(const tx of ledger){
  if(!tx||typeof tx.type!=='string')return bad('INVALID_LEDGER_ROW');
  if(!['deposit','withdraw'].includes(tx.type.trim().toLowerCase()))continue;
  const t=date(tx.date)??stamp(tx.date),v=num(tx.totalCashFlow);
  if(t===null||v===null||(tx.type.trim().toLowerCase()==='deposit'&&v<0)||(tx.type.trim().toLowerCase()==='withdraw'&&v>0))return bad('INVALID_EXTERNAL_FLOW');
  flows.push({t,v});
 }
 const sat=[...dates.keys()].filter(t=>t<=date(asOf)&&new Date(t).getUTCDay()===6).sort((a,b)=>a-b);
 if(!sat.length)return bad('NO_SATURDAY_NAV');
 const first=sat[0],last=sat.at(-1),returns=[];
 if((last-first)/week>5200)return bad('EXCESSIVE_RANGE');
 for(let end=first+week;end<=last;end+=week){
  const a=dates.get(end-week),b=dates.get(end);
  if(!(a>0&&b>0))continue;
  const f=flows.filter(x=>x.t>end-week&&x.t<=end);
  const net=f.reduce((s,x)=>s+x.v,0),den=a+f.reduce((s,x)=>s+x.v*(end-x.t)/week,0);
  const v=(b-a-net)/den;
  if(den>0&&Number.isFinite(v)&&v>-1)returns.push({end:iso(end),value:v});
 }
 return {status:'RECORDED_RESEARCH_ONLY',asOf:iso(last),returns,source:'AUTHENTICATED_CLOUD_RECORDED_NAV_AND_LEDGER_NOT_BROKER_CERTIFIED'};
}
export function validateDecision(row,uid){
 const review=row?.cro_review_history_v140;
 if(row?.user_id!==uid||review?.user_id!==uid||!DECISIONS.includes(row?.decision)||
  stamp(row.recorded_at)===null||stamp(review.recorded_at)===null||stamp(row.review_client_generated_at)===null||
  stamp(review.client_generated_at)!==stamp(row.review_client_generated_at)||stamp(review.recorded_at)>stamp(row.recorded_at)||
  typeof row.note!=='string'||row.note.length>4000)return null;
 return {review_id:row.review_client_generated_at,review_recorded_at:review.recorded_at,recorded_at:row.recorded_at,decision:row.decision,note:row.note};
}
export function outcomesForDecision(decision,panel){
 return [4,13].map(horizonWeeks=>panel?.asOf?evaluateCroOutcome({decision,weeklyReturns:panel.returns,horizonWeeks,asOf:panel.asOf}):
  {...evaluateCroOutcome({decision,weeklyReturns:[],horizonWeeks,asOf:'1900-01-01'}),reason:panel?.reason||'NO_CLOUD_NAV',status:'UNAVAILABLE'});
}
async function uidOf(db){const r=await db.auth.getUser();const uid=r.data?.user?.id;if(r.error||!uid)throw Error('AUTH');return uid;}
async function checkUid(db,uid){if(await uidOf(db)!==uid)throw Error('AUTH_CHANGED');}
const fail=r=>{if(r.error)throw Error(r.error.code==='42P01'||r.error.code==='PGRST205'?'MIGRATION_REQUIRED':'DATABASE_READ_OR_WRITE_FAILED');return r.data;};
export async function appendDecision(db,{reviewKey,decision,note}){
 if(stamp(reviewKey)===null||!DECISIONS.includes(decision)||typeof note!=='string'||Array.from(note).length>2000)throw Error('INVALID_INPUT');
 const uid=await uidOf(db);
 const review=fail(await db.from('cro_review_history_v140').select('user_id,client_generated_at,recorded_at').eq('user_id',uid).eq('client_generated_at',reviewKey).single());
 if(review?.user_id!==uid||stamp(review.client_generated_at)!==stamp(reviewKey)||stamp(review.recorded_at)===null)throw Error('INVALID_REVIEW');
 await checkUid(db,uid);
 // No user-controlled recorded_at. No automatic retry on ambiguous network result.
 const row=fail(await db.from('cro_decision_log_v160').insert({user_id:uid,review_client_generated_at:review.client_generated_at,decision,note}).select('user_id,review_client_generated_at,recorded_at,decision,note').single());
 await checkUid(db,uid);
 const verified=validateDecision({...row,cro_review_history_v140:review},uid);
 if(!verified||verified.decision!==decision||verified.note!==note)throw Error('UNCONFIRMED_WRITE');
 return verified;
}
export async function readDecisionTimeline(db){
 const uid=await uidOf(db);
 const data=fail(await db.from('cro_decision_log_v160').select('user_id,review_client_generated_at,recorded_at,decision,note,cro_review_history_v140!inner(user_id,client_generated_at,recorded_at)').eq('user_id',uid).order('recorded_at',{ascending:false}).limit(50));
 if(!Array.isArray(data))throw Error('INVALID_READ');
 const decisions=data.map(r=>validateDecision(r,uid));if(decisions.some(x=>!x))throw Error('INVALID_READ_PROVENANCE');
 let panel;
 try{const cloud=fail(await db.from('portfolio_db').select('history_data,ledger_data').eq('id',1).single());panel=recordedWeeklyPanel(cloud?.history_data,cloud?.ledger_data);}
 catch(_){panel={status:'UNAVAILABLE',reason:'CLOUD_NAV_READ_FAILED',asOf:null,returns:[]};}
 await checkUid(db,uid);
 return {rows:decisions.map(d=>({...d,outcomes:outcomesForDecision(d,panel)})),panel:{status:panel.status,reason:panel.reason,asOf:panel.asOf,source:panel.source,eligible:panel.returns.length}};
}
