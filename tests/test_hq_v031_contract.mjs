import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { taskSession } from '../assets/hq/research.mjs';

const samples = JSON.parse(execFileSync('python3', ['-m', 'aos.hq_task_contract'], { encoding: 'utf8' }));

test('ten independent simulations never substitute a different receipt for a draft', async () => {
  const session = taskSession();
  await session.load(Object.values(samples));
  assert.equal(session.history.length, 10);
  const id = samples.pending.run_id;
  const draft = await session.review(id, 'RETURN', 'CHECK_METHOD');
  assert.equal(session.history.find(v => v.run_id === id).status, 'AWAITING_REVIEW');
  await assert.rejects(session.load([samples.returned], draft));
  assert.equal(session.history.length, 0);
  assert.equal(session.reviews.get(id), draft);
  await session.load(Object.values(samples));
  assert.equal(session.history.length, 10);
  await assert.rejects(session.load([{ ...samples.approved, evidence: '{}' }]));
  assert.equal(session.history.length, 0);
});

test('only matching synthetic assignment and review responses advance the selected task', async () => {
  const session = taskSession();
  const command = session.assign('PORTFOLIO_REPORT');
  const execute = review => JSON.parse(execFileSync('python3', ['-c', `
import json, sys
from aos.hq_task_contract import SyntheticRun
command, decision = json.load(sys.stdin)
run = SyntheticRun(command)
for _ in range(3):
    run.advance()
run.publish()
if decision:
    run.review(decision)
print(json.dumps(run.bundle()))
`], { input: JSON.stringify([command, review]), encoding: 'utf8' }));
  const bundle = execute(null);
  await session.load([bundle], command);
  const review = await session.review(bundle.run_id, 'APPROVE', null);
  await assert.rejects(session.load([execute({ ...review, request_id: crypto.randomUUID() })]));
  await session.load([execute(review)], review);
  assert.equal(session.history[0].status, 'APPROVED');
  assert.equal(session.reviews.size, 0);
  await assert.rejects(session.review(bundle.run_id, 'RETURN', 'CHECK_SOURCE'));
});
