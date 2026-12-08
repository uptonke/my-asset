import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {evaluateArchived,marketPanel,vintageWindow,firstVintage,reconcileAnchor} from '../scripts/cro_counterfactual_v1710.mjs';
const cols=['asset_id','timestamp','raw_price','adjusted_price','fx_rate','price_date','fx_date','local_price_return','twd_price_return','local_total_return_proxy','twd_total_return_proxy','momentum_1m','momentum_3m','momentum_6m','momentum_12m','realized_vol_annual_26w','max_drawdown_52w','market_beta_52w','quality'];
const day=86400000,iso=t=>new Date(t).toISOString().slice(0,10),anchorDate='2026-04-18';
const registry={registered_at:'2026-04-10T17:00:00Z',decision_recorded_at:'2026-04-10T00:00:00Z',spec:{assets:[{id:'AAA',currency:'USD',baseline_bps:10000,alternative_bps:5000},{id:'BBB',currency:'TWD',baseline_bps:0,alternative_bps:5000}],cost_bps:20,rationale:'synthetic'}};
const anchor={status:'RECORDED_AUTOMATED_RECONCILED',nav:100,cash:0,captured_at:'2026-04-18T05:00:00Z',holdings:[{id:'AAA',currency:'USD',value:100,provider_symbol:'AAA',native_price:100,price_date:'2026-04-17',fx_rate:30,fx_date:'2026-04-17'}]};
function vintage(i){
 const t=Date.parse(anchorDate)+i*7*day,end=iso(t),before=iso(t-7*day),observed_at=new Date(t+day).toISOString(),recorded_at=new Date(t+day+1000).toISOString();
 const assets=[{asset_id:'asset:AAA:USD',ticker:'AAA',currency:'USD',kind:'asset',identity_status:'VERIFIED_PROVIDER_ID',provider_symbol:'AAA'},{asset_id:'asset:BBB:TWD',ticker:'BBB',currency:'TWD',kind:'asset',identity_status:'VERIFIED_PROVIDER_ID',provider_symbol:'BBB.TW'}];
 const rows=[];
 for(const a of assets){
  const usd=a.currency==='USD',a0=usd?100:50,fx0=usd?30:1,local=usd?.02:.01,fx=usd?.01:0;
  for(const [d,k] of [[before,0],[end,1]]){
   const p=iso(Date.parse(d)-day);
   const x={asset_id:a.asset_id,timestamp:d,raw_price:a0*(1+local)**k,adjusted_price:a0*(1+local)**k,fx_rate:fx0*(1+fx)**k,price_date:p,fx_date:usd?p:null,quality:'RETROSPECTIVE_ADJUSTED_PROXY',local_total_return_proxy:k?local:null,twd_total_return_proxy:k?(1+local)*(1+fx)-1:null};
   rows.push(cols.map(c=>x[c]??null));
  }
 }
 const payload=JSON.stringify({version:'1.0.3',research_only:true,execution_permission:false,historical_universe_certified:false,frequency:'W-SAT',observed_at,columns:cols,assets,rows,timestamps:[before,end]});
 return {vintage_week:iso(t-5*day),observed_at,recorded_at,payload,payload_sha256:createHash('sha256').update(payload).digest('hex')};
}
const records=Array.from({length:13},(_,i)=>vintage(i+1));
const run=(o={})=>evaluateArchived({registry,horizonWeeks:4,asOf:'2026-08-01',records,anchor,...o});
const r=run();assert.equal(r.status,'ARCHIVED_PROXY_RESEARCH_ONLY');assert.equal(r.receipts.length,4);
assert.equal(r.actual_cost_certified,false);assert.equal(r.actual_baseline_certified,false);assert.equal(r.causal_attribution,false);
assert.ok(Math.abs(r.baseline_return_pct-(((1.02*1.01)**4)-1)*100)<1e-8);
assert.equal(run({horizonWeeks:13}).receipts.length,13);
assert.equal(run({asOf:'2026-05-23'}).reason,'ARCHIVE_WINDOW_NOT_CLOSED');
assert.equal(run({records:records.slice(1)}).reason,'MISSING_FIRST_WEEK_VINTAGE');
assert.equal(run({records:[{...records[0],payload:'corrupt'},...records.slice(1)]}).reason,'VINTAGE_INTEGRITY');
assert.equal(run({anchor:{...anchor,holdings:[{...anchor.holdings[0],native_price:99}]}}).reason,'ANCHOR_MARK_MISMATCH');
assert.equal(run({anchor:{...anchor,status:'UNAVAILABLE',reason:'ANCHOR_NOT_AUTOMATED'}}).reason,'ANCHOR_NOT_AUTOMATED');
assert.equal(run({anchor:{...anchor,cash:1,nav:101}}).reason,'CASH_TOTAL_RETURN_EVIDENCE_MISSING');
const later={...records[0],recorded_at:new Date(Date.parse(records[0].recorded_at)+1000).toISOString()};
assert.equal(firstVintage([later,records[0]],'2026-04-25').recorded_at,records[0].recorded_at);
assert.equal(vintageWindow('2026-04-25').from,'2026-04-25T16:00:00.000Z');
console.log('Counterfactual archive: exact first vintage, hash, mark/FX/anchor reconciliation, maturity and research-only governance passed');
