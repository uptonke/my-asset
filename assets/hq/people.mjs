import { ambient } from './life.mjs';
import { activity, speaker } from './activity.mjs';
import { group } from './kit.mjs';
import { staff, position, floorOf } from './office.mjs';

const navy = 0x253144,
  black = 0x1d2032,
  white = 0xf7fbff;
const pi = Math.PI;

export function characters(k) {
  const { live, pad, ball, oval, pole, box, shadow } = k;
  const actors = [...staff, ...ambient.slice(0, 3)].map((a) => {
    const { skin, hair, style, jacket, route } = a;
    const root = group(live, a.x, 0, a.z, a.yaw);
    root.userData.floorId = a.floorId ?? floorOf(a.room).id;
    const body = group(root, 0, route ? 0.95 : 0.62, 0);
    const torso = group(body);
    const head = group(torso, 0, 0.98, 0.045);
    shadow(root, 0, 0.039, 0, 1.33, 1);
    // Tailored jackets with lapels, shirts and a lanyard on the coordinators.
    pad(torso, jacket, 0, 0.35, 0, 0.62, 0.71, 0.412);
    pad(torso, white, 0, 0.508, 0.203, 0.179, 0.328, 0.031);
    for (const s of [-1, 1]) {
      box(torso, jacket, s * 0.097, 0.491, 0.223, 0.073, 0.371, 0.031).rotation.z = -s * 0.3;
    }
    if (route) {
      box(torso, 0x294076, 0, 0.423, 0.243, 0.033, 0.41, 0.02);
      box(torso, white, 0, 0.24, 0.25, 0.18, 0.13, 0.026);
    }
    pole(torso, skin, 0, 0.73, 0, 0.26, 0.23, 0.26);
    oval(head, skin, 0, 0.018, 0, 0.791, 0.797, 0.75);
    // Eyes, ears, eyebrows, nose and smile.
    const eyes = [];
    for (const s of [-1, 1]) {
      ball(head, skin, 0.367 * s, -0.048, 0.018, 0.145, 0.184, 0.128);
      eyes.push(ball(head, black, 0.143 * s, -0.025, 0.342, 0.055, 0.085, 0.04));
      pad(head, hair, 0.147 * s, 0.067, 0.341, 0.114, 0.027, 0.025).rotation.z = s * 0.08;
      if (style === 'spec') {
        const lens = group(head, 0.15 * s, -0.02, 0.37, s * 0.29);
        for (const t of [-1, 1]) {
          box(lens, navy, t * 0.101, 0, 0, 0.017, 0.16, 0.026);
          box(lens, navy, 0, t * 0.077, 0, 0.219, 0.017, 0.026);
        }
      }
    }
    if (style === 'spec') box(head, navy, 0, -0.014, 0.391, 0.1, 0.019, 0.022);
    ball(head, skin, 0, -0.074, 0.36, 0.081, 0.075, 0.063);
    const mouth = box(head, 0x773e37, 0, -0.162, 0.337, 0.1, 0.018, 0.021);
    oval(head, hair, 0, 0.126, -0.086, 0.87, 0.763, 0.745);
    ball(head, hair, -0.107, 0.268, 0.145, 0.63, 0.292, 0.486).rotation.z = 0.29;
    ball(head, hair, 0.236, 0.239, 0.124, 0.363, 0.32, 0.461).rotation.z = -0.48;
    if (style === 'curl' || style === 'puff') {
      for (let j = 0; j < 7; j++) {
        const angle = (pi * j) / 3.5;
        ball(head, hair, 0.291 * Math.sin(angle), 0.303, 0.23 * Math.cos(angle), 0.358, 0.338, 0.32);
      }
    }
    if (style === 'bun' || style === 'puff') {
      ball(head, 0xe79659, 0, 0.397, -0.24, 0.313, 0.185, 0.27);
      ball(head, hair, 0, 0.528, -0.331, 0.473, 0.446, 0.446);
    }
    if (style === 'bob') {
      pad(head, hair, 0, 0.012, -0.21, 0.836, 0.69, 0.445);
      for (const s of [-1, 1]) ball(head, hair, 0.348 * s, 0.019, 0.028, 0.17, 0.695, 0.409);
    }
    if (style === 'phones') {
      pad(head, navy, 0, 0.32, 0, 0.945, 0.438, 0.147);
      for (const s of [-1, 1]) ball(head, 0x29738d, s * 0.444, 0, 0.016, 0.167, 0.334, 0.285);
    }
    const limbs = [-1, 1].map((s) => {
      const shoulder = group(torso, s * 0.328, 0.569, 0.009);
      pad(shoulder, jacket, 0, -0.18, 0, 0.186, 0.426, 0.236);
      const elbow = group(shoulder, 0, -0.348, 0);
      pad(elbow, jacket, 0, -0.164, 0, 0.164, 0.38, 0.186);
      ball(elbow, skin, 0, -0.382, 0, 0.179, 0.211, 0.171);
      const thigh = group(body, s * 0.153, 0.039, 0);
      pad(thigh, navy, 0, -0.208, 0, 0.248, 0.506, 0.299);
      const shin = group(thigh, 0, -0.423, 0);
      pad(shin, navy, 0, -0.21, 0, 0.223, 0.495, 0.263);
      pad(shin, black, 0, -0.442, 0.059, 0.259, 0.189, 0.418);
      return { s, shoulder, elbow, thigh, shin };
    });
    if (a.kind === 'guard') {
      pole(head, navy, 0, 0.36, 0, 0.96, 0.21, 0.95);
      pad(head, navy, 0, 0.29, 0.4, 0.72, 0.06, 0.37);
      box(torso, 0xffc356, 0.17, 0.48, 0.218, 0.12, 0.16, 0.035);
    }
    const mop = group(root, 0.47, 0, 0.43);
    if (a.kind === 'cleaner') {
      pole(mop, 0xd4dae5, 0, 0.9, 0, 0.07, 1.73, 0.07);
      pad(mop, 0x44959c, 0, 0.09, 0, 0.72, 0.13, 0.29);
      pad(torso, 0xffec88, 0, 0.27, 0.21, 0.6, 0.075, 0.04);
    }
    const folder = group(root, 0, 1.23, 0.37);
    if (a.kind === 'reception') {
      pad(torso, 0xfa7857, 0, 0.64, 0.21, 0.34, 0.105, 0.11);
      pad(folder, 0xf7b963, 0, 0, 0, 0.58, 0.44, 0.07);
      box(folder, white, 0.13, 0.1, 0.04, 0.21, 0.09, 0.02);
    }
    const marker = group(root, 0, 2.6, 0),
      bubble = group(root, 0, 2.65, 0);
    box(marker, 0xffb329, 0, 0, 0, 0.23, 0.23, 0.23, 'lit').rotation.z = pi / 4;
    pad(bubble, white, 0, 0, 0, 0.84, 0.39, 0.12);
    for (const x of [-0.2, 0, 0.2]) ball(bubble, navy, x, 0, 0.07, 0.09, 0.09, 0.09);
    // Rigid clothing, hair and accessories follow their joint. Only the eyes
    // and mouth change their own local transforms among the mesh parts.
    root.traverse((part) => {
      if (!part.children.length && part !== mouth && !eyes.includes(part)) {
        part.updateMatrix();
        part.matrixAutoUpdate = false;
      }
    });
    return { root, body, torso, head, limbs, eyes, mouth, marker, bubble, mop, folder };
  });
  // Simulation time drives travel and task milestones. Small motions use
  // visible, unpaused seconds so 4x work never implies 4x typing or blinking.
  const catHome = ambient[3];
  const cat = group(live, catHome.x, 0.78, catHome.z, catHome.yaw ?? 0);
  cat.userData.floorId = catHome.floorId ?? 1;
  const ginger = 0xd77c37;
  oval(cat, ginger, 0, 0, 0, 0.53, 0.45, 0.91);
  ball(cat, ginger, 0.09, 0.12, 0.31, 0.45, 0.42, 0.42);
  for (const side of [-1, 1]) {
    box(cat, ginger, 0.09 + side * 0.14, 0.31, 0.31, 0.13, 0.15, 0.11).rotation.z = side * 0.42;
    box(cat, navy, 0.09 + side * 0.08, 0.14, 0.5, 0.065, 0.02, 0.02);
  }
  oval(cat, 0xf7d89c, 0.23, -0.08, 0, 0.14, 0.16, 0.69);
  let time = 0;
  function animate(t, frame, reduced, dt, scene, angle = 0, floorId) {
    if (k.conferenceScreen) k.conferenceScreen.visible = scene.lit;
    if (k.screens) for (const [id, screen] of k.screens) screen.visible = scene.people[id].active;
    cat.rotation.z = reduced ? 0 : (scene?.extras[3].roll ?? 0) * 1.5;
    const elapsed = Math.min(dt, 0.12);
    time += elapsed;
    const lead = speaker(frame);
    actors.forEach((actor, i) => {
      const { root, body, torso, head, limbs, eyes, mouth } = actor;
      const npc = ambient[i - staff.length];
      const p = npc ? scene?.extras[i - staff.length] : scene?.people[i];
      const a = frame.agents[i] ?? { state: 'Idle', revision: 0, recent: [{}] };
      if (p) {
        root.userData.floorId = p.floorId;
        if (floorId && p.floorId !== floorId) {
          actor.revision = undefined;
          return;
        }
        root.position.set(p.x, 0, p.z);
        const turn = p.yaw - root.rotation.y;
        const snap = reduced || actor.revision === undefined;
        root.rotation.y = snap
          ? p.yaw
          : root.rotation.y + Math.atan2(Math.sin(turn), Math.cos(turn)) * (1 - Math.exp(-elapsed * 14));
        actor.bubble.rotation.y = angle - root.rotation.y;
      }
      if (npc?.kind === 'reception') actor.folder.scale.setScalar(p?.active ? 1 : 0);
      actor.marker.scale.setScalar(p?.marker && !p.chat ? 1 : 0);
      actor.bubble.scale.setScalar(p?.chat ? 1 : 0);
      const standing = p ? !p.sitting : a.route;
      let cue = activity(a, lead)[1];
      if (p?.walking) cue = 'walk';
      else if (p?.discussion && p.sitting) cue = p.chat ? 'talk' : p.discussion.lead == null ? 'read' : 'listen';
      else if (p?.chat && a.state !== 'Attending meeting') cue = 'talk';
      else if (npc?.kind === 'reception' && p?.sitting) cue = 'check';
      else if (p?.active && p.sitting) cue = 'type';
      const first = actor.revision === undefined;
      const submitted = a.state === 'Awaiting approval' && actor.state !== a.state;
      actor.state = a.state;
      if (actor.revision !== a.revision || submitted) {
        actor.revision = a.revision;
        actor.started = time;
        // A restored checkpoint is a still state, not a new command.
        actor.command = first || a.monitor ? undefined : submitted ? 'submit' : a.recent[0].kind;
      }
      if (reduced) actor.command = undefined;
      const age = time - actor.started;
      const pulse = age < 1.4 ? Math.sin((pi * age) / 1.4) ** 2 : 0;
      const response = (kind) => (actor.command === kind ? pulse : 0);
      const blend = reduced || first || (!dt && actor.cue !== cue) ? 1 : 1 - Math.exp(-elapsed * 10);
      actor.cue = cue;
      const ease = (from, to) => from + (to - from) * blend;
      const phase = time * (1.65 + (i % 5) * 0.13) + i * 2.4;
      if (npc?.kind === 'cleaner') actor.mop.position.z = 0.46 + (reduced ? 0 : Math.sin(phase * 2) * 0.23);
      const breath = reduced ? 0 : Math.sin(phase);
      const blink = (time + i * 1.53) % (3.4 + (i % 5) * 0.26);
      const closed = !reduced && blink < 0.18 ? Math.sin((pi * blink) / 0.18) : 0;
      for (const eye of eyes) eye.scale.y = 0.085 - 0.072 * closed;
      const talk = cue === 'talk';
      const listen = cue === 'listen';
      const typing = cue === 'type';
      const checking = cue === 'check';
      const scanning = cue === 'scan';
      const focused = typing || checking || scanning || cue === 'read';
      // Listeners turn towards the speaker in their own seat coordinates.
      const presenter = scene?.people[p?.discussion?.lead ?? lead?.id] ?? lead;
      const listener = p ?? a;
      const look = listen
        ? Math.atan2((presenter.x - listener.x) * Math.cos(listener.yaw), Math.abs(presenter.z - listener.z))
        : 0;
      const gaze = reduced ? 0 : Math.tanh(2 * Math.sin(phase * 0.44));
      const lift = response('submit') + response('assign');
      mouth.scale.y = talk && !reduced ? 0.018 + 0.025 * Math.max(0, Math.sin(6 * phase)) : 0.018;
      torso.rotation.x = ease(
        torso.rotation.x,
        (focused ? 0.115 : 0.012) + 0.013 * breath - 0.14 * lift - (p?.relax ? 0.21 : 0)
      );
      head.rotation.y = ease(
        head.rotation.y,
        listen ? 0.48 * look : gaze * (scanning ? 0.42 : talk ? 0.38 : 0.08) + 0.42 * response('assign')
      );
      head.rotation.x = ease(
        head.rotation.x,
        (focused ? 0.14 : 0) +
          (talk ? 0.08 : 0.02) * breath +
          0.38 * response('approve') +
          0.24 * response('resolve') -
          0.19 * lift
      );
      head.rotation.z = ease(head.rotation.z, (a.state === 'Blocked' ? 0.18 : 0) - 0.24 * response('return'));

      let stride = 0,
        step = 0,
        bend = 0;
      if (p) {
        const pace = p.walking ? (p.destination ? 1 : (p.stride ?? 1)) : 0;
        actor.stride = reduced ? 0 : ease(actor.stride ?? 0, pace);
        stride = actor.stride;
        const cycle = ((p.distance ?? p.x) * pi) / (0.71 + (i % 4) * 0.02) + i;
        step = stride * Math.sin(cycle);
        bend = stride * Math.cos(cycle);
        body.position.y = ease(body.position.y, standing ? 0.963 + 0.038 * Math.abs(step) : 0.62);
        body.rotation.y = 0.08 * step;
      } else if (a.route) {
        const p = a.revision ? a : position(a, t);
        root.position.x = p.x;
        root.rotation.y = p.yaw;
        // Follow actual displacement even between UI samples. Ease to planted
        // feet at each stop, and keep the assigned coordinator in place.
        if (!a.revision && !reduced) stride = p.stride;
        const angle = (p.x * pi) / 0.74 + i;
        step = stride * Math.sin(angle);
        bend = stride * Math.cos(angle) * Math.sign(p.yaw);
        body.position.y = 0.963 + 0.038 * Math.abs(step);
        body.rotation.y = 0.08 * step;
      }
      // Pause between bursts of input. Reviewers point briefly rather than
      // raising a hand continuously during an entire review.
      const burst = reduced ? 0 : Math.max(0, Math.min(1, 0.7 + Math.sin(phase * 0.71)));
      const tap = typing ? 0.104 * burst * Math.sin((p?.active ? 17 : 11) * time + i) : 0;
      const gesture =
        (npc?.kind === 'cleaner' ? 0.38 : 0) +
        (talk ? 0.78 : checking ? 0.44 : 0) * (0.45 + 0.55 * breath) +
        0.77 * response('submit') +
        0.55 * response('resolve');
      for (const { s, shoulder, elbow, thigh, shin } of limbs) {
        const reach = s === 1 ? gesture : 0;
        if (standing) {
          elbow.rotation.y = 0;
          thigh.rotation.x = 0.54 * step * s;
          shin.rotation.x = Math.max(0, -s * bend * 0.51);
          shoulder.rotation.x = -0.43 * step * s - 0.1 - 0.28 * reach;
          elbow.rotation.x = ease(elbow.rotation.x, (focused ? -1.2 : -0.24) - reach);
        } else {
          thigh.rotation.x = -1.4;
          shin.rotation.x = 1.24;
          shoulder.rotation.x = ease(shoulder.rotation.x, (focused ? -0.45 : -0.26) - 0.26 * reach);
          elbow.rotation.set(ease(elbow.rotation.x, -1.02 - reach + s * tap), -s * 0.32, 0);
        }
      }
    });
    k.update();
  }
  return { animate, actors };
}
