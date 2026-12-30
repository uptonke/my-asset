import { projectReplay } from '../assets/hq/life.mjs';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import * as canonicalMeeting from '../aos/meeting.mjs';
import * as hqCloudTasks from '../assets/hq/cloud-tasks.mjs';
import * as meetingReplayMod from '../assets/hq/meeting-replay.mjs';

const req1 = '11111111-1111-4111-8111-111111111111';
const req2 = '22222222-2222-4222-8222-222222222222';
const req3 = '33333333-3333-4333-8333-333333333333';
const taipeiToday = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(Date.now());
const baseQueued = taipeiToday + 'T00:00:00Z';
const baseStarted = taipeiToday + 'T00:00:02Z';
const baseFinished = taipeiToday + 'T00:00:10Z';

function sampleTask(overrides = {}) {
  return {
    request_id: req1,
    kind: 'DAILY',
    day: taipeiToday,
    queued_at: baseQueued,
    started_at: baseStarted,
    finished_at: baseFinished,
    status: 'DELIVERED',
    risk_status: 'NORMAL',
    ...overrides,
  };
}

function sampleMeetingRow(overrides = {}) {
  return {
    schema_version: 'AOS_MEETING_V1',
    task_id: req1,
    kind: 'DAILY',
    day: taipeiToday,
    offsets_us: [0, 3, 3, 9],
    ...overrides,
  };
}

test('browser copy assets/hq/aos-meeting.mjs is byte-for-byte identical to aos/meeting.mjs', () => {
  assert.deepEqual(
    readFileSync('assets/hq/aos-meeting.mjs'),
    readFileSync('aos/meeting.mjs'),
  );
});

test('cloudMeetingSummary enforces strict envelope, freshness, task binding, and allowlist', () => {
  const now = Date.now();
  const tasks = {
    sent: now,
    tasks: [
      sampleTask({ request_id: req1, kind: 'DAILY', status: 'PARTIAL' }),
      sampleTask({ request_id: req2, kind: 'HOLDINGS', status: 'DELIVERED' }),
      sampleTask({ request_id: req3, kind: 'HOLDINGS', status: 'BLOCKED', finished_at: baseFinished, risk_status: null }),
    ],
  };

  const valid = hqCloudTasks.cloudMeetingSummary({
    version: 'AOS_CLOUD_MEETINGS_V1',
    sent: now,
    meeting: sampleMeetingRow({ task_id: req1, kind: 'DAILY', offsets_us: [0, 3, 3, 9] }),
  }, tasks, now);
  assert.ok(valid);
  assert.equal(valid.task_id, req1);
  assert.equal(valid.kind, 'DAILY');
  assert.equal(valid.day, taipeiToday);
  assert.equal(valid.status, 'PARTIAL');
  assert.deepEqual(valid.offsets_us, [0, 3, 3, 9]);
  assert.equal(valid.events.length, 10);
  assert.deepEqual(valid.events.map(e => e.seq), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);

  const validHoldings = hqCloudTasks.cloudMeetingSummary({
    version: 'AOS_CLOUD_MEETINGS_V1',
    sent: now,
    meeting: sampleMeetingRow({ task_id: req2, kind: 'HOLDINGS', offsets_us: [0, 1200, 2400, 5000] }),
  }, tasks, now);
  assert.ok(validHoldings);
  assert.equal(validHoldings.task_id, req2);

  // Explicit null clear is valid
  const cleared = hqCloudTasks.cloudMeetingSummary({
    version: 'AOS_CLOUD_MEETINGS_V1',
    sent: now,
    meeting: null,
  }, tasks, now);
  assert.deepEqual(cleared, { sent: now, meeting: null, task_id: null, events: null });

  // Fail closed on malformed/tampered/private/cross-task/stale envelopes
  const rejects = [
    null,
    {},
    { version: 'AOS_CLOUD_MEETINGS_V2', sent: now, meeting: sampleMeetingRow() },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now + 1, meeting: sampleMeetingRow() },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now - 15001, meeting: sampleMeetingRow() },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow(), body: 'private' },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow(), ticker: '2330' },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow(), name: 'Noah' },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow(), amount: 100 },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow(), reason: 'x' },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow(), account: 'u1' },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: { ...sampleMeetingRow(), body: 'secret' } },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow({ task_id: req3, kind: 'HOLDINGS' }) },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow({ task_id: '44444444-4444-4444-8444-444444444444' }) },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow({ kind: 'HOLDINGS' }) },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow({ day: '2026-01-01' }) },
    { version: 'AOS_CLOUD_MEETINGS_V1', sent: now, meeting: sampleMeetingRow({ offsets_us: [0, 5, 4, 9] }) },
  ];
  for (const bad of rejects) {
    assert.equal(hqCloudTasks.cloudMeetingSummary(bad, tasks, now), null);
  }
  assert.equal(hqCloudTasks.cloudMeetingSummary({
    version: 'AOS_CLOUD_MEETINGS_V1',
    sent: now,
    meeting: sampleMeetingRow(),
  }, null, now), null);
});

