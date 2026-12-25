import assert from 'node:assert/strict';
import { test } from 'node:test';
import { preferences, frameMeter, nextScale } from '../assets/hq/display.mjs';

test('display settings are bounded and never include search or task text', () => {
  const settings = {
    mode: '3d',
    quality: 'Medium',
    resolution: '.7',
    speed: 4,
    labels: false,
    reduced: true,
    city: false,
  };
  assert.deepEqual(preferences({ ...settings, query: 'example', bogus: 123 }), settings);
  for (const data of [
    null,
    false,
    123,
    [],
    { mode: 'other', quality: 'constructor', resolution: 1, speed: 3, labels: 1, reduced: 'yes', city: 'on' },
  ])
    assert.deepEqual(preferences(data), {});
});

test('the FPS sample excludes initial setup, waits for full intervals and resets on resume', () => {
  const sample = frameMeter();
  for (const t of [1, 1800, 3400, 3420, 3440]) assert.equal(sample(t), undefined);
  for (let t = 3460; t < 4400; t += 20) assert.equal(sample(t), undefined);
  assert.equal(sample(4400), 20);
  assert.equal(sample(4500), undefined);
});

test('adaptive scale lowers work after sustained slow frames and stops at a floor', () => {
  assert.equal(nextScale(1, 16.7), 1);
  assert.equal(nextScale(1, 35), 0.85);
  assert.equal(nextScale(0.85, 23), 0.85);
  assert.equal(nextScale(0.85, 48), 0.7);
  assert.equal(nextScale(0.7, 48), 0.6);
  assert.equal(nextScale(0.6, 100), 0.6);
});
