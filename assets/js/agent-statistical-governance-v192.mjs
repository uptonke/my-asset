// Research ranking eligibility, not confidence intervals or trading permission.
// Floors are explicit engineering policy, not empirical significance.
export const POLICY='CRO_STATISTICAL_GOVERNANCE_V192';
const weekly=(min,annualized=false)=>Object.freeze({min,annualized});
const context=Object.freeze({min:null,annualized:false});
export const STAT_RULES=Object.freeze({
 RET_DIETZ:weekly(52,true),RET_MWR:weekly(52,true),
 EFF_SHARPE:weekly(52,true),EFF_SORTINO:weekly(52,true),EFF_PSR:weekly(52),
 EFF_VOL:weekly(26,true),SPY_ADJ_ALPHA:weekly(52),TW50_ADJ_ALPHA:weekly(52),
 RISK_APPROVED_TE:weekly(26,true),RISK_APPROVED_IR:weekly(52,true),
 XRAY_PC1:context,CRISIS_CORR:context,DOWNSIDE_BETA:context,TAIL_HES:context,EVT_XI:context,EVT_ES:context
});
const own=(o,k)=>Object.hasOwn(o,k);
const finite=x=>typeof x==='number'&&Number.isFinite(x);
export function statisticalEligibility(row){
 if(!row||!own(STAT_RULES,row.id))return null;
 const rule=STAT_RULES[row.id];
 const n=row.source?.statistical_n;
 const count=Number.isSafeInteger(n)&&n>=0&&n<=5200?n:null;
 const reason=rule.min===null?'SAMPLE_BASIS_NOT_GOVERNED':count===null?'SAMPLE_COUNT_UNVERIFIED':count<rule.min?(rule.annualized&&row.id.startsWith('RET_')?'SHORT_ANNUALIZATION':'INSUFFICIENT_SAMPLE'):'MINIMUM_MET';
 const eligible=reason==='MINIMUM_MET';
 return {id:row.id,sample_count:count,minimum:rule.min,status:eligible?'ELIGIBLE_RESEARCH':'DIAGNOSTIC_ONLY',
  reason,annualized:rule.annualized,uncertainty:eligible?'NOT_ESTIMATED':'INSUFFICIENT_OR_UNVERIFIED',value:row.value,unit:row.unit};
}
export const statisticallyEligible=row=>{const s=statisticalEligibility(row);return !s||s.status==='ELIGIBLE_RESEARCH';};
export function statisticalGovernance(preview,legacyFocus,priorFocus,newFocus){
 const rows=preview.rows.filter(r=>r.status==='CANDIDATE_ONLY'&&finite(r.value)&&own(STAT_RULES,r.id)).map(statisticalEligibility);
 return {version:POLICY,rows,legacy_focus_eligible:legacyFocus.filter(id=>!own(STAT_RULES,id)||rows.some(r=>r.id===id&&r.status==='ELIGIBLE_RESEARCH')),
  prior_review_focus:priorFocus.slice(),governed_review_focus:newFocus.slice()};
}
// Historical v191 receipts remain valid, but a new policy receipt must match
// known rules, counts, reason and focus eligibility. No invented CI or p-value.
export function validateGovernance(g,review){
 if(!g||g.version!==POLICY||!Array.isArray(g.rows)||g.rows.length>Object.keys(STAT_RULES).length||
  !Array.isArray(g.legacy_focus_eligible)||!Array.isArray(g.prior_review_focus)||!Array.isArray(g.governed_review_focus))return false;
 const ids=new Set(),blocked=new Set();
 for(const r of g.rows){
  if(!r||!own(STAT_RULES,r.id)||ids.has(r.id)||!finite(r.value)||!['','%'].includes(r.unit)||
   !(r.sample_count===null||Number.isSafeInteger(r.sample_count)&&r.sample_count>=0&&r.sample_count<=5200))return false;
  const e=statisticalEligibility({id:r.id,value:r.value,unit:r.unit,source:{statistical_n:r.sample_count}});
  if(Object.keys(r).length!==Object.keys(e).length||Object.keys(e).some(k=>r[k]!==e[k]))return false;
  ids.add(r.id);if(r.status!=='ELIGIBLE_RESEARCH')blocked.add(r.id);
 }
 const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const focusOk=id=>!own(STAT_RULES,id)||ids.has(id)&&!blocked.has(id);
 return g.prior_review_focus.length<=3&&new Set(g.prior_review_focus).size===g.prior_review_focus.length&&g.prior_review_focus.every(id=>typeof id==='string'&&/^[A-Z0-9_]{1,60}$/.test(id))&&
 equal(g.legacy_focus_eligible,review.legacy_focus.filter(focusOk))&&equal(g.governed_review_focus,review.review_focus)&&review.review_focus.every(focusOk);
}
