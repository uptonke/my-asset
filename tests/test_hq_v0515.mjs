import assert from 'node:assert/strict';
import { test } from 'node:test';
import { placeSignal } from '../assets/hq/display.mjs';

test('monitor labels can switch sides and reserve more space than icons', () => {
  const view = { width: 390, top: 95, bottom: 708, half: 33, scale: 50 };
  const hit = { x: 195, y: 300 };
  const placed = [];
  const first = placeSignal(hit, true, view, [], placed);
  assert.equal(first.x, 219);
  placed.push(first);
  assert.equal(placeSignal(hit, false, view, [], placed), null);
  const edge = placeSignal({ x: 330, y: 300 }, true, view, [], placed);
  assert.equal(edge, null);
  assert.equal(placeSignal({ x: 330, y: 300 }, true, view, [], []).x, 306);
  const pins = [{ x: 305, y: 264 }];
  assert.equal(placeSignal(hit, true, view, pins, []).x, 171);
  assert.equal(placeSignal(hit, false, view, pins, []).x, 219);
  assert.equal(placeSignal({ x: 195, y: 100 }, true, view, [], []), null);
});
