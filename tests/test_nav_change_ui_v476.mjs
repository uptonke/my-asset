import assert from 'node:assert/strict';
import fs from 'node:fs';
import {customNavWindow,navDates,waterfall,navRanking,orderedComponents,navMoney,navTone} from '../assets/js/nav-change-ui-v476.mjs';
const mk=(start,end,a,b,price,fx,external=0,residual=0,status='RESEARCH_ONLY')=>{
 const pnl=price+fx;
 return {start,end,start_nav_twd:a,end_nav_twd:b,nav_change_twd:b-a,actual_pnl_twd:b-a-external,status,identity_error_twd:0,
 components_twd:{net_external_flow_twd:external,price_twd:price,fx_twd:fx,interaction_twd:0,execution_vs_close_twd:0,unallocated_asset_pnl_twd:0,recorded_other_cashflow_twd:0,unexplained_twd:residual},
 security_rows:[{ticker:'X',bucket:'global_equity',pnl_twd:pnl,status:'DECOMPOSED',price_twd:price,fx_twd:fx,interaction_twd:0,execution_vs_close_twd:0}],
 bucket_pnl_twd:{global_equity:pnl},cashflow_totals_twd:{deposit:external},missing:[]};
};
const a='2026-11-21',b='2026-11-28',c='2026-12-05';
const first=mk(a,b,1000,1200,80,20,100);
const second=mk(b,c,1200,1100,-130,10,0,20,'PARTIAL');
const report={custom_basis:'ADJACENT_OBSERVED_MONEY_SUM',custom_intervals:[first,second]};
assert.deepEqual(navDates(report),[a,b,c]);
const w=customNavWindow(report,a,c);
assert.equal(w.status,'PARTIAL');assert.equal(w.nav_change_twd,100);assert.equal(w.actual_pnl_twd,0);assert.equal(w.dietz_return_pct,null);
assert.equal(w.security_rows[0].pnl_twd,-20);assert.equal(w.components_twd.unexplained_twd,20);assert.equal(w.identity_error_twd,0);
assert.equal(w.interval_count,2);assert.equal(w.cashflow_totals_twd.deposit,100);
assert.equal(customNavWindow(report,b,c).nav_change_twd,-100);
assert.equal(customNavWindow(report,'2026-11-25',c).reason,'CUSTOM_EXACT_SNAPSHOTS_REQUIRED');
assert.equal(customNavWindow({...report,custom_intervals:[first,{...second,status:'UNAVAILABLE'}]},a,c).reason,'CUSTOM_INTERVAL_GAP');
assert.equal(customNavWindow({...report,custom_intervals:[first,{...second,start_nav_twd:1199}]},a,c).reason,'CUSTOM_IDENTITY_FAILED');
assert.equal(customNavWindow({...report,custom_intervals:[first,first,second]},a,c).reason,'CUSTOM_INTERVAL_GAP');
assert.equal(customNavWindow({...report,custom_intervals:[first,{...second,components_twd:{...second.components_twd,fx_twd:11}}]},a,c).reason,'CUSTOM_IDENTITY_FAILED');
assert.equal(customNavWindow({...report,custom_intervals:[first,{...second,security_rows:[{...second.security_rows[0],status:'ENDPOINT_ONLY',price_twd:null,fx_twd:null}]}]},a,c).security_rows[0].price_twd,null);
const chart=waterfall(w);
assert.equal(chart.rows[0].amount,1000);assert.equal(chart.rows.at(-1).amount,1100);
assert.equal(chart.rows.at(-2).to,1100);assert.ok(chart.rows.every(r=>Number.isFinite(r.y)&&r.height>0));
assert.ok(chart.rows.some(r=>r.tone==='residual'));assert.equal(waterfall({...w,end_nav_twd:1101}),null);
assert.equal(waterfall({...w,status:'UNAVAILABLE'}),null);
assert.equal(navRanking({...w,security_rows:[{ticker:'A',pnl_twd:10},{ticker:'B',pnl_twd:-20}]},'loss')[0].ticker,'B');
assert.equal(navRanking({...w,security_rows:[{ticker:'A',pnl_twd:10},{ticker:'B',pnl_twd:-20}]},'gain','a')[0].ticker,'A');
const source=fs.readFileSync('assets/js/src/app.bundle.source.js','utf8'),runtime=fs.readFileSync('assets/js/app.bundle.js','utf8'),html=fs.readFileSync('index.html','utf8');
assert.equal(source,runtime);
assert.ok(source.includes("navChangePeriod=ref('1W')"));
assert.ok(source.includes('isLoggedIn.value&&cloudHydrated.value?performanceAttribution.value?.nav_change_attribution:null'));
assert.ok(source.includes('navChangeModule.value=await import'));
assert.ok(html.includes('id="perf-nav-change"')&&html.includes('nav-change-overview')&&html.includes('navOpen(\'LIVE\')')&&html.includes('navCustomDates'));
console.log('NAV v4.7.6–8 custom range, waterfall and integration checks passed');

assert.equal(navMoney(-0.05283196365),'−0.05');
assert.equal(navMoney(1.371620084),'+1.37');
assert.equal(navMoney(-0.001),'−<0.01');
assert.equal(navMoney(0),'0');
assert.equal(navMoney(null),'—');
assert.equal(navMoney(529691,false),'529,691');
assert.equal(navTone(-1),'nav-change-down');
assert.equal(navTone(1),'nav-change-up');
assert.equal(navTone(0),'');
const unordered={...w,components_twd:Object.fromEntries(Object.entries(w.components_twd).reverse())};
assert.deepEqual(orderedComponents(unordered).map(x=>x[0]),orderedComponents(w).map(x=>x[0]));
assert.deepEqual(waterfall(unordered),waterfall(w));
assert.ok(waterfall(w).rows.every(r=>r.leftPct>=0&&r.widthPct>=0&&r.endPct>=0&&r.endPct<=100&&r.leftPct+r.widthPct<=100+1e-8));
console.log('NAV v4.7.9 ordering, precision and responsive chart geometry passed');
