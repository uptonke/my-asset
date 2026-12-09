// Service-side only. Read first archived vintage per completed week, never pick a better-performing vintage.
import {createHash} from 'node:crypto';
import {scenarioSpec,scenarioWindow,evaluateScenario,ANCHOR_POLICY,MAX_ANCHOR_DRIFT_BPS} from './cro_counterfactual_v174.mjs';
const DAY=86400000,WEEK=7*DAY,iso=t=>new Date(t).toISOString().slice(0,10);
const date=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&iso(Date.parse(x))===x?Date.parse(x):null;
const stamp=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
const pos=x=>typeof x==='number'&&Number.isFinite(x)&&x>0;
const near=(x,y)=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x-y)<=1e-9*Math.max(1,Math.abs(y));
const dayStart=d=>date(d)-8*3600000;
const hash=x=>createHash('sha256').update(x,'utf8').digest('hex');
const COLUMNS=['asset_id','timestamp','raw_price','adjusted_price','fx_rate','price_date','fx_date','local_price_return','twd_price_return','local_total_return_proxy','twd_total_return_proxy','momentum_1m','momentum_3m','momentum_6m','momentum_12m','realized_vol_annual_26w','max_drawdown_52w','market_beta_52w','quality'];
export function vintageWindow(end){const t=dayStart(end);return {from:new Date(t+DAY).toISOString(),until:new Date(t+8*DAY).toISOString()};}
export function firstVintage(records,end){
 const w=vintageWindow(end),from=stamp(w.from),until=stamp(w.until);
 return records.filter(r=>stamp(r.recorded_at)!==null&&stamp(r.recorded_at)>=from&&stamp(r.recorded_at)<until).sort((a,b)=>stamp(a.recorded_at)-stamp(b.recorded_at)||String(a.vintage_week).localeCompare(String(b.vintage_week)))[0]||null;
}
function loadVintage(r,end){
 const from=stamp(vintageWindow(end).from),observed=stamp(r?.observed_at),recorded=stamp(r?.recorded_at);
 if(!r||observed===null||recorded===null||observed<from||observed>recorded||typeof r.payload!=='string'||hash(r.payload)!==r.payload_sha256)throw Error('VINTAGE_INTEGRITY');
 let p;try{p=JSON.parse(r.payload);}catch(_){throw Error('VINTAGE_INTEGRITY');}
 if(p.version!=='1.0.3'||p.frequency!=='W-SAT'||p.research_only!==true||p.execution_permission!==false||p.historical_universe_certified!==false||stamp(p.observed_at)!==observed||JSON.stringify(p.columns)!==JSON.stringify(COLUMNS)||!Array.isArray(p.assets)||!Array.isArray(p.rows)||!Array.isArray(p.timestamps))throw Error('VINTAGE_CONTRACT');
 if(new Set(p.timestamps).size!==p.timestamps.length||new Set(p.assets.map(a=>a.asset_id)).size!==p.assets.length)throw Error('VINTAGE_DUPLICATE');
 const previous=iso(date(end)-WEEK);
 if(!p.timestamps.includes(previous)||!p.timestamps.includes(end))throw Error('VINTAGE_MISSING_EXACT_WEEK');
 const map=new Map();
 for(const r of p.rows){
  if(!Array.isArray(r)||r.length!==COLUMNS.length)throw Error('VINTAGE_CONTRACT');
  if(r[1]!==previous&&r[1]!==end)continue;
  const key=r[0]+'|'+r[1];if(map.has(key))throw Error('VINTAGE_DUPLICATE');
  map.set(key,Object.fromEntries(COLUMNS.map((c,i)=>[c,r[i]])));
 }
 return {p,map,previous};
}
function markValid(row,end,currency){
 const cutoff=date(end)-DAY,p=date(row?.price_date);
 if(!row||row.quality!=='RETROSPECTIVE_ADJUSTED_PROXY'||!pos(row.raw_price)||!pos(row.adjusted_price)||!pos(row.fx_rate)||p===null||p>cutoff||cutoff-p>7*DAY)return false;
 if(currency==='TWD')return row.fx_rate===1&&row.fx_date===null;
 const f=date(row.fx_date);return f!==null&&f<=cutoff&&cutoff-f<=4*DAY;
}
export function marketPanel(spec,records,window){
 const s=scenarioSpec(spec);if(!s)return {status:'UNAVAILABLE',reason:'INVALID_SPEC'};
 const rows=[],receipts=[],identities=new Map(),anchorMarks=[];
 for(let t=date(window.anchor_date)+WEEK;t<=date(window.end_date);t+=WEEK){
  const end=iso(t),r=firstVintage(records,end);
  if(!r)return {status:'UNAVAILABLE',reason:'MISSING_FIRST_WEEK_VINTAGE',missing_week:end};
  try{
   const {p,map,previous}=loadVintage(r,end);
   for(const a of s.assets){
    if(a.id==='CASH_TWD'){
     if(s.anchor_policy!==ANCHOR_POLICY)throw Error('CASH_TOTAL_RETURN_EVIDENCE_MISSING');
     rows.push({id:a.id,end,local_total_return:Math.expm1(Math.log1p(s.cash_annual_bps/10000)/52),fx_return:0});
     continue;
    }
    const matches=p.assets.filter(x=>x.kind==='asset'&&x.ticker===a.id&&x.currency===a.currency&&x.identity_status==='VERIFIED_PROVIDER_ID'&&typeof x.provider_symbol==='string'&&x.provider_symbol);
    if(matches.length!==1)throw Error('ASSET_IDENTITY_UNAVAILABLE');
    const x=matches[0],identity=x.asset_id+'|'+x.provider_symbol;
    if(identities.has(a.id)&&identities.get(a.id)!==identity)throw Error('ASSET_IDENTITY_CHANGED');
    identities.set(a.id,identity);
    const before=map.get(x.asset_id+'|'+previous),after=map.get(x.asset_id+'|'+end);
    if(!markValid(before,previous,a.currency)||!markValid(after,end,a.currency))throw Error('MISSING_ADJUSTED_OR_FX_MARK');
    const local=after.adjusted_price/before.adjusted_price-1,fx=after.fx_rate/before.fx_rate-1;
    if(!near(after.local_total_return_proxy,local)||!near(after.twd_total_return_proxy,(1+local)*(1+fx)-1))throw Error('RETURN_RECONCILIATION_FAILED');
    rows.push({id:a.id,end,local_total_return:local,fx_return:fx});
    if(previous===window.anchor_date)anchorMarks.push({id:a.id,currency:a.currency,provider_symbol:x.provider_symbol,raw_price:before.raw_price,price_date:before.price_date,fx_rate:before.fx_rate,fx_date:before.fx_date});
   }
   receipts.push({end,vintage_week:r.vintage_week,observed_at:r.observed_at,recorded_at:r.recorded_at,payload_sha256:r.payload_sha256});
  }catch(e){return {status:'UNAVAILABLE',reason:e.message,missing_week:end};}
 }
 return {status:'ARCHIVED_PROXY_RESEARCH_ONLY',rows,receipts,anchorMarks};
}
export function reconcileAnchor(spec,anchor,marks){
 const s=scenarioSpec(spec);
 if(!s||anchor?.status!=='RECORDED_AUTOMATED_RECONCILED'||!pos(anchor.nav)||typeof anchor.cash!=='number'||!Number.isFinite(anchor.cash)||anchor.cash<0||!Array.isArray(anchor.holdings)||!Array.isArray(marks))return {status:'UNAVAILABLE',reason:anchor?.reason||'ANCHOR_EVIDENCE_MISSING'};
 const holdings=new Map();
 for(const h of anchor.holdings){
  if(typeof h.id!=='string'||holdings.has(h.id)||!pos(h.value)||!pos(h.native_price)||!pos(h.fx_rate)||!['USD','TWD'].includes(h.currency))return {status:'UNAVAILABLE',reason:'INVALID_ANCHOR_HOLDINGS'};
  holdings.set(h.id,h);
 }
 if(Math.abs([...holdings.values()].reduce((n,a)=>n+a.value,anchor.cash)-anchor.nav)>.01)return {status:'UNAVAILABLE',reason:'ANCHOR_NAV_RECONCILIATION'};
 const modern=s.anchor_policy===ANCHOR_POLICY;
 if(!modern&&(anchor.cash>0||s.assets.some(a=>a.id==='CASH_TWD')))return {status:'UNAVAILABLE',reason:'CASH_TOTAL_RETURN_EVIDENCE_MISSING'};
 if(holdings.size!==s.assets.filter(a=>a.id!=='CASH_TWD'&&a.baseline_bps>0).length)return {status:'UNAVAILABLE',reason:'ANCHOR_UNIVERSE_MISMATCH'};
 const reconciledTotal=[...holdings.values()].reduce((n,h)=>n+h.value,anchor.cash);
 if(!pos(reconciledTotal))return {status:'UNAVAILABLE',reason:'ANCHOR_NAV_RECONCILIATION'};
 let max=0;
 const actual=[];
 for(const a of s.assets){
  if(a.id==='CASH_TWD'){const weight=anchor.cash/reconciledTotal;actual.push({id:a.id,weight});max=Math.max(max,Math.abs(weight*10000-a.baseline_bps));continue;}
  const h=holdings.get(a.id),m=marks.find(x=>x.id===a.id);
  if(!a.baseline_bps){if(h)return {status:'UNAVAILABLE',reason:'ANCHOR_UNIVERSE_MISMATCH'};actual.push({id:a.id,weight:0});continue;}
  if(!h||!m||h.currency!==a.currency||h.provider_symbol!==m.provider_symbol||h.price_date!==m.price_date||!near(h.native_price,m.raw_price)||!near(h.fx_rate,m.fx_rate)||a.currency==='USD'&&h.fx_date!==m.fx_date)return {status:'UNAVAILABLE',reason:'ANCHOR_MARK_MISMATCH'};
  const weight=h.value/reconciledTotal;actual.push({id:a.id,weight});
  max=Math.max(max,Math.abs((modern?weight:h.value/anchor.nav)*10000-a.baseline_bps));
 }
 if(modern){
  const drift=.5*actual.reduce((n,a,i)=>n+Math.abs(a.weight*10000-s.assets[i].baseline_bps),0);
  const details={max_weight_error_bps:max,one_way_drift_bps:drift,drift_limit_bps:MAX_ANCHOR_DRIFT_BPS,actual_weights:actual,registered_weights:s.assets.map(a=>({id:a.id,bps:a.baseline_bps})),captured_at:anchor.captured_at,quote_timestamps_verified:false};
  if(drift>MAX_ANCHOR_DRIFT_BPS+1e-8)return {status:'UNAVAILABLE',reason:'ANCHOR_DRIFT_LIMIT_EXCEEDED',...details};
  return {status:'RECORDED_ANCHOR_REBASED',...details};
 }
 // Registration bps rounding allowance, not exact share/weight equality.
 if(max>1+1e-8)return {status:'UNAVAILABLE',reason:'ANCHOR_WEIGHT_MISMATCH',max_weight_error_bps:max};
 return {status:'RECORDED_ANCHOR_MATCH_WITHIN_1BP',max_weight_error_bps:max,captured_at:anchor.captured_at,quote_timestamps_verified:false};
}
export function evaluateArchived({registry,horizonWeeks,asOf,records,anchor,costEvidence}){
 const w=scenarioWindow(registry?.registered_at,horizonWeeks);
 const base={version:'1.7.10',protocol:'FIRST_WEEK_VINTAGE_V1',research_only:true,execution_permission:false,causal_attribution:false,actual_baseline_certified:false,actual_cost_certified:false,horizon_weeks:horizonWeeks,...w,cost_status:'ASSUMED_ONLY',cost_evidence:costEvidence||{status:'BROKER_COST_EVIDENCE_UNAVAILABLE'},status:'UNAVAILABLE'};
 if(!w||stamp(registry?.decision_recorded_at)===null||stamp(registry.registered_at)<stamp(registry.decision_recorded_at)||date(asOf)===null)return {...base,reason:'INVALID_REGISTRY'};
 if(asOf<iso(date(w.end_date)+8*DAY))return {...base,reason:'ARCHIVE_WINDOW_NOT_CLOSED',status:'PENDING'};
 const s=scenarioSpec(registry.spec);
 if(!s)return {...base,reason:'INVALID_SPEC'};
 const modern=s.anchor_policy===ANCHOR_POLICY;
 const policy=modern?{anchor_policy:ANCHOR_POLICY,cash_return:{status:'PREDECLARED_ASSUMPTION_ONLY',annual_bps:s.cash_annual_bps,weekly_return:Math.expm1(Math.log1p(s.cash_annual_bps/10000)/52),day_count:'52_WEEK_EFFECTIVE',actual_cash_return_certified:false}}:{};
 Object.assign(base,policy);
 const panel=marketPanel(s,records,w);
 if(panel.status!=='ARCHIVED_PROXY_RESEARCH_ONLY')return {...base,reason:panel.reason,missing_week:panel.missing_week??null};
 const gate=reconcileAnchor(registry.spec,anchor,panel.anchorMarks);
 if(gate.status!==(modern?'RECORDED_ANCHOR_REBASED':'RECORDED_ANCHOR_MATCH_WITHIN_1BP'))return {...base,reason:gate.reason,anchor:gate,receipts:panel.receipts};
 if(stamp(gate.captured_at)===null||stamp(gate.captured_at)<=stamp(registry.registered_at)||iso(stamp(gate.captured_at)+8*3600000)!==w.anchor_date)return {...base,reason:'ANCHOR_CAPTURE_TIME_MISMATCH',receipts:panel.receipts};
 const result=evaluateScenario({registry,weeklyRows:panel.rows,asOf,horizonWeeks,inputClass:'UNVERIFIED_PROXY',...(modern?{baselineWeights:gate.actual_weights}:{})});
 if(result.status!=='SCENARIO_RESEARCH_ONLY')return {...base,reason:result.reason,anchor:gate,receipts:panel.receipts};
 return {...result,...base,status:'ARCHIVED_PROXY_RESEARCH_ONLY',anchor:gate,receipts:panel.receipts,input_class:'UNVERIFIED_PROXY',limitations:[...result.limitations,'First archive per completed week in fixed seven-day window; provider revisions still possible across vintages',modern?'Recorded anchor date-mark reconciled and baseline rebased under predeclared 500 bps one-way drift limit; fixed alternative target unchanged':'Recorded anchor date-mark and rounded weights matched; not broker or exact valuation timestamp certified',...(modern?['TWD cash uses predeclared constant effective annual assumption, not observed interest']:[]),'Actual costs unavailable; only assumed cost-adjusted scenario difference, not verified economic value']};
}
