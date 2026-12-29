import test from 'node:test';
import assert from 'node:assert/strict';
import { readWeeklyStatus } from '../assets/js/aos-weekly-status.mjs';

const row = { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' };
const client = data => ({ rpc: async (...args) => {
  assert.deepEqual(args, ['aos_weekly_status_v1']);
  return { data, error: null };
} });

test('allow only brief and alert states from the owner RPC', async () => {
  for (const [weeklyBrief, weeklyAlert] of [['DELIVERED','NORMAL'], ['DELIVERED','ALERT'],
    ['PARTIAL','ALERT_UNVERIFIED'], ['PARTIAL',null], ['BLOCKED','UNVERIFIED'], ['STALE',null]]) {
    const data = { ...row, weeklyBrief, weeklyAlert };
    assert.deepEqual(await readWeeklyStatus(client(data)), data);
  }
});

test('reject private fields, contradictory states and failed reads', async () => {
  for (const change of [{ body:'private' }, { amount:1 }, { ticker:'TEST' }, { threshold:1 }, { evidence:'private' },
    { version:'unknown' }, { weeklyAlert:'private' }, { weeklyBrief:'STALE' }, { weeklyBrief:'PARTIAL' },
    { weeklyBrief:'BLOCKED' }, { weeklyBrief:'private' }]) {
    assert.equal(await readWeeklyStatus(client({ ...row, ...change })), null);
  }
  assert.equal(await readWeeklyStatus(client(null)), null);
  assert.equal(await readWeeklyStatus({ rpc: async () => ({ data:row, error:{} }) }), null);
  assert.equal(await readWeeklyStatus({ rpc: async () => { throw Error('offline'); } }), null);
});
