// Isolated CRO research challenger; never modifies legacy provider input or permissions.
import {VERSION as EVIDENCE_VERSION,METRICS,SOURCE_CONTRACTS} from './agent-evidence-v190.mjs';
import {statisticallyEligible,statisticalGovernance} from './agent-statistical-governance-v192.mjs';
export const VERSION='CRO_REVIEW_V191';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const spec=(group,lane,priority)=>Object.freeze({group,lane,priority});
export const REVIEW=Object.freeze({
 ALOC_LIMIT_BREACH_COUNT:spec('POLICY','GOVERNANCE',100),
 ALOC_LIMIT_UNKNOWN_COUNT:spec('POLICY','GOVERNANCE',98),
 ALOC_BAND_BREACH_COUNT:spec('POLICY','GOVERNANCE',96),
 AUDT_FINGERPRINT_REVIEW_COUNT:spec('AUDIT','GOVERNANCE',95),
 AUDT_OPEN_CASE_COUNT:spec('AUDIT','GOVERNANCE',94),
 AUDT_RESEARCH_RECONCILED_COUNT:spec('AUDIT','CONTEXT',0),
 MON_POLICY_DISTANCE:spec('POLICY','CONTEXT',0),
 HOLD_MAX_WEIGHT:spec('CONCENTRATION','CONTEXT',0),
 PORT_NAV:spec('CAPITAL','CONTEXT',0),PORT_CASH:spec('CAPITAL','CONTEXT',0),
 ATTR_UNEXPLAINED:spec('AUDIT','CONTEXT',0),
 RISK_APPROVED_TE:spec('ACTIVE_RISK','REPORT_RESEARCH',60),
 RISK_APPROVED_IR:spec('ACTIVE_RISK','REPORT_RESEARCH',59),
 EFF_SORTINO:spec('EFFICIENCY','PANEL_RESEARCH',55),
 OPT_CURRENT_T_ES95:spec('OPT_PROXY','PROXY_REVIEW',65),
 OPT_CURRENT_T_MEDIAN:spec('OPT_PROXY','CONTEXT',0),
 OPT_BOUND_SAMPLE_WEEKS:spec('OPT_PROXY','CONTEXT',0),
 OPT_REPLAY_CANDIDATE_COUNT:spec('OPT_PROXY','CONTEXT',0)
});
const legacyIds=new Set('RET_DIETZ RET_MWR SPY_ADJ_ALPHA TW50_ADJ_ALPHA SPY_ALPHA TWII_ALPHA RET_SPREAD EFF_PSR EFF_VOL EFF_SHARPE XRAY_USD XRAY_PC1 XRAY_MAPPED XRAY_PAIR REB_TRIM REB_ADD REB_BLOCK REB_TOTAL_TRIM CRISIS_CORR DOWNSIDE_BETA TAIL_HES TAIL_JES TAIL_PROB EVT_XI EVT_ES'.split(' '));
function compare(preview,legacy,govern){
 if(preview?.version!==EVIDENCE_VERSION||preview.research_only!==true||preview.execution_permission!==false||
    !Array.isArray(preview.rows)||!Array.isArray(preview.ranking_rows)||preview.ranking_rows.length!==0||
    !Array.isArray(legacy?.rows)||!Array.isArray(legacy?.rule_focus_ids))throw Error('REVIEW_INPUT');
 const ids=new Set();
 for(const r of legacy.rows){
  if(!Array.isArray(r)||r.length!==5||!legacyIds.has(r[0])||ids.has(r[0])||
     typeof r[1]!=='string'||!finite(r[3])||typeof r[4]!=='string')throw Error('LEGACY_ROW');
  ids.add(r[0]);
 }
 const baseline=legacy.rule_focus_ids;
 if(baseline.length>3||new Set(baseline).size!==baseline.length||baseline.some(id=>!ids.has(id)))throw Error('LEGACY_FOCUS');
 const byId=new Map(preview.rows.map(r=>[r.id,r]));
 const valid=id=>{
  const r=byId.get(id),c=SOURCE_CONTRACTS[id];
  return !!(c&&r?.status==='CANDIDATE_ONLY'&&finite(r.value)&&r.unit===METRICS[id].unit&&r.quality===c.quality&&
    r.basis===c.basis&&r.source?.source_version===c.version&&r.source.as_of===preview.anchor);
 };
 const matched=legacy.rows.filter(([id,,,value,unit])=>valid(id)&&byId.get(id).value===value&&byId.get(id).unit===unit);
 const matchedIds=new Set(matched.map(r=>r[0]));
 const mismatch=legacy.rows.filter(([id,,,value,unit])=>valid(id)&&(byId.get(id).value!==value||byId.get(id).unit!==unit));
 const review=[];
 for(const [id,s] of Object.entries(REVIEW)){
  if(!valid(id))continue;
  const r=byId.get(id);
  if(govern&&!statisticallyEligible(r))continue;
  // Provisional sample floors, not statistical significance or policy approval.
  if(s.lane==='PANEL_RESEARCH'&&!(r.source.sample_weeks>=26))continue;
  if(s.lane==='PROXY_REVIEW'&&!(valid('OPT_BOUND_SAMPLE_WEEKS')&&byId.get('OPT_BOUND_SAMPLE_WEEKS').value>=52&&
     valid('OPT_REPLAY_CANDIDATE_COUNT')&&byId.get('OPT_REPLAY_CANDIDATE_COUNT').value>=1))continue;
  review.push({id,group:s.group,lane:s.lane,priority:s.lane==='GOVERNANCE'&&r.value===0?0:s.priority,family:r.dependency_family});
 }
 const candidates=review.filter(r=>r.priority>0);
 baseline.forEach((id,i)=>{
  if(!matchedIds.has(id)||govern&&!statisticallyEligible(byId.get(id)))return;
  const r=byId.get(id),old=legacy.rows.find(x=>x[0]===id);
  candidates.push({id,group:'LEGACY_'+old[1],lane:'LEGACY_MATCH',priority:50-i,family:r.dependency_family});
 });
 candidates.sort((a,b)=>b.priority-a.priority||(a.id<b.id?-1:a.id>b.id?1:0));
 const focus=[],groups=new Set(),families=new Set();
 for(const r of candidates){
  if(groups.has(r.group)||families.has(r.family))continue;
  focus.push(r.id);groups.add(r.group);families.add(r.family);
  if(focus.length===3)break;
 }
 return {version:VERSION,research_only:true,execution_permission:false,provider_permission:false,
   legacy_count:legacy.rows.length,matched_count:matched.length,mismatch_count:mismatch.length,
   review_count:review.length,focus_count:focus.length,overlap:focus.filter(id=>baseline.includes(id)).length,
   legacy_focus:baseline.slice(),review_focus:focus,review};
}

export function reviewComparison(preview,legacy){
 const prior=compare(preview,legacy,false),result=compare(preview,legacy,true);
 return {...result,statistical_governance:statisticalGovernance(preview,result.legacy_focus,prior.review_focus,result.review_focus)};
}
