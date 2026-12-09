// AGENT 1.7.0–1.7.4. Scenario arithmetic, not certified execution or causal inference.
const DAY=86400000,WEEK=7*DAY,iso=t=>new Date(t).toISOString().slice(0,10);
const date=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&iso(Date.parse(x))===x?Date.parse(x):null;
const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const bps=x=>Number.isInteger(x)&&x>=0&&x<=10000;
export const ANCHOR_POLICY='RECORDED_ANCHOR_REBASE_V2';
export const MAX_ANCHOR_DRIFT_BPS=500;
export function scenarioSpec(x){
 if(!x||!Array.isArray(x.assets)||x.assets.length<1||x.assets.length>40||!Number.isInteger(x.cost_bps)||x.cost_bps<0||x.cost_bps>1000||typeof x.rationale!=='string'||!x.rationale.trim()||Array.from(x.rationale).length>2000)return null;
 const modern=Object.hasOwn(x,'anchor_policy')||Object.hasOwn(x,'cash_annual_bps');
 if(modern&&(x.anchor_policy!==ANCHOR_POLICY||!Number.isInteger(x.cash_annual_bps)||x.cash_annual_bps< -1000||x.cash_annual_bps>1000))return null;
 const ids=new Set();let base=0,alt=0;
 for(const a of x.assets){
  if(!a||typeof a.id!=='string'||!/^[A-Z0-9][A-Z0-9._^=-]{0,39}$/.test(a.id)||ids.has(a.id)||!['TWD','USD'].includes(a.currency)||!bps(a.baseline_bps)||!bps(a.alternative_bps)||(!a.baseline_bps&&!a.alternative_bps&&!(modern&&a.id==='CASH_TWD'))||a.id==='CASH_TWD'&&a.currency!=='TWD')return null;
  ids.add(a.id);base+=a.baseline_bps;alt+=a.alternative_bps;
 }
 if(base!==10000||alt!==10000||modern&&!ids.has('CASH_TWD'))return null;
 return {assets:x.assets.map(a=>({id:a.id,currency:a.currency,baseline_bps:a.baseline_bps,alternative_bps:a.alternative_bps})).sort((a,b)=>a.id.localeCompare(b.id,'en')),cost_bps:x.cost_bps,rationale:x.rationale.trim(),...(modern?{anchor_policy:ANCHOR_POLICY,cash_annual_bps:x.cash_annual_bps}:{})};
}
export function scenarioWindow(registeredAt,horizon){
 const t=stamp(registeredAt);
 if(t===null||![4,13].includes(horizon))return null;
 const local=Math.floor((t+8*3600000)/DAY)*DAY;
 const anchor=local+((6-new Date(local).getUTCDay()+7)%7||7)*DAY;
 return {anchor_date:iso(anchor),end_date:iso(anchor+horizon*WEEK)};
}
// AI shadow registrations have their own immutable registration time; no human decision fabricated.
export function validRegistryTime(row){
 const t=stamp(row?.registered_at);
 if(t===null)return false;
 if(row?.source_kind==='AI_SHADOW')return row.decision_recorded_at===undefined&&typeof row.run_id==='string'&&/^[0-9a-f-]{36}$/i.test(row.run_id);
 const decision=stamp(row?.decision_recorded_at);return decision!==null&&t>=decision;
}
export function scenarioStatus(row,asOf){
 const s=scenarioSpec(row?.spec),t=stamp(row?.registered_at),decision=stamp(row?.decision_recorded_at);
 if(!s||t===null||decision===null||t<decision||date(asOf)===null)return {status:'UNAVAILABLE',reason:'INVALID_REGISTRY'};
 return {status:'REGISTERED_RESEARCH_ONLY',horizons:[4,13].map(h=>{const w=scenarioWindow(row.registered_at,h);return {horizon_weeks:h,...w,status:asOf<w.end_date?'PENDING':'UNAVAILABLE',reason:asOf<w.end_date?'HORIZON_NOT_MATURED':'MARKET_VINTAGE_ADAPTER_NOT_CONNECTED'};})};
}
// Initial capital normalized to 1. Alternative targets are POST-cost weights.
// Solve self-financing wealth v = 1 - rate * sum(abs(v*target_i-base_i)), excluding cash.
export function initialRebalance(spec,baselineWeights){
 const s=scenarioSpec(spec);if(!s)return null;
 const modern=s.anchor_policy===ANCHOR_POLICY;
 const baseline=modern?baselineWeights:s.assets.map(a=>({id:a.id,weight:a.baseline_bps/10000}));
 if(!modern&&baselineWeights!==undefined||!Array.isArray(baseline)||baseline.length!==s.assets.length||
  baseline.some((b,i)=>b?.id!==s.assets[i].id||!finite(b.weight)||b.weight<0||b.weight>1)||
  Math.abs(baseline.reduce((n,b)=>n+b.weight,0)-1)>1e-10)return null;
 if(modern&&(baseline.some((b,i)=>b.id!=='CASH_TWD'&&((b.weight>0)!==(s.assets[i].baseline_bps>0)))||
  .5*baseline.reduce((n,b,i)=>n+Math.abs(b.weight-s.assets[i].baseline_bps/10000),0)*10000>MAX_ANCHOR_DRIFT_BPS+1e-8))return null;
 const cost=v=>s.cost_bps/10000*s.assets.reduce((sum,a,i)=>sum+(a.id==='CASH_TWD'?0:Math.abs(v*a.alternative_bps/10000-baseline[i].weight)),0);
 let lo=0,hi=1;
 for(let i=0;i<80;i++){const mid=(lo+hi)/2;if(mid+cost(mid)>1)hi=mid;else lo=mid;}
 const v=(lo+hi)/2,c=cost(v);
 if(!(v>0)||Math.abs(v+c-1)>1e-10)return null;
 return {wealth:v,cost_fraction:c,one_way_turnover_pre_cost:.5*s.assets.reduce((n,a,i)=>n+Math.abs(a.alternative_bps/10000-baseline[i].weight),0),baseline};
}
// Pure evaluator accepts explicitly classified SYNTHETIC or UNVERIFIED_PROXY inputs only.
// Caller must supply exact contiguous local total return and USD/TWD FX returns.
// No production adapter, inferred prices, zero-cost defaults, or certified baseline.
export function evaluateScenario({registry,weeklyRows,asOf,horizonWeeks,inputClass,baselineWeights}){
 const base={version:'1.7.4',research_only:true,execution_permission:false,causal_attribution:false,actual_baseline_certified:false,input_class:inputClass,status:'UNAVAILABLE',horizon_weeks:horizonWeeks};
 const fail=(reason,extra={})=>({...base,...extra,reason});
 if(!['SYNTHETIC','UNVERIFIED_PROXY'].includes(inputClass))return fail('SOURCE_NOT_CLASSIFIED');
 const s=scenarioSpec(registry?.spec);
 const w=scenarioWindow(registry?.registered_at,horizonWeeks);
 if(!s||!validRegistryTime(registry)||!w||date(asOf)===null)return fail('INVALID_REGISTRY');
 if(asOf<w.end_date)return fail('HORIZON_NOT_MATURED',w);
 if(!Array.isArray(weeklyRows))return fail('MISSING_MARKET_PANEL',w);
 const assets=new Map(s.assets.map(a=>[a.id,a])),byKey=new Map();
 for(const row of weeklyRows){
  const t=date(row?.end),a=assets.get(row?.id);
  if(!a||t===null||new Date(t).getUTCDay()!==6||!finite(row.local_total_return)||row.local_total_return<=-1||!finite(row.fx_return)||row.fx_return<=-1||a.currency==='TWD'&&row.fx_return!==0)return fail('INVALID_MARKET_ROW',w);
  const k=row.end+'|'+row.id;
  if(byKey.has(k))return fail('DUPLICATE_MARKET_ROW',w);
  byKey.set(k,(1+row.local_total_return)*(1+row.fx_return));
 }
 const init=initialRebalance(s,baselineWeights);if(!init)return fail('INVALID_COST_SOLVE',w);
 let b=init.baseline.map(x=>x.weight),a=s.assets.map(a=>init.wealth*a.alternative_bps/10000);
 let bp=1,ap=1,bdd=0,add=init.wealth-1,baselineWealth=1,alternativeWealth=init.wealth;
 for(let i=1;i<=horizonWeeks;i++){
  const end=iso(date(w.anchor_date)+i*WEEK);
  for(let j=0;j<s.assets.length;j++){
   const id=s.assets[j].id,g=byKey.get(end+'|'+id);
   if(g===undefined)return fail('MISSING_EXACT_ASSET_WEEK',{...w,missing:{end,id}});
   b[j]*=g;a[j]*=g;
  }
  baselineWealth=b.reduce((x,y)=>x+y,0);alternativeWealth=a.reduce((x,y)=>x+y,0);
  if(!finite(baselineWealth)||!finite(alternativeWealth)||baselineWealth<=0||alternativeWealth<=0)return fail('INVALID_WEALTH',w);
  bp=Math.max(bp,baselineWealth);ap=Math.max(ap,alternativeWealth);
  bdd=Math.min(bdd,baselineWealth/bp-1);add=Math.min(add,alternativeWealth/ap-1);
 }
 return {...base,...w,status:'SCENARIO_RESEARCH_ONLY',baseline_return_pct:(baselineWealth-1)*100,alternative_return_pct:(alternativeWealth-1)*100,incremental_return_pp:(alternativeWealth-baselineWealth)*100,baseline_weekly_drawdown_pct:bdd*100,alternative_weekly_drawdown_pct:add*100,assumed_initial_cost_pct:init.cost_fraction*100,one_way_turnover_pct:init.one_way_turnover_pre_cost*100,limitations:[s.anchor_policy===ANCHOR_POLICY?'Recorded anchor weights used under predeclared rebasing policy; not broker certified':'Both allocations hypothetical and user-declared, baseline not actual holdings','One rebalance at anchor then buy-and-hold total-return sleeves; no external flows','Cost assumption not verified fees, taxes or slippage','Local total return and FX inputs not certified; no causal economic value or model promotion']};
}
