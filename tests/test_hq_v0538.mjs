import assert from 'node:assert/strict';
import test from 'node:test';
import { life } from '../assets/hq/life.mjs';
import { floorOf, staff } from '../assets/hq/office.mjs';
import { projectTeam } from '../assets/hq/department.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

const peerDeptIds = staff
  .filter((a) => ['chair', 'cio', 'risk', 'quant', 'macro', 'audit'].includes(a.room))
  .map((a) => a.id);

test('department staff naturally walk to visit colleagues and chat without manual assignments, staying deterministic on 1F', () => {
  const run = () => {
    const sim = simulation();
    const world = life(0);
    const walked = new Set();
    const chatted = new Set();
    const maxDist = new Map(peerDeptIds.map(id => [id, 0]));
    for (let i = 0; i <= 352; i++) {
      const t = i * 0.25; // 0..88s (before scheduled 09:30 meeting at t=90)
      const frame = sim.read(t);
      const scene = world.advance(t, frame);
      assert.equal(scene.lit, false, 'ambient visits must not light the conference room');
      assert.deepEqual(scene.discussions, [], 'ambient visits must not create conference discussions');
      for (const id of peerDeptIds) {
        const p = scene.people[id];
        const home = staff[id];
        assert.equal(p.floorId, 1, `ambient walker ${id} stays on floor 1`);
        assert.ok(!p.ride && !p.queue, `ambient walker ${id} does not use elevator`);
        assert.ok(Number.isFinite(p.x) && Number.isFinite(p.z));
        const d = Math.hypot(p.x - home.x, p.z - home.z);
        if (d > maxDist.get(id)) maxDist.set(id, d);
        if (p.walking && d > 1.5) walked.add(id);
        if (p.chat && d > 1.5) chatted.add(id);
      }
    }
    return { walked: [...walked].sort((a, b) => a - b), chatted: [...chatted].sort((a, b) => a - b), snapshot: structuredClone(world.scene.people) };
  };

  const r1 = run();
  const r2 = run();
  assert.ok(r1.walked.length >= 4, `expected at least 4 distinct department staff to walk, got ${r1.walked.length}`);
  assert.ok(r1.chatted.length >= 2, `expected at least 2 distinct department staff to chat at colleague desks, got ${r1.chatted.length}`);
  assert.ok(!r1.walked.includes(0), 'Chairman Ada Chen stays seated at her desk receiving visits');
  assert.deepEqual(r1.walked, r2.walked, 'ambient movement must be deterministic');
  assert.deepEqual(r1.snapshot.map(p => [p.x, p.z, p.floorId]), r2.snapshot.map(p => [p.x, p.z, p.floorId]));
});

test('ambient walking respects pinned active cloud role and connected local department service', () => {
  // 1. Pinned active Q-12 cloud role (Aria Roy, id = 6) stays seated while other staff walk
  const sim = simulation();
  const world = life(0);
  const pinnedId = 6;
  const home = staff[pinnedId];
  let othersWalked = 0;
  for (let i = 0; i <= 360; i++) {
    const t = i * 0.25;
    const scene = world.advance(t, sim.read(t), null, pinnedId);
    const aria = scene.people[pinnedId];
    assert.equal(aria.walking, false, 'pinned cloud role must remain seated');
    assert.ok(Math.hypot(aria.x - home.x, aria.z - home.z) < 0.05, 'pinned cloud role stays at home desk');
    for (const id of peerDeptIds) {
      if (id !== pinnedId && scene.people[id].walking) othersWalked++;
    }
  }
  assert.ok(othersWalked > 0, 'unpinned colleagues should still walk naturally');

  // 2. Local department service pins CIO (4), CRO (6), AUDITOR (12) at desks
  const sim2 = simulation();
  const world2 = life(0);
  const localStatus = { state: 'STANDBY', active: null, phase: 'STANDBY', stream: 's1' };
  for (let i = 0; i <= 200; i++) {
    const t = i * 0.25;
    const frame = projectTeam(sim2.read(t), localStatus);
    const scene = world2.advance(t, frame);
    for (const id of [4, 6, 12]) {
      const p = scene.people[id];
      assert.equal(p.walking, false);
      assert.equal(p.chat, false);
      assert.equal(p.x, staff[id].x);
      assert.equal(p.z, staff[id].z);
    }
  }
});
