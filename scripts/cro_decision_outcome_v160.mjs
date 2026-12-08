// AGENT 1.6.0: prospective observed outcomes only; no trading actions.
export function evaluateCroOutcome({decision,weeklyReturns,horizonWeeks,asOf}) {
 const base={version:'1.6.0',research_only:true,execution_permission:false,causal_attribution:false,status:'UNAVAILABLE',horizon_weeks:horizonWeeks};
 const fail=(reason,extra={})=>({...base,reason,...extra});
 const day=86400000,week=7*day;
 const iso=t=>new Date(t).toISOString().slice(0,10);
 const validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&iso(Date.parse(d))===d;
 const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
 const recorded=stamp(decision?.recorded_at),review=stamp(decision?.review_recorded_at);
 if(recorded===null||review===null||recorded<review||!['NO_ACTION','DEFER','EXECUTION_REPORTED','REVIEW_ONLY'].includes(decision?.decision)||!decision?.review_id)return fail('INVALID_DECISION_PROVENANCE');
 if(![4,13].includes(horizonWeeks)||!validDate(asOf)||!Array.isArray(weeklyReturns))return fail('INVALID_INPUT');
 // Date-only NAVs are Taipei dates. Begin strictly after the decision's local date,
 // even when the decision itself was recorded on Saturday.
 const localDate=Math.floor((recorded+8*3600000)/day)*day;
 const weekday=new Date(localDate).getUTCDay();
 const anchor=localDate+((6-weekday+7)%7||7)*day,end=anchor+horizonWeeks*week;
 const meta={anchor_date:iso(anchor),end_date:iso(end),decision:decision.decision};
 if(Date.parse(asOf)<end)return fail('HORIZON_NOT_MATURED',meta);
 const map=new Map();
 for(const row of weeklyReturns){
  const d=row?.end,v=row?.value;
  if(!validDate(d)||new Date(Date.parse(d)).getUTCDay()!==6||map.has(d)||typeof v!=='number'||!Number.isFinite(v)||v<=-1)return fail('INVALID_WEEKLY_INPUT',meta);
  map.set(d,v);
 }
 const missing=[],values=[];
 for(let i=1;i<=horizonWeeks;i++){const d=iso(anchor+i*week);if(!map.has(d))missing.push(d);else values.push(map.get(d));}
 if(missing.length)return fail('MISSING_EXACT_WEEK', {...meta,missing,observed_weeks:values.length});
 let wealth=1,peak=1,drawdown=0;
 for(const v of values){wealth*=1+v;peak=Math.max(peak,wealth);drawdown=Math.min(drawdown,wealth/peak-1);}
 if(!Number.isFinite(wealth)||!Number.isFinite(drawdown))return fail('NONFINITE_OUTCOME',meta);
 return {...base,...meta,status:'OBSERVED_RESEARCH_ONLY',observed_weeks:values.length,linked_dietz_return_pct:(wealth-1)*100,max_drawdown_weekly_pct:drawdown*100,
   limitations:['Observed actual portfolio path only, not a counterfactual','Modified Dietz linking is not strict TWR','Weekly drawdown can miss intraperiod losses','Decision label is human-reported, not trade verification','No causal economic value or optimizer approval']};
}
