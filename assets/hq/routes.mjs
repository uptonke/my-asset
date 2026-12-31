import { floors, liftLanding } from './office.mjs';

export const rideSeconds = 3;
export const liftDoor = { x: liftLanding.x - 0.68, z: liftLanding.z };
export const point = (floorId, x, z, yaw = 0) => ({ floorId, x, z, yaw });

// Footprint envelopes on the half-metre walking grid, with clearance for shoulders.
// Leave chair centres accessible from the aisle. Glass runs and partitions have real door gaps.
const obstacles = {
  1: [
    // Back-left Elevator Foyer vestibule glass divider (open doorway x=-12.0..-9.5) & waiting sofa
    [-14.0, -12.1, -2.8, -2.2],
    [-9.4, -8.2, -2.8, -2.2],
    [-11.8, -9.2, -8.2, -7.0],
    // Back-center Chairman office (chair: -8.2..-0.6, door at x=-2.8..-1.0) & executive desk
    [-8.55, -7.85, -8.5, -2.2],
    [-0.95, -0.25, -8.5, -2.2],
    [-8.2, -3.0, -2.8, -2.2],
    [-6.0, -2.8, -6.2, -5.0],
    // Back-right Conference Room replacing stairwell (meeting: -0.6..7.6, door at x=5.4..7.3)
    [-0.6, 5.2, -2.8, -2.2],
    [7.25, 7.95, -8.5, -2.2],
    [0.7, 1.9, -7.6, -3.2],
    [2.0, 6.4, -6.0, -4.6],
    // Left-wall Reception counter around Liv Smith (-13.0, 0.3), copier & Accounting partition
    [-12.4, -11.4, -0.9, 1.5],
    [-13.8, -12.4, 2.4, 3.5],
    [-14.0, -9.8, 3.15, 3.85],
    // Front-left Accounting (quant) facing desk clump
    [-12.0, -9.6, 4.7, 7.5],
    // Main bullpen facing clumps: CIO (Jim/Dwight), Risk (Phyllis/Stanley), Macro (front window)
    [-6.8, -4.4, 0.3, 3.1],
    [-1.5, 0.9, 0.3, 3.1],
    [-3.7, -1.3, 4.7, 7.5],
    // Middle spine: Kitchen counter & lunch table, front Restrooms enclosure (stairwell removed)
    [2.8, 7.3, 0.1, 1.2],
    [4.2, 5.6, 1.9, 3.2],
    [2.4, 7.6, 3.7, 8.5],
    // Right wing: Breakroom wall (door at x=8.0..9.6), vending machines & café tables
    [9.8, 14.0, -3.3, -2.7],
    [8.2, 13.8, -8.5, -7.2],
    [9.2, 10.0, -5.5, -4.7],
    [11.9, 12.7, -5.5, -4.7],
    // Annex Engineering desks, north server racks & east bookcase
    [9.4, 11.8, 0.4, 3.0],
    [10.0, 13.2, -2.9, -1.8],
    [13.0, 14.0, -2.0, 0.4],
    // Far-right Audit (Toby) partition (entry at x=7.6..9.6), desk & filing cabinets
    [9.8, 14.0, 3.5, 4.1],
    [10.1, 12.7, 5.1, 6.3],
    [13.1, 14.0, 4.3, 7.6],
  ],
};

