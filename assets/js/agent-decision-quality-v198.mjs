// Replay scorecard counts from private structured evidence; no model or financial claims.
import {STAT_RULES} from './agent-statistical-governance-v192.mjs';
const id=x=>typeof x==='string'&&/^[A-Z0-9_]{1,60}$/.test(x);
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const sorted=x=>Array.isArray(x)?x.map(sorted):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,sorted(x[k])])):x;
const equal=(a,b)=>same(sorted(a),sorted(b));
const hash=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
export function validateDecisionQuality(v,d,r){
 try{
 if(!v||v.version!=='CRO_DECISION_QUALITY_V198'||v.run_id!==r.run_id||v.run_attempt!==r.run_attempt||v.nav_date!==d.nav_date||
 v.research_only!==true||['ranking_permission','execution_permission','ledger_write_permission','pit_permission'].some(k=>v[k]!==false)||
 !hash(v.input_sha256)||!hash(v.trial_key)||!hash(v.input?.source_manifest_sha256)||!(/^[a-f0-9]{40}$/).test(v.commit)||
 v.numeric_claims!=='NOT_APPLICABLE_STRUCTURED_IDS'||v.causal_claims!=='NOT_APPLICABLE_STRUCTURED_IDS'||v.performance_quality!=='NOT_MEASURED')return false;
 const p=v.input,rows=p.rows,s=d.selection,g=s.statistical_governance,review=d.health.cro_review_preview;
 if(p.nav_date!==d.nav_date||!Array.isArray(rows)||!rows.length||rows.length>62||rows.some(x=>!Array.isArray(x)||x.length!==5||!id(x[0])||!id(x[1])||typeof x[2]!=='string'||x[2].length>200||!Number.isFinite(x[3])||!['','%','pp','TWD'].includes(x[4]))||new Set(rows.map(x=>x[0])).size!==rows.length||
 !same(p.rule_focus_ids,review.legacy_focus)||s.legacy_details.some(x=>!rows.some(y=>y[0]===x.id&&y[3]===x.value&&y[4]===x.unit)))return false;
 const eligible=new Set(g.rows.filter(x=>x.status==='ELIGIBLE_RESEARCH').map(x=>x.id));
 function score(engine,ids,scope){const blocked=ids.filter(x=>Object.hasOwn(STAT_RULES,x)&&!eligible.has(x));return {engine,scope,focus_ids:ids,contract_valid:true,statistical_blocked_ids:blocked,statistical_gate_pass:!blocked.length,policy_focus_count:ids.filter(x=>x.startsWith('ALOC_')||x.startsWith('AUDT_')).length};}
 const a=review.legacy_focus,b=review.review_focus,scores=[score('RULE_V3',a,'LEGACY_NATIVE'),score('CRO_V192',b,'GOVERNED_NATIVE')],pairs=[];
 if(scores[1].statistical_blocked_ids.length)return false;
 const gem=v.gemini;
 if(gem.status==='MATCHED_LEGACY_INPUT'){
  const x=gem.selection,m=new Map(rows.map(z=>[z[0],z[1]]));
  if(!x||!same(Object.keys(x).sort(),['contract','decision_draft','focus_ids','scenario_draft'])||x.contract!=='CRO_EVIDENCE_SELECTION_V120'||!['REVIEW_ONLY','DEFER','NO_ACTION'].includes(x.decision_draft)||!['NONE','FIXED_TARGET'].includes(x.scenario_draft)||!Array.isArray(x.focus_ids)||x.focus_ids.length!==Math.min(3,new Set(m.values()).size)||x.focus_ids.some(i=>!m.has(i))||new Set(x.focus_ids.map(i=>m.get(i))).size!==x.focus_ids.length||!hash(gem.source_hash))return false;
  scores.push(score('GEMINI',x.focus_ids,'LEGACY_NATIVE'));pairs.push({left:'RULE_V3',right:'GEMINI',basis:'EXACT_LEGACY_INPUT',overlap:a.filter(i=>x.focus_ids.includes(i)).length});
 }else if(!['NO_SAVED_RUN','SAVED_RUN_NOT_PASS','SOURCE_MISMATCH','CONTRACT_INVALID','AUDIT_UNCONFIRMED','READ_UNCONFIRMED'].includes(gem.status))return false;
 pairs.push({left:'RULE_V3',right:'CRO_V192',basis:'DIFFERENT_NATIVE_UNIVERSES',overlap:a.filter(i=>b.includes(i)).length});
 return equal(scores,v.scores)&&equal(pairs,v.pairs);
 }catch{return false;}
}
