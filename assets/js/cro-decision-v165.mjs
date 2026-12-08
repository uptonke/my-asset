import {readDecisionTimeline,taipeiDate} from './cro-decision-v163.mjs';
const day=86400000, iso=t=>new Date(t).toISOString().slice(0,10);
const validDate=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&iso(Date.parse(x))===x;
export const stableJson=x=>x===null||typeof x!=='object'?JSON.stringify(x):Array.isArray(x)?'['+x.map(stableJson).join(',')+']':'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stableJson(x[k])).join(',')+'}';
const validTrade=r=>validDate(r?.date)&&typeof r.ticker==='string'&&r.ticker.trim()&&
 typeof r.shares==='number'&&Number.isFinite(r.shares)&&r.shares>0&&typeof r.price==='number'&&Number.isFinite(r.price)&&r.price>0&&
 typeof r.totalCashFlow==='number'&&Number.isFinite(r.totalCashFlow)&&
 ((String(r.type).toLowerCase()==='buy'&&r.totalCashFlow<0)||(String(r.type).toLowerCase()==='sell'&&r.totalCashFlow>0));
const timestamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
export function executionCandidates(d,ledger,asOf=taipeiDate()){
 if(d?.decision!=='EXECUTION_REPORTED'||!timestamp(d.recorded_at)||!Array.isArray(ledger)||!validDate(asOf))return {status:'NOT_ELIGIBLE_OR_LEDGER_UNAVAILABLE',candidates:[],same_day:0};
 const local=iso(Date.parse(d.recorded_at)+8*3600000),t=Date.parse(local),anchor=t+((6-new Date(t).getUTCDay()+7)%7||7)*day,end=iso(anchor+91*day);
 const counts=new Map();
 for(const r of ledger){const k=stableJson(r);counts.set(k,(counts.get(k)||0)+1);}
 const inWindow=ledger.filter(r=>validTrade(r)&&r.date>local&&r.date<=end&&r.date<=asOf);
 const same_day=ledger.filter(r=>validTrade(r)&&r.date===local&&r.date<=asOf).length;
 const candidates=inWindow.map(r=>({snapshot:r,key:stableJson(r),unique:counts.get(stableJson(r))===1&&new TextEncoder().encode(JSON.stringify(r)).length<=8000}));
 return {status:'LEDGER_CANDIDATES_ONLY',local_date:local,end_date:end,same_day,candidate_count:candidates.length,candidates:candidates.slice(0,100)};
}
export function currentLedgerStatus(snapshot,ledger){
 if(!Array.isArray(ledger))return 'LEDGER_UNAVAILABLE';
 const n=ledger.filter(r=>stableJson(r)===stableJson(snapshot)).length;
 return n===1?'UNIQUE_RECORDED_ROW':n===0?'ROW_NOT_FOUND_OR_CHANGED':'AMBIGUOUS_DUPLICATE_ROW';
}
export function outcomeSummary(rows){
 return [4,13].map(horizon=>{const outcomes=rows.map(r=>r.outcomes?.find(o=>o.horizon_weeks===horizon));
 const observed=outcomes.filter(o=>o?.status==='OBSERVED_RESEARCH_ONLY').length,pending=outcomes.filter(o=>o?.reason==='HORIZON_NOT_MATURED').length;
 return {horizon,observed,pending,unavailable:outcomes.length-observed-pending,total:outcomes.length};});
}
const uidOf=async db=>{const r=await db.auth.getUser();if(r.error||!r.data?.user?.id)throw Error('AUTH');return r.data.user.id;};
const check=async(db,uid)=>{if(await uidOf(db)!==uid)throw Error('AUTH_CHANGED');};
const unwrap=r=>{if(r.error)throw Error(['42P01','PGRST205'].includes(r.error.code)?'MIGRATION_REQUIRED':'DATABASE_ERROR');return r.data;};
const readLedger=async db=>{const row=unwrap(await db.from('portfolio_db').select('ledger_data').eq('id',1).single());if(!Array.isArray(row?.ledger_data))throw Error('LEDGER_UNAVAILABLE');return row.ledger_data;};
const keyOf=d=>d.review_id+'|'+d.recorded_at;
export async function readExecutionAudit(db){
 const uid=await uidOf(db),timeline=await readDecisionTimeline(db);await check(db,uid);
 let ledger=null;try{ledger=await readLedger(db);}catch(_){}
 const links=unwrap(await db.from('cro_ledger_link_v164').select('user_id,review_client_generated_at,decision_recorded_at,linked_at,ledger_snapshot').eq('user_id',uid).order('linked_at',{ascending:false}).limit(100));
 if(!Array.isArray(links)||links.some(l=>l.user_id!==uid||!timestamp(l.linked_at)||!timestamp(l.decision_recorded_at)||!timestamp(l.review_client_generated_at)||Date.parse(l.linked_at)<Date.parse(l.decision_recorded_at)||!l.ledger_snapshot))throw Error('INVALID_LINK_READ');
 await check(db,uid);
 const decisions=timeline.rows.filter(d=>d.decision==='EXECUTION_REPORTED').map(d=>{
  const attached=links.filter(l=>l.review_client_generated_at===d.review_id&&l.decision_recorded_at===d.recorded_at).map(l=>({...l,ledger_status:currentLedgerStatus(l.ledger_snapshot,ledger)}));
  const candidates=executionCandidates(d,ledger);return {...d,key:keyOf(d),...candidates,links:attached,candidates:candidates.candidates.map(c=>({...c,linked:attached.some(l=>stableJson(l.ledger_snapshot)===c.key)}))};
 });
 return {decisions,summary:outcomeSummary(timeline.rows),decision_count:timeline.rows.length,links_read:links.length,ledger_available:Array.isArray(ledger)};
}
export async function appendLedgerLink(db,{decision,ledgerSnapshot}){
 const uid=await uidOf(db);
 if(!timestamp(decision?.review_id)||!timestamp(decision?.recorded_at))throw Error('INVALID_DECISION');
 const row=unwrap(await db.from('cro_decision_log_v160').select('user_id,review_client_generated_at,recorded_at,decision').eq('user_id',uid).eq('review_client_generated_at',decision.review_id).eq('recorded_at',decision.recorded_at).single());
 if(row?.user_id!==uid||row.review_client_generated_at!==decision.review_id||row.recorded_at!==decision.recorded_at||row.decision!=='EXECUTION_REPORTED')throw Error('INVALID_DECISION');
 const ledger=await readLedger(db),eligible=executionCandidates({...decision,decision:row.decision},ledger).candidates.find(c=>c.unique&&c.key===stableJson(ledgerSnapshot));
 if(!eligible)throw Error('LEDGER_CHANGED_OR_INELIGIBLE');
 await check(db,uid);
 const result=unwrap(await db.from('cro_ledger_link_v164').insert({user_id:uid,review_client_generated_at:row.review_client_generated_at,decision_recorded_at:row.recorded_at,ledger_snapshot:eligible.snapshot}).select('user_id,review_client_generated_at,decision_recorded_at,linked_at,ledger_snapshot').single());
 await check(db,uid);
 if(result?.user_id!==uid||result.review_client_generated_at!==row.review_client_generated_at||result.decision_recorded_at!==row.recorded_at||!timestamp(result.linked_at)||Date.parse(result.linked_at)<Date.parse(row.recorded_at)||stableJson(result.ledger_snapshot)!==eligible.key)throw Error('UNCONFIRMED_LINK');
 return result;
}
