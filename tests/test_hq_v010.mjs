import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (path) => readFileSync(new URL('../' + path, import.meta.url), 'utf8');
const office = () => import('../assets/hq/office.mjs');

test('HQ is opt-in, with no eager dashboard asset or outbound connection permission', () => {
  const entry = read('hq.html');
  assert.match(entry, /connect-src 'none'/);
  assert.doesNotMatch(entry, /https?:\/\/|app\.bundle|supabase|three\.module/);
  for (const path of ['index.html', 'assets/js/src/app.bundle.source.js', 'assets/js/app.bundle.js']) {
    assert.doesNotMatch(read(path), /assets\/hq\/|three\.module/);
  }
});

test('two floors contain ten distinct areas with synthetic occupants', async () => {
  const { rooms, staff, snapshot } = await office();
  assert.equal(new Set(rooms.map((r) => r.id)).size, 10);
  assert.equal(new Set(staff.map((a) => a.id)).size, 16);
  for (const r of rooms) {
    assert.equal(staff.some((person) => person.room === r.id), r.id !== 'reception');
    for (const a of snapshot(0).agents.filter((a) => a.room === r.id)) {
      assert.ok(a.x > r.x0 && a.x < r.x1 && a.z > r.z0 && a.z < r.z1, a.name);
    }
  }
});

test('read-only snapshot is independent of frame history and shows all nine activities', async () => {
  const { snapshot } = await office();
  const first = snapshot(0);
  assert.throws(() => {
    first.agents[0].progress = 90;
  }, TypeError);
  const states = new Set();
  for (let i = 0; i <= 3600; i += 3) {
    const s = snapshot(i);
    assert.ok(s.synthetic && s.events.length > 0 && s.events.length <= 40);
    assert.ok(s.events.every((e, j) => e.at <= i && (!j || e.at <= s.events[j - 1].at)));
    for (const a of s.agents) {
      assert.ok(a.progress >= 0 && a.progress <= 100 && a.task && a.role);
      assert.ok(a.recent.length && a.recent[0].state === a.state);
      if (a.state === 'Completed') assert.equal(a.progress, 100);
      states.add(a.state);
    }
  }
  assert.deepEqual(
    states,
    new Set([
      'Working',
      'Idle',
      'Researching',
      'Reviewing',
      'Walking',
      'Attending meeting',
      'Awaiting approval',
      'Blocked',
      'Completed',
    ])
  );
  assert.deepEqual(snapshot(0), first);
  assert.notDeepEqual(snapshot(80), first);
  for (const bad of [-1, NaN, Infinity]) assert.throws(() => snapshot(bad));
});

test('walkers stay clear of furniture and each other without teleporting', async () => {
  const { staff, position } = await office();
  const walkers = staff.filter((a) => a.route);
  assert.equal(walkers.length, 2);
  for (let i = 0; i < 1200; i++) {
    const [a, b] = walkers.map((w) => {
      const p = position(w, i / 10);
      const prev = position(w, Math.max(0, i - 1) / 10);
      assert.ok(Math.abs(p.x) <= 11 && p.z >= -1.6 && p.z <= 0);
      assert.ok(Math.hypot(p.x - prev.x, p.z - prev.z) <= 0.19);
      return p;
    });
    assert.ok(Math.hypot(a.x - b.x, a.z - b.z) > 0.95);
  }
});
