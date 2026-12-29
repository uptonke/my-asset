import assert from 'node:assert/strict';
import { test } from 'node:test';
import { taipeiClock } from '../assets/hq/office.mjs';
import { simulation } from '../assets/hq/workflow.mjs';
import { life } from '../assets/hq/life.mjs';

test('taipeiClock formats Asia/Taipei date/time, day/night boundaries, and real-time meeting windows', () => {
  const morningBefore = taipeiClock(Date.parse('2026-12-29T00:00:00Z')); // 08:00:00 Taipei
  assert.equal(morningBefore.day, '臺北 12/29');
  assert.equal(morningBefore.time, '08:00:00');
  assert.equal(morningBefore.night, false);
  assert.equal(morningBefore.meeting, null);
  assert.equal(morningBefore.nextMeeting.name, '總經晨會');
  assert.equal(morningBefore.nextTomorrow, false);

  const morningMeeting = taipeiClock(Date.parse('2026-12-29T01:35:12Z')); // 09:35:12 Taipei
  assert.equal(morningMeeting.time, '09:35:12');
  assert.equal(morningMeeting.night, false);
  assert.equal(morningMeeting.meeting?.name, '總經晨會');
  assert.equal(morningMeeting.nextMeeting.name, '風控檢討');
  assert.equal(morningMeeting.nextTomorrow, false);

  const afternoon = taipeiClock(Date.parse('2026-12-29T06:35:00Z')); // 14:35:00 Taipei
  assert.equal(afternoon.time, '14:35:00');
  assert.equal(afternoon.night, false);
  assert.equal(afternoon.meeting, null);
  assert.equal(afternoon.nextMeeting.name, '風控檢討');
  assert.equal(afternoon.nextTomorrow, false);

  const afternoonMeeting = taipeiClock(Date.parse('2026-12-29T07:05:00Z')); // 15:05:00 Taipei
  assert.equal(afternoonMeeting.meeting?.name, '風控檢討');
  assert.equal(afternoonMeeting.nextMeeting.name, '總經晨會');
  assert.equal(afternoonMeeting.nextTomorrow, true);

  const evening = taipeiClock(Date.parse('2026-12-29T10:00:00Z')); // 18:00:00 Taipei
  assert.equal(evening.night, true);
  assert.equal(evening.meeting, null);
  assert.equal(evening.nextMeeting.name, '總經晨會');
  assert.equal(evening.nextTomorrow, true);

  const preDawn = taipeiClock(Date.parse('2026-12-28T22:59:59Z')); // 06:59:59 Taipei
  assert.equal(preDawn.time, '06:59:59');
  assert.equal(preDawn.night, true);

  const dawn = taipeiClock(Date.parse('2026-12-28T23:00:00Z')); // 07:00:00 Taipei
  assert.equal(dawn.time, '07:00:00');
  assert.equal(dawn.night, false);

  const midnight = taipeiClock(Date.parse('2026-12-28T16:00:00Z')); // 00:00:00 Taipei
  assert.equal(midnight.day, '臺北 12/29');
  assert.equal(midnight.time, '00:00:00');
  assert.equal(midnight.night, true);
});

test('real-time wall clock prevents 09:30 morning meeting in the afternoon and aligns night/preview independently', () => {
  const sim = simulation();
  const afternoonWall = taipeiClock(Date.parse('2026-12-29T06:35:00Z')); // 14:35 Taipei
  const worldAfternoon = life(90);
  // Even at animation t = 90 (which used to trigger 09:30 總經晨會), afternoon wall time has no meeting.
  const afternoonSample = sim.read(90, afternoonWall);
  assert.equal(afternoonSample.agents[1].state === 'Attending meeting', false);
  const afternoonScene = worldAfternoon.advance(110, sim.read(110, afternoonWall), afternoonWall);
  assert.equal(afternoonScene.discussions.length, 0);
  assert.equal(afternoonScene.night, false);

  // Night lighting preview overrides scene.night without mutating real Taipei wall time.
  const previewNight = { ...afternoonWall, nightOverride: true };
  const previewScene = worldAfternoon.advance(111, sim.read(111, previewNight), previewNight);
  assert.equal(previewScene.night, true);
  assert.equal(previewScene.wall.time, '14:35:00');

  // At real 09:35 Taipei, the simulated morning meeting runs and seats participants.
  const morningWall = taipeiClock(Date.parse('2026-12-29T01:35:00Z'));
  const worldMorning = life(0);
  const morningSample = sim.read(0, morningWall);
  assert.equal(morningSample.agents[1].state, 'Attending meeting');
  const startScene = worldMorning.advance(0, morningSample, morningWall);
  assert.equal(startScene.discussions[0]?.name, '總經晨會');
  const seatedScene = worldMorning.advance(20, sim.read(20, morningWall), morningWall);
  assert.deepEqual(seatedScene.discussions[0]?.present, [1, 2, 3]);
});
