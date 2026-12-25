// Dedicated rendered probe for UI 4.8.7 (tray 3 tabs, holding search, inspector card, focus & reset).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {verifyV487Source} from './source-contract.mjs';

export async function collectResearchV487Evidence({context,root,out,populatedMock,emptyMock,incumbent}){
 verifyV487Source(root);
 const dir=path.join(out,'research-os-v487-tray-search');fs.mkdirSync(dir,{recursive:true});
 const p=await context.newPage(),requests=[],errors=[],captures=[];
 const evidence={
  schema:'research-os-v487-tray-search',
  checkout:incumbent.checkout,
  run_id:incumbent.run_id,
  attempt:incumbent.attempt,
  fixture_sha256:incumbent.fixture_sha256,
  scope:'synthetic opt-in UI 4.8.7 tray tabs, read-only holding search, inspector card, focus and mode-switch reset; not production acceptance',
  production_acceptance:false,
  release_authorized:false,
  captures
 };
 const shot=async name=>{
  await p.evaluate(async()=>{await document.fonts.ready;await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));});
  const file=path.join(dir,name+'.png');
  await p.screenshot({path:file,animations:'disabled'});
  captures.push({name:path.basename(file),viewport:p.viewportSize(),sha256:createHash('sha256').update(fs.readFileSync(file)).digest('hex')});
 };
 const tick=()=>p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
 const requestState=async()=>({calls:await p.evaluate(()=>({...window.__uiAuditCalls})),requests:requests.length,writes:await p.evaluate(()=>window.__uiProbeWrites||0)});
 const overflow=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+2),'v487 document overflow at '+JSON.stringify(p.viewportSize()));
 try{
  await p.setViewportSize({width:1920,height:1080});
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>requests.push({method:r.method(),type:r.resourceType(),destination:new URL(r.url()).origin==='http://localhost:4173'?'intercepted_app':'intercepted_external'}));
  await p.route('**/*',async r=>{if(r.request().url().includes('@supabase/supabase-js@2'))return r.fulfill({contentType:'application/javascript',body:populatedMock});return r.fallback();});
  await p.goto('http://localhost:4173');
  const hero=p.locator('.terminal-hero[data-portfolio-readiness="ready"]');
  await hero.waitFor({state:'visible'});
  await p.waitForFunction(()=>document.querySelector('.terminal-hero-primary strong')?.textContent.includes('1,000,000'));
  assert.equal(await p.locator('#ros-mode-toggle').count(),0,'UI 5.0.0 sole mode has no toggle');
  await p.locator('.ros-workbar').waitFor({state:'visible'});
  await p.waitForFunction(()=>(window.__uiAuditCalls?.['table:portfolio_db']||0)>=2,null,{timeout:5000}).catch(()=>{});
  await tick();
  await p.waitForTimeout(350);
  const before=await requestState();

  // 1. Cross-workspace #ros-tray 3 tabs.
  const tray=p.locator('#ros-tray');
  await p.locator('#ros-tray-toggle').click();
  await tray.waitFor({state:'visible'});
  assert.equal(await tray.locator('[role="tablist"]').count(),1,'tray tablist mounted');
  const tabEvidence=p.locator('#ros-tray-tab-evidence');
  const tabHoldings=p.locator('#ros-tray-tab-holdings');
  const tabTasks=p.locator('#ros-tray-tab-tasks');
  assert.equal(await tabEvidence.getAttribute('aria-selected'),'true');
  assert.equal(await tabEvidence.getAttribute('aria-controls'),'ros-tray-panel');
  const evidenceRows=await tray.locator('#ros-tray-panel tbody tr').count();
  assert.equal(evidenceRows,6,'evidence tab renders 6 read-only rows');
  const evidenceText=await tray.locator('#ros-tray-panel').innerText();
  assert.ok(evidenceText.includes('PORT 即時估值')&&evidenceText.includes('1,000,000')&&evidenceText.includes('AUDT 稽核與待辦案件'));
  assert.ok(evidenceText.includes('findings P0 0 / P1 0（共 0）')&&evidenceText.includes('待辦案件 P0 1 / P1 0'),'AUDT-CHK must show findings and remediation.open_by_priority side-by-side');
  await overflow();
  await shot('1920x1080-tray-evidence');

  // Verify WAI-ARIA tablist keyboard navigation (ArrowRight/End/Home/ArrowLeft).
  await tabEvidence.focus();
  await p.keyboard.press('ArrowRight');
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-tray-tab-holdings'));
  assert.equal(await tabHoldings.getAttribute('aria-selected'),'true');
  assert.equal(await tabHoldings.getAttribute('tabindex'),'0');
  assert.equal(await tabEvidence.getAttribute('tabindex'),'-1');
  const holdingRows=await tray.locator('#ros-tray-panel tbody tr').count();
  assert.equal(holdingRows,2,'holdings tab renders 2 populated rows');
  const holdingsText=await tray.locator('#ros-tray-panel').innerText();
  assert.ok(holdingsText.includes('SYN-H01')&&holdingsText.includes('57.5%')&&holdingsText.includes('420,000'));
  assert.ok(holdingsText.includes('SYN-H02')&&holdingsText.includes('42.5%')&&holdingsText.includes('310,000'));
  assert.ok(holdingsText.includes('權重分母為證券市值（不含現金）'));
  await overflow();
  await shot('1920x1080-tray-holdings');

  await p.keyboard.press('End');
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-tray-tab-tasks'));
  assert.equal(await tabTasks.getAttribute('aria-selected'),'true');
  await p.keyboard.press('Home');
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-tray-tab-evidence'));
  await p.keyboard.press('ArrowLeft');
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-tray-tab-tasks'));
  const taskRows=await tray.locator('#ros-tray-panel tbody tr').count();
  assert.equal(taskRows,6,'tasks tab renders 6 governance rows');
  const tasksText=await tray.locator('#ros-tray-panel').innerText();
  assert.ok(tasksText.includes('私人績效報告派送')&&tasksText.includes('未授權（僅讀既有報告）')&&tasksText.includes('ECON 1.7 研究治理'));
  await overflow();
  await shot('1920x1080-tray-tasks');

  // Close tray before palette search so screenshots highlight each surface cleanly.
  await tray.getByRole('button',{name:'關閉',exact:true}).click();
  await tray.waitFor({state:'hidden'});
  evidence.tray={evidenceRows,holdingRows,taskRows,stockOnlyDenominatorNotice:true,audtSideBySide:true,tablistKeyboardNav:true};

  // 2. Palette read-only holding search + keyboard ArrowDown/Enter selection.
  const dialog=p.locator('#ros-palette'),query=p.locator('#ros-search-query');
  await p.locator('#ros-palette-toggle').click();
  await dialog.waitFor({state:'visible'});
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-search-query'));
  assert.equal(await dialog.locator('[data-ros-route]').count(),14,'blank query keeps 14 routes');
  assert.equal(await dialog.locator('[data-ros-holding]').count(),0,'blank query hides holdings');

  await query.fill('SYN-H02');await tick();
  assert.equal(await dialog.locator('[data-ros-route]').count(),0);
  assert.equal(await dialog.locator('[data-ros-holding]').count(),1);
  assert.match(await dialog.getByRole('status').innerText(),/1 檔持倉/);
  assert.ok((await dialog.locator('[data-ros-holding="SYN-H02"]').innerText()).includes('42.5%'));
  await shot('1920x1080-palette-holding');

  await query.fill('dispatch secret 寫入');await tick();
  assert.equal(await dialog.locator('[data-ros-route]').count(),0);
  assert.equal(await dialog.locator('[data-ros-holding]').count(),0);
  assert.match(await dialog.getByRole('status').innerText(),/找不到/);

  await query.fill('SYN-');await tick();
  const holdingButtons=dialog.locator('[data-ros-holding]');
  assert.equal(await holdingButtons.count(),2);
  const orderedTickers=await holdingButtons.evaluateAll(es=>es.map(e=>e.dataset.rosHolding));
  assert.deepEqual(orderedTickers,['SYN-H01','SYN-H02'],'holdings sorted by marketValueTwd desc');
  await query.press('ArrowDown');
  assert.equal(await p.evaluate(()=>document.activeElement?.dataset?.rosHolding),'SYN-H01');
  await p.keyboard.press('ArrowDown');
  assert.equal(await p.evaluate(()=>document.activeElement?.dataset?.rosHolding),'SYN-H02');
  await p.keyboard.press('Enter');
  await dialog.waitFor({state:'hidden'});
  evidence.palette={blankRoutes:14,blankHoldings:0,singleHoldingMatch:'SYN-H02',orderedTickers,keyboardSelected:'SYN-H02'};

  // 3. Inspector selected-holding card + compact single-column height + focus management + request parity.
  const inspector=p.locator('#ros-inspector'),card=inspector.locator('.ros-holding-card');
  await inspector.waitFor({state:'visible'});
  await card.waitFor({state:'visible'});
  const cardText=await card.innerText();
  assert.ok(cardText.includes('SYN-H02')&&cardText.includes('NT$ 310,000')&&cardText.includes('42.5%')&&cardText.includes('分母為證券市值（不含現金）'));
  const inspectorBox=await inspector.boundingBox();
  assert.ok(inspectorBox&&inspectorBox.height<=480,'single-column inspector must stay compact (<=480px at 1080p): '+JSON.stringify(inspectorBox));
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-inspector-heading'));
  await overflow();
  await shot('1920x1080-inspector-holding');
  await tick();
  const after=await requestState();
  assert.deepEqual(after,before,'UI 4.8.7 tray/search/inspector interactions add zero network requests, mock calls, or writes');

  // 4. Cross-route persistence (前往 HOLD), clear focus return, tray 檢視, and mode-switch reset.
  await card.getByRole('button',{name:'前往 HOLD',exact:true}).click();
  await p.locator('.holdings-terminal-view').waitFor({state:'visible'});
  assert.equal(await card.isVisible(),true,'selected holding card persists across route change');
  const holdInputWidths=await p.locator('#holdingsBodyScroll td input.w-12').evaluateAll(es=>es.map(e=>Math.round(e.getBoundingClientRect().width)));
  assert.ok(holdInputWidths.length>=2&&holdInputWidths.every(w=>w>=76),'HOLD Beta/SD inputs must widen (>=76px) under .ros-active: '+JSON.stringify(holdInputWidths));
  const holdTableParity=await p.evaluate(()=>{const b=document.querySelector('#holdingsBodyScroll table'),h=document.querySelector('#holdingsHeaderScroll table');return b&&h?Math.abs(b.getBoundingClientRect().width-h.getBoundingClientRect().width):null;});
  assert.ok(holdTableParity!==null&&holdTableParity<=1,'HOLD table/header width must stay aligned: '+holdTableParity);

  await card.getByRole('button',{name:'清除選取',exact:true}).click();
  await card.waitFor({state:'hidden'});
  await p.waitForFunction(()=>document.activeElement===document.getElementById('ros-inspector-heading'));

  await p.locator('#ros-tray-toggle').click();
  await tabHoldings.click();await tick();
  await tray.locator('tbody tr').filter({hasText:'SYN-H01'}).getByRole('button',{name:'檢視',exact:true}).click();
  await card.waitFor({state:'visible'});
  assert.ok((await card.innerText()).includes('SYN-H01')&&(await card.innerText()).includes('57.5%'));

  await p.reload();
  await p.locator('.ros-workbar').waitFor({state:'visible'});
  assert.equal(await card.count(),0,'reload clears selected holding');
  assert.equal(await tray.isVisible(),false,'reload closes tray');
  await p.locator('#ros-tray-toggle').click();
  assert.equal(await tabEvidence.getAttribute('aria-selected'),'true','reload resets tray tab to evidence');
  await tray.getByRole('button',{name:'關閉',exact:true}).click();
  await tray.waitFor({state:'hidden'});

  // Verify AUDT route jump keeps landmark focus on #terminal-main with restrained top-edge indicator (no full-screen outline).
  await p.locator('#ros-palette-toggle').click();
  await dialog.waitFor({state:'visible'});
  assert.ok((await dialog.innerText()).includes('工作區入口（導覽後焦點移至主區）'),'palette clarifies route focus lands on main');
  await query.fill('AUDT');await tick();
  await dialog.locator('[data-ros-route="governance"]').click();
  await dialog.waitFor({state:'hidden'});
  await p.locator('#research-quality').waitFor({state:'visible'});
  await p.waitForFunction(()=>document.activeElement===document.getElementById('terminal-main'));
  const mainFocusStyle=await p.locator('#terminal-main').evaluate(e=>{const s=getComputedStyle(e);return {outlineStyle:s.outlineStyle,boxShadow:s.boxShadow};});
  assert.equal(mainFocusStyle.outlineStyle,'none','restrained #terminal-main focus must suppress full-screen outline');
  await p.locator('#ros-inspector-toggle').click();
  await inspector.waitFor({state:'visible'});
  const audtInspText=await inspector.innerText();
  assert.ok(audtInspText.includes('原始 findings')&&audtInspText.includes('P0 0 / P1 0（共 0）'),'AUDT inspector must show raw findings');
  assert.ok(audtInspText.includes('待辦案件（未結案）')&&audtInspText.includes('P0 1 / P1 0'),'AUDT inspector must show open remediation count');
  const audtBox=await inspector.boundingBox();
  assert.ok(audtBox&&audtBox.height<=480,'AUDT single-column inspector must stay compact: '+JSON.stringify(audtBox));
  await overflow();
  await shot('1920x1080-inspector-audt');
  await p.locator('#ros-inspector-toggle').click();
  await inspector.waitFor({state:'hidden'});
  await p.locator('#ros-tray-toggle').click();

  evidence.inspector={focusOnSelect:true,persistsAcrossHoldRoute:true,focusOnClear:true,trayInspectSelects:'SYN-H01',modeSwitchReset:true,audtSideBySide:true,holdInputWidths,holdTableParity,mainFocusStyle};
  evidence.requestParity={before,after,zeroAddedRequests:true,zeroWrites:true};

  // 4b. Zoom-equivalent CSS viewport overflow checks (1920px @ 125%/150%/200%) on PORT.
  await p.locator('#ros-palette-toggle').click();
  await dialog.waitFor({state:'visible'});
  await query.fill('PORT');await tick();
  await dialog.locator('[data-ros-route="summary"]').click();
  await dialog.waitFor({state:'hidden'});
  await p.locator('#portfolio-overview').waitFor({state:'visible'});
  const zoomEquivalent=[];
  for(const [w,h,label] of [[1536,864,'125pct'],[1280,720,'150pct'],[960,540,'200pct']]){
   await p.setViewportSize({width:w,height:h});await tick();
   await overflow();
   zoomEquivalent.push({width:w,height:h,label,noOverflow:true});
   if(label==='125pct'||label==='200pct')await shot(w+'x'+h+'-PORT');
  }
  evidence.zoomEquivalent=zoomEquivalent;

  // 5. Mobile 390x844 tray holdings scroll/overflow check.
  await p.setViewportSize({width:390,height:844});
  await tabHoldings.click();await tick();
  await overflow();
  await shot('390x844-tray-holdings');

  // 6. Empty-ledger state shows honest message without fabricating zero rows.
  const emptyPage=await context.newPage();
  try{
   await emptyPage.setViewportSize({width:1280,height:800});
   emptyPage.on('pageerror',e=>errors.push('empty: '+e.message));
   await emptyPage.route('**/*',async r=>{if(r.request().url().includes('@supabase/supabase-js@2'))return r.fulfill({contentType:'application/javascript',body:emptyMock});return r.fallback();});
   await emptyPage.goto('http://localhost:4173');
   await emptyPage.locator('.terminal-hero[data-portfolio-readiness="ready"]').waitFor({state:'visible'});
   await emptyPage.locator('.ros-workbar').waitFor({state:'visible'});
   await emptyPage.locator('#ros-tray-toggle').click();
   await emptyPage.locator('#ros-tray-tab-holdings').click();
   await emptyPage.locator('#ros-tray-panel').getByText('目前無已載入持倉可顯示（不補零、不自動查詢）。',{exact:true}).waitFor({state:'visible'});
   assert.equal(await emptyPage.locator('#ros-tray-panel tbody tr').count(),0,'empty holdings renders zero rows');
   evidence.emptyHoldingsState={honestMessage:true,rowCount:0};
  }finally{await emptyPage.close();}

  assert.equal(await p.evaluate(()=>window.__uiProbeWrites||0),0,'zero writes in v487 probe');
  assert.deepEqual(errors,[],'v487 probe page errors');
  evidence.requests=requests;
  evidence.status='SYNTHETIC_V487_TRAY_SEARCH_WITNESS_ONLY';
  fs.writeFileSync(path.join(dir,'evidence.json'),JSON.stringify(evidence,null,2));
  console.log('Research OS 4.8.7 tray/search witness: 3 tray tabs, holding search, inspector focus, mode reset, empty state, zero writes');
 }finally{await p.close();}
}
