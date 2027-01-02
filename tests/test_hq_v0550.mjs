import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { classifyAutoDebate, parseEvidenceMeta, speakerPlaybackInfo, validateHistorySummary } from '../assets/hq/auto-debate.mjs';
import { life, projectReplay } from '../assets/hq/life.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

test('P0 classifyAutoDebate distinguishes waiting, running, done, failed, budget exhausted, and weekend closed', () => {
  const base = {
    day: '2027-01-01', // Friday Taipei
    daily: 200000,
    monthly: 5000000,
    used: 0,
    month_used: 120000,
    cron_active: true,
    min_auto_reserve_usd_micros: 144384,
    missing_inputs: ['MUSE_V2'],
    auto_status: 'WAITING_DATA',
    auto_reason: 'MUSE_V2',
    runs: [],
  };

  // 1. Waiting for data from server auto_status
  const waiting = classifyAutoDebate(base);
  assert.equal(waiting.status, 'WAITING_DATA');
  assert.match(waiting.schedule, /08:35/);
  assert.match(waiting.mode, /三模型/);
  assert.match(waiting.depth, /標準/);
  assert.equal(waiting.budget.daily, 200000);
  assert.equal(waiting.budget.monthly, 5000000);

  // 2. Running (server auto_status = RUNNING)
  const running = classifyAutoDebate({
    ...base,
    used: 144384,
    auto_status: 'RUNNING',
    auto_reason: null,
    missing_inputs: [],
    runs: [{ seq: 10, started: '2027-01-01T00:35:10Z', kind: 'AUTO', source: 'US', amount: 144384, state: 'RESERVED', current_step: 1, current_role: 'CIO', current_model: 'gemini-helium' }],
  });
  assert.equal(running.status, 'RUNNING');
  assert.equal(running.runningAuto?.seq, 10);

  // 3. Done (server auto_status = DONE)
  const done = classifyAutoDebate({
    ...base,
    used: 55808,
    auto_status: 'DONE',
    auto_reason: null,
    missing_inputs: [],
    runs: [{ seq: 11, started: '2027-01-01T00:35:10Z', kind: 'AUTO', source: 'US', amount: 55808, state: 'DONE', seen_at: null }],
  });
  assert.equal(done.status, 'DONE');
  assert.equal(done.todayAuto?.seq, 11);
  assert.equal(done.latestDone?.seq, 11);

  // 4. Failed / Interrupted (server auto_status = FAILED)
  const failed = classifyAutoDebate({
    ...base,
    used: 31000,
    auto_status: 'FAILED',
    auto_reason: 'MAX_TOKENS',
    missing_inputs: [],
    runs: [{ seq: 12, started: '2027-01-01T00:35:10Z', kind: 'AUTO', source: 'US', amount: 31000, state: 'INTERRUPTED', step: 2, stage: 'RESPONSE', reason: 'MAX_TOKENS' }],
  });
  assert.equal(failed.status, 'FAILED');

  // 5. Budget exhausted (daily cap or monthly cap)
  const dayCap = classifyAutoDebate({ ...base, used: 200000, auto_status: 'BUDGET_EXHAUSTED', auto_reason: 'DAY' });
  assert.equal(dayCap.status, 'BUDGET_EXHAUSTED');
  assert.equal(dayCap.budget.exhausted, 'DAILY');

  const monthCap = classifyAutoDebate({ ...base, used: 0, month_used: 5000000, auto_status: 'BUDGET_EXHAUSTED', auto_reason: 'MONTH' });
  assert.equal(monthCap.status, 'BUDGET_EXHAUSTED');
  assert.equal(monthCap.budget.exhausted, 'MONTHLY');

  // 6. Weekend closed (server auto_status = CLOSED)
  const sat = classifyAutoDebate({ ...base, day: '2027-01-02', auto_status: 'CLOSED', auto_reason: 'WEEKEND' });
  assert.equal(sat.status, 'CLOSED');
  assert.match(sat.label, /休市/);

  // 7. Fail-closed summary validator rejects malformed payloads
  assert.equal(validateHistorySummary(null), false);
  assert.equal(validateHistorySummary({ ...base, used: -1 }), false);
  assert.equal(validateHistorySummary({ ...base, runs: 'bad' }), false);
  assert.equal(validateHistorySummary(base), true);
});

