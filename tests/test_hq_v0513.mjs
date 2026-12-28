import assert from 'node:assert/strict';
import { test } from 'node:test';
import { researchHistory } from '../assets/hq/team.mjs';

test('private history keeps only observed phases of the current verified run', () => {
  const first = { stream: 'a', run_id: 'one', phase: 'CIO', changed_at: 1 };
  const history = researchHistory(null, first);
  const previous = { ...first, history };
  assert.deepEqual(history, [{ phase: 'CIO', at: 1 }]);
  assert.equal(researchHistory(previous, { ...first, updated_at: 2 }), history);
  const done = { ...first, phase: 'COMPLETE', changed_at: 3 };
  const end = { phase: 'COMPLETE', at: 3 };
  assert.deepEqual(researchHistory(previous, done), [...history, end]);
  assert.deepEqual(researchHistory(null, done), [end]);
  assert.deepEqual(researchHistory(previous, { ...done, stream: 'b' }), [end]);
  assert.deepEqual(researchHistory(previous, { ...done, run_id: 'two' }), [end]);
  assert.deepEqual(researchHistory(previous, { state: 'UNKNOWN' }), []);
  assert.deepEqual(researchHistory(previous, { phase: 'STANDBY', run_id: null }), []);
});
