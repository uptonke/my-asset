import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  classifyAutoDebate,
  formatDebateFailure,
  serverUnreadState,
  validateHistorySummary,
} from '../assets/hq/auto-debate.mjs';
import { life } from '../assets/hq/life.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

const baseSummary = {
  day: '2027-01-02',
  daily: 200000,
  monthly: 5000000,
  used: 0,
  month_used: 0,
  cron_active: true,
  min_auto_reserve_usd_micros: 144384,
  missing_inputs: [],
  auto_status: 'READY',
  auto_reason: null,
  runs: [],
};

test('ADR 0056 classifyAutoDebate uses authoritative server auto_status and never guesses schedule locally', () => {
  // Missing auto_status (legacy shape) fails closed to UNKNOWN rather than guessing client-side
  const legacy = { day: '2027-01-02', daily: 200000, monthly: 5000000, used: 0, month_used: 0, runs: [] };
  assert.equal(validateHistorySummary(legacy), true);
  const unknown = classifyAutoDebate(legacy);
  assert.equal(unknown.status, 'UNKNOWN');
  assert.equal(unknown.runningAuto, null);
  assert.equal(unknown.liveProgress, null);

  // DISABLED (cron_active: false)
  const disabled = classifyAutoDebate({ ...baseSummary, cron_active: false, auto_status: 'DISABLED', auto_reason: 'CRON_INACTIVE' });
  assert.equal(disabled.status, 'DISABLED');
  assert.equal(disabled.cronActive, false);
  assert.match(disabled.label, /停用/);

  // CLOSED (WEEKEND vs US_HOLIDAY)
  const weekend = classifyAutoDebate({ ...baseSummary, auto_status: 'CLOSED', auto_reason: 'WEEKEND' });
  assert.equal(weekend.status, 'CLOSED');
  assert.match(weekend.label, /週末/);
  const holiday = classifyAutoDebate({ ...baseSummary, auto_status: 'CLOSED', auto_reason: 'US_HOLIDAY' });
  assert.equal(holiday.status, 'CLOSED');
  assert.match(holiday.label, /國定假日|美股休市/);

  // BUDGET_EXHAUSTED (DAY vs MONTH) exposes exact min_auto_reserve_usd_micros
  const dayBudget = classifyAutoDebate({ ...baseSummary, used: 56000, auto_status: 'BUDGET_EXHAUSTED', auto_reason: 'DAY' });
  assert.equal(dayBudget.status, 'BUDGET_EXHAUSTED');
  assert.equal(dayBudget.budget.minAutoReserve, 144384);
  assert.match(dayBudget.detail, /0\.144384/);
  const monthBudget = classifyAutoDebate({ ...baseSummary, month_used: 4900000, auto_status: 'BUDGET_EXHAUSTED', auto_reason: 'MONTH' });
  assert.equal(monthBudget.status, 'BUDGET_EXHAUSTED');
  assert.match(monthBudget.label, /本月/);

  // WAITING_DATA lists exact missing_inputs
  const waitingData = classifyAutoDebate({
    ...baseSummary,
    auto_status: 'WAITING_DATA',
    auto_reason: 'MUSE_V2',
    missing_inputs: ['MUSE_V2', 'US_CLOSE'],
  });
  assert.equal(waitingData.status, 'WAITING_DATA');
  assert.deepEqual(waitingData.missingInputs, ['MUSE_V2', 'US_CLOSE']);
  assert.match(waitingData.detail, /Muse V2/);
  assert.match(waitingData.detail, /美股收盤/);

  // WAITING (BEFORE_WINDOW), READY, MISSED (WINDOW_ENDED)
  assert.equal(classifyAutoDebate({ ...baseSummary, auto_status: 'WAITING', auto_reason: 'BEFORE_WINDOW' }).status, 'WAITING');
  assert.equal(classifyAutoDebate({ ...baseSummary, auto_status: 'READY', auto_reason: null }).status, 'READY');
  assert.equal(classifyAutoDebate({ ...baseSummary, auto_status: 'MISSED', auto_reason: 'WINDOW_ENDED' }).status, 'MISSED');
});

