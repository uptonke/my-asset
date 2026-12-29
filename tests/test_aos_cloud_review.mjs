import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { prepareReview, reviewProjection } from '../aos/cloud_review.mjs';

const task_id = '10000000-1111-4111-8111-000000000001';
const body = '合成報告\n';
const pending = {
  schema_version: 'AOS_RESEARCH_REVIEW_V1', scope: 'RESEARCH_ONLY', task_id,
  state: 'AWAITING_REVIEW', report_sha256: createHash('sha256').update(body).digest('hex')
};

test('approval binds the exact displayed text and projects only task and state', async () => {
  const request = await prepareReview(task_id, body, pending, 'APPROVE');
  const result = { ...pending, state: 'APPROVED', review_id: request.review_id,
    expires_at: request.expires_at, reviewed_at: new Date().toISOString(), reason: null };
  assert.deepEqual(reviewProjection(task_id, pending), { task_id, state: 'AWAITING_REVIEW' });
  assert.deepEqual(reviewProjection(task_id, result, request), { task_id, state: 'APPROVED' });
  for (const change of [{ review_id: task_id }, { task_id: request.review_id }, { state: 'RETURNED' },
    { reason: 'CHECK_METHOD' }, { report_sha256: '0'.repeat(64) }, { owner_uid: 'private' },
    { scope: 'TRADE' }, { reviewed_at: result.expires_at }, { expires_at: 'invalid' }]) {
    assert.equal(reviewProjection(task_id, { ...result, ...change }, request), null);
  }
  assert.equal(reviewProjection(task_id, pending, request), null);
  assert.equal(await prepareReview(task_id, body.trim(), pending, 'APPROVE'), null);
  assert.equal(await prepareReview(task_id, body, result, 'APPROVE'), null);
  assert.equal(await prepareReview(task_id, body, pending, 'RETURN'), null);
  assert.equal(await prepareReview(task_id, body, pending, 'TRADE'), null);
});

test('return requires a known reason and an exact receipt even on later readback', async () => {
  for (const reason of ['CHECK_METHOD', 'CHECK_SOURCE']) {
    const request = await prepareReview(task_id, body, pending, 'RETURN', reason);
    const result = { ...pending, state: 'RETURNED', review_id: request.review_id, reason,
      expires_at: request.expires_at, reviewed_at: new Date().toISOString() };
    assert.deepEqual(reviewProjection(task_id, result, request), { task_id, state: 'RETURNED' });
    assert.deepEqual(reviewProjection(task_id, result), { task_id, state: 'RETURNED' });
    assert.equal(reviewProjection(task_id, { ...result, reason: 'private' }), null);
    assert.equal(reviewProjection(task_id, { ...result, state: 'EXPIRED' }, request), null);
  }
});
