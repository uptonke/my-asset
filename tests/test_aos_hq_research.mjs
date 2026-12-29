import { cloudTeamView, quantView } from '../assets/hq/display.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { researchSnapshot, publicSnapshot } from '../assets/js/hq-research.mjs';

const now = Date.parse('2026-12-30T10:00:00Z');
const day = '2026-12-30';
const task_id = '10000000-1111-4111-8111-000000000001';
const task = { request_id:task_id, kind:'HOLDINGS', day, queued_at:'2026-12-30T09:00:00Z',
  started_at:'2026-12-30T09:00:01Z', finished_at:'2026-12-30T09:00:02Z', status:'DELIVERED', risk_status:'NORMAL' };
const review = { task_id, state:'APPROVED' };
const meeting = { schema_version:'AOS_MEETING_V1', task_id, kind:task.kind, day, offsets_us:[0,1,2,3] };
const daily = { day, status:'PARTIAL' };
const row = { version:'AOS_HQ_RESEARCH_V1', daily, tasks:[task], reviews:[review], meetings:[meeting] };

test('validated history, review and meeting remain bound to the same delivered task', () => {
  const result = researchSnapshot(row, now);
  assert.deepEqual(result.tasks.tasks, [task]);
  assert.deepEqual(result.reviews.reviews, [review]);
  assert.deepEqual(result.meetings.get(task_id), meeting);
  assert.match(result.daily, /部分交付/);
  assert.match(researchSnapshot({ ...row, daily:{ day:'2026-12-29',status:'DELIVERED' } }, now).daily, /非今日/);
  assert.match(researchSnapshot({ ...row, daily:null }, now).daily, /無可核對/);
  for (const invalid of [{ report:'secret' }, { daily:{...daily,report:'secret'} }, { daily:{day:'2026-12-31',status:'DELIVERED'} },
    { tasks:[{...task,ticker:'private'}] }, { reviews:[{...review,reason:'private'}] }, { tasks:[] },
    { meetings:[{...meeting,day:'2026-12-29'}] }, { meetings:[meeting,meeting] },
    { tasks:[{...task,request_id:[task_id]}] }]) assert.equal(researchSnapshot({...row,...invalid},now), null);
});

test('public missing and invalid are distinct, expired dates survive, private fields do not', () => {
  for (const name of ['morning','twclose']) {
    assert.deepEqual(publicSnapshot(name,null,now), {row:null});
    assert.deepEqual(publicSnapshot(name,{expired:'2026-12-29'},now), {row:{expired:'2026-12-29'}});
    assert.equal(publicSnapshot(name,{expired:'2026-12-29',body:'secret'},now), null);
  }
});

test('independent HQ keeps weekly availability separate from private team activity', () => {
  const frame = { cloudMode:true, cloudTasks:researchSnapshot(row, now).tasks };
  assert.match(quantView(frame).label, /雲端週報未核對/);
  assert.equal(quantView({}).label, '終端機未連線');
  assert.match(cloudTeamView(frame).head, /持倉分析.*已交付/);
  assert.equal(cloudTeamView({ ...frame, cloudMode:false }), null);
  assert.equal(cloudTeamView({ ...frame, department:{ state:'LIVE' } }), null);
  assert.equal(cloudTeamView({ cloudMode:true }).live, false);
  const view = (...tasks) => cloudTeamView({ ...frame, cloudTasks:{ tasks } });
  assert.match(view({ ...task, kind:'TW_CLOSE' }).head, /待命/);
  assert.match(view({ ...task, status:'QUEUED' }).head, /排隊/);
  assert.match(view({ ...task, status:'BLOCKED' }, task).head, /未通過/);
  assert.match(view({ ...task, kind:'DAILY', status:'PARTIAL' }).head, /部分交付/);
  const running = view(task, { ...task, status:'RUNNING' });
  assert.match(running.head, /執行中/);
  assert.match(running.member, /個人進度未提供/);
});
