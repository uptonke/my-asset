import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as display from '../assets/hq/display.mjs';
import { life } from '../assets/hq/life.mjs';
import { staff } from '../assets/hq/office.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

test('preferences() allows theme auto/light/dark and colorSchemeMeta maps safely', () => {
  assert.equal(typeof display.colorSchemeMeta, 'function');
  assert.deepEqual(display.preferences({ theme: 'dark', quality: 'High' }), { quality: 'High', theme: 'dark' });
  assert.deepEqual(display.preferences({ theme: 'light' }), { theme: 'light' });
  assert.deepEqual(display.preferences({ theme: 'auto' }), { theme: 'auto' });
  assert.deepEqual(display.preferences({ theme: 'neon' }), {});
  assert.equal(display.colorSchemeMeta('auto'), 'light dark');
  assert.equal(display.colorSchemeMeta('light'), 'light');
  assert.equal(display.colorSchemeMeta('dark'), 'dark');
  assert.equal(display.colorSchemeMeta('invalid'), 'light dark');
});

test('hq.html, weekly-hq.html, and CSS declare color-scheme light dark and #themeMode selector', () => {
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');
  const hqCss = fs.readFileSync('assets/hq/hq.css', 'utf8');
  const weeklyCss = fs.readFileSync('assets/css/weekly-hq.css', 'utf8');

  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /<meta\s+name="color-scheme"\s+content="light dark"/);
  assert.match(hqHtml, /id="themeMode"/);
  assert.match(hqHtml, /v0\.5\.4\d/);

  assert.match(weeklyHtml, /<meta\s+name="color-scheme"\s+content="light dark"/);
  assert.match(hqCss, /color-scheme:\s*light dark/);
  assert.match(hqCss, /meta\[name=['"]color-scheme['"]\]\[content=['"]dark['"]\]/);
  assert.match(weeklyCss, /color-scheme:\s*light dark/);
});

test('3D Q-12 baton handoff walks previous role to active role desk on 2F and returns home when cleared', () => {
  const sim = simulation();
  const world = life(0);
  const cioId = 4; // Noah Kim
  const croId = 6; // Aria Roy
  const cioHome = staff[cioId];
  const croHome = staff[croId];

  let walked = false;
  let arrivedChat = false;
  let minDistToCro = Infinity;

  // Phase 1: CRO active, CIO -> CRO handoff for 25s
  for (let i = 0; i <= 100; i++) {
    const t = i * 0.25;
    const frame = sim.read(t);
    const prevState = frame.agents[cioId].state;
    const scene = world.advance(t, frame, null, croId, { from: cioId, to: croId });
    const cio = scene.people[cioId];
    const cro = scene.people[croId];

    assert.equal(frame.agents[cioId].state, prevState, 'handoff walk must not mutate simulated agents');
    assert.equal(scene.lit, false, 'handoff walk must not light 1F conference room');
    assert.equal(cio.floorId, 2, 'CIO stays strictly on 2F');
    assert.ok(!cio.ride && !cio.queue, 'CIO never touches elevator');
    assert.equal(cro.walking, false, 'receiving CRO stays pinned at desk');
    assert.ok(Math.hypot(cro.x - croHome.x, cro.z - croHome.z) < 0.05);

    const distFromHome = Math.hypot(cio.x - cioHome.x, cio.z - cioHome.z);
    const distToCro = Math.hypot(cio.x - croHome.x, cio.z - croHome.z);
    if (cio.walking && distFromHome > 1.5) walked = true;
    if (distToCro < minDistToCro) minDistToCro = distToCro;
    if (cio.chat && distToCro < 2.5 && cio.label === '交接研究中') arrivedChat = true;
  }

  assert.ok(walked, 'CIO should walk across 2F toward CRO desk during CIO -> CRO handoff');
  assert.ok(minDistToCro < 2.5, `CIO should reach CRO desk side (minDist=${minDistToCro})`);
  assert.ok(arrivedChat, 'CIO should enter handoff chat state at CRO desk side');

  // Phase 2: Handoff clears (e.g. REPORTING / completed) -> CIO walks back to own desk
  let returnedHome = false;
  for (let i = 101; i <= 220; i++) {
    const t = i * 0.25;
    const scene = world.advance(t, sim.read(t), null, null, null);
    const cio = scene.people[cioId];
    if (Math.hypot(cio.x - cioHome.x, cio.z - cioHome.z) < 0.2 && !cio.walking) {
      returnedHome = true;
      break;
    }
  }
  assert.ok(returnedHome, 'CIO should walk back to own desk once handoff clears');
});

test('3D handoff ignores invalid or cross-floor pairs fail-closed', () => {
  const sim = simulation();
  const world = life(0);
  const kaiHome = staff[13]; // 1F Engineering
  for (let i = 0; i <= 40; i++) {
    const t = i * 0.25;
    // Cross-floor invalid handoff (13 is 1F, 6 is 2F) must be ignored
    const scene = world.advance(t, sim.read(t), null, 6, { from: 13, to: 6 });
    const kai = scene.people[13];
    assert.equal(kai.floorId, 1);
    assert.ok(!kai.ride && !kai.queue);
    assert.ok(Math.hypot(kai.x - kaiHome.x, kai.z - kaiHome.z) < 0.05);
  }
});

test('meeting agenda routes the team by lift, follows the active phase and releases the room', () => {
  const sim = simulation();
  const world = life(0);
  const rides = new Set();
  const sample = (t, phase) => {
    const frame = { ...sim.read(t), liveSession:phase ? { phase } : null };
    const scene = world.advance(t, frame);
    for (const id of scene.liveGroup?.members ?? []) if (scene.people[id].ride) rides.add(id);
    return scene;
  };
  assert.equal(sample(0).liveGroup, null);
  for (let i = 1; i <= 180; i++) sample(i / 4, 'CIO');
  const scene = sample(46, 'CRO');
  assert.equal(rides.size, 3);
  assert.equal(scene.liveGroup.present.length, 3);
  assert.equal(scene.liveGroup.lead, 6);
  for (const id of scene.liveGroup.members) {
    assert.equal(scene.people[id].floorId, 1);
    assert.equal(scene.people[id].chat, id === 6);
  }
  assert.equal(sample(47, 'REPORTING').liveGroup.lead, undefined);
  assert.equal(sample(48).liveGroup, null);
  for (let i = 193; i <= 400; i++) sample(i / 4);
  for (const id of rides) assert.equal(scene.people[id].floorId, 2);
});
