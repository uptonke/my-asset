import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { test } from 'node:test';
import { assignTask, readTask, readTaskHistory, requestReview } from '../assets/hq/aos-task-contract.mjs';

const samples = JSON.parse(execFileSync('python3', ['-m', 'aos.hq_task_contract'], { encoding: 'utf8' }));
const sha = text => createHash('sha256').update(text).digest('hex');
const encode = obj => JSON.stringify(obj, Object.keys(obj).sort());
const pending = samples.pending;

function change(edit, base = pending) {
  const lines = base.events.trimEnd().split('\n').map(JSON.parse);
  edit(lines);
  const events = lines.map(encode).join('\n') + '\n';
  return { ...base, events, pin: sha(events) };
}

test('Python samples replay as simulation with verified progress, artifacts and distinct stop states', async () => {
  for (const [name, sample] of Object.entries(samples)) {
    const view = await readTask(sample);
    assert.equal(view.source, 'sim');
    assert.equal(view.execution_permission, false);
    assert.equal(view.status, name === 'pending' ? 'AWAITING_REVIEW' : name.toUpperCase());
    assert.equal(view.total, 3);
    assert.equal(view.completed, view.result ? 3 : name === 'accepted' ? 0 : 1);
    if (view.result) {
      assert.equal(view.result.cost_usd_micros, 0);
      assert.equal(view.result.evidence_sha256, sha(sample.evidence));
      assert.equal(view.evidence.source_id, 'SYNTHETIC_HOLDINGS');
    } else {
      assert.equal(view.evidence, null);
      await assert.rejects(requestReview(sample, 'APPROVE', null));
    }
  }
});

test('HQ requests round trip with AOS, with no status change before a matching receipt', async () => {
  const execute = (request, review) => JSON.parse(execFileSync('python3', ['-c', `
import json, sys
from aos.hq_task_contract import SyntheticRun
request, review = json.load(sys.stdin)
run = SyntheticRun(request)
for _ in range(3):
    run.advance()
run.publish()
if review:
    run.review(review)
print(json.dumps(run.bundle()))
`], { input: JSON.stringify([request, review]), encoding: 'utf8' }));
  for (const kind of ['PORTFOLIO_REPORT', 'CONCENTRATION_REVIEW', 'EVIDENCE_REVIEW']) {
    const request = assignTask(kind);
    const bundle = execute(request);
    assert.equal((await readTask(bundle, request)).status, 'AWAITING_REVIEW');
    await assert.rejects(readTask(bundle, assignTask(kind)));
    for (const [decision, reason] of [['APPROVE', null], ['RETURN', 'CHECK_SOURCE']]) {
      const review = await requestReview(bundle, decision, reason);
      assert.equal((await readTask(bundle)).status, 'AWAITING_REVIEW');
      const response = execute(request, review);
      const view = await readTask(response, review);
      assert.equal(view.status, decision === 'APPROVE' ? 'APPROVED' : 'RETURNED');
      assert.equal(view.receipt.request_id, review.request_id);
      await assert.rejects(readTask(response, { ...review, request_id: request.request_id }));
      await assert.rejects(readTask(bundle, review));
      await assert.rejects(requestReview(response, decision, reason));
    }
  }
  assert.throws(() => assignTask('TRADE'));
  await assert.rejects(requestReview(pending, 'RETURN', null));
  await assert.rejects(requestReview(pending, 'APPROVE', 'CHECK_SOURCE'));
});

test('reject corrupt or spliced evidence, noncanonical lines and invalid transitions even after re-pinning', async () => {
  for (const key of ['events', 'result', 'evidence']) {
    await assert.rejects(readTask({ ...pending, [key]: pending[key] + ' ' }));
  }
  for (const edit of [
    rows => { rows[0].schema_version = 'AOS_RUN_EVENT_V1'; },
    rows => { rows[1].mode = 'LIVE'; },
    rows => { rows[1].seq = 4; },
    rows => { rows[1].run_id = rows[0].task_id; },
    rows => { rows[1].occurred_at = '1999-01-01T00:00:00Z'; },
    rows => { rows[2].step = rows[1].step; },
    rows => { rows[1].actor = 'OWNER'; },
    rows => { rows[1].holdings = []; },
    rows => { rows.pop(); },
    rows => { rows.push(rows.at(-1)); },
  ]) await assert.rejects(readTask(change(edit)));
  for (const events of [pending.events.slice(0, -1), pending.events.replace('{', '{"seq":1,')])
    await assert.rejects(readTask({ ...pending, events, pin: sha(events) }));
  const altered = { ...JSON.parse(pending.result), execution_permission: true };
  const result = encode(altered);
  await assert.rejects(readTask({ ...change(rows => { rows.at(-1).result_sha256 = sha(result); }), result }));
});

test('review binds the exact pre-decision log, result, scope and request', async () => {
  for (const edit of [
    r => { r.at(-1).scope = 'TRADE'; },
    r => { r.at(-1).result_sha256 = 'a'.repeat(64); },
    r => { r.at(-1).reason = 'CHECK_METHOD'; },
    r => { r[0].occurred_at = '2021-01-01T00:00:00Z'; },
    r => { r.push({ ...r.at(-1), seq: r.length + 1 }); },
  ]) await assert.rejects(readTask(change(edit, samples.approved)));
});

test('history retains one longest prefix per run, rejects forks and reused request IDs', async () => {
  const reviewed = samples.approved;
  const older = change(rows => rows.pop(), reviewed);
  const history = await readTaskHistory([reviewed, samples.running, older, reviewed]);
  assert.deepEqual(history.map(v => v.status), ['APPROVED', 'RUNNING']);
  const fork = change(rows => {
    rows.at(-1).decision = 'RETURN';
    rows.at(-1).reason = 'CHECK_METHOD';
  }, reviewed);
  assert.equal((await readTask(fork)).status, 'RETURNED');
  await assert.rejects(readTaskHistory([reviewed, fork]));
  const reused = change(rows => { rows.at(-1).request_id = samples.running.assignment.request_id; }, reviewed);
  await assert.rejects(readTaskHistory([samples.running, reused]));
});

test('reject evidence spliced from another run and mismatched assignment', async () => {
  await assert.rejects(readTask({ ...pending, assignment: samples.running.assignment }));
  const evidence = samples.approved.evidence;
  const result = encode({ ...JSON.parse(pending.result), evidence_sha256: sha(evidence) });
  const edited = change(rows => { rows.at(-1).result_sha256 = sha(result); });
  await assert.rejects(readTask({ ...edited, evidence, result }));
});
