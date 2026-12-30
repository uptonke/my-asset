import assert from 'node:assert/strict';
import test from 'node:test';
import * as display from '../assets/hq/display.mjs';
import { team } from '../assets/hq/team.mjs';

const cio = team.find(r => r.actor === 'CIO');
const cro = team.find(r => r.actor === 'CRO');
const auditor = team.find(r => r.actor === 'AUDITOR');

function runningTask(overrides = {}) {
  return {
    request_id: '22222222-2222-4222-8222-222222222222',
    kind: 'HOLDINGS',
    day: '2026-12-30',
    queued_at: '2026-12-30T01:00:00Z',
    started_at: '2026-12-30T01:00:02Z',
    finished_at: null,
    status: 'RUNNING',
    risk_status: null,
    phase: 'CRO',
    ...overrides,
  };
}

test('cloudRoleVisual maps verified Q-12 phases to active role, stable handoff pair, and 3D cue', () => {
  assert.equal(typeof display.cloudRoleVisual, 'function', 'cloudRoleVisual must be exported');

  const cioVis = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'CIO' })] } });
  assert.equal(cioVis?.phase, 'CIO');
  assert.equal(cioVis?.role?.member.id, cio.member.id);
  assert.equal(cioVis?.handoff, null);
  assert.match(cioVis?.head ?? '', /CIO 分析中/);
  assert.equal(cioVis?.cue, '雲端研究 · 持倉分析中');

  const croVis1 = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'CRO', kind: 'DAILY' })] } });
  const croVis2 = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'CRO', kind: 'HOLDINGS' })] } });
  assert.equal(croVis1?.phase, 'CRO');
  assert.equal(croVis1?.role?.member.id, cro.member.id);
  assert.equal(croVis1?.handoff?.from.id, cio.member.id);
  assert.equal(croVis1?.handoff?.to.id, cro.member.id);
  assert.strictEqual(croVis1.handoff, croVis2.handoff, 'handoff reference must be stable across frames');
  assert.equal(croVis1?.cue, '雲端研究 · 風險檢查中');

  const audVis = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'AUDITOR' })] } });
  assert.equal(audVis?.phase, 'AUDITOR');
  assert.equal(audVis?.role?.member.id, auditor.member.id);
  assert.equal(audVis?.handoff?.from.id, cro.member.id);
  assert.equal(audVis?.handoff?.to.id, auditor.member.id);
  assert.equal(audVis?.cue, '雲端研究 · 獨立複核中');

  const repVis = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'REPORTING' })] } });
  assert.equal(repVis?.phase, 'REPORTING');
  assert.equal(repVis?.role, null);
  assert.equal(repVis?.handoff, null);
  assert.equal(repVis?.cue, null);
  assert.match(repVis?.head ?? '', /正在產出報告/);
});

test('cloudRoleVisual preserves local owner service priority and fails closed without verified RUNNING phase', () => {
  const cloudTasks = { tasks: [runningTask({ phase: 'CRO' })] };

  // Local owner service active/standby MUST override cloud visual
  assert.equal(display.cloudRoleVisual({ department: { state: 'STANDBY' }, cloudTasks }), null);
  assert.equal(display.cloudRoleVisual({ department: { state: 'WORKING', active: 'CIO' }, cloudTasks }), null);

  // Local UNKNOWN falls through to cloud visual
  assert.equal(display.cloudRoleVisual({ department: { state: 'UNKNOWN' }, cloudTasks })?.phase, 'CRO');

  // Missing phase (>15s stale omission), non-RUNNING, TW_CLOSE, unknown phase, or disconnected -> null
  for (const frame of [
    null,
    {},
    { cloudTasks: null },
    { cloudTasks: { tasks: [] } },
    { cloudTasks: { tasks: [runningTask({ phase: undefined })] } },
    { cloudTasks: { tasks: [runningTask({ status: 'QUEUED', started_at: null, phase: 'CIO' })] } },
    { cloudTasks: { tasks: [runningTask({ status: 'DELIVERED', finished_at: '2026-12-30T01:01:00Z', phase: 'CRO' })] } },
    { cloudTasks: { tasks: [runningTask({ kind: 'TW_CLOSE', phase: 'CIO' })] } },
    { cloudTasks: { tasks: [runningTask({ phase: 'UNKNOWN_PHASE' })] } },
  ]) {
    assert.equal(display.cloudRoleVisual(frame), null);
  }
});

test('applyCloudPhaseCues highlights only the verified active role in 3D without mutating simulated agents or overwriting replay/local/meetings', () => {
  assert.equal(typeof display.applyCloudPhaseCues, 'function', 'applyCloudPhaseCues must be exported');
  const makeScene = () => {
    const people = {};
    const agents = {};
    for (const r of [cio, cro, auditor]) {
      people[r.member.id] = { active: false, marker: false, chat: false, discussion: null, label: '模擬' };
      agents[r.member.id] = { id: r.member.id, state: 'Idle', department: false };
    }
    return { sample: { agents }, scene: { people } };
  };

  const visual = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'CRO' })] } });

  // Normal cloud CRO phase lights up Aria Roy only
  const s1 = makeScene();
  display.applyCloudPhaseCues(s1.sample, s1.scene, visual, false);
  assert.equal(s1.scene.people[cro.member.id].active, true);
  assert.equal(s1.scene.people[cro.member.id].marker, true);
  assert.equal(s1.scene.people[cro.member.id].label, '雲端研究 · 風險檢查中');
  assert.equal(s1.sample.agents[cro.member.id].state, 'Idle', 'must not mutate simulated agent state');
  assert.equal(s1.scene.people[cio.member.id].active, false);
  assert.equal(s1.scene.people[auditor.member.id].active, false);

  // Meeting replay active -> do not overwrite replay cues
  const s2 = makeScene();
  display.applyCloudPhaseCues(s2.sample, s2.scene, visual, true);
  assert.equal(s2.scene.people[cro.member.id].active, false);

  // Local department agent or simulated meeting discussion -> do not overwrite
  const s3 = makeScene();
  s3.sample.agents[cro.member.id].department = true;
  display.applyCloudPhaseCues(s3.sample, s3.scene, visual, false);
  assert.equal(s3.scene.people[cro.member.id].active, false);

  const s4 = makeScene();
  s4.scene.people[cro.member.id].discussion = { name: '風控檢討' };
  display.applyCloudPhaseCues(s4.sample, s4.scene, visual, false);
  assert.equal(s4.scene.people[cro.member.id].active, false);

  // REPORTING / null visual -> no-op
  const s5 = makeScene();
  const repVisual = display.cloudRoleVisual({ cloudTasks: { tasks: [runningTask({ phase: 'REPORTING' })] } });
  display.applyCloudPhaseCues(s5.sample, s5.scene, repVisual, false);
  display.applyCloudPhaseCues(s5.sample, s5.scene, null, false);
  assert.equal(s5.scene.people[cro.member.id].active, false);
});
