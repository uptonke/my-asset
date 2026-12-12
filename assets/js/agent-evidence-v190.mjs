// AGENT 1.9.0a: offline evidence foundation. No inference, execution or promotion.
export const VERSION='AGENT_EVIDENCE_V190GH';
export const MODULES=Object.freeze(['PORT','HOLD','MON','LEDG','PERF','ATTR','RISK','RCTL','MKT','ECON','OPT','AGENT','ALOC','AUDT']);
// A metric has one canonical owner. Shared inputs do not imply full module coverage.
// Source-bound research preview; registration is not promotion.
const metric=(module,unit,min=-Infinity,max=Infinity)=>Object.freeze({module,unit,min,max});
export const METRICS=Object.freeze({
 MKT_COMPASS_SCORE:metric('MKT','score',0,100), MKT_TREND_SCORE:metric('MKT','score',0,100),
 MKT_CREDIT_SCORE:metric('MKT','score',0,100),
 ECON_PANEL_ASSETS:metric('ECON','',0), ECON_BALANCED_WEEKS:metric('ECON','',0),
 ECON_TS_RESEARCH_SERIES:metric('ECON','',0), ECON_VOL_RESEARCH_SERIES:metric('ECON','',0),
 OPT_BOUND_SAMPLE_WEEKS:metric('OPT','',0), OPT_REPLAY_CANDIDATE_COUNT:metric('OPT','',0),
 OPT_CURRENT_T_ES95:metric('OPT','%'), OPT_CURRENT_T_MEDIAN:metric('OPT','%'),
 AGENT_HUMAN_DECISION_COUNT:metric('AGENT','',0), AGENT_HUMAN_CF4_COUNT:metric('AGENT','',0),
 AGENT_HUMAN_CF13_COUNT:metric('AGENT','',0), AGENT_SHADOW_CF4_COUNT:metric('AGENT','',0),
 AGENT_SHADOW_CF13_COUNT:metric('AGENT','',0),
 ALOC_BAND_BREACH_COUNT:metric('ALOC','',0), ALOC_LIMIT_BREACH_COUNT:metric('ALOC','',0),
 ALOC_LIMIT_UNKNOWN_COUNT:metric('ALOC','',0),
 AUDT_OPEN_CASE_COUNT:metric('AUDT','',0), AUDT_RESEARCH_RECONCILED_COUNT:metric('AUDT','',0),
 AUDT_FINGERPRINT_REVIEW_COUNT:metric('AUDT','',0),
 PORT_NAV:metric('PORT','TWD',0), PORT_CASH:metric('PORT','TWD',0),
 HOLD_COUNT:metric('HOLD','',0), HOLD_MAX_WEIGHT:metric('HOLD','%',0,100),
 MON_POLICY_DISTANCE:metric('MON','%',0,100),
 LEDG_NET_EXTERNAL:metric('LEDG','TWD'), LEDG_TRADE_COUNT:metric('LEDG','',0),
 ATTR_NAV_CHANGE:metric('ATTR','TWD'), ATTR_ACTUAL_PNL:metric('ATTR','TWD'),
 ATTR_UNEXPLAINED:metric('ATTR','TWD'), ATTR_BF_ALLOC:metric('ATTR','pp'),
 ATTR_BF_SELECT:metric('ATTR','pp'), ATTR_BF_INTERACTION:metric('ATTR','pp'),
 RISK_APPROVED_TE:metric('RISK','%',0), RISK_APPROVED_IR:metric('RISK',''),
 RET_DIETZ:metric('PERF','%',-100), RET_MWR:metric('PERF','%',-100),
 EFF_SHARPE:metric('PERF',''), EFF_PSR:metric('PERF','%',0,100),
 EFF_VOL:metric('RISK','%',0), EFF_SORTINO:metric('PERF',''),
 XRAY_USD:metric('RISK','%'), XRAY_PC1:metric('RISK','%',0,100),
 XRAY_MAPPED:metric('HOLD','%',0,100), XRAY_PAIR:metric('HOLD','%',0,100),
 REB_TRIM:metric('MON','',0), REB_ADD:metric('MON','',0), REB_BLOCK:metric('MON','',0),
 REB_BUFFER:metric('ALOC','%',0,100), REB_CURRENT:metric('ALOC','%',0,100),
 SPY_ADJ_ALPHA:metric('ECON','%'), TW50_ADJ_ALPHA:metric('ECON','%'),
 SPY_ALPHA:metric('ECON','%'), TWII_ALPHA:metric('ECON','%'),
 CRISIS_CORR:metric('RCTL','',-1,1), DOWNSIDE_BETA:metric('RCTL',''),
 TAIL_HES:metric('RCTL','%'), TAIL_JES:metric('RCTL','%'),
 EVT_XI:metric('RCTL',''), EVT_ES:metric('RCTL','%')
});
const own=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
const day=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
const instant=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,3})?Z$/.test(s)&&day(s.slice(0,10))&&Number.isFinite(Date.parse(s))&&Number(s.slice(11,13))<24&&Number(s.slice(14,16))<60&&Number(s.slice(17,19))<60;
const countIds=new Set(['REB_TRIM','REB_ADD','REB_BLOCK','HOLD_COUNT','LEDG_TRADE_COUNT',...Object.keys(METRICS).filter(k=>k.endsWith('_COUNT')||k.endsWith('_WEEKS')||k.endsWith('_SERIES')||k==='ECON_PANEL_ASSETS')]);
function provenanceReason(p,anchor,now){
 if(!p||!day(p.as_of)||!instant(p.generated_at))return 'SOURCE_DATE_UNAVAILABLE';
 if(p.as_of!==anchor)return 'ANCHOR_MISMATCH';
 if(Date.parse(p.generated_at)>Date.parse(now)||p.as_of>now.slice(0,10))return 'FUTURE_SOURCE';
 if(p.generated_at.slice(0,10)<p.as_of)return 'SOURCE_BEFORE_ANCHOR';
 if(Date.parse(now)-Date.parse(p.generated_at)>7*86400000)return 'STALE_SOURCE';
 if(typeof p.source_version!=='string'||! /^[A-Za-z0-9_.:-]{1,80}$/.test(p.source_version))return 'SOURCE_VERSION_UNAVAILABLE';
 if(typeof p.source_sha256!=='string'||! /^[a-f0-9]{64}$/.test(p.source_sha256))return 'SOURCE_DIGEST_UNAVAILABLE';
 return null;
}
// Explicit producer/basis allowlist. A valid format or a shared hash alone is not certification.
const contracts=Object.create(null);
function bind(ids,version,basis,quality,family){
 for(const id of ids.split(' '))contracts[id]=Object.freeze({version,basis,quality,family});
}
bind('PORT_NAV PORT_CASH HOLD_COUNT HOLD_MAX_WEIGHT','RECORDED_AUTOMATED_RECONCILED','CAPTURED_NAV','ANCHOR_RECONCILED','CAPITAL_SNAPSHOT');
bind('RET_DIETZ RET_MWR EFF_SHARPE EFF_PSR EFF_VOL EFF_SORTINO','CRO_SERVER_V183_RECOMPUTED','CERTIFIED_CONTIGUOUS_NAV_PANEL','RECOMPUTED_RESEARCH','PERFORMANCE_PANEL');
bind('SPY_ADJ_ALPHA TW50_ADJ_ALPHA','CRO_COMMON_ALPHA_V183','COMMON_WEEKLY_ADJUSTED_BENCHMARKS','RECOMPUTED_RESEARCH','COMMON_ALPHA');
bind('XRAY_USD XRAY_PC1','CRO_RISK_RECEIPT_V1','HOLDINGS_EX_CASH','RECEIPTED_PROXY','XRAY');
bind('XRAY_MAPPED XRAY_PAIR','CRO_RISK_RECEIPT_V1','ETF_LOOKTHROUGH','RECEIPTED_PROXY','LOOKTHROUGH');
bind('CRISIS_CORR DOWNSIDE_BETA','CRO_RISK_RECEIPT_V1','CURRENT_WEIGHT_MARKET_PROXY','RECEIPTED_PROXY','CRISIS');
bind('TAIL_HES','CRO_RISK_RECEIPT_V1','HISTORICAL_PROXY','RECEIPTED_PROXY','HISTORICAL_TAIL');
bind('EVT_XI EVT_ES','CRO_RISK_RECEIPT_V1','CURRENT_WEIGHT_EVT_PROXY','RECEIPTED_PROXY','EVT');
bind('LEDG_NET_EXTERNAL LEDG_TRADE_COUNT','LEDGER_EXACT_7D_V1','LEDGER_EXACT_7D','RECOMPUTED_RESEARCH','LEDGER_INTERVAL');
bind('ATTR_NAV_CHANGE ATTR_ACTUAL_PNL ATTR_UNEXPLAINED','NAV_CHANGE_V476_EXACT_7D','RECORDED_NAV_LEGACY_MARKS_7D','REPORT_BOUND_RESEARCH','NAV_BRIDGE');
bind('ATTR_BF_ALLOC ATTR_BF_SELECT ATTR_BF_INTERACTION','BF_CAPTURED_PRICE_7D','CAPTURED_PRICE_BENCHMARK_7D','REPORT_BOUND_RESEARCH','BRINSON');
bind('RISK_APPROVED_TE RISK_APPROVED_IR','ACTIVE_RISK_V43_APPROVED_FULL','APPROVED_ACTIVE_RISK_FULL','REPORT_BOUND_RESEARCH','ACTIVE_RISK');
bind('MON_POLICY_DISTANCE ALOC_BAND_BREACH_COUNT ALOC_LIMIT_BREACH_COUNT ALOC_LIMIT_UNKNOWN_COUNT','POLICY_MONITOR_V44','CAPTURED_POLICY_SCREEN','REPORT_BOUND_RESEARCH','POLICY_SCREEN');
bind('MKT_COMPASS_SCORE MKT_TREND_SCORE MKT_CREDIT_SCORE','MARKET_COMPASS_V3','MARKET_COMPASS_PRE_CAPTURE','DESCRIPTIVE_RESEARCH','MARKET_COMPASS');
bind('ECON_PANEL_ASSETS ECON_BALANCED_WEEKS','ECON_PANEL_COVERAGE','CURRENT_VINTAGE_ECON_PANEL','DESCRIPTIVE_RESEARCH','ECON_COVERAGE');
bind('ECON_TS_RESEARCH_SERIES ECON_VOL_RESEARCH_SERIES','ECON_MODEL_COVERAGE','CURRENT_VINTAGE_MODEL_COUNTS','DESCRIPTIVE_RESEARCH','ECON_MODEL_COVERAGE');
bind('OPT_BOUND_SAMPLE_WEEKS','MC_OPT_INPUT_MATCH','MC_OPT_INPUT_SAMPLE','SOURCE_MATCH_ONLY','OPT_SOURCE');
bind('OPT_REPLAY_CANDIDATE_COUNT','MC_OPT_PENALTY_REPLAY','MC_OPT_13W_CURRENT_VINTAGE','REPLAYED_PROXY','OPT_REPLAY');
bind('OPT_CURRENT_T_ES95','MC_OPT_13W_STUDENT_T_LOSS','MC_OPT_13W_CURRENT_VINTAGE_LOSS','REPLAYED_PROXY','OPT_REPLAY');
bind('OPT_CURRENT_T_MEDIAN','MC_OPT_13W_STUDENT_T_RETURN','MC_OPT_13W_CURRENT_VINTAGE_RETURN','REPLAYED_PROXY','OPT_REPLAY');
bind('AGENT_HUMAN_DECISION_COUNT','HUMAN_DECISION_ASOF','HUMAN_LOG_PRE_CAPTURE','DESCRIPTIVE_RESEARCH','HUMAN_LOG');
bind('AGENT_HUMAN_CF4_COUNT AGENT_HUMAN_CF13_COUNT','ARCHIVED_PROXY_OUTCOME_ASOF','HUMAN_ARCHIVED_PROXY_COUNTS','DESCRIPTIVE_RESEARCH','HUMAN_OUTCOMES');
bind('AGENT_SHADOW_CF4_COUNT AGENT_SHADOW_CF13_COUNT','ARCHIVED_PROXY_OUTCOME_ASOF','SHADOW_ARCHIVED_PROXY_COUNTS','DESCRIPTIVE_RESEARCH','SHADOW_OUTCOMES');
bind('AUDT_OPEN_CASE_COUNT AUDT_RESEARCH_RECONCILED_COUNT','AUDT_CLOSEOUT_V4918','LEGACY_OPEN_RESEARCH_CASES','REPORT_BOUND_RESEARCH','AUDIT_CASES');
bind('AUDT_FINGERPRINT_REVIEW_COUNT','AUDT_CAPTURE_V4917','CAPTURE_FINGERPRINT_REVIEW','REPORT_BOUND_RESEARCH','AUDIT_CAPTURE');
export const SOURCE_CONTRACTS=Object.freeze(contracts);
const exact7=new Set(['LEDGER_EXACT_7D','RECORDED_NAV_LEGACY_MARKS_7D','CAPTURED_PRICE_BENCHMARK_7D']);
function scopeReason(id,p,anchor){
 const c=SOURCE_CONTRACTS[id];
 if(!c||p.source_version!==c.version)return 'PRODUCER_NOT_BOUND';
 if(exact7.has(c.basis)){
  const start=new Date(Date.parse(anchor)-7*86400000).toISOString().slice(0,10);
  if(p.sample_start!==start||p.sample_end!==anchor)return 'INTERVAL_MISMATCH';
 }
 if(c.basis==='CERTIFIED_CONTIGUOUS_NAV_PANEL'||c.basis==='COMMON_WEEKLY_ADJUSTED_BENCHMARKS'){
  if(!day(p.sample_start)||p.sample_end!==anchor||!Number.isSafeInteger(p.sample_weeks)||p.sample_weeks<1||
    Date.parse(p.sample_end)-Date.parse(p.sample_start)!==p.sample_weeks*7*86400000)return 'PANEL_SCOPE_INVALID';
 }
 return null;
}
function govern(rows){
 const map=new Map(rows.map(r=>[r.id,r]));
 const ok=id=>map.get(id)?.status==='CANDIDATE_ONLY';
 const value=id=>map.get(id)?.value;
 const conflicts=[];
 function block(ids,reason){
  const affected=ids.filter(ok);
  if(!affected.length)return;
  conflicts.push(Object.freeze({reason,ids:Object.freeze(affected)}));
  for(const id of affected){const r=map.get(id);map.set(id,Object.freeze({...r,status:'BLOCKED',value:null,source:null,quality:null,reason}));}
 }
 function sameSource(ids){
  const present=ids.filter(ok);
  if(new Set(present.map(id=>map.get(id).source.source_sha256)).size>1)block(present,'DEPENDENT_SOURCE_MISMATCH');
 }
 for(const ids of [
 ['PORT_NAV','PORT_CASH','HOLD_COUNT','HOLD_MAX_WEIGHT'],
 ['RET_DIETZ','RET_MWR','EFF_SHARPE','EFF_PSR','EFF_VOL','EFF_SORTINO'],
 ['SPY_ADJ_ALPHA','TW50_ADJ_ALPHA'],['LEDG_NET_EXTERNAL','LEDG_TRADE_COUNT'],
 ['ATTR_NAV_CHANGE','ATTR_ACTUAL_PNL','ATTR_UNEXPLAINED'],
 ['ATTR_BF_ALLOC','ATTR_BF_SELECT','ATTR_BF_INTERACTION'],
 ['MON_POLICY_DISTANCE','ALOC_BAND_BREACH_COUNT','ALOC_LIMIT_BREACH_COUNT','ALOC_LIMIT_UNKNOWN_COUNT'],
 ['OPT_REPLAY_CANDIDATE_COUNT','OPT_CURRENT_T_ES95','OPT_CURRENT_T_MEDIAN'],
 ['AUDT_OPEN_CASE_COUNT','AUDT_RESEARCH_RECONCILED_COUNT'],
 ['AGENT_HUMAN_CF4_COUNT','AGENT_HUMAN_CF13_COUNT'],['AGENT_SHADOW_CF4_COUNT','AGENT_SHADOW_CF13_COUNT']])sameSource(ids);
 if(ok('PORT_NAV')&&ok('PORT_CASH')&&value('PORT_CASH')>value('PORT_NAV')+.01)block(['PORT_NAV','PORT_CASH','HOLD_COUNT','HOLD_MAX_WEIGHT'],'CAPITAL_IDENTITY_CONFLICT');
 if(ok('HOLD_COUNT')&&ok('HOLD_MAX_WEIGHT')&&value('HOLD_COUNT')===0&&value('HOLD_MAX_WEIGHT')>1e-8)block(['HOLD_COUNT','HOLD_MAX_WEIGHT'],'HOLDING_IDENTITY_CONFLICT');
 const bridge=['ATTR_NAV_CHANGE','ATTR_ACTUAL_PNL','ATTR_UNEXPLAINED'];
 if(bridge.some(ok)){
  if(!['PORT_NAV','LEDG_NET_EXTERNAL',...bridge].every(ok))block(bridge,'DEPENDENCY_UNAVAILABLE');
  else if(Math.abs(value('ATTR_NAV_CHANGE')-value('ATTR_ACTUAL_PNL')-value('LEDG_NET_EXTERNAL'))>.01)block(bridge,'NAV_FLOW_IDENTITY_CONFLICT');
 }
 if(ok('AUDT_RESEARCH_RECONCILED_COUNT')){
  if(!ok('AUDT_OPEN_CASE_COUNT'))block(['AUDT_RESEARCH_RECONCILED_COUNT'],'DEPENDENCY_UNAVAILABLE');
  else if(value('AUDT_RESEARCH_RECONCILED_COUNT')>value('AUDT_OPEN_CASE_COUNT'))block(['AUDT_OPEN_CASE_COUNT','AUDT_RESEARCH_RECONCILED_COUNT'],'AUDIT_COUNT_CONFLICT');
 }
 // Distinct valuation/model bases are never treated as contradictory just because
 // their values differ. Group dependent evidence; do not sum or rank it independently.
 const result=rows.map(r=>map.get(r.id));
 const families=Object.freeze([...new Set(result.filter(r=>r.status==='CANDIDATE_ONLY').map(r=>r.dependency_family))].sort());
 return {rows:result,conflicts:Object.freeze(conflicts),families};
}