test('P1 parseEvidenceMeta extracts exact source and date from Muse news, US close, TWSE/TPEx, and synthetic items', () => {
  const news = parseEvidenceMeta(
    'N1',
    '美國科技股走強｜費半收紅帶動 AI 供應鏈｜Reuters｜2027-01-01T00:15:00.000Z',
    'US',
    ['N2'],
  );
  assert.equal(news.source, 'Reuters');
  assert.match(news.date, /2027-01-01 08:15/);
  assert.equal(news.title, '美國科技股走強');
  assert.equal(news.isLate, false);

  const lateNews = parseEvidenceMeta(
    'N2',
    '盤後消息｜收盤後發布｜Bloomberg｜2026-12-31T22:00:00.000Z',
    'US',
    ['N2'],
  );
  assert.equal(lateNews.isLate, true);
  assert.equal(lateNews.source, 'Bloomberg');

  const usa = parseEvidenceMeta(
    'USA',
    '2026-12-31 紐約 Yahoo Finance 收盤（非即時）及 FRED 美債與廣義美元｜SPX 5900；2026-12-30 DGS10 4.52%',
    'US',
  );
  assert.equal(usa.date, '2026-12-31（紐約收盤）');
  assert.match(usa.source, /Yahoo Finance/);
  assert.match(usa.source, /FRED/);

  const twse = parseEvidenceMeta('TWSE', '2026-12-31 TWSE · 加權指數收盤 23000 點；2026-12-30 FRED DGS10 4.5%', 'CROSS');
  assert.equal(twse.date, '2026-12-31');
  assert.match(twse.source, /TWSE/);

  const synthetic = parseEvidenceMeta('A', '某事件帶動板塊上漲', '');
  assert.equal(synthetic.date, '合成範例');
  assert.equal(synthetic.source, '合成證據');
});

test('P2 auto debate running brings CIO/CRO/AUDITOR into 1F meeting room without fabricating speaker, and replay projects real turn/model/cross-exam', () => {
  const sim = simulation();
  const world = life(0);
  // Auto debate RESERVED -> liveSession with phase: null, autoRunning: true
  let scene;
  for (let i = 0; i <= 180; i++) {
    const t = i * 0.25;
    const frame = { ...sim.read(t), liveSession: { phase: null, autoRunning: true } };
    scene = world.advance(t, frame);
  }
  assert.equal(scene.lit, true);
  assert.equal(scene.liveGroup.present.length, 3);
  assert.equal(scene.liveGroup.lead, undefined, 'must not fabricate a speaking agent while AUTO run is RESERVED');
  for (const id of [4, 6, 12]) {
    assert.equal(scene.people[id].chat, false);
    assert.equal(scene.people[id].floorId, 1);
  }

  // Real playback speaker info with cross-examination targets
  const replayState = {
    playing: true,
    index: 4, // #5 CRO (round 2), replies to #4 (CIO)
    models: ['gemini-helium', 'gpt-6-luna', 'claude-haiku-5-5'],
    depth: 'medium-medium-low',
    turns: [
      { role: 'CIO', stance: 'FOR', reply_to: [], refs: ['N1'], text: '第一輪投資長' },
      { role: 'CRO', stance: 'AGAINST', reply_to: [1], refs: ['N1'], text: '第一輪風控長｜回應#1 真的嗎？' },
      { role: 'AUDITOR', stance: 'OPEN', reply_to: [1, 2], refs: ['N1'], text: '第一輪稽核｜回應#1 查證｜回應#2 補充' },
      { role: 'CIO', stance: 'FOR', reply_to: [3], refs: ['N1', 'USA'], text: '第二輪投資長｜檢驗：新引證 USA「SPX」→觀察｜回應#3 補充' },
      { role: 'CRO', stance: 'AGAINST', reply_to: [4], refs: ['N1', 'USA'], text: '第二輪風控長｜檢驗：假設反例 N1 若延後，則不成立｜回應#4 是否忽略匯率？' },
      { role: 'AUDITOR', stance: 'OPEN', reply_to: [4, 5], refs: ['N1', 'USA'], text: '第二輪稽核｜檢驗：假設反例 USA 若修正，則保守｜回應#4 確認｜回應#5 同意' },
    ],
  };
  const info = speakerPlaybackInfo(replayState);
  assert.equal(info.role, 'CRO');
  assert.equal(info.model, 'gpt-6-luna');
  assert.equal(info.round, 2);
  assert.equal(info.turnNumber, 5);
  assert.deepEqual(info.replyActors, ['CIO']);
  assert.match(info.challenge, /假設反例/);

  const projected = projectReplay(scene, null, info);
  assert.equal(projected.lit, true);
  assert.equal(projected.people[6].chat, true, 'CRO speaks on turn #5');
  assert.match(projected.people[6].label, /#5/);
  assert.match(projected.people[6].label, /gpt-6-luna/);
  assert.equal(projected.people[4].chat, false);
  assert.match(projected.people[4].label, /受質詢/);

  // Backward compatibility: string speaker still works
  const legacy = projectReplay(scene, null, 'CIO');
  assert.equal(legacy.people[4].chat, true);
  assert.match(legacy.people[4].label, /辯論發言/);
});

test('R-8 HQ integration preserves offline CSP on hq.html and authorized RPC boundaries on weekly-hq.html', () => {
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');
  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(weeklyHtml, /aos_debate_history_v1/);
  assert.match(weeklyHtml, /aos_research_performance_v1/);
  assert.match(weeklyHtml, /history-badge/);
});
