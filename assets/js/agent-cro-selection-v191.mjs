// Versioned offline provider contract. No provider route, key, prompt from a user,
// financial conclusion, trade authority or new Gemini call is exposed here.
import {VERSION as REVIEW_VERSION,REVIEW} from './agent-cro-review-v191.mjs';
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
 const rows=comparison.review.filter(x=>x.priority>0).map(x=>row(x.id,x.group,x.lane,x.priority));
 comparison.legacy_focus.forEach((id,i)=>{
  if(matching(id)&&!rows.some(r=>r.id===id))rows.push(row(id,'LEGACY_'+old.get(id)[1],'LEGACY_MATCH',50-i));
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
 return {contract:CONTRACT,provider_permission:false,execution_permission:false,rows,rule_focus:focus,schema,legacy_details:details(comparison.legacy_focus),review_details:details(focus)};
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