test('connectCloudTasks handles AOS_CLOUD_MEETINGS_V1 without mutating tasks, clears on revoke/null/tamper, and supports selectMeeting', () => {
  const prevWindow = globalThis.window;
  const prevLocation = globalThis.location;
  const prevHistory = globalThis.history;
  const prevBC = globalThis.BroadcastChannel;
  const key = 'cloud-tasks-' + req1;
  const channels = [];
  class FakeBC {
    constructor(name) {
      this.name = name;
      this.sent = [];
      this.closed = false;
      channels.push(this);
    }
    postMessage(msg) { this.sent.push(msg); }
    close() { this.closed = true; }
  }
  const win = new EventTarget();
  win.BroadcastChannel = FakeBC;
  globalThis.window = win;
  globalThis.BroadcastChannel = FakeBC;
  globalThis.location = { hash: '#' + key, pathname: '/hq.html', search: '' };
  globalThis.history = { state: null, replaceState() {} };

  try {
    const updates = [];
    let control = null;
    assert.equal(hqCloudTasks.connectCloudTasks((tasks, reviews, meeting) => {
      updates.push({ tasks, reviews, meeting });
    }, null, api => { control = api; }), true);
    const ch = channels[0];
    assert.ok(ch);
    assert.ok(control && typeof control.selectMeeting === 'function');

    const now = Date.now();
    ch.onmessage({
      data: {
        version: 'AOS_CLOUD_TASKS_V1',
        sent: now - 30,
        tasks: [sampleTask({ request_id: req1, kind: 'DAILY', status: 'DELIVERED' })],
      },
    });
    assert.equal(updates.at(-1).tasks.tasks.length, 1);
    assert.equal(updates.at(-1).meeting, null);

    // Valid meeting message
    ch.onmessage({
      data: {
        version: 'AOS_CLOUD_MEETINGS_V1',
        sent: now - 20,
        meeting: sampleMeetingRow({ task_id: req1, kind: 'DAILY' }),
      },
    });
    assert.equal(updates.at(-1).meeting?.task_id, req1);
    assert.equal(updates.at(-1).meeting?.events?.length, 10);

    // Explicit null clears meeting without closing channel
    ch.onmessage({
      data: {
        version: 'AOS_CLOUD_MEETINGS_V1',
        sent: now - 15,
        meeting: null,
      },
    });
    assert.equal(updates.at(-1).meeting, null);
    assert.equal(ch.closed, false);

    // Re-attach meeting then drop task from AOS_CLOUD_TASKS_V1 (revocation / policy change) -> immediately clears meeting
    ch.onmessage({
      data: {
        version: 'AOS_CLOUD_MEETINGS_V1',
        sent: now - 10,
        meeting: sampleMeetingRow({ task_id: req1, kind: 'DAILY' }),
      },
    });
    assert.equal(updates.at(-1).meeting?.task_id, req1);

    ch.onmessage({
      data: {
        version: 'AOS_CLOUD_TASKS_V1',
        sent: now - 5,
        tasks: [],
      },
    });
    assert.equal(updates.at(-1).meeting, null);
    assert.equal(ch.closed, false);

    // selectMeeting validates UUIDv4 and posts AOS_CLOUD_MEETING_SELECT_V1
    assert.equal(control.selectMeeting('not-a-uuid'), false);
    assert.equal(control.selectMeeting(req2), true);
    assert.deepEqual(ch.sent.at(-1), { version: 'AOS_CLOUD_MEETING_SELECT_V1', task_id: req2 });

    // Tampered meeting payload fails closed and stops channel
    ch.onmessage({
      data: {
        version: 'AOS_CLOUD_MEETINGS_V1',
        sent: now - 2,
        meeting: { ...sampleMeetingRow({ task_id: req1 }), secret: 'nope' },
      },
    });
    assert.equal(ch.closed, true);
    assert.equal(updates.at(-1).tasks, null);
    assert.equal(updates.at(-1).meeting, null);
    assert.equal(control, null);
  } finally {
    globalThis.window = prevWindow;
    globalThis.location = prevLocation;
    globalThis.history = prevHistory;
    globalThis.BroadcastChannel = prevBC;
  }
});

