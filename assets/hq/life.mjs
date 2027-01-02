import { staff, floorOf, position, scheduled } from './office.mjs';
import { team } from './team.mjs';
import { elevator, point, separate, travel } from './routes.mjs';

// Catalog order matches the three tasks of each employee. The room comes from
// the partner fixture, never from the current physical floor of a visitor.
export const partners = [
  [1, 4, 2],
  [0, 2, 13],
  [4, 8, 12],
  [1, 10, 2],
  [5, 1, 6],
  [4, 12, 4],
  [7, 12, 8],
  [6, 10, 6],
  [12, 9, 4],
  [8, 13, 11],
  [4, 7, 9],
  [13, 12, 13],
  [8, 9, 11],
  [11, 9, 11],
  [13, 3, 11],
  [3, 2, 12],
];
const home = (a) => point(floorOf(a.room).id, a.x, a.z, a.yaw);
const seats = staff.map(home);
const deskSide = (id) => {
  const a = staff[id];
  if (a.room === 'meeting') return point(1, 0.25, a.z + 0.64, Math.PI);
  if (a.route) return point(1, id === 15 ? -5.0 : 5.0, -1.0);
  if (id === 0) return point(1, -4.4, -3.9, Math.PI);
  if (id === 12) return point(1, 11.4, 4.5, 0);
  if (a.room === 'quant' || a.room === 'macro') return point(1, a.x, 4.2, 0);
  if (a.room === 'eng') return point(1, a.x, 3.3, Math.PI);
  return point(1, a.x, 3.6, Math.PI);
};
const conference = (i) =>
  i < 10
    ? point(1, [2.4, 3.3, 4.2, 5.1, 6.0][i % 5], i < 5 ? -4.25 : -6.35, i < 5 ? Math.PI : 0)
    : point(1, 2.2 + (i - 10) * 0.9, -3.3, Math.PI);
const lobby = point(1, -13.0, 0.3, Math.PI / 2);
const pantry = point(1, 3.6, 1.5, Math.PI / 2);
const breakSpot = point(1, 3.6, 2.3, Math.PI / 2);
const vendingLeft = point(1, 9.5, -6.7, Math.PI);
const vendingRight = point(1, 11.8, -6.7, Math.PI);
const cafeLeft = point(1, 8.85, -5.1, Math.PI / 2);
const cafeRight = point(1, 11.55, -5.1, Math.PI / 2);
const breakroomStaff = [5, 7, 8, 9, 10];
export const ambient = [
  { ...lobby, name: 'Liv Smith', kind: 'reception', jacket: 0x008780, skin: 0xf3bd96, hair: 0x482733, style: 'bun' },
  { ...point(1, -10.6, -4.4, 0), name: '警衛', kind: 'guard', jacket: 0x202f50, skin: 0xc98b60, hair: 0x231c19, style: 'part' },
  {
    ...point(1, 6.5, -1.0, 0),
    name: '工友',
    kind: 'cleaner',
    jacket: 0xf39b31,
    skin: 0xedb484,
    hair: 0x584331,
    style: 'curl',
  },
  { ...point(1, -10.5, -7.55, 0), name: '辦公室貓', kind: 'cat' },
];
const random = (id, slot) => {
  let n = Math.imul(id + 301, 2654435761) ^ Math.imul(slot + 11, 1597334677);
  n = Math.imul(n ^ (n >>> 16), 2246822507);
  return ((n ^ (n >>> 13)) >>> 0) / 4294967296;
};
export function signals(agents, t) {
  const manual = agents.filter((a) => a.assigned != null);
  const queue = manual.filter((a) => a.state === 'Awaiting approval');
  const latest = manual.sort((a, b) => b.assigned - a.assigned || b.assignmentId - a.assignmentId)[0];
  return {
    dataStatus: 'sim',
    pendingCount: queue.length,
    oldestPendingAge: Math.max(0, ...queue.map((a) => (t - a.recent[0].at) / 6)),
    newTaskId: latest ? latest.id + '@' + latest.assigned + '@' + latest.assignmentId : null,
    failedDesk: null,
  };
}
export function onDuty(previous, { pendingCount, oldestPendingAge }) {
  return oldestPendingAge >= 30 || pendingCount >= 5 || (previous && pendingCount > 3);
}
const nightAt = (t) => (555 + t / 6) % 1440 >= 1080 || (555 + t / 6) % 1440 < 420;
const make = (g) => ({ ...g, walking: false, sitting: true });
const approval = (i) =>
  i < 2
    ? point(1, -5.0 + 1.2 * i, -3.9, Math.PI)
    : point(1, -2.0 + (i - 2) * 0.78, -2.0, Math.PI);
