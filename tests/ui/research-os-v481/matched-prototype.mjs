// Test-only matched projection of the existing isolated prototype. Original HTML is
// preserved. Only synthetic fixture inputs are accepted; no runtime imports or access.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';

const hash=s=>createHash('sha256').update(s).digest('hex');
const expectedDates=['2026-04-30','2026-06-01','2026-06-12','2026-06-26','2026-06-30'];
const expectedNav=[1200000,1000000,1050000,1000000,1000000];
// No external flow between these observations; 1m/1.2m-1 = -16.666...%,
// 1.05m/1.2m-1 = -12.5%. All observations after the first stay below the peak.
const linked=[0,-100/6,-12.5,-100/6,-100/6];
const map=(dates,values)=>Object.fromEntries(dates.map((d,i)=>[d,values[i]]));
const formatMoney=n=>'NT$ '+n.toLocaleString('zh-TW',{maximumFractionDigits:0});
const pct=n=>(n>0?'+':'')+n.toFixed(2)+'%';

export function buildMatchedPrototype(original,fixture){
 assert.deepEqual(fixture.history_data.map(r=>r.date),expectedDates);
 assert.deepEqual(fixture.history_data.map(r=>r.assets),expectedNav);
 assert.deepEqual(fixture.ledger_data.map(r=>[r.type,r.ticker,r.totalCashFlow]),[['Deposit','',990000],['Buy','SYN-H01',-400000],['Buy','SYN-H02',-320000]]);
 assert.deepEqual(fixture.settings.priceMap,{'SYN-H01':420,'SYN-H02':310});
 assert.equal(fixture.performance_attribution.nav_as_of,'2026-01-10');
 const reportAsOf=fixture.performance_attribution.nav_as_of;
 const W='2026-04-30 ～ 06-30 · 既有帳本觀測';
 const unavailable={title:'獨立波動率 · 此比對未提供序列',unit:'% · 不同步',source:'未提供',window:'未提供可比序列',dates:[expectedDates.at(-1)],values:{[expectedDates.at(-1)]:null},domain:[0,1],evidence:'E03',independent:true,risk:true};
 const projection={
  perf:{title:'歷史 NAV · TWD',unit:'TWD · 帳本 NAV',source:'synthetic-ledger-history',window:W,dates:expectedDates,values:map(expectedDates,expectedNav),domain:[900000,1300000],evidence:'E01'},
  ret:{title:'累積 Modified Dietz 報酬',unit:'% · 非精確 TWR',source:'synthetic-ledger-history',window:W,dates:expectedDates,values:map(expectedDates,linked),domain:[-20,0],evidence:'E01'},
  dd:{title:'Modified Dietz 回撤',unit:'% · 全歷史高水位',source:'synthetic-ledger-history',window:W,dates:expectedDates,values:map(expectedDates,linked),domain:[-20,0],evidence:'E01',risk:true},
  vol:unavailable
 };
 const holdings=[['SYN-H01','合成持倉 01','TWD','420,000','57.5%','5.00%','E01'],['SYN-H02','合成持倉 02','TWD','310,000','42.5%','-3.13%','E01']];
 const evidence=[
  ['E01','合成帳本觀測及持倉口徑','synthetic-ledger-history','同一合成帳本與歷史。持倉權重分母為證券市值 730,000 TWD，不含現金；累積報酬及回撤保留最初觀測與全歷史高點。此來源說明不是既有 HOLD 逐標的核證回執。'],
  ['E03','獨立序列未提供','not-provided','本比對不提供可比波動率序列，不補零、不推算。'],
  ['E04','私人報告讀取與派送界線','synthetic-private-report','私人報告 NAV 截至 '+reportAsOf+'；獨立於帳本歷史。仍可讀取既有合成報告；正式派送未授權。此為合成對照，不是發布回執或生成權限。']
 ];
 let html=original;
 const once=(old,newValue)=>{assert.equal(html.split(old).length,2,'matched prototype template contract: '+old.slice(0,80));html=html.replace(old,()=>newValue);};
 const block=(start,end,newValue)=>{const a=html.indexOf(start),b=html.indexOf(end,a);assert.ok(a>=0&&b>a&&html.indexOf(start,a+start.length)<0,'unique prototype block '+start);html=html.slice(0,a)+newValue+'\n'+html.slice(b);};
 // Replace fixed demonstration projections only in the derived offline page.
 block('const D=','const $=id=>','const D='+JSON.stringify(expectedDates)+';\nconst V='+JSON.stringify(unavailable.dates)+';\nconst S='+JSON.stringify(projection)+';\nconst evidence='+JSON.stringify(evidence)+';\nconst holdings='+JSON.stringify(holdings)+';');
 once("st.period==='recent'?D.slice(-3):D","st.period==='recent'?D.slice(1):D");
 once('最近 3 筆共同日期','1M · 只裁切顯示');
 once('固定合成觀測 · 非實際投資資料 · 兩視覺方案共享同一資料與操作','原型的同 fixture 對照：PORT/HOLD/報告讀取 · 非正式資料');
 once('固定報告截至 2026-06-30','私人報告 NAV 截至 '+reportAsOf);
 once('· synthetic-v1 · 不隨觀測日期變動','· synthetic-private-report · 獨立於帳本歷史');
 once("available:'示例可讀（非核證）'","available:'既有報告可讀；正式派送未授權'");
 once("metric('固定期末報酬指數','109.60','期末 06-30 · 非 NAV 金額')+metric('固定區間報酬','+9.60%','示例指數回報','gain')+metric('期末回撤','0.00%','全歷史高水位 · 真零','risk')","metric('即時 NAV · TWD','NT$ 1,000,000','現金 270,000 · 證券 730,000')+metric('累積 Modified Dietz','-16.67%','歷史序列 · 非精確 TWR','loss')+metric('最大回撤 · 全歷史','-16.67%','切換顯示期間不重置高水位','risk')");
 once("['perf','dd','ret','vol'].map(chart)","['perf','ret','dd','vol'].map(chart)");
 once("display(val,k==='perf'?'':'%')","(k==='perf'?(val===null?'缺值':'NT$ '+val.toLocaleString('zh-TW',{maximumFractionDigits:0})):display(val,'%'))");
 once("v.toFixed(1)+'</text>'","(k==='perf'?(v/1000000).toFixed(1)+'m':v.toFixed(1))+'</text>'");
 once("display(val)+' · '+s.unit","(k==='perf'&&val!==null?'NT$ '+val.toLocaleString('zh-TW',{maximumFractionDigits:0}):display(val))+' · '+s.unit");
 once('<strong>2026-06-30</strong>','<strong>'+reportAsOf+' · 私人報告，獨立於帳本</strong>');
 once('<span>權重</span>','<span>證券市值權重</span>');
 once('<th class="num">權重</th>','<th class="num">證券市值權重</th>');
 // The matched subset has no corresponding risk/research fixture. Prevent
 // reaching the original unrelated demonstrations or advertising their data.
 once('<button data-work="risk">','<button data-work="risk" disabled>');
 once('<button data-work="research">','<button data-work="research" disabled>');
 once("['workspace','risk','RISK Risk Lab 風險'],['workspace','research','AUDT 研究證據'],","");
 once('只示範三個工作區，既有 14 條正式路由不在本原型重建。','同 fixture 對照僅涵蓋 PORT/HOLD/報告讀取；風險與研究未比對。');
 return html;
}