test('meeting-replay deduplicates, separates timing, maps roles safely, ignores identical polls, and cancels on switch/clear', () => {
  // Deduplication, sorting & unmapped actor fallback
  const raw = [
    { task_id: req1, seq: 3, offset_us: 3, type: 'SUBMIT', actor: 'CIO' },
    { task_id: req1, seq: 1, offset_us: 0, type: 'START' },
    { task_id: req1, seq: 3, offset_us: 3, type: 'SUBMIT', actor: 'CIO' },
    { task_id: req1, seq: 2, offset_us: 0, type: 'JOIN', actor: 'UNKNOWN_ROLE' },
  ];
  const normalized = meetingReplayMod.normalizeReplayEvents(raw);
  assert.deepEqual(normalized.map(e => e.seq), [1, 2, 3]);
  const unknownView = meetingReplayMod.describeReplayEvent(normalized[1]);
  assert.equal(unknownView.member, null);
  assert.match(unknownView.text, /UNKNOWN_ROLE/);

  // Relative formatting never claims an absolute clock timestamp
  assert.equal(meetingReplayMod.formatOffsetUs(0), '+0 µs');
  assert.equal(meetingReplayMod.formatOffsetUs(9), '+9 µs');
  assert.equal(meetingReplayMod.formatOffsetUs(1500), '+1.50 ms');
  assert.equal(meetingReplayMod.formatOffsetUs(2500000), '+2.50 s');

  // Controller with fake timers: no restart on poll, cancels timers on switch or null
  const scheduled = new Map();
  let nextTimerId = 1;
  const fakeTimers = {
    setTimeout(fn, ms) {
      const id = nextTimerId++;
      scheduled.set(id, { fn, ms });
      return id;
    },
    clearTimeout(id) {
      scheduled.delete(id);
    },
  };
  const states = [];
  const ctrl = meetingReplayMod.createMeetingReplayController(state => states.push(state), {
    stepMs: 500,
    timers: fakeTimers,
  });

  const events1 = canonicalMeeting.meetingReplay(sampleTask({ request_id: req1, kind: 'DAILY' }), sampleMeetingRow({ task_id: req1, kind: 'DAILY' }));
  const m1 = { sent: 1000, task_id: req1, kind: 'DAILY', day: taipeiToday, status: 'DELIVERED', offsets_us: [0, 3, 3, 9], events: events1 };

  ctrl.sync(m1);
  assert.equal(ctrl.state.playing, true);
  assert.equal(ctrl.state.stepIndex, 0);
  assert.equal(ctrl.state.submitting, null);
  assert.equal(scheduled.size, 1);

  // Step forward to seq 3 (SUBMIT CIO)
  const stepOnce = () => {
    const [id, item] = scheduled.entries().next().value;
    scheduled.delete(id);
    item.fn();
  };
  stepOnce(); // seq 2 (JOIN CIO)
  assert.equal(ctrl.state.stepIndex, 1);
  ctrl.suspend(true);
  assert.equal(scheduled.size, 0);
  ctrl.suspend(false);
  assert.equal(scheduled.size, 1);
  assert.equal(ctrl.state.submitting, null);
  stepOnce(); // seq 3 (SUBMIT CIO)
  assert.equal(ctrl.state.stepIndex, 2);
  assert.equal(ctrl.state.submitting?.actor, 'CIO');
  assert.equal(ctrl.state.submitting?.member?.name, 'Noah Kim');

  // 5-second poll with same task_id & offsets_us must NOT restart or change stepIndex!
  const beforePollCount = states.length;
  ctrl.sync({ ...m1, sent: 6000 });
  assert.equal(ctrl.state.stepIndex, 2);
  assert.equal(states.length, beforePollCount);

  // Step to seq 7 (HANDOFF CIO -> AUDITOR)
  stepOnce(); // seq 4 JOIN CRO
  stepOnce(); // seq 5 SUBMIT CRO
  assert.equal(ctrl.state.submitting?.actor, 'CRO');
  stepOnce(); // seq 6 JOIN AUDITOR
  stepOnce(); // seq 7 HANDOFF CIO -> AUDITOR
  assert.equal(ctrl.state.handoff?.from?.name, 'Noah Kim');
  assert.equal(ctrl.state.handoff?.to?.name, 'Ravi Sen');
  const original = { people:Array.from({ length:16 }, () => ({ floorId:2 })), lit:false };
  const scene = projectReplay(original, ctrl.state);
  assert.equal(scene.lit, true);
  assert.equal(scene.people.filter(p => p.floorId === 1 && p.sitting).length, 3);
  assert.equal(scene.people[ctrl.state.handoff.from.id].label, '回放 · 交接');
  assert.equal(scene.people[ctrl.state.handoff.to.id].label, '回放 · 接收');
  assert.equal(original.people.every(p => p.floorId === 2), true);
  assert.equal(projectReplay(original, null), original);

  // Step to END (seq 10)
  stepOnce(); // seq 8 HANDOFF CRO -> AUDITOR
  assert.equal(ctrl.state.handoff?.from?.name, 'Aria Roy');
  stepOnce(); // seq 9 SUBMIT AUDITOR
  assert.equal(ctrl.state.submitting?.actor, 'AUDITOR');
  stepOnce(); // seq 10 END
  assert.equal(ctrl.state.playing, false);
  assert.equal(ctrl.state.completed, true);
  assert.equal(ctrl.state.submitting, null);
  assert.equal(ctrl.state.handoff, null);
  assert.equal(scheduled.size, 0);

  // Poll after completion must NOT replay!
  ctrl.sync({ ...m1, sent: 11000 });
  assert.equal(ctrl.state.playing, false);
  assert.equal(ctrl.state.completed, true);

  // Manual replay restarts once
  ctrl.replay();
  assert.equal(ctrl.state.playing, true);
  assert.equal(ctrl.state.stepIndex, 0);
  assert.equal(scheduled.size, 1);

  // Clear (null) immediately cancels pending timers and wipes state
  ctrl.sync(null);
  assert.equal(ctrl.state, null);
  assert.equal(scheduled.size, 0);
});

