import assert from 'node:assert/strict';
import {browserLiveMarks,liveNavChange} from '../assets/js/live-nav-change-v475.mjs';
const now=new Date('2026-12-09T12:00:00+08:00');
const anchor={date:'2026-12-05',assets:5000,valuation:{date:'2026-12-05',capture_mode:'automated_completed_daily_marks',
  cutoff_date:'2026-12-04',captured_at:'2026-12-05T10:00:00+08:00',quote_dates_verified:true,ledger_count:2,
  holdings:[{ticker:'X',category:'美股',currency:'USD',shares:10,native_price:10,fx_to_twd:30,market_value_twd:3000,quote_as_of:'2026-12-04'}],
  cash_twd:2000,nav_cash_twd:2000,nav_unrounded_twd:5000}};
const ledger=[{date:'2026-12-01',type:'Deposit',totalCashFlow:5000},{date:'2026-12-01',type:'Buy',ticker:'X',shares:10,totalCashFlow:-3000}];
const make=(shares=10,price=11,fx=31,cash=2000,priceMap={X:11})=>browserLiveMarks({
  groups:shares?{US:{items:[{ticker:'X',category:'美股',isUSD:true,shares,fetchedPrice:price,marketValueTwd:shares*price*fx}]}}:{},
  priceMap,cash,fx,nav:shares*price*fx+Math.max(0,cash),now});
const run=(live=make(),tx=ledger,history=[anchor])=>liveNavChange({history,ledger:tx,live,hydrated:true});
let r=run();
assert.equal(r.status,'PROVISIONAL');assert.equal(r.nav_change_twd,410);
assert.equal(r.components_twd.price_twd,300);assert.equal(r.components_twd.fx_twd,100);assert.equal(r.components_twd.interaction_twd,10);
assert.equal(r.components_twd.unexplained_twd,0);assert.equal(r.quote_timestamps_verified,false);
assert.equal(r.security_rows[0].closing_quote_as_of,null);
assert.equal(r.anchor_ledger_fingerprint_verified,false);
const deposit={date:'2026-12-05',type:'Deposit',totalCashFlow:1000};
r=run(make(10,11,31,3000),[...ledger,deposit]);
assert.equal(r.components_twd.net_external_flow_twd,1000);assert.equal(r.actual_pnl_twd,410);
const buy={date:'2026-12-08',type:'Buy',ticker:'X',shares:2,totalCashFlow:-640};
r=run(make(12,11,31,1360),[...ledger,buy]);
assert.equal(r.status,'PROVISIONAL_PARTIAL');assert.equal(r.security_rows[0].status,'ENDPOINT_ONLY');
assert.equal(r.components_twd.endpoint_only_asset_pnl_twd,452);assert.equal(r.components_twd.price_twd,0);
const sale={date:'2026-12-08',type:'Sell',ticker:'X',shares:10,totalCashFlow:3300};
r=run(make(0,11,31,5300),[...ledger,sale]);assert.equal(r.components_twd.endpoint_only_asset_pnl_twd,300);
r=run(make(10,11,31,2000,{}));assert.equal(r.status,'PROVISIONAL_PARTIAL');assert.equal(r.security_rows.length,0);assert.equal(r.components_twd.unexplained_twd,410);
const withdraw={date:'2026-12-08',type:'Withdraw',totalCashFlow:-2100};
r=run(make(10,11,31,-100),[...ledger,withdraw]);assert.equal(r.status,'PROVISIONAL_PARTIAL');assert.equal(r.components_twd.cash_floor_change_twd,100);
assert.equal(r.identity_error_twd,0);
assert.equal(run(make(),ledger,[anchor,{date:'2026-12-06',assets:5100}]).reason,'LATEST_SNAPSHOT_NOT_AUTOMATED_PIT');
assert.equal(run(make(),[...ledger,{...deposit,date:'2026-12-10'}]).reason,'FUTURE_LEDGER');
assert.equal(run(make(11)).reason,'LEDGER_QUANTITY_MISMATCH');
assert.equal(run(make(10,11,31,2001)).reason,'LEDGER_CASH_MISMATCH');
assert.equal(liveNavChange({history:[anchor],ledger,live:make()}).reason,'CLOUD_NOT_HYDRATED');
console.log('Live NAV v4.7.5 checks passed');
