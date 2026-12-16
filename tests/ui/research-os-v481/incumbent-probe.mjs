// Additional read-only observations. No changes to incumbent snapshots or assertions.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';

export async function collectIncumbentEvidence({page,selectTab,out,root,guestMock}) {
 const dir=path.join(out,'research-os-v481-baseline');fs.mkdirSync(dir,{recursive:true});
 const captures=[];
 async function capture(name,p=page){
  const file=path.join(dir,name+'.png');await p.screenshot({path:file,animations:'disabled'});
  captures.push({name:path.basename(file),viewport:p.viewportSize(),sha256:createHash('sha256').update(fs.readFileSync(file)).digest('hex')});
 }
 const snapshot=()=>page.evaluate(()=>({...window.__uiAuditCalls}));
 const evidence={schema:'research-os-v481-incumbent-observations-v1',checkout:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),run_id:process.env.GITHUB_RUN_ID||null,attempt:process.env.GITHUB_RUN_ATTEMPT||null,fixture:'existing empty-ledger and synthetic report fixture; not matched to prototype',viewport:[1920,1080],production_acceptance:false,release_authorized:false,observations:{},tasks:[],captures};
 if(process.env.GITHUB_ACTIONS==='true')assert.equal(evidence.checkout,process.env.GITHUB_SHA);
 const original=page.viewportSize();
 await page.setViewportSize({width:1920,height:1080});
 try{
  await selectTab('summary','PORT');
  await page.locator('#portfolio-overview').waitFor({state:'visible'});
  evidence.observations.port=await page.evaluate(()=>({readiness:document.querySelector('.terminal-hero')?.dataset.portfolioReadiness,sharedSlider:!!document.querySelector('#port-shared-slider'),axisLabels:[...document.querySelectorAll('#portfolio-overview .port-axis-text')].map(e=>({font:getComputedStyle(e).fontSize,scale:e.getScreenCTM()?.a??null})),styles:[...document.querySelectorAll('link[rel=stylesheet]')].map(e=>e.getAttribute('href'))}));
  await capture('PORT');
  await selectTab('holdings','HOLD');
  await page.locator('.holdings-terminal-shell').waitFor({state:'visible'});
  evidence.observations.holdings=await page.evaluate(()=>({empty:!!document.querySelector('#holdings-empty-desktop')?.getClientRects().length,columns:document.querySelector('#holdingsBodyScroll table')?.querySelectorAll('thead th').length??null}));
  await capture('HOLD-empty');
  evidence.tasks.push({id:'holding-evidence',status:'NOT_COMPARABLE_EMPTY_FIXTURE',reason:'No populated holding to inspect; no fabricated task result.'});
  await selectTab('performance','PERF');
  const period=page.locator('#perf-pnl-period');
  await period.waitFor({state:'visible'});
  await period.selectOption('1M');
  const prior=await period.inputValue(), before=await snapshot();
  const nav=page.getByRole('navigation',{name:'績效快速導覽'});
  await nav.getByRole('button',{name:'核對證據',exact:true}).click();
  const detail=page.locator('#perf-reconciliation');assert.equal(await detail.evaluate(el=>el.open),true);
  await capture('PERF-evidence');
  await detail.locator('summary').first().click();
  assert.equal(await detail.evaluate(el=>el.open),false);
  assert.equal(await period.inputValue(),prior,'Opening/closing evidence must retain period');
  evidence.tasks.push({id:'perf-evidence',status:'INCUMBENT_ONLY',starting_period:prior,actions:['open existing reconciliation evidence','close evidence'],mock_calls_before:before,mock_calls_after:await snapshot(),matched_prototype:false});
  await period.selectOption('1W');
  const control=page.locator('#perf-report-control');
  await control.waitFor({state:'visible'});
  assert.equal(await control.getByRole('button',{name:'生成私人績效報告',exact:true}).isDisabled(),true);
  evidence.observations.report={readiness:await page.locator('#perf-control-readiness').innerText(),source:await page.locator('#research-performance .terminal-report-source').innerText(),dispatch_disabled:true};
  evidence.tasks.push({id:'report-readiness',status:'INCUMBENT_ONLY',actions:['read existing readiness and source'],dispatch_clicked:false,matched_prototype:false});
  evidence.observations.perf=await page.evaluate(()=>({signed:[...document.querySelectorAll('#research-performance .port-positive,#research-performance .port-negative')].filter(e=>e.getClientRects().length).map(e=>({text:e.textContent.trim(),color:getComputedStyle(e).color})),axis:[...document.querySelectorAll('#perf-nav-change .nav-change-chart-scroll svg g>text[text-anchor=end]')].map(e=>({font:getComputedStyle(e).fontSize,fill:getComputedStyle(e).fill,scale:e.getScreenCTM()?.a??null})),canvas:[...document.querySelectorAll('canvas')].map(e=>({id:e.id,role:e.getAttribute('role'),name:e.getAttribute('aria-label'),fallback:e.textContent.trim(),visible:!!e.getClientRects().length}))}));
  await control.scrollIntoViewIfNeeded();
  await capture('PERF-readiness');
  await selectTab('agent','AGENT');
  const reading=page.getByText('正在讀取研究紀錄…',{exact:true});
  evidence.observations.agent={loading_observed:await reading.isVisible()};
  await reading.waitFor({state:'hidden'});
  evidence.observations.agent.settled=true;
  evidence.observations.agent.start_button_disabled=await page.getByRole('button',{name:'開始整合研究',exact:true}).isDisabled();
  await page.evaluate(()=>window.scrollTo(0,0));
  await capture('AGENT-settled');
  // Separate witness on the original empty fixture after the screenshot matrix.
  // Do not change the original capture timing or suppress any visual diff.
  await page.setViewportSize({width:2560,height:1440});
  await selectTab('advanced','MKT');
  await page.waitForFunction(()=>['smlChart','cmlChart'].every(id=>{
   const chart=window.Chart?.getChart?.(id);
   return chart?.legend?.legendItems?.length>0&&chart.scales?.x?.ticks?.length>0&&chart.scales?.y?.ticks?.length>0&&chart.canvas.getBoundingClientRect().width>0;
  }),null,{timeout:15000});
  evidence.observations.mkt_settled=await page.evaluate(()=>['smlChart','cmlChart'].map(id=>{
   const chart=window.Chart.getChart(id);
   return {id,datasets:chart.data.datasets.map(d=>({label:d.label,points:d.data.length})),x_ticks:chart.scales.x.ticks.length,y_ticks:chart.scales.y.ticks.length,legend:chart.legend.legendItems.map(d=>d.text)};
  }));
  await page.locator('#smlChart').scrollIntoViewIfNeeded();
  await capture('MKT-settled');
  await page.setViewportSize({width:1920,height:1080});
  // Guest page uses the same intercepted application assets, with a denied synthetic auth mock.
  const guest=await page.context().newPage();
  try{
   await guest.route('**/*',async route=>{if(route.request().url().includes('@supabase/supabase-js@2'))return route.fulfill({contentType:'application/javascript',body:guestMock});return route.fallback();});
   await guest.goto('http://localhost:4173');
   const email=guest.locator('input[type=email]'),password=guest.locator('input[type=password]');
   await email.waitFor({state:'visible'});
   evidence.observations.login={fields:await guest.locator('input[type=email],input[type=password]').evaluateAll(es=>es.map(e=>({type:e.type,labels:[...e.labels].map(l=>l.textContent.trim()),aria_label:e.getAttribute('aria-label'),aria_labelledby:e.getAttribute('aria-labelledby')}))),accessible_email_matches:await guest.getByRole('textbox',{name:'電子郵件',exact:true}).count(),email_accessibility_snapshot:await email.ariaSnapshot()};
   await email.fill('synthetic@example.invalid');await password.fill('not-a-real-password');
   await guest.getByRole('button',{name:'登入',exact:true}).click();
   const err=guest.getByText('Access Denied: Synthetic denied',{exact:true});await err.waitFor({state:'visible'});
   evidence.observations.login.denied_error=await err.evaluate(e=>({role:e.getAttribute('role'),live:e.getAttribute('aria-live'),text:e.textContent.trim()}));
   await password.fill('');await email.fill('');
   await capture('LOGIN-denied',guest);
  }finally{await guest.close();}
 }finally{await page.setViewportSize(original);}
 fs.writeFileSync(path.join(dir,'evidence.json'),JSON.stringify(evidence,null,2));
 console.log('Research OS incumbent observations recorded; not matched task parity or visual approval');
}