const patrol = [
  point(1, -10.6, -4.4),
  point(1, -3.0, 3.5),
  point(1, 8.8, -4.0),
  point(1, 8.5, 4.5),
];
const sweepStops = [
  point(1, -10.4, 2.0),
  point(1, -3.0, 3.8),
  point(1, 10.6, -6.5),
  point(1, 8.5, 3.0),
];
// Chairman (id=0) remains seated in her office receiving visits from department heads;
// department staff visit colleagues across the single-floor Office and brief the Chairman.
const officePeers = new Map([
  [4, [8, 6, 10, 0]],
  [5, [4, 8, 9]],
  [6, [12, 4, 8, 0]],
  [7, [6, 12, 9]],
  [8, [9, 4, 10, 6]],
  [9, [8, 10, 7]],
  [10, [8, 4, 12, 0]],
  [12, [6, 10, 4]],
]);

const seatsByActor = { CIO:1, CRO:3, AUDITOR:7 };

export function projectReplay(scene, meeting, speaker = null) {
  if (!speaker && !meeting?.playing) return scene;
  const people = scene.people.slice();
  const speakerObj = typeof speaker === 'object' && speaker ? speaker : null;
  const speakerRole = speakerObj ? speakerObj.role : speaker;
  const replyActors = speakerObj?.replyActors ?? [];
  const lead = speakerRole ? team.find(role => role.actor === speakerRole)?.member.id : meeting.submitting?.member.id;
  const group = { name: speakerObj ? '三模型辯論回放' : '研究協作回放', lead, replay:true };
  for (const event of speakerRole ? team : meeting.events) {
    if (!speakerRole && (event.type !== 'JOIN' || !event.member || !meeting.joined.includes(event.actor))) continue;
    const id = event.member.id;
    let text;
    if (speakerObj) {
      text = id === lead
        ? '第' + speakerObj.round + '輪 #' + speakerObj.turnNumber + ' · ' + speakerObj.model
        : replyActors.includes(event.actor)
          ? '受質詢 · 聆聽'
          : '回放 · 聆聽';
    } else {
      const label = speakerRole ? (id === lead ? '辯論發言' : '聆聽') : id === lead ? '提交結果' : id === meeting.handoff?.from.id ? '交接' :
        id === meeting.handoff?.to.id ? '接收' : '參與';
      text = '回放 · ' + label;
    }
    let seat = conference(seatsByActor[event.actor]);
    let index = 0;
    while (people.some((p, i) => i !== id && p.floorId === 1 && p.x === seat.x && p.z === seat.z))
      seat = conference(index++);
    people[id] = { ...seat, sitting:true, walking:false,
      discussion:group, chat:id === lead, active:false, marker:false, label:text };
  }
  return { ...scene, people, lit:true, meeting:group.name };
}

