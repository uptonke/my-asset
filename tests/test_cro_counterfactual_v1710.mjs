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

const modernSpec={anchor_policy:'RECORDED_ANCHOR_REBASE_V2',cash_annual_bps:200,cost_bps:100,rationale:'predeclared',
 assets:[{id:'AAA',currency:'USD',baseline_bps:9500,alternative_bps:6000},{id:'BBB',currency:'TWD',baseline_bps:0,alternative_bps:3000},{id:'CASH_TWD',currency:'TWD',baseline_bps:500,alternative_bps:1000}]};
const modernRegistry={...registry,spec:modernSpec};
const rebasedAnchor={...anchor,nav:100,cash:8,holdings:[{...anchor.holdings[0],value:92}]};
const modern=run({registry:modernRegistry,anchor:rebasedAnchor});
assert.equal(modern.status,'ARCHIVED_PROXY_RESEARCH_ONLY');
assert.equal(modern.anchor.status,'RECORDED_ANCHOR_REBASED');
assert.ok(Math.abs(modern.anchor.one_way_drift_bps-300)<1e-8);
assert.deepEqual(modern.anchor.actual_weights.map(x=>x.id),['AAA','BBB','CASH_TWD']);
assert.equal(modern.cash_return.actual_cash_return_certified,false);
const stock=(1.02*1.01)**4,cash=1.02**(4/52);
assert.ok(Math.abs(modern.baseline_return_pct-(.92*stock+.08*cash-1)*100)<1e-9);
const wealth=(1-.01*.92)/(1+.01*(.3-.6));
assert.ok(Math.abs(modern.assumed_initial_cost_pct-(1-wealth)*100)<1e-9);
assert.ok(Math.abs(modern.alternative_return_pct-(wealth*(.6*stock+.3*1.01**4+.1*cash)-1)*100)<1e-9);
assert.ok(Math.abs(modern.one_way_turnover_pct-32)<1e-8);
const exactlyLimit=run({registry:modernRegistry,anchor:{...rebasedAnchor,cash:10,holdings:[{...anchor.holdings[0],value:90}]}});
assert.equal(exactlyLimit.status,'ARCHIVED_PROXY_RESEARCH_ONLY');
assert.equal(run({registry:modernRegistry,anchor:{...rebasedAnchor,cash:10.01,holdings:[{...anchor.holdings[0],value:89.99}]}}).reason,'ANCHOR_DRIFT_LIMIT_EXCEEDED');
assert.equal(run({registry:modernRegistry,anchor:{...rebasedAnchor,cash:-1}}).status,'UNAVAILABLE');
assert.equal(run({registry:modernRegistry,anchor:{...rebasedAnchor,holdings:[{...anchor.holdings[0],id:'BBB',value:92}]}}).reason,'ANCHOR_MARK_MISMATCH');
assert.equal(run({registry:{...modernRegistry,spec:{...modernSpec,cash_annual_bps:null}},anchor:rebasedAnchor}).reason,'INVALID_SPEC');
const zeroSpec={...registry.spec,anchor_policy:'RECORDED_ANCHOR_REBASE_V2',cash_annual_bps:0,assets:[...registry.spec.assets,{id:'CASH_TWD',currency:'TWD',baseline_bps:0,alternative_bps:0}]};
assert.equal(run({registry:{...registry,spec:zeroSpec},anchor}).status,'ARCHIVED_PROXY_RESEARCH_ONLY');
assert.equal(run({registry:{...registry,spec:{...zeroSpec,cash_annual_bps:undefined}},anchor}).reason,'INVALID_SPEC');
assert.equal(run({registry:modernRegistry,anchor:rebasedAnchor,records:records.slice(1)}).reason,'MISSING_FIRST_WEEK_VINTAGE');
console.log('1.7.10.2: exact rebased weights, fixed alternative, cost and cash arithmetic, drift boundary and legacy gating passed');

const {decision_recorded_at:unused,...aiReg}=modernRegistry;
const ai={...aiReg,source_kind:'AI_SHADOW',run_id:'00000000-0000-4000-8000-000000000002'};
const aiResult=run({registry:ai,anchor:rebasedAnchor});
assert.equal(aiResult.status,'ARCHIVED_PROXY_RESEARCH_ONLY');
assert.equal(aiResult.incremental_return_pp,modern.incremental_return_pp);
assert.equal(run({registry:{...ai,decision_recorded_at:registry.decision_recorded_at},anchor:rebasedAnchor}).reason,'INVALID_REGISTRY');
assert.equal(run({registry:{...ai,run_id:'invalid'},anchor:rebasedAnchor}).reason,'INVALID_REGISTRY');
