// AGENT 1.9.0a: offline evidence foundation. No inference, execution or promotion.
export const VERSION='AGENT_EVIDENCE_V190EF';
export const MODULES=Object.freeze(['PORT','HOLD','MON','LEDG','PERF','ATTR','RISK','RCTL','MKT','ECON','OPT','AGENT','ALOC','AUDT']);
// A metric has one canonical owner. Shared inputs do not imply full module coverage.
// Only metrics explicitly present in the existing CRO registry are adapted in this slice.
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
// p must describe the exact input snapshot, not the enclosing report alone.
// A caller-supplied digest is a reference, NOT proof of source identity or eligibility.
// Missing provenance and all unregistered metrics fail closed. No promoted facts exist.
export function buildEvidencePreview(registry,provenance,{anchor,now}={}){
 if(!day(anchor)||!instant(now)||anchor>now.slice(0,10))throw Error('INVALID_CONTEXT');
 if(!registry||typeof registry!=='object'||Array.isArray(registry))throw Error('INVALID_REGISTRY');
 const rows=Object.entries(METRICS).map(([id,spec])=>{
  const f=own(registry,id)?registry[id]:null;
  const p=provenance&&own(provenance,id)?provenance[id]:null;
  let reason=null;
  if(!f||f.value===null||f.value===undefined)reason='MISSING_FACT';
  else if(f.id!==id||f.unit!==spec.unit||typeof f.value!=='number'||!Number.isFinite(f.value)||f.value<spec.min||f.value>spec.max||(countIds.has(id)&&!Number.isSafeInteger(f.value)))reason='INVALID_FACT';
  else reason=provenanceReason(p,anchor,now);
  const valid=reason===null;
  return Object.freeze({id,module:spec.module,unit:spec.unit,value:valid?f.value:null,
   status:valid?'CANDIDATE_ONLY':reason==='MISSING_FACT'?'UNAVAILABLE':'BLOCKED',
   reason:reason||'PROMOTION_NOT_IMPLEMENTED',source:valid?Object.freeze({as_of:p.as_of,generated_at:p.generated_at,source_version:p.source_version,source_sha256:p.source_sha256}):null});
 });
 const coverage=MODULES.map(module=>{
  const all=rows.filter(r=>r.module===module);
  const candidates=all.filter(r=>r.status==='CANDIDATE_ONLY').length;
  return Object.freeze({module,registered:all.length,candidates,blocked:all.filter(r=>r.status==='BLOCKED').length,unavailable:all.filter(r=>r.status==='UNAVAILABLE').length,status:!all.length?'ADAPTER_PENDING':candidates?'CANDIDATE_ONLY':'NO_CANDIDATE'});
 });
 return Object.freeze({version:VERSION,anchor,generated_at:now,research_only:true,execution_permission:false,rows:Object.freeze(rows),coverage:Object.freeze(coverage),ranking_rows:Object.freeze([])});
}