export function life(start = 0) {
  const people = seats.map(make);
  const extras = ambient.map((a) => ({ ...make(a), speed: 1.55 }));
  const [liv, guard, cleaner, cat] = extras;
  const crowd = [...people, liv, guard, cleaner];
  const lift = elevator();
  const endpoints = staff.map((a) => deskSide(a.id));
  let lastAgents, lastPinned = null, lastHandoffKey = '';
  let tick = Math.floor(start * 30),
    lastDelivery = -Infinity,
    delivery,
    greeted,
    duty = false;
  const scene = { people, extras, night: nightAt(start), meeting: '', lit: false, wall: null };
  function step(t, agents, liveSession, dt, wall = null, pinnedId = null, handoff = null) {
    lift.advance(dt);
    for (const p of crowd) {
      if (!p.offset) continue;
      p.x = p.offset.originX;
      p.z = p.offset.originZ;
    }
    const status = signals(agents, t);
    scene.night = wall ? (wall.nightOverride ?? wall.night) : nightAt(t);
    scene.wall = wall;
    duty = onDuty(duty, status);
    const sessions = new Map();
    const occupied = new Set();
    scene.discussions = [];
    scene.seconds = t;
    function discussion(name, turn) {
      return { name, turn, members: [], present: [], lead: undefined };
    }
    function reserve(id, group, preferred) {
      if (agents[id].monitor || sessions.has(id)) return;
      let index = preferred;
      if (occupied.has(index)) {
        index = 0;
        while (occupied.has(index)) index++;
      }
      occupied.add(index);
      sessions.set(id, { group, seat: conference(index) });
    }
    const queue = agents
      .filter((a) => a.assigned != null && a.state === 'Awaiting approval')
      .sort((a, b) => a.recent[0].at - b.recent[0].at || a.id - b.id);
    scene.liveGroup = null;
    if (liveSession) {
      const group = discussion(liveSession.autoRunning ? '自動研究 · 主管會議室' : '雲端研究 · 主管會議室', null);
      group.lead = liveSession.phase ? team.find(role => role.actor === liveSession.phase)?.member.id : undefined;
      scene.liveGroup = group;
      for (const { member, actor } of team) reserve(member.id, group, seatsByActor[actor]);
    }
    const fixed = wall ? wall.meeting : scheduled(t);
    if (fixed) {
      const turn = wall
        ? Math.floor((10 * (wall.minute - fixed.minute + wall.second / 60)) / fixed.span)
        : Math.floor((10 * ((t % 8640) - fixed.start)) / fixed.duration);
      const group = discussion(fixed.name, turn);
      for (const id of fixed.members) {
        if (!agents[id].revision) reserve(id, group, id);
      }
    }
    for (const a of agents) {
      const p = people[a.id];
      if ((scene.liveGroup && sessions.get(a.id)?.group === scene.liveGroup) || a.assigned == null || a.recent[0].kind !== 'assign') continue;
      const age = t - a.assigned;
      const other = partners[a.id][a.job];
      if (agents[other].monitor) continue;
      const same = staff[other].room === a.room;
      const room = !same && a.job === 2;
      const end = (room ? 25 : 20) + random(a.id, a.revision) * 3;
      if (age < 1.2 || age >= end) continue;
      const name = a.task + ' · 跨部門討論';
      if (room) {
        const index = occupied.size % 5;
        const group = discussion(name, Math.floor(age / 6));
        reserve(a.id, group, index);
        if ((agents[other].assigned == null || agents[other].state === 'Completed') && !sessions.has(other))
          reserve(other, group, index + 5);
      } else if (p.revision !== a.revision || p.arrived == null || t - p.arrived < 3) {
        sessions.set(a.id, { seat: endpoints[other], other });
      }
    }
    const validHandoff =
      handoff &&
      Number.isInteger(handoff.from) &&
      Number.isInteger(handoff.to) &&
      handoff.from !== handoff.to &&
      staff[handoff.from] &&
      staff[handoff.to] &&
      floorOf(staff[handoff.from].room).id === 1 &&
      floorOf(staff[handoff.to].room).id === 1 &&
      !agents[handoff.from]?.monitor &&
      !agents[handoff.from]?.department &&
      !agents[handoff.to]?.monitor &&
      !agents[handoff.to]?.department &&
      !sessions.has(handoff.from) &&
      !sessions.has(handoff.to)
        ? handoff
        : null;
    if (validHandoff) {
      sessions.set(validHandoff.from, { seat: endpoints[validHandoff.to], other: validHandoff.to, handoff: true });
    }
    if (t >= 2) {
      const busy = new Set();
      for (const [id, session] of sessions) {
        busy.add(id);
        if (session.other != null) busy.add(session.other);
      }
      for (const a of agents) {
        if (a.monitor || a.assigned != null || a.revision > 0 || a.state === 'Blocked' || a.id === pinnedId) busy.add(a.id);
      }
      for (const [id, candidates] of officePeers) {
        if (busy.has(id)) continue;
        const phase = (id * 7) % 30;
        const slot = Math.floor((t + phase) / 30);
        const localT = (t + phase) % 30;
        if (localT < 3 || localT >= 19 || random(id + 70, slot) >= 0.65) continue;
        const startIdx = Math.floor(random(id + 90, slot) * candidates.length);
        for (let k = 0; k < candidates.length; k++) {
          const other = candidates[(startIdx + k) % candidates.length];
          if (busy.has(other)) continue;
          sessions.set(id, { seat: endpoints[other], other, ambient: true });
          busy.add(id);
          busy.add(other);
          break;
        }
      }
      // Deterministic Breakroom visits (vending machines & café tables) for non-busy staff.
      const brSlot = Math.floor(t / 26);
      const brLocal = t % 26;
      if (brLocal >= 1 && brLocal < 23) {
        const startA = Math.floor(random(131, brSlot) * breakroomStaff.length);
        let picked = 0;
        for (let k = 0; k < breakroomStaff.length && picked < 2; k++) {
          const id = breakroomStaff[(startA + k) % breakroomStaff.length];
          if (busy.has(id)) continue;
          const sit = picked === 0 ? brLocal >= 11 : brLocal >= 9;
          const seat = picked === 0 ? (sit ? cafeLeft : vendingLeft) : (sit ? cafeRight : vendingRight);
          sessions.set(id, { seat, ambient: true, breakroom: true, sit });
          busy.add(id);
          picked++;
        }
      }
    }
    scene.meeting = '';
    scene.lit = false;
    for (const a of agents) {
      const id = a.id,
        p = people[id],
        session = sessions.get(id),
        event = a.recent[0];
      const manual = a.assigned != null,
        done = a.state === 'Completed';
      const base = a.route && a.revision ? home(a) : seats[id];
      let goal = base;
      p.marker = manual && !done;
      p.chat = false;
      p.discussion = null;
      p.active = false;
      p.relax = false;
      if (a.monitor) {
        if (p.queue || p.ride) lift.cancel(p);
        p.offset = p.ride = p.destination = null;
        p.exiting = false;
        const working = a.state === 'Working';
        Object.assign(p, a.department ? seats[id] : breakSpot, {
          walking: false, sitting: !!a.department, active: working, marker: working, label: a.monitor.label,
        });
        continue;
      }
      if (a.route && !a.revision && !session && !p.ride && !p.exiting && p.floorId === 1) {
        if (p.queue) lift.cancel(p);
        p.destination = null;
        p.distance = undefined;
        p.label = '';
        const pos = position(a, t);
        Object.assign(p, pos, { walking: pos.stride > 0, sitting: false });
        continue;
      }
      if (p.revision !== a.revision) {
        p.revision = a.revision;
        p.arrived = null;
        p.restAt = null;
      }
      const receiving = manual && event.kind === 'assign' && t - a.assigned < 1.2;
      if (manual && session?.group !== scene.liveGroup && a.state === 'Awaiting approval') goal = approval(queue.indexOf(a));
      else if (session) {
        goal = session.seat;
        if (session.group) {
          p.discussion = session.group;
          if (session.group !== scene.liveGroup && !session.group.members.length) scene.discussions.push(session.group);
          session.group.members.push(id);
        }
      } else if (manual && done && p.restAt != null && id % 4 === 1 && t - p.restAt > 2 && t - p.restAt < 18)
        goal = breakSpot;
      const reached = travel(p, goal, dt, lift);
      p.sitting = !!reached && !receiving && (goal === base ? !a.route : !!(session?.group || session?.sit));
      if (session && goal === session.seat && reached) {
        if (!session.ambient && !session.handoff) p.arrived ??= t;
        if (session.breakroom) {
          p.relax = true;
        } else {
          p.chat = true;
        }
        if (session.group) {
          session.group.present.push(id);
          scene.meeting = session.group.name;
          scene.lit = true;
        }
      }
      if (goal === base && reached && manual && done) {
        p.restAt ??= t;
        p.relax = t - p.restAt < 2;
      }
      p.active = !!(p.marker && reached && goal === base && !receiving);
      p.label = p.ride
        ? '搭乘中'
        : receiving
          ? '接到任務'
          : p.chat
            ? '討論中'
            : p.walking
              ? '移動中'
              : p.relax
                ? session?.breakroom
                  ? session.sit
                    ? '休息區小憩'
                    : '販賣機小憩'
                  : '短暫休息'
                : '';
      if (p.queue) p.label = '候梯中 · 第 ' + p.queue + ' 位';
      if (session?.handoff) {
        p.active = true;
        p.label = reached ? '交接研究中' : '前往交接研究';
      }
    }
    for (const [id, session] of sessions) {
      if (session.other == null || !people[id].chat) continue;
      const peer = people[session.other];
      if (
        !peer.discussion && peer.sitting &&
        peer.floorId === people[id].floorId &&
        Math.hypot(people[id].x - peer.x, people[id].z - peer.z) < 3
      ) {
        peer.chat = true;
        peer.yaw = Math.atan2(people[id].x - peer.x, people[id].z - peer.z);
      }
    }

    if (scene.liveGroup) {
      const group = scene.liveGroup;
      if (!group.present.includes(group.lead)) group.lead = undefined;
      for (const id of group.present) {
        const person = people[id];
        person.chat = id === group.lead;
        if (person.chat && liveSession?.autoRunning && liveSession.step) {
          person.label = '處理中 #' + liveSession.step + '/6' + (liveSession.model ? ' · ' + liveSession.model : '');
        } else {
          person.label = person.chat ? '研究中' : liveSession.phase === 'REPORTING' ? '報告生成中' : group.lead == null ? '等候中' : '聆聽中';
        }
      }
    }
    for (const group of scene.discussions) {
      const { present, turn } = group;
      if (present.length > 1) group.lead = present[turn % present.length];
      for (const id of present) {
        const person = people[id];
        person.chat = id === group.lead;
        person.label = person.chat ? '發言中' : group.lead == null ? '準備中' : '聆聽中';
      }
    }

    if (status.newTaskId !== greeted) {
      greeted = status.newTaskId;
      if (greeted && !delivery && t - lastDelivery > 24) {
        const [id, at] = greeted.split('@').map(Number);
        if (t - at < 2) {
          delivery = endpoints[id];
          lastDelivery = t;
        }
      }
    }
    const slot = Math.floor(t / 120);
    const breakTime = t % 120 > 93 && random(18, slot) < 0.35;
    const welcome = t - lastDelivery < 1.4;
    const stop = welcome ? lobby : (delivery ?? (breakTime ? (slot % 2 ? vendingLeft : pantry) : lobby));
    const reached = travel(liv, stop, dt, lift);
    liv.sitting = !!reached && stop === lobby && !welcome;
    liv.chat = welcome;
    liv.active = !!delivery;
    if (delivery && reached && stop === delivery) delivery = null;
    // A seeded dwell between patrols avoids a metronomic back-and-forth.
    const beat = Math.floor(t / 32);
    if (guard.beat !== beat && t % 32 >= random(21, beat) * 8) {
      guard.beat = beat;
      guard.stop = patrol[Math.floor(random(17, beat) * patrol.length)];
    }
    const checkpoint = duty ? point(1, -2.0, -2.0, Math.PI) : (guard.stop ?? patrol[0]);
    travel(guard, checkpoint, dt, lift);
    guard.sitting = false;
    const cycle = Math.floor(t / (scene.night ? 16 : 46));
    const sweep = sweepStops[Math.floor(random(19, cycle) * sweepStops.length)];
    travel(cleaner, sweep, dt, lift);
    cleaner.sitting = false;
    separate(crowd, dt);
    const nap = Math.floor(t / 60);
    cat.roll = t % 60 < 2 && random(20, nap) < 0.45 ? Math.sin((Math.PI * (t % 60)) / 2) : 0;
  }
  return {
    scene,
    advance(t, frame, wall = null, pinnedId = null, handoff = null) {
      const handoffKey = handoff ? handoff.from + '>' + handoff.to : '';
      const target = Math.floor(t * 30);
      if (target === tick && (lastAgents !== frame.agents || scene.wall !== wall || lastPinned !== pinnedId || lastHandoffKey !== handoffKey))
        step(t, frame.agents, frame.liveSession, 0, wall, pinnedId, handoff);
      while (tick < target) step(++tick / 30, frame.agents, frame.liveSession, 1 / 30, wall, pinnedId, handoff);
      lastAgents = frame.agents;
      lastPinned = pinnedId;
      lastHandoffKey = handoffKey;
      return scene;
    },
  };
}