export async function collectMatchedPrototype({context,root,out,fixture,incumbent}){
 const dir=path.join(out,'research-os-v481-matched');fs.mkdirSync(dir,{recursive:true});
 const original=fs.readFileSync(path.join(root,'tests/ui/research-os-v481/index.html'),'utf8');
 const html=buildMatchedPrototype(original,fixture);
 assert.equal(hash(JSON.stringify(fixture)),incumbent.fixture_sha256);
 const p=await context.newPage(),requests=[],errors=[],captures=[],tasks=[];
 const shot=async name=>{const f=path.join(dir,name+'.png');await p.screenshot({path:f,animations:'disabled'});captures.push({name:path.basename(f),viewport:p.viewportSize(),sha256:hash(fs.readFileSync(f))});};
 try{
  await p.setViewportSize({width:1920,height:1080});
  p.on('request',r=>requests.push({method:r.method(),type:r.resourceType()}));
  p.on('pageerror',e=>errors.push(e.message));
  await p.route('**/*',r=>r.abort('blockedbyclient'));
  await p.setContent(html);
  assert.deepEqual(incumbent.valuation,{nav_twd:1000000,cash_twd:270000,stock_value_twd:730000,stock_unrealized_pnl_twd:10000});
  for(const t of ['NT$ 1,000,000','現金 270,000','證券 730,000'])assert.ok((await p.locator('#metrics').innerText()).includes(t));
  const values=[];
  for(let n=0;n<expectedDates.length;n++){
   const date=expectedDates[n];await p.locator('#date-perf').selectOption(date);
   const v=await Promise.all(['perf','ret','dd'].map(k=>p.locator('[data-value='+k+']').innerText()));
   assert.equal(v[0],formatMoney(expectedNav[n]));assert.equal(v[1],pct(linked[n]));assert.equal(v[2],pct(linked[n]));
   values.push({date,values:v});
  }
  assert.deepEqual(values,incumbent.port.all_observations,'same dates, numeric display and order');
  await p.locator('#period').selectOption('recent');await p.locator('#cursor').focus();await p.locator('#cursor').press('Home');
  assert.equal(await p.locator('#date-perf').inputValue(),'2026-06-01');
  assert.equal(await p.locator('[data-value=dd]').innerText(),'-16.67%');
  assert.ok((await p.locator('#metrics').innerText()).includes('最大回撤 · 全歷史'));
  assert.ok((await p.locator('#metrics').innerText()).includes('-16.67%'));
  await shot('PORT-same-fixture');
  tasks.push({id:'port-observation',status:'MATCHED_DISPLAY_VALUES',dates:values,period:'1M only display crop',prototype_controls:'date select then keyboard Home; not a matched time benchmark'});
  await p.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
  const holdStart={viewport:p.viewportSize(),route:'prototype portfolio',period:await p.locator('#period').inputValue(),date:await p.locator('#date-perf').inputValue(),scrollY:await p.evaluate(()=>window.scrollY)};
  const stepScroll=[holdStart.scrollY],observe=async()=>stepScroll.push(await p.evaluate(()=>window.scrollY));
  await p.locator('#search').click();await observe();
  await p.locator('#query').fill('SYN-H02');await observe();await p.keyboard.press('Enter');await observe();
  const ins=p.locator('#inspect-body'),text=await ins.innerText();
  for(const t of ['SYN-H02','310,000','42.5%','-3.13%'])assert.ok(text.includes(t),t);
  const selectedRow=p.locator('#hold-rows tr').filter({has:p.locator('button[data-holding=SYN-H02]')});
  const otherRow=p.locator('#hold-rows tr').filter({has:p.locator('button[data-holding=SYN-H01]')});
  const h=await selectedRow.locator('td').allTextContents(),other=await otherRow.locator('td').allTextContents();
  assert.deepEqual(h.slice(3,6).map(x=>x.trim()),[incumbent.holding.cells[8],incumbent.holding.cells[13],incumbent.holding.cells[11]].map(x=>x.trim()));
  assert.equal(other[4].trim(),incumbent.holding.other_weight_witness.displayed_weight);
  await ins.locator('[data-evidence=E01]').click();await p.locator('#detail').waitFor({state:'visible'});await observe();await shot('HOLD-same-fixture-source');await p.keyboard.press('Escape');await observe();
  await p.locator('#return-holdings').click();await observe();
  assert.equal(await p.evaluate(()=>document.activeElement.dataset.holding),'SYN-H02');
  tasks.push({id:'holding-context',status:'MATCHED_VALUE_SUBSET_NOT_EQUIVALENT_SOURCE_ACTION',prototype_start:holdStart,prototype_steps:['open palette','enter code','Enter','open fixture source','Escape','return focus'],scrollY_after_each_action:stepScroll,incumbent_source_action:'not verified equivalent',no_step_count_superiority:true});
  await p.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
  const reportStart={viewport:p.viewportSize(),route:'prototype portfolio',report_state:await p.locator('#report-state').inputValue(),period:await p.locator('#period').inputValue(),scrollY:await p.evaluate(()=>window.scrollY)};
  await p.locator('#report-detail').click();
  const report=await p.locator('#detail-body').innerText();
  assert.ok(report.includes(fixture.performance_attribution.nav_as_of));assert.ok(report.includes('正式派送未授權'));
  assert.ok(incumbent.report.status.includes('正式派送未授權'));assert.ok(incumbent.report.source.includes(fixture.performance_attribution.nav_as_of));
  assert.equal(await p.getByRole('button',{name:'生成私人績效報告',exact:true}).count(),0);
  await shot('PERF-same-readiness');await p.keyboard.press('Escape');
  tasks.push({id:'report-readiness',status:'MATCHED_AS_OF_AND_NO_DISPATCH',prototype_start:reportStart,prototype_steps:['open fixture report source','Escape'],incumbent_dispatch_disabled:true,not_full_perf_reconciliation:true});
  assert.deepEqual(requests,[],'offline prototype has no requests');assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(dir,'evidence.json'),JSON.stringify({schema:'research-os-v481-matched-projection-v1',checkout:incumbent.checkout,run_id:incumbent.run_id,attempt:incumbent.attempt,fixture_sha256:incumbent.fixture_sha256,original_sha256:hash(original),derived_sha256:hash(html),scope:'matched PORT/HOLD displayed subset and existing report source/readiness; distinct actions and no performance superiority',production_acceptance:false,release_authorized:false,captures,tasks,requests,incumbent_task_trace:incumbent.tasks},null,2));
  console.log('Research OS matched display subset recorded; no full workflow or production parity claim');
 }finally{await p.close();}
}