test('ADR 0056 RUNNING exposes real current_step/role/model/updated_at and UNCONFIRMED stops live animation', () => {
  const runRow = {
    seq: 77,
    started: '2027-01-02T00:35:05Z',
    updated_at: '2027-01-02T00:35:40Z',
    seen_at: null,
    kind: 'AUTO',
    source: 'US',
    amount: 144384,
    state: 'RESERVED',
    current_step: 2,
    current_role: 'CRO',
    current_model: 'gpt-6-luna',
    step: null,
    stage: null,
    reason: null,
  };
  const running = classifyAutoDebate({
    ...baseSummary,
    used: 144384,
    auto_status: 'RUNNING',
    auto_reason: null,
    runs: [runRow],
  });
  assert.equal(running.status, 'RUNNING');
  assert.equal(running.runningAuto?.seq, 77);
  assert.equal(running.liveProgress?.step, 2);
  assert.equal(running.liveProgress?.role, 'CRO');
  assert.equal(running.liveProgress?.model, 'gpt-6-luna');
  assert.equal(running.liveProgress?.updatedAt, '2027-01-02T00:35:40Z');

  // UNCONFIRMED (NO_RECEIPT after 4m) MUST NOT animate speaking even though legacy state === 'RESERVED'
  const unconfirmed = classifyAutoDebate({
    ...baseSummary,
    used: 144384,
    auto_status: 'UNCONFIRMED',
    auto_reason: 'NO_RECEIPT',
    runs: [{ ...runRow, current_step: null, current_role: null, current_model: null }],
  });
  assert.equal(unconfirmed.status, 'UNCONFIRMED');
  assert.equal(unconfirmed.runningAuto, null);
  assert.equal(unconfirmed.liveProgress, null);
  assert.match(unconfirmed.detail, /不自動重送|停止/);

  // UNCONFIRMED (DISPATCHED without reservation)
  const dispatched = classifyAutoDebate({
    ...baseSummary,
    auto_status: 'UNCONFIRMED',
    auto_reason: 'DISPATCHED',
    runs: [],
  });
  assert.equal(dispatched.status, 'UNCONFIRMED');
  assert.equal(dispatched.runningAuto, null);
  assert.equal(dispatched.liveProgress, null);
});

test('ADR 0056 formatDebateFailure maps safe step/stage/reason codes and serverUnreadState tracks seen_at', () => {
  const f1 = formatDebateFailure({ step: 2, stage: 'RESPONSE', reason: 'MAX_TOKENS' });
  assert.match(f1, /第 2 步/);
  assert.match(f1, /CRO|OpenAI/);
  assert.match(f1, /輸出上限/);

  const f2 = formatDebateFailure({ step: 4, stage: 'HTTP_503', reason: 'UNVERIFIED' });
  assert.match(f2, /第 4 步/);
  assert.match(f2, /HTTP 503/);

  const f3 = formatDebateFailure({ step: 3, stage: 'PROGRESS', reason: 'UNVERIFIED' });
  assert.match(f3, /進度/);

  assert.equal(formatDebateFailure({ step: null, stage: null, reason: null }), '');

  const failed = classifyAutoDebate({
    ...baseSummary,
    used: 12000,
    auto_status: 'FAILED',
    auto_reason: 'MAX_TOKENS',
    runs: [{
      seq: 80,
      started: '2027-01-02T00:35:05Z',
      updated_at: '2027-01-02T00:36:00Z',
      seen_at: null,
      kind: 'AUTO',
      source: 'US',
      amount: 12000,
      state: 'INTERRUPTED',
      current_step: null,
      current_role: null,
      current_model: null,
      step: 2,
      stage: 'RESPONSE',
      reason: 'MAX_TOKENS',
    }],
  });
  assert.equal(failed.status, 'FAILED');
  assert.match(failed.failureDiagnostic, /第 2 步/);
  assert.match(failed.failureDiagnostic, /輸出上限/);

  // Cross-device server seen_at unread calculation
  const unread = serverUnreadState({
    ...baseSummary,
    runs: [
      { seq: 91, started: '2027-01-02T00:36:00Z', kind: 'AUTO', source: 'US', amount: 50000, state: 'DONE', seen_at: null },
      { seq: 90, started: '2027-01-01T00:36:00Z', kind: 'PANEL', source: 'US', amount: 40000, state: 'DONE', seen_at: '2027-01-01T01:00:00Z' },
      { seq: 89, started: '2026-12-31T00:36:00Z', kind: 'AUTO', source: 'US', amount: 40000, state: 'DONE', seen_at: null },
      { seq: 88, started: '2026-12-30T00:36:00Z', kind: 'AUTO', source: 'US', amount: 10000, state: 'INTERRUPTED', seen_at: null },
    ],
  });
  assert.equal(unread.count, 2);
  assert.equal(unread.latestSeq, 91);
  assert.deepEqual(unread.seqs, [91, 89]);
});

test('ADR 0056 3D Meeting Room animates real current_role/step/model during RUNNING and stops when UNCONFIRMED clears liveSession', () => {
  const sim = simulation();
  const world = life(0);
  let scene;
  for (let i = 0; i <= 180; i++) {
    const t = i * 0.25;
    const frame = {
      ...sim.read(t),
      liveSession: { autoRunning: true, phase: 'CRO', step: 2, model: 'gpt-6-luna' },
    };
    scene = world.advance(t, frame);
  }
  assert.equal(scene.lit, true);
  assert.equal(scene.liveGroup.present.length, 3);
  assert.equal(scene.liveGroup.lead, 6);
  assert.equal(scene.people[6].chat, true);
  assert.match(scene.people[6].label, /#2\/6/);
  assert.match(scene.people[6].label, /gpt-6-luna/);

  // UNCONFIRMED clears liveSession -> speaking stops immediately
  const after = world.advance(45.5, { ...sim.read(45.5), liveSession: null });
  assert.equal(after.lit, false);
  assert.equal(after.people[6].chat, false);
});
