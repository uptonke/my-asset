import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDeptReader } from '../assets/hq/aos-dept-status.mjs';
import { departmentText, researchStep } from '../assets/hq/department.mjs';

test('only observed neighbouring roles on the same live run show a handoff', async () => {
  const read = createDeptReader();
  const stream = crypto.randomUUID();
  let run_id = crypto.randomUUID(), seq = 0, status;
  async function step(phase) {
    const now = 1800000000000 + ++seq;
    const file = phase && new Blob([JSON.stringify({
      version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq, phase,
      run_id, updated_at: now, changed_at: now,
    })]);
    status = researchStep(status, await read(file, now));
    return status.handoff;
  }
  assert.equal(await step('PREPARING'), undefined);
  assert.equal(await step('CIO'), undefined);
  const first = await step('CRO');
  assert.equal(first.from.name, 'Noah Kim');
  assert.equal(first.to.name, 'Aria Roy');
  assert.match(departmentText(status), /Noah → Aria/);
  assert.equal(await step('CRO'), first);
  assert.equal((await step('AUDITOR')).to.name, 'Ravi Sen');
  assert.equal(await step('COMPLETE'), undefined);
  run_id = crypto.randomUUID();
  assert.equal(await step('CIO'), undefined);
  run_id = crypto.randomUUID();
  assert.equal(await step('CRO'), undefined);
  assert.ok(await step('AUDITOR'));
  assert.equal(await step(null), undefined);
  assert.equal(await step('AUDITOR'), undefined);
  run_id = crypto.randomUUID();
  await step('CIO');
  assert.equal(await step('AUDITOR'), undefined);
  assert.equal(await step('BLOCKED'), undefined);
});
