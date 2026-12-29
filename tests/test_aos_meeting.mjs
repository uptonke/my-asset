import assert from 'node:assert/strict';
import test from 'node:test';
import { meetingReplay } from '../aos/meeting.mjs';

const task = { request_id: '11111111-1111-4111-8111-111111111111', kind: 'DAILY', day: '2026-12-29', status: 'PARTIAL' };
const row = { schema_version: 'AOS_MEETING_V1', task_id: task.request_id, kind: task.kind, day: task.day, offsets_us: [0, 3, 3, 9] };

test('completed collaboration replays two independent submissions to the auditor', () => {
  const events = meetingReplay(task, row);
  assert.ok(events.every(e => e.task_id === task.request_id));
  assert.deepEqual(events.map(e => [e.seq, e.offset_us, e.type, e.actor, e.to].filter(v => v !== undefined)), [
    [1,0,'START'], [2,0,'JOIN','CIO'], [3,3,'SUBMIT','CIO'], [4,3,'JOIN','CRO'],
    [5,3,'SUBMIT','CRO'], [6,3,'JOIN','AUDITOR'], [7,3,'HANDOFF','CIO','AUDITOR'],
    [8,3,'HANDOFF','CRO','AUDITOR'], [9,9,'SUBMIT','AUDITOR'], [10,9,'END']
  ]);
  assert.deepEqual(meetingReplay(task, row), events);
});

test('missing, cross-task, malformed or private data cannot drive animation', () => {
  for (const item of [null, {}, ...[{ task_id: '22222222-2222-4222-8222-222222222222' }, { day: '2026-12-28' }, { kind: 'HOLDINGS' },
    { schema_version: 'V2' }, { report: 'private' }, { ticker: 'X' }, { amount: 1 },
    ...[[0,1,2], [1,2,3,4], [0,2,1,4], [0,null,2,3], [0,1,2,900000000], [0,1,2,3,4]].map(offsets_us => ({ offsets_us }))
  ].map(change => ({ ...row, ...change }))]) assert.equal(meetingReplay(task, item), null);
  for (const status of ['RUNNING','BLOCKED','INTERRUPTED','UNAVAILABLE']) {
    assert.equal(meetingReplay({ ...task, status }, row), null);
  }
});
