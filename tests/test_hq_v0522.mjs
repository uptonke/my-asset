import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { departmentConnection } from '../assets/hq/department.mjs';
import { riskView } from '../assets/hq/display.mjs';

const taipei = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });

test('HQ browser risk reader stays byte-for-byte identical to canonical aos/risk_status.mjs', () => {
  assert.equal(
    readFileSync('assets/hq/aos-risk-status.mjs', 'utf8'),
    readFileSync('aos/risk_status.mjs', 'utf8'),
  );
});

test('riskView renders all four AOS statuses, never maps null to NORMAL or DISABLED, and enforces plain Terminal href', () => {
  const complete = { state: 'STANDBY', phase: 'COMPLETE' };
  const cases = [
    ['ALERT', 'alert', '有提醒', '有提醒'],
    ['UNVERIFIED', 'unverified', '無法核對', '無法核對'],
    ['NORMAL', 'normal', '正常', ''],
    ['DISABLED', 'disabled', '未啟用', ''],
  ];
  for (const [status, tone, label, badge] of cases) {
    const view = riskView({ ...complete, risk: status }, './index.html');
    assert.equal(view.status, status);
    assert.equal(view.source, 'live');
    assert.equal(view.tone, tone);
    assert.equal(view.badge, badge);
    assert.match(view.short, new RegExp('本次研究.*' + label));
    assert.match(view.head, new RegExp('本次研究.*' + label));
    assert.match(view.scope, /不含現金.*單純盤後歸因.*雲端日報/);
    assert.equal(view.href, './index.html');
  }
  for (const empty of [
    null,
    { state: 'UNKNOWN', active: null },
    { state: 'STANDBY', phase: 'STANDBY', risk: 'ALERT' },
    { state: 'RUNNING', phase: 'CIO', risk: 'ALERT' },
    { state: 'BLOCKED', phase: 'BLOCKED', risk: 'ALERT' },
    { ...complete, risk: null },
    { ...complete, risk: undefined },
    { ...complete, risk: 'PRIVATE' },
  ]) {
    const view = riskView(empty, './index.html?token=secret');
    assert.equal(view.status, null);
    assert.equal(view.source, 'unknown');
    assert.equal(view.tone, 'none');
    assert.equal(view.badge, '');
    assert.equal(view.task, null);
    assert.match(view.short, /尚無本次研究狀態/);
    assert.doesNotMatch(view.short + ' ' + view.head, /正常|未啟用|有提醒|無法核對/);
    assert.equal(view.href, './index.html');
  }
});

test('departmentConnection binds risk.json to confirmed COMPLETE runs, clears on phase/run change, and discards in-flight reads on stop', async () => {
  const stream = crypto.randomUUID();
  const runId = crypto.randomUUID();
  const seen = [];
  const connection = departmentConnection(state => seen.push(state));
  let seq = 0, phase = 'COMPLETE', currentRun = runId, riskPayload = null, holdRisk = null;
  const now = () => Date.now();
  const changedAt = now() - 2000;
  const dir = {
    getFileHandle: async name => ({
      getFile: async () => {
        if (name === 'dept.json') {
          const ts = now();
          return new Blob([JSON.stringify({
            version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq: ++seq,
            run_id: phase === 'STANDBY' ? null : currentRun, phase, changed_at: changedAt, updated_at: ts,
          })]);
        }
        if (name === 'risk.json') {
          if (holdRisk) await holdRisk;
          if (!riskPayload) throw new Error('missing');
          return new Blob([JSON.stringify(riskPayload)]);
        }
        throw new Error('missing');
      },
    }),
  };
  riskPayload = {
    version: 'AOS_RISK_STATUS_V1', stream, run_id: runId,
    changed_at: changedAt, day: taipei.format(now()), status: 'ALERT',
  };
  connection.start(dir, false);
  try {
    // Wait for initial UNKNOWN then second advancing heartbeat -> STANDBY/COMPLETE with risk ALERT.
    const deadline = Date.now() + 3500;
    while (Date.now() < deadline && seen.at(-1)?.risk !== 'ALERT') {
      await new Promise(resolve => setTimeout(resolve, 60));
    }
    assert.equal(seen.at(-1)?.risk, 'ALERT');

    // Invalid extra private field must clear risk to null immediately on next poll.
    riskPayload = { ...riskPayload, amount: 12345 };
    const clearDeadline = Date.now() + 2500;
    while (Date.now() < clearDeadline && seen.at(-1)?.risk !== null) {
      await new Promise(resolve => setTimeout(resolve, 60));
    }
    assert.equal(seen.at(-1)?.risk, null);

    // Valid NORMAL on same run, then disconnect while risk.json read is in-flight.
    riskPayload = {
      version: 'AOS_RISK_STATUS_V1', stream, run_id: runId,
      changed_at: changedAt, day: taipei.format(now()), status: 'NORMAL',
    };
    let releaseRisk;
    holdRisk = new Promise(resolve => { releaseRisk = resolve; });
    await new Promise(resolve => setTimeout(resolve, 1100));
    connection.stop();
    const countAfterStop = seen.length;
    assert.equal(seen.at(-1)?.state, 'UNKNOWN');
    assert.equal(seen.at(-1)?.risk, undefined);
    releaseRisk();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(seen.length, countAfterStop);
  } finally {
    connection.stop();
  }
});
