// Versioned offline provider contract. No provider route, key, prompt from a user,
// financial conclusion, trade authority or new Gemini call is exposed here.
import {VERSION as REVIEW_VERSION,REVIEW} from './agent-cro-review-v191.mjs';
import {statisticallyEligible,validateGovernance,STAT_RULES} from './agent-statistical-governance-v192.mjs';
import {validateNavSampleAudit} from './agent-nav-sample-audit-v193.mjs';
import {validateNavResearchLanes} from './agent-nav-research-lanes-v194.mjs';
import {validateCashReconciliation} from './agent-cash-reconciliation-v195.mjs';
import {validateNavRemediation} from './agent-nav-remediation-v196.mjs';
import {validateUncertainty} from './agent-stat-uncertainty-v197.mjs';
import {validateDecisionQuality} from './agent-decision-quality-v198.mjs';
import {validateProspective} from './agent-prospective-v199.mjs';
import {validateAutonomousGuard} from './agent-autonomous-guard-v1910.mjs';
export const CONTRACT='CRO_REVIEW_SELECTION_V191';
const labels=Object.freeze({
 RET_DIETZ:'年化 Modified Dietz 報酬',RET_MWR:'年化 MWR／XIRR',SPY_ADJ_ALPHA:'SPY 含息代理 Jensen Alpha',TW50_ADJ_ALPHA:'0050 含息代理 Jensen Alpha',
 SPY_ALPHA:'SPY Jensen Alpha',TWII_ALPHA:'台股指數 Jensen Alpha',RET_SPREAD:'基準 Alpha 差異',
 EFF_PSR:'機率 Sharpe 比率',EFF_VOL:'年化波動率',EFF_SHARPE:'歷史 Sharpe',EFF_SORTINO:'Sortino',
 XRAY_USD:'美元曝險',XRAY_PC1:'第一主成分解釋比例',XRAY_MAPPED:'ETF 底層股票映射',XRAY_PAIR:'ETF 成分重疊',
 REB_TRIM:'減碼候選數',REB_ADD:'加碼候選數',REB_BLOCK:'受限制加碼數',REB_TOTAL_TRIM:'計畫減碼權重',
 CRISIS_CORR:'危機相關性',DOWNSIDE_BETA:'下檔 Beta',TAIL_HES:'現有權重歷史代理 ES95',TAIL_JES:'跳躍壓力 ES95',TAIL_PROB:'低於門檻的模擬機率',EVT_XI:'單日 EVT 尾部形狀',EVT_ES:'單日 EVT ES95',
 ALOC_LIMIT_BREACH_COUNT:'風險限制超限數',ALOC_LIMIT_UNKNOWN_COUNT:'未確認限制數',ALOC_BAND_BREACH_COUNT:'配置區間偏離數',
 AUDT_FINGERPRINT_REVIEW_COUNT:'來源指紋待審數',AUDT_OPEN_CASE_COUNT:'未結稽核案件數',AUDT_RESEARCH_RECONCILED_COUNT:'研究調節但未結案件數',
 MON_POLICY_DISTANCE:'配置政策偏離',HOLD_MAX_WEIGHT:'最大持倉占 NAV',PORT_NAV:'淨資產',PORT_CASH:'現金',
 ATTR_UNEXPLAINED:'NAV 未解釋殘差',RISK_APPROVED_TE:'核准基準年化追蹤誤差',RISK_APPROVED_IR:'核准基準資訊比率',
 OPT_CURRENT_T_ES95:'現有投組 13 週 Student-t ES95（損失）',OPT_CURRENT_T_MEDIAN:'現有投組 13 週 Student-t 報酬中位數',OPT_BOUND_SAMPLE_WEEKS:'最佳化樣本週數',OPT_REPLAY_CANDIDATE_COUNT:'重播候選數'
});
export const label=id=>labels[id]??id;
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join(',')===keys.slice().sort().join(',');
export function buildSelectionPreview(preview,legacy,comparison){
 if(comparison?.version!==REVIEW_VERSION||comparison.provider_permission!==false||comparison.execution_permission!==false||preview?.execution_permission!==false)throw Error('SELECTION_INPUT');
 const map=new Map(preview.rows.map(r=>[r.id,r])),old=new Map(legacy.rows.map(r=>[r[0],r]));
 const matching=id=>{
  const r=map.get(id),o=old.get(id);
  return r?.status==='CANDIDATE_ONLY'&&finite(r.value)&&o&&r.value===o[3]&&r.unit===o[4];
 };
 const row=(id,group,lane,priority)=>{
  const r=map.get(id);
  if(!Object.hasOwn(labels,id)||r?.status!=='CANDIDATE_ONLY'||!finite(r.value)||!r.source||!r.quality)throw Error('SELECTION_FACT');
  return {id,label:label(id),group,lane,priority,family:r.dependency_family,value:r.value,unit:r.unit,basis:r.basis,quality:r.quality,sample_weeks:r.source.sample_weeks??null};
 };
 if(!validateGovernance(comparison.statistical_governance,comparison))throw Error('STATISTICAL_GOVERNANCE');
 const rows=comparison.review.filter(x=>x.priority>0&&statisticallyEligible(map.get(x.id))).map(x=>row(x.id,x.group,x.lane,x.priority));
 comparison.legacy_focus.forEach((id,i)=>{
  if(matching(id)&&statisticallyEligible(map.get(id))&&!rows.some(r=>r.id===id))rows.push(row(id,'LEGACY_'+old.get(id)[1],'LEGACY_MATCH',50-i));
 });
 rows.sort((a,b)=>b.priority-a.priority||(a.id<b.id?-1:a.id>b.id?1:0));
 const focus=[],groups=new Set(),families=new Set();
 for(const r of rows){
  if(groups.has(r.group)||families.has(r.family))continue;
  groups.add(r.group);families.add(r.family);focus.push(r.id);
  if(focus.length===3)break;
 }
 if(JSON.stringify(focus)!==JSON.stringify(comparison.review_focus))throw Error('RULE_PARITY');
 // Provider may choose only from the eligible set, not descriptive context or new numbers.
 const schema=rows.length?{type:'OBJECT',properties:{contract:{type:'STRING',enum:[CONTRACT]},focus_ids:{type:'ARRAY',items:{type:'STRING',enum:rows.map(r=>r.id)},minItems:focus.length,maxItems:focus.length}},required:['contract','focus_ids']}:null;
 const details=ids=>ids.map(id=>{
  const r=map.get(id),o=old.get(id);
  if(r?.status==='CANDIDATE_ONLY'&&finite(r.value)&&(!o||matching(id)))return {id,value:r.value,unit:r.unit,basis:r.basis,quality:r.quality,sample_weeks:r.source.sample_weeks??null};
  if(o&&finite(o[3]))return {id,value:o[3],unit:o[4],basis:'LEGACY_ONLY',quality:'LEGACY_ONLY',sample_weeks:null};
  throw Error('DETAIL_FACT');
 });
 return {contract:CONTRACT,provider_permission:false,execution_permission:false,rows,rule_focus:focus,schema,statistical_governance:comparison.statistical_governance,legacy_details:details(comparison.legacy_focus),review_details:details(focus)};
}
export function validateSelection(text,selection){
 if(!selection?.schema||selection.provider_permission!==false||selection.execution_permission!==false)return null;
 let x;try{x=JSON.parse(text)}catch{return null}
 if(!exact(x,['contract','focus_ids'])||x.contract!==CONTRACT||!Array.isArray(x.focus_ids)||x.focus_ids.length!==selection.rule_focus.length)return null;
 const byId=new Map(selection.rows.map(r=>[r.id,r])),ids=new Set(),groups=new Set(),families=new Set();
 for(const id of x.focus_ids){
  const r=byId.get(id);
  if(!r||ids.has(id)||groups.has(r.group)||families.has(r.family))return null;
  ids.add(id);groups.add(r.group);families.add(r.family);
 }
 return Object.freeze(x.focus_ids.slice());
}

