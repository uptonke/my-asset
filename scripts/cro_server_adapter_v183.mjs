// Server CRO adapter: only certified contiguous Saturday NAV and matching alpha cache.
// Missing sources are not converted to zero or substituted with another metric.
import {croRegistry,croFocusCandidates,croRankRules,croCompact,croFixedWeekly,croWeeklyRisk,computePSR,computeMinTrackRecordLength95,validatedXirr,compatibleAlphaCache,croCommonEligible,makeDietz} from './cro_shared_core_v183.mjs';
import {boundRiskPayload} from './cro_bound_risk_v183.mjs';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const roundPct=x=>finite(x)?Number((x*100).toFixed(2)):null;
const date=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(Date.parse(x)).toISOString().slice(0,10)===x;
export function buildServerCRO({history,ledger,fullHistory,fullLedger,alpha,now,rfPct,boundRisk=null}){
 if(!Array.isArray(history)||history.length<2||!Array.isArray(ledger)||!finite(rfPct)||rfPct<=-100||!Number.isFinite(Date.parse(now)))throw Error('INVALID_CERTIFIED_INPUT');
 if(history.some((r,i)=>!date(r.date)||new Date(r.date).getUTCDay()!==6||!finite(r.assets)||r.assets<=0||(i&&Date.parse(r.date)-Date.parse(history[i-1].date)!==604800000)))throw Error('CERTIFIED_CONTIGUOUS_PANEL_REQUIRED');
 if(ledger.some(r=>!date(r.date)||!finite(r.totalCashFlow)||!['deposit','withdraw'].includes(String(r.type).trim().toLowerCase())||(String(r.type).trim().toLowerCase()==='deposit'&&r.totalCashFlow<0)||(String(r.type).trim().toLowerCase()==='withdraw'&&r.totalCashFlow>0)))throw Error('INVALID_EXTERNAL_FLOW');
 const calc=makeDietz(ledger);
 const panel=croFixedWeekly(history,(a,b,ta,tb)=>calc(a.assets,b.assets,ta,tb)?.periodReturn??null);
 if(panel.eligible!==history.length-1)throw Error('CERTIFIED_DIETZ_FAILED');
 const risk=croWeeklyRisk(panel,rfPct/100,computePSR,computeMinTrackRecordLength95);
 const years=(Date.parse(history.at(-1).date)-Date.parse(history[0].date))/86400000/365.25;
 const annual=panel.eligible>=2?roundPct(Math.pow(panel.returns.reduce((acc,r)=>acc*(1+r.value),1),1/years)-1):null;
 const xirr=validatedXirr(history,ledger);
 const mwr=roundPct(xirr.rate);
 const stamp=Date.parse(alpha?.generated_at),age=Date.parse(now)-stamp;
 const alphaSourceOK=compatibleAlphaCache(alpha,fullHistory,fullLedger)&&Number.isFinite(age)&&age>=0&&age<=7*86400000;
 const common=alphaSourceOK?alpha.cro_common_weekly:null;
 const commonOK=croCommonEligible(common,risk.end_dates);
 const payload={report_metadata:{not_an_execution_order:true},return_metrics:{strict_twr_available:false,modified_dietz_return_annualized:annual,money_weighted_return_mwr_xirr_annualized:mwr,common_weekly:commonOK?common:null,weekly_end_dates:risk.end_dates},risk_efficiency:{raw_return_sample_n:panel.eligible,weekly_risk_sample_n:risk.eligible,historical_psr_sample_n:risk.psr_n,historical_psr_benchmark_sharpe:0,historical_psr_min_track_record_95_obs:risk.min,historical_sharpe:risk.sharpe,historical_psr:risk.psr,portfolio_volatility:risk.vol,sortino_ratio:risk.sortino,weekly_inference_status:risk.inference}};
 Object.assign(payload,boundRiskPayload(boundRisk));
 const facts=croRegistry(payload),candidates=croFocusCandidates(facts);
 if(!candidates.length)throw Error('NO_ELIGIBLE_CRO_EVIDENCE');
 return {contract:'CRO_EVIDENCE_SELECTION_V120',rows:croCompact(candidates).rows,rule_focus_ids:croRankRules(facts),ranking_version:'RULE_V3',facts:Object.fromEntries(Object.entries(facts).map(([k,v])=>[k,v.value])),weekly:risk,return_diagnostics:{annualized_dietz_pct:annual,mwr_pct:mwr,mwr_status:xirr.status,mwr_residual:xirr.residual,strict_twr_available:false,sample_days:years*365.25},provenance:{first_nav:history[0].date,last_nav:history.at(-1).date,rf_pct:rfPct,alpha_cache:commonOK?'ELIGIBLE':alphaSourceOK?'SAMPLE_MISMATCH_OR_UNAVAILABLE':'SOURCE_MISMATCH_OR_STALE',alpha_generated_at:alphaSourceOK?alpha.generated_at:null},coverage:{RETURN:'PARTIAL_CERTIFIED_WINDOW',EFFICIENCY:'SHARED_ENGINE',COMMON_WEEKLY_ALPHA:commonOK?'ELIGIBLE':'UNAVAILABLE',XRAY:'UNAVAILABLE_UNBOUND_SOURCE',REBALANCE:'UNAVAILABLE_POLICY_PARITY',CRISIS:'UNAVAILABLE_UNBOUND_SOURCE',TAIL:'UNAVAILABLE_UNBOUND_SOURCE',EVT:'UNAVAILABLE_UNBOUND_SOURCE',...(boundRisk?.coverage||{})},risk_receipts:boundRisk?.receipts||{}};
}
