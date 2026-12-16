// Supplemental populated incumbent baseline. Uses the existing UI Acceptance
// network interception, not the production account, and leaves the old matrix intact.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';

export async function collectPopulatedEvidence({context,out,root,seed,mock}){
 const dir=path.join(out,'research-os-v481-populated');fs.mkdirSync(dir,{recursive:true});
 const fixture={
  ...seed,
  ledger_data:[
   {id:1,date:'2026-04-01',type:'Deposit',ticker:'',category:'現金',shares:0,price:0,totalCashFlow:990000},
   {id:2,date:'2026-04-02',type:'Buy',ticker:'SYN-H01',category:'台股',shares:1000,price:400,totalCashFlow:-400000},
   {id:3,date:'2026-04-02',type:'Buy',ticker:'SYN-H02',category:'台股',shares:1000,price:320,totalCashFlow:-320000}
  ],
  history_data:[
   {date:'2026-04-30',assets:1200000},
   {date:'2026-06-01',assets:1000000},
   {date:'2026-06-12',assets:1050000},
   {date:'2026-06-26',assets:1000000},
   {date:'2026-06-30',assets:1000000}
  ],
  stock_meta:{'SYN-H01':{beta:1,std:20,risk:'High'},'SYN-H02':{beta:0,std:0,risk:'Low'}},
  settings:{...seed.settings,exchangeRate:32.5,sheetUrl:'',priceMap:{'SYN-H01':420,'SYN-H02':310}}
 };
 // Explicitly keep the original report fixture independent: its historical
 // period/as-of does not describe these ledger NAV observations.
 const edits=[
  ['const seed='+JSON.stringify(seed)+';','const seed='+JSON.stringify(fixture)+';'],
  ["settings:{...seed.settings,...JSON.parse(localStorage.getItem('ui-mock-settings')||'{}')}","settings:{...seed.settings}"],
  ['update(row){if(row.settings)','update(row){window.__uiProbeWrites=(window.__uiProbeWrites||0)+1;throw Error("Synthetic populated probe denies writes");if(row.settings)'],
  ['upsert:async row=>{localStorage','upsert:async row=>{window.__uiProbeWrites=(window.__uiProbeWrites||0)+1;throw Error("Synthetic populated probe denies writes");localStorage']
 ];
 let populatedMock=mock;
 for(const [old,neu] of edits){assert.equal(populatedMock.split(old).length,2,'mock contract changed');populatedMock=populatedMock.replace(old,neu);}
 const p=await context.newPage();
 const errors=[],requests=[],captures=[],tasks=[];
 const evidence={schema:'research-os-v481-populated-incumbent-v1',checkout:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),run_id:process.env.GITHUB_RUN_ID||null,attempt:process.env.GITHUB_RUN_ATTEMPT||null,fixture_sha256:createHash('sha256').update(JSON.stringify(fixture)).digest('hex'),scope:'incumbent characterization; same fixture to be reused in migrated workspaces',prototype_comparison:'NOT_COMPARABLE_FULL_FIXTURE_AND_EVIDENCE_SEMANTICS',production_acceptance:false,release_authorized:false,captures,tasks};
 if(process.env.GITHUB_ACTIONS==='true')assert.equal(evidence.checkout,process.env.GITHUB_SHA);
 const readCalls=()=>p.evaluate(()=>({...window.__uiAuditCalls}));
 const scroll=()=>p.evaluate(()=>({documentY:window.scrollY,holdingsX:document.getElementById('holdingsBodyScroll')?.scrollLeft??null}));
 const numeric=t=>Number(t.replace(/NT\$|[,\s%]/g,'').replace('−','-'));
 const shot=async name=>{const file=path.join(dir,name+'.png');await p.screenshot({path:file,animations:'disabled'});captures.push({name:path.basename(file),viewport:p.viewportSize(),sha256:createHash('sha256').update(fs.readFileSync(file)).digest('hex')});};
 const route=async code=>{
  const button=p.locator('.terminal-nav-button').filter({has:p.locator('.terminal-function-code',{hasText:new RegExp('^'+code+'$')})});
  await button.click();assert.equal(await button.getAttribute('aria-current'),'page');
  await p.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
 };
 try{
  await p.setViewportSize({width:1920,height:1080});
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>requests.push({method:r.method(),type:r.resourceType(),destination:new URL(r.url()).origin==='http://localhost:4173'?'intercepted_app':'intercepted_external'}));
  await p.route('**/*',async r=>{if(r.request().url().includes('@supabase/supabase-js@2'))return r.fulfill({contentType:'application/javascript',body:populatedMock});return r.fallback();});
  await p.goto('http://localhost:4173');
  const hero=p.locator('.terminal-hero[data-portfolio-readiness="ready"]');
  await hero.waitFor({state:'visible'});
  await p.waitForFunction(()=>document.querySelector('.terminal-hero-primary strong')?.textContent.includes('1,000,000'));
  const values=(await hero.locator('strong').allTextContents()).map(numeric);
  assert.deepEqual(values,[1000000,270000,730000,10000],'NAV, cash, market value and P/L stay distinct');
  evidence.valuation={nav_twd:values[0],cash_twd:values[1],stock_value_twd:values[2],stock_unrealized_pnl_twd:values[3]};
  const slider=p.locator('#port-shared-slider');
  await slider.waitFor({state:'visible'});
  const port=p.locator('#portfolio-overview');
  const readouts=()=>port.locator('.port-point-readout').allTextContents();
  const charts=port.locator('.port-chart svg[role=img]');
  assert.equal(await charts.count(),3);
  await slider.focus();await slider.press('Home');
  let first=await readouts();assert.equal(first.length,3);assert.ok(first.every(x=>x.includes('2026-04-30')));
  await slider.press('End');
  let last=await readouts();assert.ok(last.every(x=>x.includes('2026-06-30')));
  const dd=port.locator('.port-chart-dd .port-dd-kpis strong');
  const fullMax=await dd.nth(1).innerText();assert.ok(Math.abs(numeric(fullMax)+16.67)<=0.01,'full-history drawdown fixture');
  await port.getByRole('button',{name:'1M',exact:true}).click();
  assert.equal(await dd.nth(1).innerText(),fullMax,'display crop must not reset high-water mark');
  await slider.focus();await slider.press('Home');
  assert.ok((await readouts()).every(x=>x.includes('2026-06-01')));
  evidence.port={first,last,cropped_first:await readouts(),full_history_max_drawdown:fullMax,axes:await port.locator('.port-axis-text').evaluateAll(es=>es.map(e=>({text:e.textContent,font:getComputedStyle(e).fontSize,screen_scale:e.getScreenCTM()?.a??null})))};
  await port.locator('.port-history').scrollIntoViewIfNeeded();await shot('PORT-populated');
  await route('HOLD');
  const body=p.locator('#holdingsBodyScroll');
  const row=body.locator('tbody tr').filter({has:p.locator('td').filter({hasText:/^\s*SYN-H02\s*$/})});
  await row.waitFor({state:'visible'});
  const cells=await row.locator('td').allTextContents();
  assert.equal(cells.length,23);
  assert.equal(numeric(cells[7]),320000);
  assert.equal(numeric(cells[8]),310000);
  assert.equal(numeric(cells[9]),-10000);
  assert.ok(Math.abs(numeric(cells[11])+3.13)<=0.011,'signed return, two-decimal display');
  // The incumbent formatPercent displays one decimal, unlike the return cell.
  // Independently calculated: 310000/730000=42.46575...%, 420000/730000=57.53424...%.
  // Exact rendered strings reject both a NAV denominator (31.0%, 42.0%) and precision drift.
  const columns=await p.locator('#holdingsHeaderScroll th').allTextContents();
  assert.equal(columns.length,23);
  assert.equal(columns[13].trim(),'現有權重%');
  assert.equal(cells[13].trim(),'42.5%','SYN-H02 stock-only denominator, one-decimal display');
  const otherRow=body.locator('tbody tr').filter({has:p.locator('td').filter({hasText:/^\s*SYN-H01\s*$/})});
  const otherCells=await otherRow.locator('td').allTextContents();
  assert.equal(otherCells.length,23);
  assert.equal(numeric(otherCells[8]),420000);
  assert.equal(otherCells[13].trim(),'57.5%','SYN-H01 stock-only denominator, one-decimal display');
  evidence.holding={ticker:'SYN-H02',columns,cells,weight_basis:'stock market value 730000, not portfolio NAV',weight_display_decimals:1,other_weight_witness:{ticker:'SYN-H01',market_value_twd:numeric(otherCells[8]),displayed_weight:otherCells[13].trim()},source_note:'Prototype fixture uses a different holding value/weight context and synthetic source detail; not matched financial evidence.'};
  const startCalls=await readCalls(),startRequests=requests.length,startScroll=await scroll();
  await body.focus();await body.press('ArrowRight');
  await body.evaluate(e=>{e.scrollLeft=1200;});
  await p.waitForFunction(()=>Math.abs(document.getElementById('holdingsBodyScroll').scrollLeft-document.getElementById('holdingsHeaderScroll').scrollLeft)<=1);
  await shot('HOLD-populated-context');
  await body.evaluate(e=>{e.scrollLeft=0;});
  await p.waitForFunction(()=>document.getElementById('holdingsHeaderScroll').scrollLeft===0);
  tasks.push({id:'holding-visible-context',status:'INCUMBENT_ONLY',starting_scroll:startScroll,ending_scroll:await scroll(),steps:['focus and inspect known row','scroll to governance and rationale columns','return to table start'],note:'Existing desktop row exposes inline decision/rationale, not the prototype source modal. No equivalent per-holding evidence action verified; no step-count superiority claim.',mock_calls_before:startCalls,mock_calls_after:await readCalls(),requests_during_task:requests.slice(startRequests)});
  await shot('HOLD-populated-return');
  await route('PERF');
  const control=p.locator('#perf-report-control');
  await control.waitFor({state:'visible'});
  assert.equal(await control.getByRole('button',{name:'生成私人績效報告',exact:true}).isDisabled(),true);
  evidence.report={status:await p.locator('#perf-control-readiness').innerText(),source:await p.locator('#research-performance .terminal-report-source').innerText(),dispatch_clicked:false,scope:'original synthetic private report independent of ledger history'};
  await control.scrollIntoViewIfNeeded();await shot('PERF-readiness');
  for(const [width,height] of [[430,932],[320,700]]){
   await p.setViewportSize({width,height});
   await p.locator('#terminal-mobile-view').selectOption('holdings');
   assert.equal(await p.locator('#terminal-mobile-view').inputValue(),'holdings');
   const ticker=p.locator('.holdings-terminal-view').getByText('SYN-H02',{exact:true}).filter({visible:true});
   await ticker.first().waitFor({state:'visible'});
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2));
   await shot('HOLD-'+width);
  }
  assert.equal(await p.evaluate(()=>window.__uiProbeWrites||0),0,'no attempted mock ledger/settings write');
  assert.deepEqual(errors,[],'populated probe page errors');
  evidence.request_categories=requests;evidence.mock_calls=await readCalls();evidence.status='INCUMBENT_CHARACTERIZATION_ONLY';
  fs.writeFileSync(path.join(dir,'evidence.json'),JSON.stringify(evidence,null,2));
  console.log('Research OS populated incumbent characterization recorded; no production or matched prototype acceptance');
 }finally{await p.close();}
}