const basisLabels=Object.freeze({
 CAPTURED_NAV:'已核證 NAV 錨點',CERTIFIED_CONTIGUOUS_NAV_PANEL:'連續核證實際 NAV 面板',
 COMMON_WEEKLY_ADJUSTED_BENCHMARKS:'共同週含息代理基準',HOLDINGS_EX_CASH:'不含現金的持倉曝險',ETF_LOOKTHROUGH:'ETF 穿透代理',
 CURRENT_WEIGHT_MARKET_PROXY:'現有權重市場代理',HISTORICAL_PROXY:'歷史報酬代理',CURRENT_WEIGHT_EVT_PROXY:'現有權重 EVT 代理',
 CAPTURED_POLICY_SCREEN:'已保存政策研究檢查；非正式合規結論',LEGACY_OPEN_RESEARCH_CASES:'歷史未結稽核案件；研究調節不等於結案',
 CAPTURE_FINGERPRINT_REVIEW:'估值快照指紋診斷；待審不等於已確認錯誤',
 APPROVED_ACTIVE_RISK_FULL:'核准基準研究全樣本；非正式績效歸因',
 MC_OPT_13W_CURRENT_VINTAGE_LOSS:'13 週當前資料版本、Student-t 模擬損失代理；非實際報酬或交易訊號',
 LEGACY_ONLY:'原 CRO 證據；新版來源尚未核對'
});
const qualityLabels=Object.freeze({ANCHOR_RECONCILED:'錨點核對',RECOMPUTED_RESEARCH:'重算研究',RECEIPTED_PROXY:'已綁定代理',REPORT_BOUND_RESEARCH:'報告綁定研究',REPLAYED_PROXY:'已重播代理',LEGACY_ONLY:'舊版限定'});
const ordered=x=>Array.isArray(x)?x.map(ordered):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,ordered(x[k])])):x;
const equal=(a,b)=>JSON.stringify(ordered(a))===JSON.stringify(ordered(b));
export function decorateReceipt(record){
 if(!record)return null;
 const base=record.health||{},d=record.research_detail_v191;
 let h=base,status=d==null?'LEGACY':'INVALID',selection=null;
 if(record.mode==='DRY_RUN'&&d?.version==='CRO_RESEARCH_DETAIL_V1918'&&d.nav_date===base.nav_date&&d.health?.nav_date===base.nav_date&&
    equal(d.health.cross_module_preview,base.cross_module_preview)&&equal(d.health.cro_review_preview,base.cro_review_preview)&&
    d.selection?.contract===CONTRACT&&d.selection.provider_permission===false&&d.selection.execution_permission===false){
  const review=base.cro_review_preview,s=d.selection;
  const valid=(rows,ids)=>Array.isArray(rows)&&Array.isArray(ids)&&rows.length===ids.length&&rows.length<=3&&rows.every((r,i)=>r?.id===ids[i]&&Object.hasOwn(labels,r.id)&&finite(r.value)&&['','%','pp','TWD'].includes(r.unit)&&Object.hasOwn(basisLabels,r.basis)&&Object.hasOwn(qualityLabels,r.quality)&&(r.sample_weeks===null||Number.isSafeInteger(r.sample_weeks)&&r.sample_weeks>0));
  if(review&&(s.statistical_governance==null||validateGovernance(s.statistical_governance,review))&&valid(s.legacy_details,review.legacy_focus)&&valid(s.review_details,review.review_focus)&&Number.isSafeInteger(s.eligible_count)&&s.eligible_count>=review.focus_count&&s.eligible_count<=62){
   status='VERIFIED';h=d.health;selection=s;
   if(h.nav_sample_audit&&!validateNavSampleAudit(h.nav_sample_audit,h,s)){
    h={...h,nav_sample_audit_error:'AUDIT_BLOCKED'};delete h.nav_sample_audit;
   }
   if(h.nav_research_lanes&&!validateNavResearchLanes(h.nav_research_lanes,h.nav_sample_audit,s)){
    h={...h,nav_research_lanes_error:'LANES_BLOCKED'};delete h.nav_research_lanes;
   }
   if(h.cash_reconciliation&&!validateCashReconciliation(h.cash_reconciliation,h.nav_research_lanes)){
    h={...h,cash_reconciliation_error:'CASH_RESEARCH_BLOCKED',cash_reconciliation_reason:'RECEIPT_VALIDATION_FAILED'};delete h.cash_reconciliation;
   }
   if(h.nav_remediation&&!validateNavRemediation(h.nav_remediation,h.nav_research_lanes,h.cash_reconciliation)){
    h={...h,nav_remediation_error:'REMEDIATION_BLOCKED',nav_remediation_reason:'RECEIPT_VALIDATION_FAILED'};delete h.nav_remediation;
   }
   const quality=record.decision_quality_v198;
   if(quality!=null){
    if(record.lane==='SHADOW'&&record.status==='PASS'&&validateDecisionQuality(quality,{...d,health:h},record))h={...h,decision_quality:quality};
    else h={...h,decision_quality_error:'RECEIPT_VALIDATION_FAILED'};
   }
   const prospective=record.prospective_v199;
   if(prospective!=null){
    if(record.lane==='SHADOW'&&record.status==='PASS'&&validateProspective(prospective,h.decision_quality,{...d,health:h},record))h={...h,prospective:prospective};
    else h={...h,prospective_error:'RECEIPT_VALIDATION_FAILED'};
   }
   const uncertainty=record.stat_uncertainty_v197;
   if(uncertainty!=null){
    if(record.lane==='SHADOW'&&record.status==='PASS'&&validateUncertainty(uncertainty,{...d,health:h},record))
     h={...h,stat_uncertainty:uncertainty};
    else h={...h,stat_uncertainty_error:'RECEIPT_VALIDATION_FAILED'};
   }
  }
 }
 const details=(ids,rows)=>Array.isArray(ids)?ids.map(id=>{
  const r=rows?.find(x=>x.id===id);
  return {id,label:label(id),value:r?.value??null,unit:r?.unit??'',basis:r?basisLabels[r.basis]:null,quality:r?qualityLabels[r.quality]:null,sample_weeks:r?.sample_weeks??null};
 }):[];
 const guard=record.autonomous_guard_v1910;
 const guard_display=guard==null?null:validateAutonomousGuard(guard,record,h,status)?guard:{status:'RECEIPT_VALIDATION_FAILED'};
 return {...record,health:h,detail_status:status,guard_display,summary_compaction:base.health_compaction??null,
  review_display:{legacy:details(h.cro_review_preview?.legacy_focus,selection?.legacy_details),
    review:details(h.cro_review_preview?.review_focus,selection?.review_details),eligible_count:selection?.eligible_count??null,
    statistical_governance:selection?.statistical_governance?{...selection.statistical_governance,rows:selection.statistical_governance.rows.map(r=>({...r,label:label(r.id)}))}:null}};
}