// p must describe the exact input snapshot, not the enclosing report alone.
// A caller-supplied digest is a reference, NOT proof of source identity or eligibility.
// Missing provenance and all unregistered metrics fail closed. No promoted facts exist.
export function buildEvidencePreview(registry,provenance,{anchor,now,strict=true}={}){
 if(!day(anchor)||!instant(now)||anchor>now.slice(0,10))throw Error('INVALID_CONTEXT');
 if(!registry||typeof registry!=='object'||Array.isArray(registry))throw Error('INVALID_REGISTRY');
 let rows=Object.entries(METRICS).map(([id,spec])=>{
  const f=own(registry,id)?registry[id]:null;
  const p=provenance&&own(provenance,id)?provenance[id]:null;
  let reason=null;
  if(!f||f.value===null||f.value===undefined)reason='MISSING_FACT';
  else if(f.id!==id||f.unit!==spec.unit||typeof f.value!=='number'||!Number.isFinite(f.value)||f.value<spec.min||f.value>spec.max||(countIds.has(id)&&!Number.isSafeInteger(f.value)))reason='INVALID_FACT';
  else reason=provenanceReason(p,anchor,now)|| (strict?scopeReason(id,p,anchor):null);
  const valid=reason===null,c=SOURCE_CONTRACTS[id];
  return Object.freeze({id,module:spec.module,unit:spec.unit,value:valid?f.value:null,
   status:valid?'CANDIDATE_ONLY':reason==='MISSING_FACT'?'UNAVAILABLE':'BLOCKED',
   reason:reason||'PROMOTION_NOT_IMPLEMENTED',basis:c?.basis??'UNBOUND',quality:valid&&strict?c?.quality??null:null,dependency_family:c?.family??'UNBOUND',source:valid?Object.freeze({as_of:p.as_of,generated_at:p.generated_at,source_version:p.source_version,source_sha256:p.source_sha256,sample_start:p.sample_start??null,sample_end:p.sample_end??null,sample_weeks:p.sample_weeks??null,statistical_n:Number.isSafeInteger(p.statistical_n)&&p.statistical_n>=0&&p.statistical_n<=5200?p.statistical_n:null}):null});
 });
 const governed=strict?govern(rows):{rows,conflicts:Object.freeze([]),families:Object.freeze([])};
 rows=governed.rows;
 const coverage=MODULES.map(module=>{
  const all=rows.filter(r=>r.module===module);
  const candidates=all.filter(r=>r.status==='CANDIDATE_ONLY').length;
  return Object.freeze({module,registered:all.length,candidates,blocked:all.filter(r=>r.status==='BLOCKED').length,unavailable:all.filter(r=>r.status==='UNAVAILABLE').length,status:!all.length?'ADAPTER_PENDING':candidates?'CANDIDATE_ONLY':'NO_CANDIDATE'});
 });
 return Object.freeze({version:VERSION,anchor,generated_at:now,research_only:true,execution_permission:false,rows:Object.freeze(rows),conflicts:governed.conflicts,dependency_families:governed.families,coverage:Object.freeze(coverage),ranking_rows:Object.freeze([])});
}
