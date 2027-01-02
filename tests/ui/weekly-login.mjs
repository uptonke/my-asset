import { createPanel } from '../../supabase/functions/aos-panel/gateway.mjs';
import { createDebateGateway } from '../../supabase/functions/aos-gemini-debate/gateway.mjs';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import path from 'node:path';
import fs from 'node:fs';
const require = createRequire(path.resolve(process.env.UI_DEPS, 'package.json'));
const { chromium } = require('playwright');
const origin = 'http://localhost:4175';
const project = 'https://yrccanqxzrcoknzabifz.supabase.co';
const sdkUrlPath = '/@supabase/supabase-js@2.121.0/dist/umd/supabase.js';
const sdkBody = fs.readFileSync(path.join(process.env.UI_DEPS, 'node_modules', '@supabase/supabase-js/dist/umd/supabase.js'));
const output = process.env.UI_OUTPUT;
fs.mkdirSync(output, { recursive: true });
const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
try {
  for (const [label, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    const page = await browser.newPage({ viewport: { width, height }, serviceWorkers: 'block' });
    const denied = [];
    let modelCalls = 0, checkpoint, savedDebate;
    const config = { SUPABASE_SERVICE_ROLE_KEY:'fixture-service', SUPABASE_URL:project, SUPABASE_ANON_KEY:'fixture', GEMINI_API_KEY:'fixture-only',
      AGENT_OWNER_UID:'00000000-0000-4000-8000-000000000001', AOS_DEBATE_BUDGET:JSON.stringify({
        rounds:1, input_rate:1500000, output_rate:7500000, max_usd_micros:50000, expires_at:'2099-01-01T00:00:00Z',
      }) };
    const published_at = Date.now() - 10000;
    const provider = async (endpoint,init) => {
      if (endpoint.endsWith('/rpc/aos_debate_reserve_v1')) return Response.json('1');
      if (endpoint.endsWith('/rpc/aos_debate_finish_v1')) {
        savedDebate=JSON.parse(init.body).p_archive;
        return Response.json(true);
      }
      if (endpoint === project + '/auth/v1/user') return Response.json({
        id:config.AGENT_OWNER_UID, role:'authenticated', is_anonymous:false,
      });
      const at = published_at;
      const day = new Date(at + 28800000).toISOString().slice(0,10);
      if (endpoint === project + '/rest/v1/rpc/aos_latest_morning_v1') return Response.json({
        version:'AOS_MACRO_BRIEF_V2', date:day, at, count:2, headline:'合成晨報', limited:true,
        items:['合成晨報','次則事件'].map(title => ({ title, published_at, source:'範例社', summary:'合成摘要' })),
      });
      if (endpoint === project + '/rest/v1/rpc/aos_panel_fred_v1') return Response.json({});
      if (endpoint === project + '/rest/v1/rpc/aos_us_snapshot_v2') return Response.json({
        day:new Date(at-172800000).toISOString().slice(0,10),close_utc:'21:00',horizons:{1:'2030-01-02',5:'2030-01-08',20:'2030-01-30'},quotes:{SPX:'5500',IXIC:'17200',XLK:'221'}, macro:{}
      });
      if (['aos_debate_close_v2','aos_debate_close_v3','aos_debate_close_v4'].some(name=>endpoint === project + '/rest/v1/rpc/'+name)) return Response.json({
        as_of:day, sensitivity:Object.fromEntries(['CBC','DGS2','DGS10','DCOILWTICO'].map(k=>[k,{n:0,last:null,beta:null}])),
        day, closed:false, context:{ CBC:{ day, values:['33.050'] }, BFI82U:{ day, values:['-10','2','3','-5'] } }, twse:'加權指數收盤 12345.67 點', tpex:'上櫃三大法人買賣超 +1,234 元',
      });
      if (endpoint===project+'/rest/v1/rpc/aos_panel_forecasts_v2') {
        const args=JSON.parse(init.body);
        assert.equal(args.p_plans[0].sector,'XLK');
        for (const [h,target] of Object.entries(args.p_dates)) evidenceTasks.push({
          case_hash:args.p_case,excerpt:'#4 CIO · N2 · 次則事件',metric:'XLK',direction:'UP',target,horizon:Number(h),
          baseline:{day:args.p_day,value:'221'},benchmark:{day:args.p_day,value:'5500'},created_at:new Date().toISOString(),status:'PENDING'});
        return Response.json(3);
      }
      if (endpoint===project+'/rest/v1/rpc/aos_panel_resume_v1') {
        const data=JSON.parse(init.body);
        if (data.save_state) {
          checkpoint=data.save_state;
          return Response.json({id:crypto.randomUUID(),expires_at:new Date(Date.now()+900000).toISOString()});
        }
        return Response.json(checkpoint);
      }
      modelCalls++;
      if (modelCalls===7) return Response.json({modelVersion:'gemini-helium',candidates:[{finishReason:'MAX_TOKENS'}]});
      const wire = JSON.parse(init.body);
      const input = JSON.parse(wire.input ?? wire.messages?.[0].content ?? wire.contents[0].parts[0].text);
      const turn = { text:'合成發言 ' + modelCalls, stance:'OPEN', refs:['N2'], reviews:'UI' };
      const schema = wire.generationConfig?.responseJsonSchema ?? wire.text?.format.schema ?? wire.output_config.format.schema;
      if (schema.properties.future) turn.future='待驗證產業差異';
      if (wire.input) Object.assign(turn,{text:'N1 缺乏盤中價量資料。',refs:['N2','N1']});
      for (const id of input.reply_to) if (Object.hasOwn(schema.properties,'reply_' + id)) turn['reply_' + id] = '如何核對' + id + '？';
      if (schema.properties.challenge) {
        const additions = [
          {challenge:'TWSE',basis:'加權指數收盤',effect:'指數點位不能驗證盤中方向',refs:['N2','TWSE']},
          {challenge:'COUNTER',basis:'利率變動早於新聞發布',effect:'無法以此次報導解釋變動'},
          {challenge:'COUNTER',basis:'外資賣超但匯率升值',effect:'資金外流假說需再核實'},
        ];
        Object.assign(turn,additions[input.turns.length-3]);
      }
      if (schema.properties.forecasts) Object.assign(turn,{refs:['N2','USA'],forecasts:[{news:'N2',sector:'XLK',direction:'UP'}],
        challenge:'COUNTER',basis:'板塊未呈現差異',effect:'價格差異無法驗證'});
      const text = JSON.stringify(turn);
      const usage = {input_tokens:100,output_tokens:40};
      if (wire.input) return Response.json({model:wire.model,status:'completed',usage:{...usage,total_tokens:140},
        output:[{type:'message',role:'assistant',status:'completed',content:[{type:'output_text',text}]}]});
      if (wire.messages) return Response.json({model:wire.model,role:'assistant',stop_reason:'end_turn',content:[{type:'text',text}],usage});
      return Response.json({ modelVersion:'gemini-helium', candidates:[{ finishReason:'STOP',
        content:{ role:'model', parts:[{ text }] } }],
        usageMetadata:{ promptTokenCount:100, candidatesTokenCount:40, thoughtsTokenCount:10, totalTokenCount:150 } });
    };
    const gateway = createDebateGateway(name=>config[name],provider);
    const panelConfig = { ...config,AOS_PANEL_MAX_USD_MICROS:'200000',SUPABASE_SERVICE_ROLE_KEY:'fixture-service',AOS_OPENAI_API_KEY:'demo-a',AOS_ANTHROPIC_API_KEY:'demo-b',
      AOS_PANEL_RATES:JSON.stringify({openai:[125000,500000],anthropic:[125000,500000]}) };
    const panelGateway = createPanel(name=>panelConfig[name],provider);
    let submissions = 0, meetingId = null, gathering = false;
    let followups = 0, receipt = null, writes = 0, wrongVersion = true;
    const report = '合成私人研究 <b>原文</b>';
    const digest = createHash('sha256').update(report).digest('hex');
    let interrupt = false;
    const evidenceTasks = [];
    let unread=true;
    let reads = 0, signedOut = false, running = false;
    page.on('pageerror', e => denied.push(e.message));
    await page.route('**/*', async route => {
      const req = route.request();
      const { origin: host, pathname: file } = new URL(req.url());
      if (host === origin && (['/weekly-hq.html','/hq.html'].includes(file) || file.startsWith('/assets/'))) {
        return route.fulfill({ path: path.resolve('.' + file), ...(/\.m?js$/.test(file) ? { contentType:'text/javascript' } : {}) });
      }
      const headers = { 'access-control-allow-origin': origin };
      if (host === 'https://unpkg.com' && file === sdkUrlPath) {
        return route.fulfill({ body: sdkBody, headers, contentType:'text/javascript' });
      }
      if (host === 'https://api.github.com' && req.method() === 'GET') {
        assert.equal(req.frame(), page.mainFrame());
        const stamp = new Date(Date.now() - 1000).toISOString();
        if (file === '/repos/uptonke/my-asset/pulls') return route.fulfill({ headers, json: [
          { number: 547, state: 'closed', merged_at: stamp, title: 'feat(hq): Real-First connected mode hiding simulated tasks/approvals while preserving 3D ambience (HQ 0.5.40)', updated_at: stamp },
        ] });
        if (file === '/repos/uptonke/my-asset/actions/runs') return route.fulfill({ headers, json: { workflow_runs: [
          { id: 90001, name: 'Validation Gate', status: 'completed', conclusion: 'success', head_branch: 'main', updated_at: stamp },
        ] } });
      }
      if (host === project && req.method() === 'POST') {
        assert.equal(req.frame(), page.mainFrame());
        if (file === '/auth/v1/token') return route.fulfill({ headers, json: {
          access_token: 'synthetic-access', refresh_token: 'synthetic-refresh', expires_in: 3600,
          token_type: 'bearer', user: { id: 'synthetic-owner' },
        } });
        if (file === '/auth/v1/logout') {
          signedOut = true;
          return route.fulfill({ headers, status:204 });
        }
        assert.equal(req.headers().authorization, 'Bearer synthetic-access');
        if (['/functions/v1/aos-gemini-debate','/functions/v1/aos-panel'].includes(file)) {
          const routeGateway = file.endsWith('aos-panel') ? panelGateway : gateway;
          const res = await routeGateway(new Request(req.url(), { method:'POST', body:req.postData(),
            headers:{ 'content-type':'application/json', authorization:'Bearer synthetic.owner.jwt', accept:req.headers().accept } }));
          return route.fulfill({ status:res.status, headers, contentType:res.headers.get('content-type'), body:await res.text() });
        }
        const at = Date.now() - 1000;
        const day = new Date(at + 28800000).toISOString().slice(0, 10);
        const stamp = new Date(at).toISOString();
        const task_id = meetingId ?? '11111111-1111-4111-8111-111111111111';
        if (file === '/rest/v1/rpc/aos_debate_history_v1') {
          const {p_id}=req.postDataJSON();
          return route.fulfill({headers,json:p_id?savedDebate:{day,daily:200000,monthly:5000000,used:12000,month_used:43000,
            runs:[{seq:1,started:stamp,kind:'PANEL',source:'EVENT',amount:12000,state:'DONE'}]}});
        }
        if (file === '/rest/v1/rpc/aos_research_performance_v1') {
          const {p_seen}=req.postDataJSON();
          if (p_seen.length) {
            assert.deepEqual(p_seen,['12345678-0000-4000-8000-000000000001']);
            unread=false;
          }
          const yesterday=new Date(at+28800000-86400000).toISOString().slice(0,10);
          const stats=['all','yesterday','horizon','sector','model','coverage'].map((axis,i)=>({
            axis,label:['全部','昨日','5','XLE','gemini-helium FOR','已存立場'][i],
            total:5,cases:2,hits:1,misses:1,flat:1,pending:1,missing:1,mean_pp:-0.25
          }));
          return route.fulfill({headers,json:{yesterday,stats,unread:Number(unread),items:unread?[{
            id:'12345678-0000-4000-8000-000000000001',target:yesterday,metric:'XLE',direction:'DOWN',status:'HIT',horizon:5,spread_pp:-2,debate:'1234567890'
          }]:[]}});
        }
        if (file === '/rest/v1/rpc/aos_evidence_tasks_v2') {
          return route.fulfill({ headers, json:{ first_day:'2030-01-02', last_day:'2030-01-08', horizons:{1:'2030-01-02',5:'2030-01-08',20:'2030-01-30'}, bases:{ SPX:{day:'2029-12-31',value:'5500'}, TAIEX:{day:'2029-12-31',value:'12345.67'} }, tasks:evidenceTasks } });
        }
        if (file === '/rest/v1/rpc/aos_us_register_v1') {
          const {p_case,p_excerpt,p_metric,p_direction,p_target,p_base,p_horizon}=req.postDataJSON();
          assert.deepEqual([p_metric,p_direction,p_target,p_base.value,p_horizon],['SPX','UP','2030-01-08','5500',5]);
          evidenceTasks.push({case_hash:p_case,excerpt:p_excerpt,metric:p_metric,direction:p_direction,target:p_target,
            baseline:p_base,horizon:p_horizon,status:'PENDING',created_at:stamp});
          return route.fulfill({ headers, json:task_id });
        }
        if (file === '/rest/v1/rpc/aos_evidence_add_v1') {
          const {p_case,p_excerpt,p_metric,p_direction,p_target,p_base} = req.postDataJSON();
          assert.match(p_case,/^[a-f0-9]{64}$/);
          assert.match(p_excerpt,/缺乏盤中價量資料/);
          if (p_metric==='MANUAL') {
            assert.deepEqual([p_target,p_direction,p_base],[null,null,null]);
            evidenceTasks.push({id:task_id,case_hash:p_case,excerpt:p_excerpt,metric:p_metric,status:'PENDING',created_at:stamp});
            return route.fulfill({ headers, json:task_id });
          }
          assert.equal(p_direction,'DOWN');
          assert.equal(p_metric,'TAIEX');
          assert.equal(p_base.value,'12345.67');
          assert.equal(p_target,'2030-01-02');
          evidenceTasks.push({case_hash:p_case,excerpt:p_excerpt,metric:p_metric,direction:p_direction,target:p_target,
            baseline:p_base,status:'PENDING',created_at:stamp});
          return route.fulfill({ headers, json:task_id });
        }
        if (file === '/rest/v1/rpc/aos_evidence_close_v1') {
          assert.deepEqual(req.postDataJSON(),{p_id:task_id});
          evidenceTasks.find(t=>t.id===task_id).status='RESOLVED';
          return route.fulfill({ headers, status:204 });
        }
        if (file === '/rest/v1/rpc/aos_task_read_v1') {
          assert.deepEqual(req.postDataJSON(), { request_id:task_id });
          return route.fulfill({ headers, json:{ request_id:task_id, day, kind:'HOLDINGS', status:'DELIVERED',
            queued_at:stamp, started_at:stamp, finished_at:stamp, report } });
        }
        if (file === '/rest/v1/rpc/aos_task_review_v1') {
          const args = req.postDataJSON();
          assert.equal(args.task_id, task_id);
          const base = { task_id, scope:'RESEARCH_ONLY', schema_version:'AOS_RESEARCH_REVIEW_V1', report_sha256:digest };
          if (!args.review_id) {
            assert.deepEqual(args, { task_id });
            return route.fulfill({ headers, json:receipt ?? { ...base, state:'AWAITING_REVIEW',
              report_sha256:wrongVersion ? '0'.repeat(64) : digest } });
          }
          writes++;
          assert.deepEqual(Object.keys(args).sort(), ['decision','expires_at','reason','report_sha256','review_id','task_id']);
          assert.equal(args.report_sha256, digest);
          assert.equal(args.decision, label === 'desktop' ? 'APPROVE' : 'RETURN');
          assert.equal(args.reason, label === 'desktop' ? null : 'CHECK_SOURCE');
          assert.ok(Date.parse(args.expires_at) > Date.now() && Date.parse(args.expires_at) <= Date.now() + 45000);
          receipt = { ...base, state:args.decision === 'APPROVE' ? 'APPROVED' : 'RETURNED',
            reason:args.reason, review_id:args.review_id, expires_at:args.expires_at, reviewed_at:stamp };
          if (label === 'desktop') return route.abort();
          return route.fulfill({ headers, json:receipt });
        }
        if (file === '/rest/v1/rpc/aos_task_followup_v1') {
          const args = req.postDataJSON();
          assert.equal(args.parent_id, task_id);
          if (args.decision_id) {
            assert.equal(args.decision_id, receipt.review_id);
            assert.deepEqual(Object.keys(args).sort(), ['decision_id','parent_id','valid_until']);
            assert.ok(Date.parse(args.valid_until) > Date.now() && Date.parse(args.valid_until) <= Date.now()+45000);
            followups++;
            if (label === 'mobile') return route.abort();
          } else assert.deepEqual(args, { parent_id:task_id });
          return route.fulfill({ headers, json:{ parent_id:task_id, decision_id:receipt.review_id,
            kind:'HOLDINGS', state:receipt.state, child_id:followups ? '44444444-4444-4444-8444-444444444444' : null,
            child_status:followups ? 'QUEUED' : null, child_day:followups ? day : null } });
        }
        if (file === '/rest/v1/rpc/aos_task_submit_v1') {
          submissions++;
          const body = req.postDataJSON();
          assert.deepEqual(Object.keys(body).sort(), ['expires_at','kind','request_id']);
          assert.equal(body.kind, 'HOLDINGS');
          if (label === 'mobile') {
            meetingId = body.request_id;
            gathering = true;
          }
          assert.match(body.request_id, /^[a-f0-9-]{36}$/);
          assert.ok(Date.parse(body.expires_at) > Date.now() && Date.parse(body.expires_at) <= Date.now() + 45000);
          return route.fulfill({ headers, json:{ request_id:body.request_id, kind:body.kind, day,
            queued_at:stamp, started_at:null, finished_at:null, status:'QUEUED' } });
        }
        if (file === '/rest/v1/rpc/morning_status_v1') return route.fulfill({ headers, json: {
          version:'AOS_MACRO_BRIEF_V1', date:day, at, count:1, headline:'合成晨報', limited:false,
        } });
        if (file === '/rest/v1/rpc/aos_tw_close_status_v1') return route.fulfill({ headers, json: {
          version:'AOS_TW_CLOSE_STATUS_V1', day, at, status:'PUBLISHED', pin:'a'.repeat(64),
        } });
        if (file === '/rest/v1/rpc/aos_hq_research_v1' && interrupt) {
          interrupt = false;
          return route.fulfill({ headers, status:503, json:{ message:'offline' } });
        }
        if (file === '/rest/v1/rpc/aos_hq_research_v1' && (running || gathering)) return route.fulfill({ headers, json: {
          version:'AOS_HQ_RESEARCH_V1', daily:null, meetings:[], reviews:[],
          tasks:[{ request_id:gathering ? meetingId : '22222222-2222-4222-8222-222222222222', kind:'HOLDINGS', day, queued_at:stamp,
            started_at:stamp, finished_at:null, status:'RUNNING', risk_status:null, phase:'CRO' }],
        } });
        if (file === '/rest/v1/rpc/aos_hq_research_v1') return route.fulfill({ headers, json: {
          version:'AOS_HQ_RESEARCH_V1', daily:{ day, status:'PARTIAL' },
          tasks:[{ request_id:task_id, kind:'HOLDINGS', day, queued_at:stamp, started_at:stamp, finished_at:stamp,
            status:'DELIVERED', risk_status:'NORMAL' }],
          reviews:[{ task_id, state:receipt?.state ?? 'AWAITING_REVIEW' }],
          meetings:[{ schema_version:'AOS_MEETING_V1', task_id, kind:'HOLDINGS', day, offsets_us:[0,3,6,9] }],
        } });
        if (file === '/rest/v1/rpc/aos_weekly_status_v1') {
          if (label === 'mobile') return route.fulfill({ headers, body:'null', contentType:'application/json' });
          reads++;
          return route.fulfill({ headers, json: reads === 1
            ? { version:'AOS_WEEKLY_STATUS_V1', weeklyBrief:'DELIVERED', weeklyAlert:'ALERT' }
            : { version:'AOS_WEEKLY_STATUS_V1', weeklyBrief:'DELIVERED', weeklyAlert:'NORMAL', body:'private' } });
        }
        if (file === '/rest/v1/rpc/aos_macro_status_v1') {
          return route.fulfill({ headers, json: {
            version:'AOS_MACRO_STATUS_V1', status:'LIVE', asOf:day, updatedAt:stamp,
            score:56.07, regime:'觀望偏多', label:'脆弱偏多', fredStatus:'ON',
          } });
        }
        if (file === '/rest/v1/rpc/aos_cro_research_status_v1') {
          return route.fulfill({ headers, json: {
            version:'AOS_CRO_RESEARCH_STATUS_V1', status:'LIVE',
            tradeTelemetryStatus:'PASS', tradeTelemetryAt:stamp,
            observationStatus:'OBSERVED', observationAt:stamp,
            researchStatus:'NOT_REQUESTED', researchAt:stamp, researchCount:2,
            counterfactualRegistered:1, counterfactualPublished:0, counterfactualLatestAt:null,
          } });
        }
        if (file === '/rest/v1/rpc/aos_shadow_research_status_v1') {
          return route.fulfill({ headers, json: {
            version:'AOS_SHADOW_RESEARCH_STATUS_V1', status:'LIVE',
            telemetryStatus:'PASS', telemetryAt:stamp,
            runStatus:'PASS', runNavDate:day, runCount:1,
            registeredCount:0, outcomeCount:0, outcomeLatestAt:null,
          } });
        }
      }
      denied.push(file);
      return route.abort();
    });
    if (label === 'mobile') await page.addInitScript(() => {
      window.showDirectoryPicker = undefined;
      if (window !== window.top || location.pathname !== '/weekly-hq.html') return;
      function drop(event) {
        if (typeof event.data !== 'string' || !event.data.startsWith('AOS_REVIEW_')) return;
        event.stopImmediatePropagation();
        window.removeEventListener('message', drop);
      }
      window.addEventListener('message', drop);
      function dropPreview(event) {
        if (event.data !== 'AOS_DEBATE_PREVIEW') return;
        event.stopImmediatePropagation();
        window.removeEventListener('message', dropPreview);
      }
      window.addEventListener('message', dropPreview);
    });
    await page.goto(origin + '/hq.html');
    if (label === 'mobile') {
      await page.click('#tasks');
      await page.locator('.research-plan select').selectOption('daily');
      assert.equal(await page.locator('.research-plan .primary').isVisible(), false);
      await page.getByRole('link', { name:'登入雲端 HQ 指派' }).click();
    } else {
      await page.click('#settings');
      await page.getByRole('link', { name:'獨立登入雲端 HQ' }).click();
    }
    await page.waitForURL(origin + '/weekly-hq.html');
    await page.fill('#email', 'owner@example.invalid');
    await page.fill('#password', 'synthetic-only');
    await page.click('#login');
    const hq = page.frameLocator('iframe');
    if (label === 'mobile') {
      await page.locator('#dispatch').filter({ hasText:'個人研究日報' }).waitFor();
      await page.click('#dispatch-cancel');
    }
    const panel = hq.locator('.quant-status');
    if (label === 'desktop') await panel.filter({ hasText:'週報提醒 · 有提醒' }).waitFor({ timeout:12000 });
    await page.locator('#daily').filter({ hasText:'今日 · 部分交付' }).waitFor();
    await page.locator('#notice').filter({ hasText:label === 'mobile' ? '目前無可核對週報' : '週報未核對' }).waitFor({ timeout:14000 });
    await panel.filter({ hasText:'週報提醒 · 有提醒' }).waitFor({ state:'hidden' });
    await panel.filter({ hasText:'雲端週報未核對' }).waitFor();
    await page.locator('#performance-badge').filter({hasText:'1'}).waitFor();
    await page.click('#performance-open');
    const score=page.locator('#performance');
    await score.getByText('命中率 33.3%').waitFor();
    await score.getByText('平均報酬差 -0.25 個百分點').waitFor();
    await score.getByText('XLE · 預期跑輸 · 符合方向').waitFor();
    assert.ok(await score.evaluate(d=>d.scrollWidth<=d.clientWidth));
    await page.screenshot({path:path.join(output,label+'-performance.png')});
    await score.getByText('將以下 1 筆標為已讀').click();
    await page.locator('#performance-badge').waitFor({state:'hidden'});
    await score.getByText('命中率 33.3%').waitFor();
    await page.keyboard.press('Escape');
    await hq.locator('#tasks').click();
    await hq.locator('.public-task[data-source="live"]').filter({hasText:'雲端已發布'}).waitFor();
    const box = hq.locator('.cloud-task-box[data-source="live"]');
    await box.locator('.cloud-task-review[data-review="awaiting"]').waitFor();
    assert.equal(await page.inputValue('#password'), '');
    assert.equal(await page.evaluate(() => Object.keys(localStorage).some(key => key.includes('auth-token'))), false);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path:path.join(output, label+'-weekly-login.png') });
    await box.locator('.cloud-replay-btn').click();
    const debate = hq.locator('.debate');
    const preview = debate.getByRole('button', { name:'預覽題目與費用' });
    assert.equal(await debate.getByLabel('辯論議題').inputValue(),'US');
    await debate.getByLabel('辯論模式').selectOption('single');
    await preview.click();
    if (label === 'mobile') {
      await debate.getByText('正在開啟免費預覽…').waitFor();
      assert.ok(await preview.isDisabled());
      const login = debate.getByRole('link', { name:'重新登入雲端 HQ' });
      await login.waitFor();
      assert.equal(await login.getAttribute('target'), '_top');
      assert.equal(modelCalls, 0);
      await preview.click();
    }
    await page.locator('#debate p').filter({ hasText:'gemini-helium' }).filter({ hasText:'US$0.048384' }).waitFor();
    await page.click('#debate-cancel');
    assert.equal(modelCalls, 0);
    await debate.getByLabel('辯論議題').selectOption('EVENT');
    await preview.click();
    await page.locator('#debate p').filter({ hasText:'合成晨報' }).filter({ hasText:'來源受限' })
      .filter({ hasText:'33.050' }).filter({ hasText:'合計 -5' }).filter({ hasText:'12345.67' }).filter({ hasText:'+1,234' }).waitFor();
    assert.equal(modelCalls, 0);
    await page.click('#debate-confirm');
    await debate.locator('article').nth(2).filter({ hasText:'合成發言 3' }).waitFor();
    assert.equal(modelCalls, 3);
    await debate.locator('article').first().locator('summary').click();
    await debate.getByText('N2 · 採用，間接傳導｜次則事件').first().waitFor();
    await debate.locator('.debate-status').scrollIntoViewIfNeeded();
    assert.ok(await debate.evaluate(el => el.scrollWidth <= el.clientWidth));
    await page.screenshot({ path:path.join(output, label+'-gemini-debate.png') });
    await debate.getByRole('button', { name:'清除紀錄' }).click();
    assert.equal(await debate.locator('article').count(), 0);
    await debate.getByLabel('辯論模式').selectOption('panel');
    assert.equal(await debate.getByLabel('思考深度',{exact:true}).inputValue(),'medium-medium-low');
    await debate.getByLabel('思考深度',{exact:true}).selectOption('low-none-off');
    for (const market of ['US','CROSS']) {
      await debate.getByLabel('辯論議題').selectOption(market);
      await preview.click();
      await page.locator('#panel-details summary').click();
      await page.locator('#panel-details').filter({hasText:'SPX 5500'}).waitFor();
      await page.click('#debate-cancel');
    }
    await debate.getByLabel('辯論議題').selectOption('EVENT');
    await preview.click();
    await page.locator('#panel-details').filter({hasText:'US$0.055808'}).filter({hasText:'Anthropic'}).waitFor();
    assert.equal(modelCalls,3);
    await page.locator('#panel-details summary').click();
    await page.locator('#panel-details details div').filter({hasText:'合成晨報'}).filter({hasText:'DGS10 樣本不足'}).waitFor();
    await page.click('#debate-cancel');
    assert.equal(modelCalls,3);
    const depth = debate.getByLabel('思考深度',{exact:true});
    await depth.selectOption('custom');
    await debate.getByLabel('GPT 思考深度').selectOption('medium');
    await preview.click();
    await page.locator('#panel-details').filter({hasText:'US$0.057600'}).waitFor();
    await page.click('#debate-cancel');
    assert.equal(modelCalls,3);
    await depth.selectOption('high-high-high');
    await preview.click();
    await page.locator('#panel-details').filter({hasText:'US$0.177152'}).filter({hasText:'US$0.200000'}).filter({hasText:'gpt-6-luna'}).waitFor();
    assert.ok(await page.locator('#debate').evaluate(el=>el.scrollWidth <= el.clientWidth));
    await page.screenshot({path:path.join(output,label+'-panel-preview.png')});
    await page.click('#debate-confirm');
    await page.locator('#debate').filter({hasText:'從第 4 次繼續'}).waitFor();
    assert.equal(modelCalls,7);
    await page.screenshot({path:path.join(output,label+'-panel-resume.png')});
    await page.getByRole('button',{name:'確認付費續跑'}).click();
    await debate.locator('article').nth(5).filter({hasText:'claude-haiku-5-5 · 思考 高'}).waitFor();
    await debate.locator('article').nth(3).filter({hasText:'新引證 TWSE「加權指數收盤」'}).waitFor();
    await debate.locator('article').nth(4).filter({hasText:'假設反例 N2 若利率變動早於新聞發布'}).waitFor();
    const research = debate.locator('.panel-research');
    await research.filter({hasText:'研究摘要 · 尚無定論'}).filter({hasText:'稽核結論 #6'}).waitFor();
    assert.doesNotMatch(await research.innerText(),/未引用/);
    await debate.locator('article').nth(4).filter({hasText:'未來假說 · 待驗證產業差異'}).waitFor();
    assert.ok(await research.evaluate(el=>el.scrollWidth <= el.clientWidth));
    await research.scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,label+'-panel-audit.png')});
    const beforePlayback=modelCalls;
    await page.click('#history-open');
    const archive=page.locator('#debate-history');
    await archive.getByText('完整回放').click();
    await archive.locator('article').nth(5).filter({hasText:'claude-haiku-5-5'}).waitFor();
    await archive.getByText('逐則播放').click();
    await archive.locator('article.speaking').first().waitFor();
    assert.ok(await archive.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await page.screenshot({path:path.join(output,label+'-archive.png')});
    await archive.getByText('關閉',{exact:true}).click();
    assert.equal(modelCalls,beforePlayback);
    await research.getByRole('button',{name:'轉研究任務'}).click({timeout:4000});
    const evidence = page.locator('#evidence');
    await evidence.getByLabel('驗證指標').selectOption('SPX');
    await evidence.getByLabel('美股驗證期限').selectOption('5');
    assert.equal(await evidence.getByLabel('驗證日（臺北）').isVisible(),false);
    await evidence.getByLabel('預期方向').selectOption('UP');
    await page.screenshot({path:path.join(output,label+'-us-register.png')});
    await evidence.locator('#evidence-add').click();
    await evidence.locator('article').filter({hasText:'紐約 · 第 5 交易日'}).waitFor();
    await evidence.getByRole('button',{name:'關閉'}).click();
    await research.getByRole('button',{name:'轉研究任務'}).click();
    await evidence.getByLabel('驗證指標').selectOption('TAIEX');
    assert.equal(await evidence.locator('#evidence-add').isDisabled(),true);
    await evidence.getByLabel('預期方向').selectOption('DOWN');
    await evidence.getByText(/12345.67/).first().waitFor();
    assert.equal(evidenceTasks.length,1);
    await page.screenshot({path:path.join(output,label+'-evidence-register.png')});
    await evidence.locator('#evidence-add').click();
    await evidence.locator('article').filter({hasText:'待盤後驗證 · TWSE'}).waitFor();
    assert.ok(await evidence.evaluate(el=>el.scrollWidth<=el.clientWidth));
    await page.screenshot({path:path.join(output,label+'-evidence.png')});
    await evidence.getByRole('button',{name:'關閉'}).click();
    await research.getByRole('button',{name:'轉研究任務'}).click();
    await evidence.locator('#evidence-add').click();
    await evidence.getByRole('button',{name:'人工結案'}).click();
    await evidence.locator('article').filter({hasText:'人工結案'}).waitFor();
    await evidence.getByRole('button',{name:'關閉'}).click();
    assert.equal(modelCalls,10);
    await debate.getByRole('button',{name:'清除紀錄'}).click();
    await page.locator('#evidence-history').click();
    await evidence.locator('article').filter({hasText:'待盤後驗證 · TWSE'}).waitFor();
    assert.equal(await evidence.locator('#evidence-add').isVisible(),false);
    await evidence.getByRole('button',{name:'關閉'}).click();
    assert.equal(evidenceTasks.length,3);
    assert.equal(evidenceTasks[2].status,'RESOLVED');
    await debate.getByLabel('辯論議題').selectOption('US');
    await preview.click();
    await page.locator('#panel-details').filter({hasText:'自動登記'}).waitFor();
    assert.equal(evidenceTasks.length,3);
    await page.click('#debate-confirm');
    await debate.getByText('未來假說 · 已自動登記 3 筆').waitFor();
    assert.equal(modelCalls,16);
    await debate.getByRole('button',{name:'查看本場驗證任務'}).click();
    await evidence.locator('article').filter({hasText:'第 20 交易日 · 預期跑贏 SPX'}).waitFor();
    assert.equal(evidenceTasks.length,6);
    assert.equal(await evidence.locator('article').count(),3);
    assert.equal(await evidence.locator('#evidence-add').isVisible(),false);
    await page.screenshot({path:path.join(output,label+'-sector-tasks.png')});
    await evidence.getByRole('button',{name:'關閉'}).click();
    await debate.getByRole('button',{name:'清除紀錄'}).click();
    const agenda = hq.locator('.meeting-agenda');
    const choice = agenda.getByRole('combobox', { name:'研究議題' });
    const question = agenda.getByRole('textbox', { name:'自訂研究問題' });
    await question.fill('美股下跌20%應該賣掉哪些股票？');
    assert.equal(await agenda.locator('button.primary').isVisible(), false);
    assert.equal(await choice.inputValue(), '');
    await question.fill('如果全部持倉同步下跌20%，會損失多少？');
    assert.equal(await choice.inputValue(), 'holdings');
    await question.fill(label === 'mobile' ? '台股損益有互相抵銷嗎？' : '晨報能解釋今天的損益嗎？');
    assert.equal(await choice.inputValue(), label === 'mobile' ? 'tw-close' : 'daily');
    await agenda.getByRole('button', { name:'確認研究議題' }).click();
    await page.locator('#dispatch').filter({ hasText:label === 'mobile' ? '台股盤後分析' : '個人研究日報' }).waitFor();
    await page.click('#dispatch-cancel');
    assert.equal(submissions, 0);
    await choice.selectOption('holdings');
    assert.equal(await question.inputValue(), '');
    await agenda.filter({ hasText:'集中度' }).waitFor();
    await agenda.scrollIntoViewIfNeeded();
    assert.ok(await agenda.evaluate(el => el.scrollWidth <= el.clientWidth));
    await page.screenshot({ path:path.join(output, label+'-meeting-agenda.png') });
    if (label === 'mobile') {
      await agenda.getByRole('button', { name:'確認研究議題' }).click();
      await page.click('#dispatch-send');
      await page.locator('#dispatch-result').filter({ hasText:'已受理' }).waitFor();
      await hq.locator('.meeting-stage').filter({ hasText:meetingId.slice(0,8) }).waitFor();
      await hq.locator('.meeting-stage [data-cue="working"]').filter({ hasText:'CRO' }).waitFor();
      await hq.locator('.meeting-stage').filter({ hasText:'已入席' }).waitFor();
      gathering = false;
      await hq.locator('.meeting-stage').scrollIntoViewIfNeeded();
      await hq.locator('.meeting-stage [data-cue="submit"]').first().waitFor();
      await page.screenshot({ path:path.join(output, 'mobile-meeting-playback.png') });
    } else {
      await hq.locator('#close').click();
      await hq.locator('#tasks').click();
      const plan = hq.locator('.research-plan');
      await plan.locator('textarea').fill('請分析我的持倉');
      await plan.getByRole('button', { name:'確認雲端指派' }).click();
      await page.locator('#dispatch').filter({ hasText:'持倉分析' }).waitFor();
      assert.equal(submissions, 0);
      await page.click('#dispatch-send');
      await page.locator('#dispatch-result').filter({ hasText:'已受理' }).waitFor();
      assert.equal(submissions, 1);
      await plan.getByRole('button', { name:'確認雲端指派' }).click();
      await page.locator('#dispatch-result').filter({ hasText:'不會重複送出' }).waitFor();
      assert.equal(await page.locator('#dispatch').isVisible(), false);
      await box.locator('.cloud-replay-btn').click();
    }
    const replay = hq.locator('.meeting-replay[data-source="live"]');
    await replay.waitFor();
    assert.equal(await replay.locator('.replay-event').count(), 10);
    await hq.locator('#close').click();
    await hq.locator('#pending').click();
    const review = page.locator('#review');
    const openReview = hq.getByRole('button', { name:'私人審閱' });
    if (label === 'mobile') {
      await openReview.click();
      await hq.getByRole('link', { name:'重新登入最新版雲端 HQ' }).waitFor();
      assert.equal(await review.isVisible(), false);
      assert.equal(writes, 0);
    }
    await openReview.click();
    await page.click('#review-load');
    await review.filter({ hasText:'無法核對' }).waitFor();
    assert.equal(await page.locator('#review-body').textContent(), '');
    await page.click('#review-close');
    wrongVersion = false;
    await openReview.click();
    await page.click('#review-load');
    await page.locator('#review-body').filter({ hasText:report }).waitFor();
    assert.ok(!(await hq.locator('body').textContent()).includes(report));
    await page.screenshot({ path:path.join(output, label+'-hq-review.png') });
    assert.equal(await page.locator('#review-return').isDisabled(), true);
    if (label === 'mobile') await page.selectOption('#review-reason','CHECK_SOURCE');
    const decision = label === 'mobile' ? '#review-return' : '#review-approve';
    page.once('dialog', d => d.dismiss());
    await page.click(decision);
    assert.equal(writes, 0);
    page.once('dialog', d => d.accept());
    await page.click(decision);
    if (label === 'desktop') await page.click('#review-check');
    await page.locator('#review-status').filter({ hasText:label === 'desktop' ? '已核准' : '已退回' }).waitFor();
    assert.equal(writes, 1);
    await page.click('#review-close');
    const track = hq.getByRole('button', { name:'追蹤決議' });
    await track.click();
    await page.click('#review-track');
    await page.locator('#review-follow').waitFor();
    assert.equal(followups, 0);
    page.once('dialog', d => d.dismiss());
    await page.click('#review-follow');
    assert.equal(followups, 0);
    page.once('dialog', d => d.accept());
    await page.click('#review-follow');
    if (label === 'mobile') await page.click('#review-track');
    await page.locator('#review-status').filter({ hasText:'44444444' }).waitFor();
    assert.equal(await page.isVisible('#review-follow'), false);
    await page.click('#review-close');
    await track.click();
    await page.click('#review-track');
    await page.locator('#review-status').filter({ hasText:'已排隊' }).waitFor();
    assert.equal(followups, 1);
    assert.ok(!(await hq.locator('body').textContent()).includes(receipt.review_id));
    await page.click('#review-close');
    assert.equal(await page.locator('#review-body').textContent(), '');
    await hq.locator('#tasks').click();
    await hq.getByRole('button', { name:'研究成果', exact:true }).click();
    const team = hq.locator('.research-team');
    await team.locator('.dept-status').filter({ hasText:'持倉分析' }).waitFor();
    assert.equal(await team.locator('.dept-member').filter({ hasText:'團隊已交付' }).count(), 3);
    interrupt = true;
    await page.locator('#notice').filter({ hasText:'日報及研究任務未核對' }).waitFor();
    await team.locator('.dept-status').filter({ hasText:'雲端手動研究未核對' }).waitFor();
    assert.equal(await page.locator('#daily').textContent(), '');
    running = true;
    await team.locator('.dept-status').filter({ hasText:'CIO → CRO' }).waitFor();
    assert.doesNotMatch(await page.innerText('#notice'), /日報及研究任務未核對/);
    if (label === 'mobile') assert.match(await page.innerText('#notice'), /目前無可核對週報/);
    assert.equal(await team.locator('.dept-member').filter({ hasText:'風險檢查中' }).count(), 1);
    await team.locator('.row').filter({ hasText:'Aria Roy' }).getByText('風險檢查中').waitFor();
    await hq.locator('#rooms [data-id="risk"] .active-research[data-source="cloud"]').waitFor({ state: 'attached' });
    assert.equal(await hq.locator('.pin[data-id="risk"] .active-research[data-source="cloud"]').count(), 1);
    assert.equal(await hq.locator('#rooms [data-id="cio"] .active-research').count(), 0);
    if (label === 'mobile') assert.equal(await hq.locator('#directory [data-id="risk"] .active-research[data-source="cloud"]').count(), 1);
    await team.locator('.row').filter({ hasText:'Aria Roy' }).click();
    const ariaPeer = hq.locator('.member-cloud-research .handoff-peer');
    await ariaPeer.filter({ hasText:'查看上一階段 · Noah Kim' }).waitFor();
    await ariaPeer.click();
    await hq.locator('.member-cloud-research .handoff-peer').filter({ hasText:'查看目前負責人 · Aria Roy' }).waitFor();
    await hq.locator('#back').click();
    await hq.locator('.macro-entry').click();
    await hq.locator('.macro-panel').filter({ hasText:'今日晨報 1 則' }).waitFor();
    await hq.locator('#morning-summary').filter({hasText:'昨日美股驗證'}).waitFor({state:'attached'});
    await hq.locator('#rooms [data-id="eng"] .eng-badge[data-eng="ok"]').filter({ hasText:'CI 正常' }).waitFor({ state:'attached' });
    await hq.locator('.badge[data-real="true"]').filter({ hasText:'真實優先' }).waitFor();
    await hq.locator('#pending').click();
    assert.equal(await hq.locator('.task-switch [data-sim-tab="true"]:visible').count(), 0);
    await hq.locator('.cloud-review-box').waitFor();
    await hq.locator('#agents').click();
    await hq.locator('.members .row').filter({ hasText:'Jules King' }).click();
    await hq.locator('.real-member-card[data-source="real-first"]').filter({ hasText:'待命中' }).waitFor();
    assert.equal(await hq.locator('.assignment').isVisible(), false);
    await hq.locator('#back').click();
    await hq.locator('.members .row').filter({ hasText:'Kai Wong' }).click();
    await hq.locator('.eng-member-status[data-source="live"]').waitFor();
    assert.ok(await hq.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
    await hq.getByRole('button', { name:'查看部門' }).click();
    await hq.locator('.eng-status[data-source="live"]').waitFor();
    assert.ok(await hq.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
    assert.doesNotMatch(await page.innerText('body'), /private/);
    if (label === 'mobile') {
      await page.evaluate(() => window.dispatchEvent(new Event('offline')));
      assert.equal(await page.locator('iframe').count(), 0);
      assert.equal(await page.locator('#daily').textContent(), '');
      await page.evaluate(() => window.dispatchEvent(new Event('online')));
      await page.locator('#daily').filter({ hasText:'無可核對紀錄' }).waitFor();
    }
    await page.click('#logout');
    await page.locator('#login:enabled').waitFor();
    assert.equal(await page.locator('#daily').textContent(), '');
    assert.equal(await page.locator('#performance-notice').textContent(), '');
    assert.equal(await page.locator('#performance-content').textContent(), '');
    await page.evaluate(() => window.dispatchEvent(new Event('online')));
    assert.equal(await page.locator('iframe').count(), 0);
    assert.ok(signedOut);
    assert.equal(submissions, 1);
    assert.deepEqual(denied, []);
    await page.close();
  }
} finally {
  await browser.close();
}
