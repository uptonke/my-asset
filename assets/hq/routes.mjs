import { floors, liftLanding } from './office.mjs';

export const rideSeconds = 3;
export const liftDoor = { x: liftLanding.x + 0.68, z: liftLanding.z };
export const point = (floorId, x, z, yaw = 0) => ({ floorId, x, z, yaw });

// Footprint envelopes on the half-metre walking grid, with clearance for shoulders.
// Leave chair centres accessible from the aisle. Glass runs have real door gaps.
const obstacles = {
  1: [
    [-11.4, -10.3, -6.9, -2.4],
    [-10.3, -2.7, -5.8, -4],
    [-10.5, -1.5, -2.35, -1.65],
    [1.5, 13, -2.35, -1.65],
    [-0.3, 0.3, -7, -1.7],
    [5.2, 8.1, -6.1, -2.8],
    [9.2, 13, -6.6, -4.7],
    [0.3, 1.1, -7, -3.5],
    [1, 4, -7, -5.8],
    [-12.5, -5.6, 3.25, 5],
    [-4.9, -4.1, 2, 3],
    [-4, 4.6, 2.35, 5.9],
    [5.1, 12.8, 1.3, 3.15],
    [7, 13, 4.2, 5.6],
  ],
  2: [
    [-14, -7.8, -0.85, -0.15],
    [-5.35, 3.35, -0.85, -0.15],
    [5.7, 14, -0.85, -0.15],
    [-6.85, -6.15, -6, -0.25],
    [4.15, 4.85, -6, -0.25],
    [-12.8, -9, -4, -2.25],
    [-8.3, -6.9, -5.5, -1.9],
    [-13.9, -12.9, -5.3, -2],
    [-2.65, 0.15, -4.8, -1.4],
    [-6.4, -5, -5.6, -2],
    [7.2, 10.55, -4, -2.2],
    [5, 5.9, -5.6, -2],
    [9.7, 14, -5.7, -4.3],
    [12.6, 14, -2.8, -1],
    ...[-9.14, 0, 9.21].flatMap((x) => [
      [x - 1.43, x + 1.43, 0.7, 4.3],
      [x - 2, x + 2, 4.97, 5.9],
    ]),
    ...[-12.92, -4.52, 4.42].map((x) => [x - 0.63, x + 0.63, 0.95, 4]),
    [10.5, 14, 0.3, 1.55],
    [12.5, 14, 2.6, 4],
  ],
};

const grids = new Map();
const key = (x, z) => x * 100 + z;
function grid(id) {
  if (grids.has(id)) return grids.get(id);
  const { width, depth } = floors.find((f) => f.id === id);
  const cells = new Map();
  for (let i = 1 - width; i < width; i++)
    for (let j = 1 - depth; j < depth; j++) {
      const x = i / 2,
        z = j / 2;
      if (Math.abs(x - liftDoor.x) < 0.46 && Math.abs(z - liftDoor.z) < 1) continue;
      if (!obstacles[id].some(([l, r, b, t]) => x >= l && x <= r && z >= b && z <= t))
        cells.set(key(i, j), point(id, x, z));
    }
  grids.set(id, cells);
  return cells;
}
const distance = (a, b) => Math.hypot(a.x - b.x, a.z - b.z);
function nearest(cells, p) {
  const exact = cells.get(key(Math.round(p.x * 2), Math.round(p.z * 2)));
  if (exact) return exact;
  let best;
  for (const c of cells.values()) if (!best || distance(c, p) < distance(best, p)) best = c;
  return best;
}

// A* over orthogonal neighbours. Re-plan only when the destination changes.
export function route(from, to) {
  if (from.floorId !== to.floorId) throw new Error('Use the lift for cross-floor routes');
  const cells = grid(from.floorId),
    start = nearest(cells, from),
    end = nearest(cells, to);
  const open = new Set([start]),
    previous = new Map(),
    cost = new Map([[start, 0]]);
  const score = new Map([[start, 0]]);
  while (open.size) {
    let current;
    for (const p of open) if (!current || score.get(p) < score.get(current)) current = p;
    if (current === end) {
      const path = [to];
      for (let p = end; p; p = previous.get(p)) path.unshift(p);
      return path;
    }
    open.delete(current);
    const k = key(current.x * 2, current.z * 2);
    for (const delta of [1, -1, 100, -100]) {
      const next = cells.get(k + delta),
        g = cost.get(current) + 0.5;
      if (!next || g >= (cost.get(next) ?? Infinity)) continue;
      previous.set(next, current);
      cost.set(next, g);
      score.set(next, g + Math.abs(next.x - end.x) + Math.abs(next.z - end.z));
      open.add(next);
    }
  }
  throw new Error('No aisle connects ' + JSON.stringify([from, to]));
}

export function travel(p, goal, dt) {
  p.walking = false;
  if (p.ride) {
    p.ride.remaining -= dt;
    if (p.ride.remaining > 0) return;
    p.floorId = p.ride.to;
    p.ride = null;
    p.destination = null;
    p.exiting = true;
    p.path = [liftLanding];
  }
  if (
    !p.exiting &&
    (!p.destination || p.destination.floorId !== goal.floorId || distance(p.destination, goal) > 0.001)
  ) {
    p.destination = goal;
    const crossing = p.floorId !== goal.floorId;
    p.path =
      distance(p, goal) < 0.001 && !crossing
        ? []
        : route(p, crossing ? point(p.floorId, liftLanding.x, liftLanding.z) : goal);
    if (crossing) p.path.push(liftDoor);
  }
  let budget = dt * (p.speed ?? 2.35);
  while (p.path.length && budget > 0) {
    const next = p.path[0],
      d = distance(p, next);
    if (d > 0.0001) {
      p.yaw = Math.atan2(next.x - p.x, next.z - p.z);
      const step = Math.min(d, budget);
      p.x += ((next.x - p.x) * step) / d;
      p.z += ((next.z - p.z) * step) / d;
      p.distance = (p.distance ?? 0) + step;
      budget -= step;
      p.walking = true;
    }
    if (d > 0.0001 && distance(p, next) > 0.0001) return;
    p.path.shift();
  }
  if (p.path.length) return;
  if (p.exiting) {
    p.exiting = false;
    return;
  }
  if (p.floorId !== goal.floorId) {
    p.ride = { to: goal.floorId, remaining: rideSeconds };
    p.floorId = null;
    return;
  }
  p.yaw = goal.yaw;
  return true;
}