const grids = new Map();
const key = (x, z) => x * 100 + z;
function grid(id) {
  if (grids.has(id)) return grids.get(id);
  const { width, depth } = floors.find((f) => f.id === id) ?? floors[0];
  const blocked = obstacles[id] ?? [];
  const cells = new Map();
  for (let i = 1 - width; i < width; i++)
    for (let j = 1 - depth; j < depth; j++) {
      const x = i / 2,
        z = j / 2;
      if (Math.abs(x - liftDoor.x) < 0.46 && Math.abs(z - liftDoor.z) < 1) continue;
      if (!blocked.some(([l, r, b, t]) => x >= l && x <= r && z >= b && z <= t))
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

export function elevator() {
  const waiting = [], riders = [];
  let floor = 1, remaining = 0, doors = 0;
  function cancel(p) {
    const passenger = riders.indexOf(p);
    if (passenger >= 0) riders.splice(passenger, 1);
    const index = waiting.indexOf(p);
    if (index >= 0) waiting.splice(index, 1);
    p.queue = 0;
  }
  return {
    cancel,
    advance(dt) {
      if (!dt) return;
      if (remaining > 0) {
        remaining -= dt;
        if (remaining > 0) return;
        remaining = 0;
        floor = 3 - floor;
        for (const [i, p] of riders.entries()) p.ride.remaining = i * 0.6;
        doors = riders.length ? 1.2 : 0;
        riders.length = 0;
        return;
      }
      doors = Math.max(0, doors - dt);
      if (doors > 0) return;
      if (riders.length || (waiting.length && waiting[0].floorId !== floor)) remaining = rideSeconds;
    },
    target(p, goal) {
      if (goal.floorId === p.floorId) {
        if (p.queue) cancel(p);
        return goal;
      }
      if (!p.queue) {
        if (distance(p, liftLanding) > 1.6) return point(p.floorId, liftLanding.x, liftLanding.z);
        waiting.push(p);
      }
      const index = waiting.indexOf(p);
      let ahead = 0;
      for (let i = 0; i < index; i++) if (waiting[i].floorId === p.floorId) ahead++;
      p.queue = ahead + 1;
      if (!index && floor === p.floorId && !remaining && (!doors || riders.length) && riders.length < 2)
        return goal;
      return point(p.floorId, liftLanding.x + 0.9 + (ahead % 4) * 0.8, liftLanding.z - 0.3 + Math.floor(ahead / 4) * 0.8, -Math.PI / 2);
    },
    board(p) {
      cancel(p);
      riders.push(p);
      p.ride.remaining = null;
      doors = riders.length === 1 ? (waiting[0]?.floorId === floor ? 1.6 : 0.35) : 0;
    },
  };
}

export function travel(p, goal, dt, lift) {
  if (dt) p.walking = false;
  if (p.ride) {
    if (p.ride.remaining === null) return;
    p.ride.remaining -= dt;
    if (p.ride.remaining > 0 || !dt) return;
    p.floorId = p.ride.to;
    p.ride = null;
    p.destination = null;
    p.exiting = true;
    p.path = [liftLanding];
  }
  const requested = goal;
  if (lift && !p.exiting) goal = lift.target(p, goal);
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
    lift?.board(p);
    p.floorId = null;
    return;
  }
  p.yaw = goal.yaw;
  return requested === goal;
}

function shift(p, x, z) {
  const cells = grid(p.floorId);
  const i = Math.round((p.x + x) * 2), j = Math.round((p.z + z) * 2);
  if (cells.has(key(i, j))) {
    p.x += x;
    p.z += z;
    return true;
  }
  return false;
}

export function separate(people, dt) {
  const decay = Math.exp(-dt * 6);
  for (const p of people) {
    if (!p.floorId || p.sitting || !(p.walking || p.queue || p.chat || p.relax || (!dt && p.offset))) {
      if (p.offset) p.offset = null;
      continue;
    }
    const offset = (p.offset ??= { x: 0, z: 0 });
    offset.originX = p.x;
    offset.originZ = p.z;
    if (!dt) {
      p.x += offset.x;
      p.z += offset.z;
    } else if (offset.x || offset.z) shift(p, offset.x * decay, offset.z * decay);
  }
  if (!dt) return;
  for (let pass = 0; pass < 3; pass++) {
    let moved = false;
    for (let i = 0; i < people.length; i++) {
      const a = people[i];
      if (!a.floorId) continue;
      for (let j = i + 1; j < people.length; j++) {
        const b = people[j];
        if (a.floorId !== b.floorId || (!a.offset && !b.offset)) continue;
        const x = a.x - b.x, z = a.z - b.z;
        if (Math.abs(x) > 1.15 || Math.abs(z) > 1.15) continue;
        const d = Math.hypot(x, z);
        if (d >= 1.15) continue;
        const push = Math.max(0, 0.72 - d);
        const side = pass === 0 && (a.walking || b.walking) ? Math.min(dt * 2, (1.15 - d) * 0.22) : 0;
        if (!push && !side) continue;
        const dx = d ? (x * push - z * side) / d : 0;
        const dz = d ? (z * push + x * side) / d : push;
        const share = a.offset && b.offset ? 0.5 : 1;
        const first = a.offset && shift(a, dx * share, dz * share);
        const second = b.offset && shift(b, -dx * (first ? share : 1), -dz * (first ? share : 1));
        if (first && b.offset && !second) shift(a, dx * share, dz * share);
        moved ||= first || second;
      }
    }
    if (!moved) break;
  }
  for (const p of people) {
    if (!p.offset) continue;
    p.offset.x = p.x - p.offset.originX;
    p.offset.z = p.z - p.offset.originZ;
    if (Math.abs(p.offset.x) + Math.abs(p.offset.z) < 0.0001) {
      p.x = p.offset.originX;
      p.z = p.offset.originZ;
      p.offset.x = p.offset.z = 0;
    }
  }
}
