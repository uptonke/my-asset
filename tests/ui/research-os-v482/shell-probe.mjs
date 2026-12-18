import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyShellSource} from './source-contract.mjs';

// New mode has its own receipt; the incumbent matrix and populated witness stay intact.
export async function collectResearchShellEvidence({context,root,out,populatedMock,incumbent}){
 verifyShellSource(root);
 const dir=path.join(out,'research-os-v482-shell');fs.mkdirSync(dir,{recursive:true});
 const p=await context.newPage(),requests=[],errors=[],captures=[],routeWitness=[];
 const evidence={schema:'research-os-shell-v482',checkout:incumbent.checkout,run_id:incumbent.run_id,attempt:incumbent.attempt,fixture_sha256:incumbent.fixture_sha256,scope:'synthetic opt-in shell with original financial workspaces; not full migration or production acceptance',production_acceptance:false,release_authorized:false,captures,routeWitness};
 const shot=async name=>{await p.evaluate(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});const file=path.join(dir,name+'.png');await p.screenshot({path:file,animations:'disabled'});captures.push({name:path.basename(file),viewport:p.viewportSize(),sha256:createHash('sha256').update(fs.readFileSync(file)).digest('hex')});};
 const tick=async()=>{await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));};
 const calls=()=>p.evaluate(()=>({...window.__uiAuditCalls}));
 const requestState=async()=>({calls:await calls(),requests:requests.length,writes:await p.evaluate(()=>window.__uiProbeWrites||0)});
 const overflow=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'research shell document overflow at '+JSON.stringify(p.viewportSize()));
 const routeNav=code=>p.locator('.terminal-nav-button').filter({has:p.locator('.terminal-function-code',{hasText:new RegExp('^'+code+'$')})});
 const dialog=p.locator('#ros-palette'),query=p.locator('#ros-search-query'),toggle=p.locator('#ros-mode-toggle');
 const routeTable=[
  ['PORT','summary','#portfolio-overview'],['HOLD','holdings','.holdings-terminal-view'],['MON','monitor','.management-live-heading'],['LEDG','ledger','#ledger-wizard'],
  ['PERF','performance','#research-performance'],['ATTR','decision-attribution','#research-decision'],['ALOC','allocation-policy','#research-allocation'],['RISK','risk-attribution','#research-risk'],
  ['RCTL','analytics:risk','.analytics-command-toolbar'],['MKT','advanced','.mkt-stat-grid'],['ECON','econometrics','#research-econometrics'],['OPT','analytics:optimizer','#synthetic-risk-engine-v03'],['AGENT','agent','#research-agent'],['AUDT','governance','#research-quality']
 ];
 const active=async(code,key,selector)=>{
  assert.equal(await routeNav(code).getAttribute('aria-current'),'page',code+' exact route');
  await p.locator(selector).waitFor({state:'visible'});
  if(key.startsWith('analytics:'))assert.match(await p.locator('.analytics-command-toolbar h3').innerText(),key.endsWith('optimizer')?/最佳化實驗室/:/風險管理/);
  if(code==='OPT'){
   // This exact populated ledger fixture has no syntheticRiskMeta. The original
   // conditional decision summary must not appear or invent an available risk result.
   assert.equal(await p.locator('#optimizer-decision-summary').count(),0,'OPT missing synthetic risk must not mount decision summary');
   await p.locator('#synthetic-risk-engine-v03').getByText('尚未產生 synthetic risk。',{exact:false}).waitFor({state:'visible'});
  }
  assert.equal(await p.locator('.terminal-content > section:visible').count(),1,code+' one mounted visible workspace');
 };
 const paletteRoute=async(code,key,selector)=>{
  await p.locator('#ros-palette-toggle').click();await dialog.waitFor({state:'visible'});
  await query.fill(code);const result=dialog.locator('[data-ros-route="'+key+'"]');await result.click();
  await dialog.waitFor({state:'hidden'});await active(code,key,selector);
 };
 try{
  await p.setViewportSize({width:1920,height:1080});
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>requests.push({method:r.method(),type:r.resourceType(),destination:new URL(r.url()).origin==='http://localhost:4173'?'intercepted_app':'intercepted_external'}));
  await p.route('**/*',async r=>{if(r.request().url().includes('@supabase/supabase-js@2'))return r.fulfill({contentType:'application/javascript',body:populatedMock});return r.fallback();});
  await p.goto('http://localhost:4173');
  const hero=p.locator('.terminal-hero[data-portfolio-readiness="ready"]');
  await hero.waitFor({state:'visible'});
  await p.waitForFunction(()=>document.querySelector('.terminal-hero-primary strong')?.textContent.includes('1,000,000'));
  await toggle.waitFor({state:'visible'});
  assert.equal(await toggle.getAttribute('aria-pressed'),'false','fresh session defaults to legacy');
  assert.equal(await p.locator('.ros-workbar').count(),0);
  const values=()=>hero.locator('strong').allTextContents();
  const port=p.locator('#portfolio-overview'),slider=p.locator('#port-shared-slider');
  const readouts=()=>port.locator('.port-point-readout').allTextContents();
  await port.getByRole('button',{name:'1M',exact:true}).click();await slider.focus();await slider.press('Home');
  const legacyValues=await values(),legacyReadouts=await readouts();
  assert.ok(legacyReadouts.every(x=>x.includes('2026-06-01')));
  await p.evaluate(()=>{window.__rosSameNodes=[document.getElementById('terminal-main'),document.getElementById('port-shared-slider'),document.getElementById('terminal-fx')];});
  await p.waitForTimeout(350);
  const before=await requestState();
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'true');
  await p.locator('#ros-inspector-toggle').click();await p.locator('#ros-inspector').waitFor({state:'visible'});
  assert.match(await p.locator('#ros-inspector').innerText(),/PORT/);
  await p.locator('#ros-layout-split').click();await tick();
  assert.equal(await p.locator('#terminal-main').evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(' ').length),2,'wide split has two columns');
  await overflow();await shot('1920x1080-PORT-split');
  await p.locator('#ros-layout-single').click();await p.locator('#ros-inspector').waitFor({state:'hidden'});
  await p.locator('#ros-tray-toggle').click();await p.locator('#ros-tray').waitFor({state:'visible'});
  await p.locator('#ros-tray').getByRole('button',{name:'關閉',exact:true}).click();
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-tray-toggle'));
  await p.locator('#ros-palette-toggle').focus();await p.keyboard.press('Control+k');
  await dialog.waitFor({state:'visible'});await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-search-query'));
  assert.equal(await dialog.locator('[data-ros-route]').count(),14);
  await query.fill('dispatch secret 寫入');assert.equal(await dialog.locator('[data-ros-route]').count(),0);assert.match(await dialog.getByRole('status').innerText(),/找不到/);
  await query.fill('PORT');await query.press('ArrowDown');
  assert.equal(await p.evaluate(()=>document.activeElement.dataset.rosRoute),'summary');
  await shot('1920x1080-palette');await p.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-palette-toggle'));
  await p.locator('#ros-palette-toggle').click();await query.fill('PORT');await query.press('Enter');await dialog.waitFor({state:'hidden'});
  await p.waitForFunction(()=>document.activeElement===document.getElementById('terminal-main'));
  assert.deepEqual(await values(),legacyValues);assert.deepEqual(await readouts(),legacyReadouts);
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  assert.ok(await p.evaluate(()=>window.__rosSameNodes.every((e,i)=>e===[document.getElementById('terminal-main'),document.getElementById('port-shared-slider'),document.getElementById('terminal-fx')][i])));
  await tick();const after=await requestState();
  assert.deepEqual(after,before,'layout, palette, same-route selection and fallback add no requests or mock calls');
  evidence.layoutOnly={before,after,legacyValues,legacyReadouts,reversible:true,sameDomNodes:true};
  await toggle.click();
  for(const [code,key,selector] of routeTable){
   const begin=await requestState();
   await paletteRoute(code,key,selector);
   await tick();await overflow();
   if(code==='HOLD'){
    const row=p.locator('#holdingsBodyScroll tbody tr').filter({has:p.locator('td').filter({hasText:/^\s*SYN-H02\s*$/})});
    const cells=await row.locator('td').allTextContents();
    assert.deepEqual(cells.slice(7,14),incumbent.holding.cells.slice(7,14),'same populated financial holding fields');
   }
   if(code==='LEDG'){
    const wizard=p.locator('#ledger-wizard');await wizard.getByRole('button',{name:'內部交易',exact:true}).click();
    const draft=wizard.getByPlaceholder('代號 / 名稱 (如 AAPL)');await draft.fill('SYN-DRAFT');
    const submit=p.getByRole('button',{name:'確認送出',exact:true});
    assert.equal(await submit.isDisabled(),true);await toggle.click();
    assert.equal(await draft.inputValue(),'SYN-DRAFT');assert.equal(await submit.isDisabled(),true);
    await toggle.click();assert.equal(await draft.inputValue(),'SYN-DRAFT');assert.equal(await submit.isDisabled(),true);
    evidence.ledgerDraftRetained=true;
   }
   if(code==='PERF'){
    const period=p.locator('#perf-pnl-period');await period.selectOption('1M');await toggle.click();
    assert.equal(await period.inputValue(),'1M');await toggle.click();assert.equal(await period.inputValue(),'1M');
    const control=p.locator('#perf-report-control');assert.equal(await control.getByRole('button',{name:'生成私人績效報告',exact:true}).isDisabled(),true);
    assert.equal(await p.locator('#research-performance .terminal-report-source').innerText(),incumbent.report.source);
    evidence.perfPeriodRetained=true;
   }
   await p.evaluate(()=>{document.activeElement?.blur();window.scrollTo({top:0,behavior:'instant'});});await shot('1920x1080-'+code);
   routeWitness.push({code,key,begin,end:await requestState(),existingDestination:true});
  }
  assert.equal(await p.getByRole('link',{name:'HQ 研究總部'}).getAttribute('href'),'./hq.html');
  for(const [width,height] of [[2560,1440],[1440,900],[1280,800],[1024,768],[768,1024],[430,932],[390,844],[375,812],[320,700]]){
   await p.setViewportSize({width,height});
   if(width<1024){await p.locator('#terminal-mobile-view').selectOption('holdings');await active('HOLD','holdings','.holdings-terminal-view');}
   else await paletteRoute('HOLD','holdings','.holdings-terminal-view');
   await overflow();await p.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));await shot(width+'x'+height+'-HOLD');
   if(width<=430){
    const ticker=p.locator('.holdings-terminal-view').getByText('SYN-H02',{exact:true}).filter({visible:true}).first();
    await ticker.waitFor({state:'visible'});const card=ticker.locator('xpath=ancestor::div[contains(@class,"cursor-pointer")][1]');
    await card.evaluate(e=>e.scrollIntoView({block:'center',behavior:'instant'}));
    const bounds=await card.boundingBox();assert.ok(bounds&&bounds.y>=0&&bounds.y+bounds.height<=height+1,'complete mobile card '+width+': '+JSON.stringify(bounds));
    assert.match(await card.innerText(),/42\.5%/);
   }
  }
  assert.equal(await p.evaluate(()=>window.__uiProbeWrites||0),0,'no write attempts before reload');
  await p.reload();await toggle.waitFor({state:'visible'});assert.equal(await toggle.getAttribute('aria-pressed'),'false','refresh resets legacy');
  assert.equal(await p.locator('.ros-workbar').count(),0);
  assert.equal(await p.evaluate(()=>window.__uiProbeWrites||0),0);
  assert.deepEqual(errors,[]);
  const guest=await context.newPage();
  try{
   const denied=populatedMock.replace("getSession:async()=>({data:{session:{user:{id:'synthetic-ui'}}},error:null})","getSession:async()=>({data:{session:null},error:null})").replace("getUser:async()=>({data:{user:{id:'synthetic-ui'}},error:null})","getUser:async()=>({data:{user:null},error:null}),signInWithPassword:async()=>({error:{message:'Synthetic denied'}})");
   assert.ok(denied.includes("message:'Synthetic denied'")&&denied.includes('session:null'));
   await guest.route('**/*',async r=>{if(r.request().url().includes('@supabase/supabase-js@2'))return r.fulfill({contentType:'application/javascript',body:denied});return r.fallback();});
   await guest.goto('http://localhost:4173');await guest.getByRole('button',{name:'登入',exact:true}).waitFor({state:'visible'});
   await guest.keyboard.press('Control+k');assert.equal(await guest.locator('#ros-mode-toggle,#ros-palette,.ros-workbar').count(),0,'no shell controls in guest');
   evidence.guestNoAccess=true;
  }finally{await guest.close();}
  evidence.requests=requests;evidence.status='SYNTHETIC_SHELL_WITNESS_ONLY';
  fs.writeFileSync(path.join(dir,'evidence.json'),JSON.stringify(evidence,null,2));
  console.log('Research OS 4.8.2 shell witness: 14 existing routes, reversible state, layout-only request parity, guest denial');
 }finally{await p.close();}
}
