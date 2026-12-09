import {scenarioSpec} from '../../scripts/cro_counterfactual_v174.mjs';
const good=x=>typeof x==='number'&&Number.isFinite(x);
const bp=x=>good(x)&&x>=0&&x<=100&&Math.abs(x*100-Math.round(x*100))<1e-7?Math.round(x*100):null;
export function percentSpec(draft){
 if(!Array.isArray(draft?.assets))return null;
 const assets=draft.assets.map(a=>({id:typeof a.id==='string'?a.id.trim().toUpperCase():'',currency:a.currency,baseline_bps:bp(a.baseline_pct),alternative_bps:bp(a.alternative_pct)}));
 const modern=Object.hasOwn(draft,'cash_annual_pct');
 const cash=modern&&good(draft.cash_annual_pct)&&Math.abs(draft.cash_annual_pct*100-Math.round(draft.cash_annual_pct*100))<1e-7?Math.round(draft.cash_annual_pct*100):null;
 return scenarioSpec({assets,cost_bps:draft.cost_bps,rationale:draft.rationale,...(modern?{anchor_policy:'RECORDED_ANCHOR_REBASE_V2',cash_annual_bps:cash}:{})});
}
// Largest-remainder allocation, exact 10,000 bps, deterministic ties.
// Never suppress negative cash, missing holdings, or weight reconciliation failures.
export function importWeights(rows,cash,nav){
 if(!Array.isArray(rows)||!good(cash)||cash<0||!good(nav)||nav<=0)return null;
 const ids=new Set(),values=[];
 for(const a of rows){
  if(typeof a?.id!=='string'||!/^[A-Z0-9][A-Z0-9._^=-]{0,39}$/.test(a.id)||a.id==='CASH_TWD'||ids.has(a.id)||!['USD','TWD'].includes(a.currency)||!good(a.value)||a.value<=0)return null;
  ids.add(a.id);values.push({...a});
 }
 if(cash>0)values.push({id:'CASH_TWD',currency:'TWD',value:cash});
 if(values.length<1||values.length>40||Math.abs(values.reduce((n,a)=>n+a.value,0)-nav)>0.01)return null;
 const scaled=values.map(a=>{const exact=a.value/nav*10000;return {...a,n:Math.floor(exact),rem:exact-Math.floor(exact)};});
 const gap=10000-scaled.reduce((n,a)=>n+a.n,0);if(gap<0||gap>scaled.length)return null;
 scaled.sort((a,b)=>b.rem-a.rem||a.id.localeCompare(b.id,'en'));
 for(let i=0;i<gap;i++)scaled[i].n++;
 // Fail rather than silently drop sub-basis-point positions.
 if(scaled.some(a=>a.n===0))return null;
 return scaled.sort((a,b)=>a.id.localeCompare(b.id,'en')).map(a=>({id:a.id,currency:a.currency,baseline_pct:a.n/100,alternative_pct:a.n/100}));
}
