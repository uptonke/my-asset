import { group } from './kit.mjs';
import { staff, position } from './office.mjs';

const navy = 0x253144,
  black = 0x1d2032,
  white = 0xf7fbff;
const pi = Math.PI;

export function characters(k) {
  const { live, pad, ball, oval, pole, box, shadow } = k;
  const actors = staff.map((a) => {
    const { skin, hair, style, jacket, route } = a;
    const root = group(live, a.x, 0, a.z, a.yaw);
    const body = group(root, 0, route ? 0.95 : 0.62, 0);
    const torso = group(body);
    const head = group(torso, 0, 0.98, 0.045);
    if (route) shadow(root, 0, 0.019, 0, 1.33, 1);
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
    // Rigid clothing, hair and accessories follow their joint. Only the eyes
    // and mouth change their own local transforms among the mesh parts.
    root.traverse((part) => {
      if (!part.children.length && part !== mouth && !eyes.includes(part)) {
        part.updateMatrix();
        part.matrixAutoUpdate = false;
      }
    });
    return { root, body, torso, head, limbs, eyes, mouth };
  });
  const animate = (t, frame, reduced) => {
    actors.forEach(({ root, body, torso, head, limbs, eyes, mouth }, i) => {
      const a = frame.agents[i];
      const walking = a.state === 'Walking',
        busy = ['Working', 'Researching'].includes(a.state);
      const talk = a.state === 'Attending meeting';
      const beat = t * 2 + i * 52;
      const step = Math.sin(5.35 * t + i);
      // Stagger the blinks. Reduced-motion poses must never get stuck mid-blink.
      const blink = (t + i * 1.53) % (3.4 + (i % 5) * 0.26);
      const closed = !reduced && blink < 0.18 ? Math.sin((Math.PI * blink) / 0.18) : 0;
      for (const eye of eyes) eye.scale.y = 0.085 - 0.072 * closed;
      mouth.scale.y = talk && !reduced ? 0.018 + 0.025 * Math.max(0, Math.sin(6 * beat)) : 0.018;
      if (a.route) {
        // Coordinators stop in their own lane to handle assigned work.
        const p = a.revision ? a : position(a, t);
        root.position.x = p.x;
        root.rotation.y = p.yaw;
        body.position.y = walking ? 0.976 + 0.046 * Math.abs(step) : 0.963;
      }
      body.rotation.y = walking ? 0.091 * step : 0;
      torso.rotation.x = (busy ? 0.112 : 0.015) + 0.018 * Math.sin(beat);
      head.rotation.y = Math.sin(0.37 * beat) * (busy ? 0.14 : talk ? 0.52 : 0.34);
      head.rotation.x = (busy ? 0.12 : 0) + Math.sin(beat) * (talk ? 0.082 : 0.034);
      // A short nod on approval and a thoughtful tilt while waiting for help.
      const since = t - a.recent[0].at;
      if (!reduced && a.recent[0].kind === 'approve' && since >= 0 && since < 1.4)
        head.rotation.x += 0.28 * Math.sin((Math.PI * since) / 1.4) ** 2;
      head.rotation.z = a.state === 'Blocked' ? 0.16 + 0.045 * Math.sin(beat) : 0;
      if (a.state === 'Awaiting approval') head.rotation.x -= 0.12;
      for (const { s, shoulder, elbow, thigh, shin } of limbs) {
        if (a.route) {
          const swing = walking ? step * s : 0;
          thigh.rotation.x = 0.54 * swing;
          shin.rotation.x = Math.max(0, -s * Math.cos(5.35 * t + i) * 0.51) * (walking ? 1 : 0);
          shoulder.rotation.x = -0.43 * swing - 0.1;
          elbow.rotation.x = -0.24;
        } else {
          thigh.rotation.x = -1.4;
          shin.rotation.x = 1.24;
          const gesture = (talk || a.state === 'Reviewing') && s === 1 ? 0.5 + 0.5 * Math.sin(beat) : 0;
          shoulder.rotation.x = -0.45 - 0.23 * gesture;
          elbow.rotation.set(-1.02 - 0.99 * gesture + (busy ? s * 0.088 * Math.sin(11 * t + i) : 0), -s * 0.32, 0);
        }
      }
    });
    k.update();
  };
  return { animate, actors };
}
