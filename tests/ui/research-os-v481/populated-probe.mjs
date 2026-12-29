// Supplemental populated incumbent baseline. Uses the existing UI Acceptance
// network interception, not the production account, and leaves the old matrix intact.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {collectMatchedPrototype} from './matched-prototype.mjs';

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
  ['select(){return this},eq(){return this},single:async()=>{if(window.__uiHoldPortfolio)','select(fields){(window.__uiProbeTrace||=[]).push({op:"portfolio_select",projection:typeof fields==="string"&&/^[a-zA-Z0-9_, *]+$/.test(fields)?fields:"OTHER",caller:String(new Error().stack||"").split("\\n").filter(x=>x.includes("app.bundle.js")).slice(0,3)});return this},eq(){return this},single:async()=>{(window.__uiProbeTrace||=[]).push({op:"portfolio_single"});if(window.__uiHoldPortfolio)'],
  ['update(row){if(row.settings)','update(row){window.__uiProbeWrites=(window.__uiProbeWrites||0)+1;throw Error("Synthetic populated probe denies writes");if(row.settings)'],
  ['upsert:async row=>{localStorage','upsert:async row=>{window.__uiProbeWrites=(window.__uiProbeWrites||0)+1;throw Error("Synthetic populated probe denies writes");localStorage']
 ];
 let populatedMock=mock;
 for(const [old,neu] of edits){assert.equal(populatedMock.split(old).length,2,'mock contract changed');populatedMock=populatedMock.replace(old,neu);}
 const p=await context.newPage();
 const errors=[],requests=[],captures=[],tasks=[];
 const evidence={schema:'research-os-v481-populated-incumbent-v1',checkout:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),run_id:process.env.GITHUB_RUN_ID||null,attempt:process.env.GITHUB_RUN_ATTEMPT||null,fixture_sha256:createHash('sha256').update(JSON.stringify(fixture)).digest('hex'),scope:'incumbent characterization; same fixture to be reused in migrated workspaces',prototype_comparison:'MATCHED_SAME_FIXTURE_SUBSET_REQUIRES_SEPARATE_RECEIPT_FULL_TASKS_NOT_EQUIVALENT',production_acceptance:false,release_authorized:false,captures,tasks};
 if(process.env.GITHUB_ACTIONS==='true')assert.equal(evidence.checkout,process.env.GITHUB_SHA);
 const readCalls=()=>p.evaluate(()=>({...window.__uiAuditCalls}));
 const readTrace=()=>p.evaluate(()=>[...(window.__uiProbeTrace||[])]);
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
  assert.match(await hero.locator('.port-price-context [role=status]').innerText(), /股價未同步 · 設定匯率/);
  const slider=p.locator('#port-shared-slider');
  await slider.waitFor({state:'visible'});
  const port=p.locator('#portfolio-overview');
  const readouts=()=>port.locator('.port-point-readout').allTextContents();
  const charts=port.locator('.port-chart svg[role=img]');
  assert.equal(await charts.count(),3);
  await slider.focus();await slider.press('Home');
  let first=await readouts();assert.equal(first.length,3);assert.ok(first.every(x=>x.includes('2026-04-30')));
  const allObservations=[];
  for(let index=0;index<fixture.history_data.length;index++){
   if(index)await slider.press('ArrowRight');
   const date=fixture.history_data[index].date;
   const points=await port.locator('.port-point-readout span').allTextContents();
   assert.deepEqual(points,[date,date,date]);
   allObservations.push({date,values:(await port.locator('.port-point-readout strong').allTextContents()).map(x=>x.trim())});
  }
  await slider.press('End');
  let last=await readouts();assert.ok(last.every(x=>x.includes('2026-06-30')));
  const dd=port.locator('.port-chart-dd .port-dd-kpis strong');
  const fullMax=await dd.nth(1).innerText();assert.ok(Math.abs(numeric(fullMax)+16.67)<=0.01,'full-history drawdown fixture');
  await port.getByRole('button',{name:'1M',exact:true}).click();
  assert.match(await port.locator('#port-range-scope').innerText(), /報酬自 2026-04-30 起算/);
  assert.equal(await dd.nth(1).innerText(),fullMax,'display crop must not reset high-water mark');
  await slider.focus();await slider.press('Home');
  assert.ok((await readouts()).every(x=>x.includes('2026-06-01')));
  evidence.port={first,last,all_observations:allObservations,cropped_first:await readouts(),full_history_max_drawdown:fullMax,axes:await port.locator('.port-axis-text').evaluateAll(es=>es.map(e=>({text:e.textContent,font:getComputedStyle(e).fontSize,screen_scale:e.getScreenCTM()?.a??null})))};
  await port.locator('.port-history').scrollIntoViewIfNeeded();await shot('PORT-populated');
  const beforeHoldRoute=(await readTrace()).length;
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
  assert.deepEqual(cells.slice(18,20).map(t=>t.trim()),['試算尚無資料','決策權 · 尚無資料']);
  assert.match(cells[20],/無法顯示試算理由/);
  const columns=await p.locator('#holdingsHeaderScroll th').allTextContents();
  assert.equal(columns.length,23);
  assert.equal(columns[13].trim(),'現有權重%');
  assert.equal(cells[13].trim(),'42.5%','SYN-H02 stock-only denominator, one-decimal display');
  const weight=await row.locator('.hold-weight-track i').evaluate(el=>parseFloat(el.style.width));
  assert.ok(Math.abs(weight-42.46575)<0.001,'bar uses unrounded securities weight');
  const otherRow=body.locator('tbody tr').filter({has:p.locator('td').filter({hasText:/^\s*SYN-H01\s*$/})});
  const otherCells=await otherRow.locator('td').allTextContents();
  assert.equal(otherCells.length,23);
  assert.equal(numeric(otherCells[8]),420000);
  assert.equal(otherCells[13].trim(),'57.5%','SYN-H01 stock-only denominator, one-decimal display');
  evidence.holding={ticker:'SYN-H02',columns,cells,weight_basis:'stock market value 730000, not portfolio NAV',weight_display_decimals:1,other_weight_witness:{ticker:'SYN-H01',market_value_twd:numeric(otherCells[8]),displayed_weight:otherCells[13].trim()},source_note:'Original prototype fixture differed; separate derived counterpart matches displayed values only, not per-holding source action.'};
  const startCalls=await readCalls(),startRequests=requests.length,startScroll=await scroll(),startTrace=(await readTrace()).length;
  const routeTrace=(await readTrace()).slice(beforeHoldRoute);
  const pairedScroll=()=>p.evaluate(()=>{const b=document.getElementById('holdingsBodyScroll'),h=document.getElementById('holdingsHeaderScroll');return {body:b.scrollLeft,header:h.scrollLeft,bodyMax:b.scrollWidth-b.clientWidth,headerMax:h.scrollWidth-h.clientWidth,keyboardEnd:window.__uiProbeKeyboardScrollEnd??null};});
  const waitPaired=async(phase,target)=>{try{await p.waitForFunction(({phase,target})=>{const b=document.getElementById('holdingsBodyScroll'),h=document.getElementById('holdingsHeaderScroll');if(phase==='keyboard')return window.__uiProbeKeyboardScrollEnd===true&&b.scrollLeft>0&&Math.abs(b.scrollLeft-h.scrollLeft)<=1;return target===0?b.scrollLeft===0&&h.scrollLeft===0:b.scrollLeft>0&&Math.abs(b.scrollLeft-target)<=1&&Math.abs(b.scrollLeft-h.scrollLeft)<=1;},{phase,target});}catch(error){throw new Error('HOLD '+phase+' scroll synchronization: '+JSON.stringify(await pairedScroll()),{cause:error});}};
  await body.focus();
  assert.equal(await body.evaluate(e=>document.activeElement===e),true,'HOLD scroll region keyboard focus');
  await body.evaluate(e=>e.scrollTo({left:0,behavior:'instant'}));
  await waitPaired('start',0);
  // Wait for the native keyboard animation to finish before issuing the unrelated
  // deterministic inspect/reset commands. The header is never written by the test.
  await body.evaluate(e=>{window.__uiProbeKeyboardScrollEnd=false;e.addEventListener('scrollend',()=>{window.__uiProbeKeyboardScrollEnd=e.scrollLeft>0;},{once:true});});
  await body.press('ArrowRight');
  await waitPaired('keyboard',null);
  const keyboardScroll=await pairedScroll();
  const inspectTarget=await body.evaluate(e=>{const target=Math.min(1200,e.scrollWidth-e.clientWidth);e.scrollTo({left:target,behavior:'instant'});return target;});
  assert.ok(inspectTarget>0,'HOLD horizontal overflow exists');
  await waitPaired('inspect',inspectTarget);
  const inspectScroll=await pairedScroll();
  await shot('HOLD-populated-context');
  await body.evaluate(e=>e.scrollTo({left:0,behavior:'instant'}));
  await waitPaired('return',0);
  evidence.holding_scroll_witness={keyboard:keyboardScroll,inspect:inspectScroll,returned:await pairedScroll()};
  tasks.push({id:'holding-visible-context',status:'INCUMBENT_ONLY',starting_scroll:startScroll,ending_scroll:await scroll(),steps:['focus and inspect known row','scroll to governance and rationale columns','return to table start'],note:'Existing desktop row exposes inline decision/rationale, not the prototype source modal. No equivalent per-holding evidence action verified; no step-count superiority claim.',mock_calls_before:startCalls,mock_calls_after:await readCalls(),requests_during_task:requests.slice(startRequests),route_trace:routeTrace,inspection_trace:(await readTrace()).slice(startTrace)});
  await shot('HOLD-populated-return');
  const idleStart=(await readTrace()).length;await p.waitForTimeout(250);
  evidence.holding_idle_observation={duration_ms:250,trace:(await readTrace()).slice(idleStart),note:'short no-action witness, not proof of absence of periodic work'};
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
   const card=ticker.first().locator('xpath=ancestor::div[contains(@class,"cursor-pointer")][1]');
   await card.evaluate(e=>e.scrollIntoView({block:'center',behavior:'instant'}));
   const bounds=await card.boundingBox(),cardText=await card.innerText();
   assert.ok(bounds&&bounds.y>=0&&bounds.y+bounds.height<=height+1,'complete populated card in viewport '+width+': '+JSON.stringify(bounds));
   assert.ok(cardText.includes('310,000')&&cardText.includes('42.5%'),'matching mobile holding value/weight');
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2));
   assert.match(cardText,/試算尚無資料/);
   assert.match(cardText,/決策權 · 尚無資料/);
   assert.match(cardText,/無法顯示試算理由/);
   const arrow=card.locator('svg.hold-chevron path');
   assert.ok(await arrow.isVisible());
   const closed=await arrow.getAttribute('d');
   await shot('HOLD-'+width);
   await card.press('Enter');
   assert.equal(await card.getAttribute('aria-expanded'),'true');
   assert.notEqual(await arrow.getAttribute('d'),closed);
   await card.click();
   assert.equal(await card.getAttribute('aria-expanded'),'false');
   assert.equal(await arrow.getAttribute('d'),closed);
   (evidence.mobile_cards??=[]).push({width,height,bounds,document_scroll:await p.evaluate(()=>window.scrollY),ticker:'SYN-H02',value_and_weight_visible:true});
  }
  assert.equal(await p.evaluate(()=>window.__uiProbeWrites||0),0,'no attempted mock ledger/settings write');
  assert.deepEqual(errors,[],'populated probe page errors');
  evidence.request_categories=requests;evidence.mock_calls=await readCalls();evidence.portfolio_read_trace=await readTrace();evidence.status='INCUMBENT_CHARACTERIZATION_ONLY';
  fs.writeFileSync(path.join(dir,'evidence.json'),JSON.stringify(evidence,null,2));
  console.log('Research OS populated incumbent characterization recorded');
 }finally{await p.close();}
 const probe=await context.newPage();
 try{
  const p=probe;
  await p.setViewportSize({width:320,height:700});
  // Exercise a valid target including a deliberate zero without modifying the baseline fixture.
  const withTargets={...fixture,rebalance_meta:{
   target_vector_complete:true,target_sync_status:'COMPLETE_DELEGATED_TARGET_SYNCED',
   target_weight_source:'dual_blend_cloud_target_and_v105_native_target',
   target_weights_pct:{'SYN-H01':100,'SYN-H02':0},cash_target_weight_pct:0,
   target_source_generated_at:'2026-06-30T08:00:00Z'
  }};
  const targetMock=populatedMock.replace(JSON.stringify(fixture),JSON.stringify(withTargets));
  await p.route(url=>url.href.includes('@supabase/supabase-js@2'),route=>route.fulfill({contentType:'application/javascript',body:targetMock}));
  await p.goto('http://localhost:4173');
  await p.locator('.terminal-hero[data-portfolio-readiness="ready"]').waitFor({state:'attached'});
  await p.locator('#terminal-mobile-view').selectOption('holdings');
  const planned=p.locator('.holdings-terminal-view [aria-expanded]').filter({hasText:'SYN-H02'}).filter({visible:true}).first();
  await planned.waitFor();
  assert.match(await planned.innerText(),/試算 · 減碼/);
  assert.match(await planned.innerText(),/決策權 · MC/);
  assert.doesNotMatch(await planned.innerText(),/尚無資料|無法顯示試算理由/);
  assert.equal(await p.evaluate(()=>window.__uiProbeWrites||0),0,'read-only holding projection');
 }finally{await probe.close();}
 await collectMatchedPrototype({context,root,out,fixture,incumbent:evidence});
 // Separate opt-in shell receipt; old matrix and matched prototype actions remain intact.
 const {collectResearchShellEvidence}=await import('../research-os-v482/shell-probe.mjs');
 await collectResearchShellEvidence({context,root,out,populatedMock,incumbent:evidence});
 // Dedicated UI 4.8.7 rendered probe (tray 3 tabs, holding search, inspector card, focus & reset).
 const {collectResearchV487Evidence}=await import('../research-os-v487/tray-search-probe.mjs');
 await collectResearchV487Evidence({context,root,out,populatedMock,emptyMock:mock,incumbent:evidence});
}
