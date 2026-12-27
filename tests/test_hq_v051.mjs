import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readInbox } from '../assets/hq/department.mjs';
import { createDeptReader } from '../assets/hq/aos-dept-status.mjs';

const now = Date.now();
const stream = crypto.randomUUID(), run_id = crypto.randomUUID();
const file = data => new Blob([JSON.stringify(data)]);
const entry = { version: 'AOS_OWNER_INBOX_V1', stream, run_id, changed_at: now, status: 'AWAITING_REVIEW' };
const read = createDeptReader();
const initial = { version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq: 1,
  updated_at: now - 1, changed_at: now - 1, phase: 'REPORTING', run_id };
const first = await read(file(initial), now);
const done = await read(file({ ...initial, seq: 2, updated_at: now, phase: 'COMPLETE', changed_at: now }), now);

test('only an explicit local request bound to the observed run can be pending', async () => {
  assert.equal(await readInbox(file(entry), done), 'AWAITING_REVIEW');
  assert.equal(await readInbox(file(entry), first), null);
  assert.equal(await readInbox(null, done), null);
  for (const change of [{ stream: crypto.randomUUID() }, { run_id: crypto.randomUUID() },
    { changed_at: now - 1 }, { status: 'BLOCKED' }, { status: 'APPROVED' }, { version: 'SIM' },
    { report: 'private' }]) assert.equal(await readInbox(file({ ...entry, ...change }), done), null);
  assert.equal(await readInbox(new Blob(['{']), done), null);
  assert.equal(await readInbox(file({ ...entry, status: 'BLOCKED' }), { ...done, phase: 'BLOCKED' }), 'BLOCKED');
  assert.equal(await readInbox(file({ ...entry, status: 'EMPTY', run_id: null }),
    { ...done, phase: 'STANDBY', run_id: null }), 'EMPTY');
});
