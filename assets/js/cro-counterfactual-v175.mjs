import {scenarioSpec,scenarioStatus} from '../../scripts/cro_counterfactual_v174.mjs';
import {taipeiDate} from './cro-decision-v163.mjs';
import {stableJson} from './cro-decision-v165.mjs';
import {readArchivedResults} from './cro-counterfactual-result-v1710.mjs';
const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x));
const uidOf=async db=>{const r=await db.auth.getUser();if(r.error||!r.data?.user?.id)throw Error('AUTH');return r.data.user.id;};
const check=async(db,uid)=>{if(await uidOf(db)!==uid)throw Error('AUTH_CHANGED');};
const unwrap=r=>{if(r.error)throw Error(['42P01','PGRST205'].includes(r.error.code)?'MIGRATION_REQUIRED':'DATABASE_ERROR');return r.data;};
const fields='user_id,review_client_generated_at,decision_recorded_at,registered_at,spec';
function valid(row,uid){return row?.user_id===uid&&stamp(row.review_client_generated_at)&&stamp(row.decision_recorded_at)&&stamp(row.registered_at)&&Date.parse(row.registered_at)>=Date.parse(row.decision_recorded_at)&&scenarioSpec(row.spec);}
export async function registerScenario(db,{reviewKey,decisionRecordedAt,spec}){
 const frozen=scenarioSpec(spec);
 if(!frozen||!stamp(reviewKey)||!stamp(decisionRecordedAt))throw Error('INVALID_SPEC');
 const uid=await uidOf(db);
 const d=unwrap(await db.from('cro_decision_log_v160').select('user_id,review_client_generated_at,recorded_at').eq('user_id',uid).eq('review_client_generated_at',reviewKey).eq('recorded_at',decisionRecordedAt).single());
 if(d?.user_id!==uid||d.review_client_generated_at!==reviewKey||d.recorded_at!==decisionRecordedAt)throw Error('INVALID_DECISION');
 await check(db,uid);
 const row=unwrap(await db.from('cro_counterfactual_registry_v172').insert({user_id:uid,review_client_generated_at:reviewKey,decision_recorded_at:decisionRecordedAt,spec:frozen}).select(fields).single());
 await check(db,uid);
 if(!valid(row,uid)||row.review_client_generated_at!==reviewKey||row.decision_recorded_at!==decisionRecordedAt||stableJson(row.spec)!==stableJson(frozen))throw Error('UNCONFIRMED_WRITE');
 return row;
}
export async function readScenarios(db){
 const uid=await uidOf(db);
 const rows=unwrap(await db.from('cro_counterfactual_registry_v172').select(fields).eq('user_id',uid).order('registered_at',{ascending:false}).limit(50));
 await check(db,uid);
 if(!Array.isArray(rows)||rows.some(r=>!valid(r,uid)))throw Error('INVALID_READ');
 const registered=rows.map(r=>({...r,...scenarioStatus(r,taipeiDate())}));
 const results=await readArchivedResults(db,registered,uid);
 await check(db,uid);
 return results;
}