test('Terminal calls aos_task_meeting_v1 for selected task, validates with meetingReplay, broadcasts AOS_CLOUD_MEETINGS_V1, and clears on switch/error/logout', async () => {
  const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
  const sliceStart = src.indexOf('function cloudTaskRow(');
  const sliceEnd = src.indexOf('async function morningStatus(');
  assert.ok(sliceStart > 0 && sliceEnd > sliceStart);

  const session = { user: { id: 'owner' } };
  let authChange;
  const summaryRow1 = {
    request_id: req1,
    kind: 'DAILY',
    day: taipeiToday,
    queued_at: baseQueued,
    started_at: baseStarted,
    finished_at: baseFinished,
    status: 'DELIVERED',
    risk_status: 'NORMAL',
  };
  const fullRow1 = {
    request_id: req1,
    kind: 'DAILY',
    day: taipeiToday,
    queued_at: baseQueued,
    started_at: baseStarted,
    finished_at: baseFinished,
    status: 'DELIVERED',
    report: '個人研究日報｜' + taipeiToday + '（臺北）\nPRIVATE REPORT BODY 1',
  };
  const summaryRow2 = {
    request_id: req2,
    kind: 'HOLDINGS',
    day: taipeiToday,
    queued_at: baseQueued,
    started_at: baseStarted,
    finished_at: baseFinished,
    status: 'DELIVERED',
    risk_status: 'NORMAL',
  };
  let meetingHandler = async (args) => {
    if (args.task_id === req1) return { data: sampleMeetingRow({ task_id: req1, kind: 'DAILY' }), error: null };
    if (args.task_id === req2) return { data: sampleMeetingRow({ task_id: req2, kind: 'HOLDINGS', offsets_us: [0, 5, 10, 20] }), error: null };
    return { data: null, error: null };
  };
  const rpcCalls = [];
  const supabase = {
    auth: {
      getSession: async () => ({ data: { session } }),
      onAuthStateChange(fn) { authChange = fn; return { data: { subscription: { unsubscribe() {} } } }; },
    },
    rpc(name, args) {
      rpcCalls.push([name, args]);
      const exec = async () => {
        if (name === 'aos_task_read_v1' && args?.request_id) {
          if (args.request_id === req1) return { data: fullRow1, error: null };
          const { risk_status: _rs, ...rest2 } = summaryRow2;
          return { data: { ...rest2, report: '個人持倉研究報告\nPRIVATE 2' }, error: null };
        }
        if (name === 'aos_task_read_v1') {
          return { data: [summaryRow1, summaryRow2], error: null };
        }
        if (name === 'aos_task_review_v1') {
          return { data: null, error: { code: 'PGRST202' } };
        }
        if (name === 'aos_task_meeting_v1') {
          return meetingHandler(args);
        }
        return { data: null, error: { code: 'PGRST202' } };
      };
      const promise = exec();
      promise.abortSignal = () => promise;
      return promise;
    },
  };

  const channels = [];
  class FakeBC {
    constructor(name) {
      this.name = name;
      this.posted = [];
      this.closed = false;
      channels.push(this);
    }
    postMessage(msg) { this.posted.push(msg); }
    close() { this.closed = true; }
  }

  const setup = new Function('supabase', 'window', 'BroadcastChannel', 'cloudMeetingModule', `
    const ref = value => ({ value }), onMounted = fn => fn(), watch = () => {}, onUnmounted = () => {};
    const currentTab = ref('agent'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(sliceStart, sliceEnd)}
    return {
      cloudTaskRows, cloudTaskReport, cloudMeetingSnapshot,
      readCloudTaskById, startCloudTaskChannel, closeCloudTasks, clearCloudTaskPanel,
    };
  `);

  const win = new EventTarget();
  win.BroadcastChannel = FakeBC;
  win.crypto = globalThis.crypto;
  const api = setup(supabase, win, FakeBC, canonicalMeeting);

  try {
    // Start channel & open report 1 -> fetches aos_task_meeting_v1 and posts AOS_CLOUD_MEETINGS_V1
    const key = api.startCloudTaskChannel(true);
    assert.match(key, /^cloud-tasks-/);
    const ch = channels[0];

    await api.readCloudTaskById(req1);
    await new Promise(r => setTimeout(r, 15));
    const meetingMsgs = () => ch.posted.filter(m => m && m.version === 'AOS_CLOUD_MEETINGS_V1');
    assert.ok(meetingMsgs().length >= 1);
    const firstMsg = meetingMsgs().at(-1);
    assert.deepEqual(Object.keys(firstMsg).sort(), ['meeting', 'sent', 'version']);
    assert.deepEqual(firstMsg.meeting, sampleMeetingRow({ task_id: req1, kind: 'DAILY' }));
    assert.equal(JSON.stringify(firstMsg).includes('PRIVATE'), false);

    // READ poll keeps task + meeting fresh
    await ch.onmessage({ data: 'READ' });
    await new Promise(r => setTimeout(r, 15));
    assert.equal(meetingMsgs().at(-1).meeting?.task_id, req1);

    // HQ selects req2 via AOS_CLOUD_MEETING_SELECT_V1
    await ch.onmessage({ data: { version: 'AOS_CLOUD_MEETING_SELECT_V1', task_id: req2 } });
    await new Promise(r => setTimeout(r, 15));
    assert.equal(meetingMsgs().at(-1).meeting?.task_id, req2);
    assert.deepEqual(meetingMsgs().at(-1).meeting?.offsets_us, [0, 5, 10, 20]);

    // Tampered RPC response with private field must fail closed and broadcast null
    meetingHandler = async () => ({
      data: { ...sampleMeetingRow({ task_id: req2, kind: 'HOLDINGS' }), ticker: '2330' },
      error: null,
    });
    await ch.onmessage({ data: { version: 'AOS_CLOUD_MEETING_SELECT_V1', task_id: req2 } });
    await new Promise(r => setTimeout(r, 15));
    assert.equal(meetingMsgs().at(-1).meeting, null);

    // Logout immediately closes channel and sends null sentinel
    authChange('SIGNED_OUT', null);
    assert.equal(ch.closed, true);
    assert.equal(ch.posted.at(-1), null);
  } finally {
    api.closeCloudTasks();
  }
});
