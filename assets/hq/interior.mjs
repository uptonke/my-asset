import { liftDoor } from './routes.mjs';
import { group } from './kit.mjs';
import { surfaces } from './surfaces.mjs';
import { floors, staff } from './office.mjs';

const white = 0xf8fbff,
  trim = 0xc9d6df,
  ink = 0x273952,
  dark = 0x192b41,
  steel = 0x54657a;
const oak = 0xc7976b,
  walnut = 0x865438,
  paper = 0xf9fbef,
  teal = 0x316479;
const right = Math.PI / 2;
export function interior(k) {
  const art = surfaces(k);
  art.shadow.userData.base = true;
  for (const floor of floors) buildFloor(k, floor, art);
}

function buildFloor(k, floor, art) {
  const { box, pad, ball, drum, pot, pole, shadow, plane } = k;
  const { width, depth } = floor;
  const f = group(k.fixed);
  f.userData.floorId = floor.id;
  const lift = group(f, liftDoor.x, 0, liftDoor.z, -right);
  box(lift, ink, 0, 1.28, 0, 1.53, 2.56, 0.16);
  for (const sign of [-1, 1]) {
    box(lift, trim, sign * 0.327, 1.1, 0.09, 0.63, 2.2, 0.06);
    box(lift, steel, sign * 0.327, 1.1, -0.09, 0.63, 2.2, 0.06);
  }
  for (let i = 0; i < floor.id; i++) box(lift, 0x5af6c7, i * 0.16, 2.37, 0, 0.1, 0.1, 0.19, 'lit');
  const side = group(f, -width / 2, 0, 0, right);
  plane(f, art.shadow, 0.24, -0.76, 0.24, width + 5.4, depth + 5.8, true);
  box(f, ink, 0, -0.43, 0, width + 0.25, 0.28, depth + 0.25);
  box(f, white, 0, -0.22, 0, width + 0.46, 0.33, depth + 0.46);
  box(f, trim, 0, -0.06, 0, width + 0.25, 0.09, depth + 0.25);
  box(f, white, width / 2, 0.13, 0, 0.18, 0.26, depth);

  function wall(parent, x, z, w, height = 3.2) {
    box(parent, 0xe4e9ed, x, height / 2, z, w, height, 0.2);
    box(parent, white, x, height + 0.035, z, w + 0.025, 0.07, 0.235);
    box(parent, 0x98a7b6, x, 0.105, z + 0.106, w, 0.21, 0.04);
  }
  function windows(parent, x, z, width, count) {
    wall(parent, x, z, width, 0.43);
    box(parent, trim, x, 3.02, z, width, 0.36, 0.19);
    box(parent, white, x, 3.22, z, width, 0.12, 0.26);
    for (let j = 0; j < 4; j++)
      box(parent, white, x, 2.88 - j * 0.105, z + 0.12, width, 0.045, 0.115).rotation.x = 0.32;
    const w = width / count;
    for (let j = 0; j < count; j++) {
      const px = x - width / 2 + w * (j + 0.5);
      plane(parent, art.window, px, 1.64, z, w, 2.45);
      box(parent, 0x788fa9, px - w / 2, 1.65, z, 0.065, 2.5, 0.12);
    }
    for (const s of [-1, 1]) box(parent, white, x + (s * width) / 2, 1.63, z, 0.2, 3.26, 0.31);
    box(parent, 0x7893ad, x, 2.46, z + 0.04, width, 0.055, 0.07);
    box(parent, white, x, 0.45, z + 0.04, width, 0.11, 0.35);
  }
  function glass(x, z, length, yaw = 0, height = 1.72) {
    const g = group(f, x, 0, z, yaw);
    box(g, trim, 0, 0.13, 0, length, 0.26, 0.105);
    box(g, 0x91c5db, 0, height * 0.5, 0, length, height, 0.055, 'glass');
    box(g, 0x5e798d, 0, height, 0, length, 0.065, 0.084);
    box(g, 0xffffff, 0, height * 0.57, 0, length, 0.114, 0.065, 'glass');
    const pieces = Math.ceil(length / 2.2);
    for (let j = 0; j <= pieces; j++)
      box(g, 0x65788a, length * (j / pieces - 0.5), height * 0.5, 0, 0.056, height, 0.087);
  }

  function tree(parent, x, z, s = 1, y = 0) {
    const g = group(parent, x, y, z);
    g.scale.setScalar(s);
    shadow(g, 0, 0.055, 0, 1.55, 1.46);
    pot(g, white, 0, 0.343, 0, 0.79, 0.68, 0.79);
    drum(g, 0x78543d, 0, 0.69, 0, 0.69, 0.029, 0.69);
    pole(g, 0x376743, 0, 1.06, 0, 0.084, 0.9, 0.084);
    if (s > 1.07) {
      for (let i = 0; i < 15; i++) {
        const leaf = group(g, 0, 0, 0, i * 2.4);
        const h = (i % 5) * 0.18;
        const green = [0x25734c, 0x87b753, 0x41a051][i % 3];
        pole(leaf, 0x377840, 0, 1.14 + h * 0.4, 0.118, 0.039, 0.85 + h, 0.039).rotation.x = 0.29;
        ball(leaf, green, 0, 1.42 + h, 0.339, 0.226, 0.853, 0.088).rotation.x = 0.89 - h * 0.67;
      }
      return;
    }
    for (let i = 0; i < 10; i++) {
      const leaf = group(g, 0, 0, 0, i * 2.4);
      const h = i / 10;
      ball(
        leaf,
        [0x217652, 0x43914b, 0x70ac42, 0x2f8954][i % 4],
        0,
        1.01 + h * 0.82,
        0.38 - h * 0.23,
        0.34,
        0.87,
        0.2
      ).rotation.x = 1.27 - h * 0.98;
    }
  }
  function lamp(parent, x, z, h = 1.9, y = 0) {
    const g = group(parent, x, y, z);
    drum(g, ink, 0, 0.055, 0, 0.47, 0.08, 0.47);
    pole(g, 0xc28643, 0, h / 2, 0, 0.046, h, 0.046);
    pot(g, 0xffe7b0, 0, h, 0, 0.67, 0.49, 0.67, 'lit').rotation.z = Math.PI;
    ball(g, 0xfff5ce, 0, h - 0.22, 0, 0.42, 0.15, 0.42, 'lit');
  }
  function books(parent, x, y, z, n) {
    const cols = [0x425578, 0x247f8a, 0xf5c27e, 0xaa5b45, 0xf8faf5, 0x6896b7, 0x2e435a];
    for (let j = 0; j < n; j++) {
      const h = 0.29 + ((j * 11) % 4) * 0.05;
      box(parent, cols[j % cols.length], x + j * 0.12, y + h / 2, z, 0.108, h, 0.29);
      if (j % 2 === 0) box(parent, white, x + j * 0.12, y + 0.09, z + 0.15, 0.08, 0.03, 0.022);
    }
  }
  function bookcase(parent, x, z, w, h = 2.16, yaw = 0) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.05, 0, w * 1.65, 1.34);
    box(g, walnut, 0, h / 2, -0.17, w, h, 0.12);
    for (const s of [-1, 1]) box(g, oak, s * w * 0.48, h / 2, 0, 0.075, h, 0.48);
    const levels = Math.round(h / 0.54);
    for (let j = 0; j <= levels; j++) {
      const y = (j * (h - 0.1)) / levels + 0.065;
      box(g, oak, 0, y, 0, w, 0.075, 0.5);
      if (j < levels) {
        books(g, -w * 0.43 + (j % 2) * 0.31, y + 0.04, 0.045, Math.max(3, Math.floor((w - 0.58) * 6)));
        if (j % 2 === 0) pad(g, 0xc3d6dd, w * 0.31, y + 0.2, 0.04, w * 0.25, 0.31, 0.32);
      }
    }
  }
  function artwork(parent, x, y, z, w = 1) {
    box(parent, white, x, y, z, w + 0.14, w * 1.25 + 0.14, 0.1);
    plane(parent, art.poster, x, y, z + 0.056, w, w * 1.25);
  }
  function chair(parent, x, z, yaw, c = ink) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.054, 0, 1.36, 1.42);
    pole(g, steel, 0, 0.3, 0, 0.15, 0.47, 0.15);
    for (let j = 0; j < 5; j++) {
      const leg = group(g, 0, 0, 0, (j * 2 * Math.PI) / 5);
      box(leg, ink, 0, 0.15, 0.19, 0.068, 0.064, 0.4);
      pole(leg, dark, 0, 0.106, 0.375, 0.109, 0.092, 0.109).rotation.z = right;
    }
    pad(g, c, 0, 0.55, 0, 0.81, 0.18, 0.75);
    pad(g, c, 0, 1, -0.351, 0.84, 0.94, 0.18).rotation.x = -0.13;
    for (const s of [-1, 1]) {
      box(g, ink, s * 0.395, 0.71, 0, 0.055, 0.28, 0.11);
      pad(g, c, s * 0.395, 0.86, 0, 0.095, 0.069, 0.45);
    }
  }
  function monitor(parent, x, z, map, s = 1, y = 0.9) {
    const g = group(parent, x, y, z, Math.PI);
    g.scale.setScalar(s);
    pad(g, steel, 0, 0.032, 0, 0.44, 0.055, 0.28);
    box(g, steel, 0, 0.22, -0.02, 0.08, 0.42, 0.07);
    pad(g, dark, 0, 0.505, 0, 1.12, 0.7, 0.084);
    plane(g, map, 0, 0.52, 0.045, 1.035, 0.587);
    box(g, 0x83a1b3, 0, 0.5, -0.045, 0.155, 0.083, 0.01);
  }
  function mug(parent, x, z, y = 0.9) {
    drum(parent, white, x, y + 0.119, z, 0.17, 0.232, 0.17);
    drum(parent, 0x6a3d29, x, y + 0.239, z, 0.136, 0.012, 0.136);
    pad(parent, white, x + 0.09, y + 0.122, z, 0.1, 0.124, 0.046);
  }
  function papers(parent, x, z, y = 0.9) {
    const g = group(parent, x, y, z, 0.24);
    box(g, 0x557aa5, 0, 0.025, 0, 0.39, 0.046, 0.51);
    box(g, paper, 0.01, 0.052, -0.02, 0.345, 0.012, 0.44);
    for (let j = 0; j < 4; j++) box(g, 0x8097ad, 0, 0.061, 0.11 - j * 0.055, 0.245, 0.006, 0.019);
  }
  function station(a) {
    const g = group(f, a.x, 0, a.z, a.yaw);
    const chief = a.room === 'chair';
    const triple = ['quant', 'cio', 'risk'].includes(a.room);
    const w = a.room === 'meeting' ? 1.28 : chief ? 3.17 : triple ? 2.98 : 2.62;
    if (k.live && staff[a.id] === a) {
      const lamp = group(k.live, a.x, 0, a.z, a.yaw);
      lamp.userData.floorId = floor.id;
      box(lamp, 0x7deaff, 0, 1.405, 1.26, 0.78, 0.42, 0.03, 'lit');
      (k.screens ??= new Map()).set(a.id, lamp);
    }
    chair(g, 0, 0, 0, chief ? 0x693c2d : ink);
    shadow(g, 0, 0.043, 1.03, w * 1.56, 2.18);
    for (const sign of [-1, 1]) {
      const x = sign * (w / 2 - 0.19);
      box(g, chief ? walnut : white, x, 0.44, 1.01, 0.115, 0.8, 0.91);
      box(g, chief ? dark : steel, x, 0.081, 1.01, 0.145, 0.076, 1.01);
    }
    box(g, chief ? walnut : trim, 0, 0.64, 1.52, w - 0.23, 0.43, 0.074);
    pad(g, chief ? walnut : 0xe5e3dc, 0, 0.835, 1.025, w, 0.13, 1.11);
    pad(g, 0x405471, 0, 0.908, 0.796, 1.065, 0.021, 0.564);
    box(g, 0xd6e0e7, -0.05, 0.933, 0.716, 0.6, 0.047, 0.22);
    ball(g, white, -0.419, 0.96, 0.69, 0.12, 0.085, 0.17);
    const screen = { eng: art.code, risk: art.matrix, macro: art.atlas, quant: art.big }[a.room] ?? art.chart;
    box(g, steel, 0, 1.09, 1.54, w - 0.08, 0.35, 0.06);
    if (triple) {
      monitor(g, 0, 1.35, screen, 0.85);
      for (const sign of [-1, 1]) {
        const arm = group(g, sign * 0.95, 0, 1.25, sign * 0.23);
        monitor(arm, 0, 0, sign === 1 ? art.risk : art.chart, 0.8);
      }
    } else if (!chief) {
      monitor(g, -0.52, 1.32, screen, 0.9);
      monitor(g, 0.52, 1.32, art.chart, 0.86);
    } else monitor(g, 0.12, 1.29, screen);
    // Paper notes and a lockable pedestal.
    for (let i = 0; i < 2; i++) box(g, i ? 0xffd280 : 0x8ac5ce, 0.55 + i * 0.16, 0.91, 0.65, 0.14, 0.01, 0.15);
    box(g, trim, w / 2 - 0.5, 0.41, 1.08, 0.46, 0.74, 0.79);
    for (let i = 0; i < 3; i++) box(g, steel, w / 2 - 0.5, 0.22 + i * 0.22, 0.68, 0.19, 0.025, 0.025);
    if (a.id % 2 || chief) papers(g, -w * 0.354, 1.068);
    else tree(g, -w * 0.38, 0.93, 0.27, 0.9);
    mug(g, w * 0.35, 0.71);
    if (chief) lamp(g, 1.185, 1.23, 0.61, 0.9);
  }
  function sofa(parent, x, z, yaw, w, c) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.05, 0, w * 1.53, 1.98);
    pad(g, c, 0, 0.346, 0, w, 0.47, 1);
    pad(g, c, 0, 0.811, -0.413, w, 0.74, 0.32).rotation.x = -0.13;
    pad(g, c, 0, 0.59, 0.096, w - 0.27, 0.17, 0.79);
    for (const s of [-1, 1]) pad(g, c, s * (w / 2 - 0.104), 0.67, 0.007, 0.268, 0.485, 1.03);
    if (w > 1.9) pad(g, 0xffcd7b, -w * 0.25, 0.856, -0.073, 0.44, 0.45, 0.19).rotation.z = 0.23;
  }
  function coffeeTable(x, z) {
    shadow(f, x, 0.06, z, 1.71, 1.71);
    drum(f, ink, x, 0.31, z, 0.45, 0.53, 0.45);
    drum(f, oak, x, 0.6, z, 1.14, 0.1, 1.14);
    mug(f, x + 0.2, z - 0.09, 0.652);
    tree(f, x - 0.15, z + 0.11, 0.22, 0.65);
  }

  function cabinets(x, z, count, yaw = 0) {
    const g = group(f, x, 0, z, yaw);
    const w = count * 0.68;
    box(g, steel, 0, 0.53, 0, w, 1, 0.61);
    box(g, oak, 0, 1.06, 0, w + 0.06, 0.07, 0.65);
    for (let n = 0; n < count; n++) {
      const dx = (n + 0.5 - count / 2) * 0.68;
      for (const y of [0.29, 0.78]) {
        box(g, 0xd3dce1, dx, y, 0.32, 0.645, 0.46, 0.035);
        box(g, ink, dx, y + 0.08, 0.347, 0.18, 0.035, 0.03);
      }
    }
  }

  // Desks follow the seat coordinates used by animation and hit testing.
  for (const a of staff) {
    if (floor.rooms.includes(a.room) && !['reception', 'ops'].includes(a.room)) station(a);
  }
  if (floor.id === 1) collaboration();
  else research();

  function collaboration() {
    plane(f, art.carpet, 0, 0, -3.25, width, 7.5, true);
    plane(f, art.tile, 0, 0, 3.75, width, 6.5, true);
    plane(f, art.wood, 9.1, 0.009, 3.75, 7.8, 6.5, true);
    box(f, 0x526b80, 0, 0.008, -0.75, width, 0.012, 2.5);
    for (const z of [-1.88, 0.38]) box(f, 0xb3c3cc, 0, 0.017, z, width, 0.005, 0.04);
    windows(side, 2.5, 0, 9, 6);
    wall(side, -4.5, 0, 5);
    windows(f, -10.92, -7, 4.16, 3);
    wall(f, -6.5, -7, 4.68);
    windows(f, -2.08, -7, 4.16, 3);
    windows(f, 6.5, -7, 13, 8);
    glass(0, -4.5, 5, right, 2.54);
    glass(-6.1, -2, 8.8);
    glass(7.4, -2, 11.2);
    box(f, white, -11.75, 0.095, 7, 2.5, 0.19, 0.16);
    box(f, white, 3.25, 0.095, 7, 19.5, 0.19, 0.16);

    // Boardroom with a slatted presentation wall.
    for (let i = 0; i < 24; i++) box(f, walnut, -8.74 + i * 0.193, 1.62, -6.85, 0.12, 3.16, 0.12);
    box(f, dark, -6.5, 1.88, -6.71, 3.52, 2, 0.095);
    if (k.live) {
      const screen = group(k.live);
      screen.userData.floorId = 1;
      plane(screen, art.big, -6.5, 1.88, -6.65, 3.38, 1.86);
      box(screen, 0xffe5ae, -6.5, 3, -6.65, 4.3, 0.08, 0.12, 'lit');
      k.conferenceScreen = screen;
    }
    shadow(f, -6.5, 0.034, -4.86, 9, 3.57);
    for (const x of [-9.1, -3.9]) box(f, ink, x, 0.43, -4.86, 0.28, 0.84, 1.16);
    pad(f, oak, -6.5, 0.86, -4.86, 7.05, 0.15, 1.36);
    box(f, walnut, -6.5, 0.94, -4.86, 5.8, 0.02, 0.22);
    for (const x of [-9.48, -8.2, -6.5, -4.8, -3.52]) {
      chair(f, x, -5.8, 0, teal);
      chair(f, x, -3.92, Math.PI, teal);
      papers(f, x, -5.14, 0.94);
      mug(f, x + 0.29, -4.6, 0.94);
    }
    tree(f, -1.85, -6.17, 0.92);

    // Engineering library and server racks.
    bookcase(f, 0.52, -5.23, 2.64, 2.16, right);
    cabinets(2.6, -6.4, 3);
    books(f, 2, 1.1, -6.4, 7);
    for (const x of [10.09, 11.05, 12.01]) {
      box(f, ink, x, 1.05, -5.62, 0.92, 2.1, 0.96);
      for (let j = 0; j < 8; j++) {
        const y = 0.24 + j * 0.225;
        box(f, dark, x, y, -5.122, 0.82, 0.186, 0.06);
        box(f, j % 3 ? 0x66ded8 : 0xffbc6c, x - 0.24, y, -5.083, 0.16, 0.04, 0.025, 'lit');
        box(f, steel, x + 0.16, y, -5.083, 0.3, 0.038, 0.025);
      }
    }
    tree(f, 12.05, -3.07, 1.13);
    // Service stations bookend the original two walking lanes.
    for (const sign of [-1, 1]) {
      const g = group(f, 12.32 * sign, 0, -0.75, -sign * right);
      cabinets(12.32 * sign, -0.75, 3, -sign * right);
      pad(g, white, 0.28, 1.44, 0, 1.04, 0.69, 0.65);
      box(g, ink, 0.28, 1.49, 0.34, 0.87, 0.13, 0.06);
      box(g, white, 0.28, 1.43, 0.45, 0.67, 0.025, 0.23);
      box(g, steel, 0.28, 1.8, 0, 0.81, 0.08, 0.5);
      papers(g, -0.56, 0, 1.1);
    }

    // Stone welcome desk on the entry axis, fluted wood face, inset lettering.
    const front = group(f, -9, 0, 4.07);
    chair(front, 0, -0.99, 0);
    shadow(front, 0, 0.042, 0, 6.4, 2.12);
    pad(front, walnut, 0, 0.55, 0, 4.32, 1.07, 1.08);
    for (let i = 0; i < 34; i++) box(front, oak, -1.98 + i * 0.12, 0.56, 0.55, 0.06, 1, 0.07);
    pad(front, white, 0, 1.1, 0, 4.52, 0.16, 1.24);
    box(front, ink, 0, 0.61, 0.612, 2.22, 0.76, 0.09);
    plane(front, art.brand, 0, 0.61, 0.666, 1.74, 0.58);
    monitor(front, 0, 0.05, art.chart, 0.79, 1.18);
    papers(front, 1.52, 0, 1.18);
    tree(front, -1.65, 0, 0.4, 1.18);
    for (const x of [-11.96, -6.06]) tree(f, x, 4.11, 1.15);
    box(f, steel, -8.45, 0.014, 5.98, 2.78, 0.024, 1.04);
    for (let j = 0; j < 9; j++) box(f, trim, -8.45, 0.03, 5.6 + j * 0.094, 2.5, 0.01, 0.017);
    artwork(side, -3.45, 1.8, 0.17, 1.48);
    bookcase(side, -5.33, 0.41, 1.85, 1.08);

    // Waiting lounge.
    pad(f, 0xb7c9d0, 0.2, 0.032, 4.16, 8.62, 0.05, 4.12);
    for (const sign of [-1, 1]) {
      sofa(f, 0.2 + sign * 3.41, 4.14, -sign * right, 2.82, teal);
      sofa(f, 0.2 + sign * 1.31, 2.72, 0, 1.42, 0xad663e);
      coffeeTable(0.2 + sign * 1.06, 4.52);
    }
    tree(f, -4.54, 2.5, 1.08);
    lamp(f, 4.37, 2.79);

    // Pantry with fridge, walnut cabinetry, espresso machine and microwave.
    const bar = group(f, 9.65, 0, 2.3);
    box(bar, ink, 0, 0.51, 0, 5.24, 1.02, 1);
    for (let i = 0; i < 6; i++) {
      const x = -2.16 + i * 0.865;
      box(bar, oak, x, 0.54, 0.51, 0.838, 0.9, 0.05);
      box(bar, ink, x + 0.27, 0.77, 0.55, 0.03, 0.21, 0.05);
    }
    box(bar, white, 0, 1.08, 0, 5.34, 0.12, 1.09);
    box(bar, steel, 0, 1.48, -0.48, 5.32, 0.68, 0.09);
    box(bar, trim, 1.62, 1.49, 0.01, 1.24, 0.68, 0.71);
    box(bar, ink, 1.49, 1.5, 0.38, 0.86, 0.48, 0.06);
    for (const y of [1.4, 1.58]) box(bar, dark, 2.05, y, 0.38, 0.1, 0.08, 0.055);
    pad(bar, ink, -1.71, 1.58, 0, 0.86, 0.89, 0.59);
    box(bar, steel, -1.71, 1.48, 0.3, 0.66, 0.41, 0.055);
    for (const x of [-1.71, -0.98, -0.66]) mug(bar, x, 0.36, 1.14);
    tree(bar, 0.29, 0, 0.38, 1.14);
    box(bar, steel, -3.46, 1.14, 0, 1.24, 2.27, 1.12);
    for (const [y, h] of [
      [0.79, 1.51],
      [1.94, 0.69],
    ]) {
      box(bar, 0xd5dde2, -3.46, y, 0.58, 1.22, h, 0.08);
      box(bar, ink, -3.91, y, 0.656, 0.05, h * 0.52, 0.07);
    }
    for (const x of [8.44, 11.61]) {
      coffeeTable(x, 4.9);
      for (const sign of [-1, 1]) {
        const px = x + sign * 0.94;
        pole(f, ink, px, 0.25, 4.9, 0.15, 0.5, 0.15);
        drum(f, steel, px, 0.07, 4.9, 0.54, 0.08, 0.54);
        drum(f, teal, px, 0.51, 4.9, 0.66, 0.15, 0.66);
      }
    }
  }

  function research() {
    plane(f, art.carpet, 0, 0, 0, width, depth, true);
    plane(f, art.wood, -10.25, 0.009, -3.25, 7.5, 5.5, true);
    plane(f, art.wood, 9.25, 0.009, -3.25, 9.5, 5.5, true);
    wall(side, 3.25, 0, 5.5);
    windows(side, -2.75, 0, 6.5, 4);
    windows(f, -10.25, -6, 7.5, 5);
    windows(f, -4.92, -6, 3.16, 2);
    wall(f, -1, -6, 4.68);
    windows(f, 2.92, -6, 3.16, 2);
    windows(f, 9.25, -6, 9.5, 6);
    for (const x of [-6.5, 4.5]) glass(x, -3.25, 5.5, right, 2.54);
    glass(-11.05, -0.5, 5.9);
    glass(-1, -0.5, 8.1);
    glass(10, -0.5, 8);
    for (const x of [-5, 5]) box(f, 0xced7db, x, 0.01, 2.75, 0.035, 0.012, 6.5);

    bookcase(side, 3.41, 0.41, 2.65, 1.62);
    tree(f, -7.42, -4.67, 1.15);
    sofa(f, -7.55, -2.96, -right, 1.49, 0xad6137);
    lamp(f, -12.9, -4.8);
    const map = group(f, -1, 1.92, -5.84);
    box(map, ink, 0, 0, 0, 3.57, 2.02, 0.08);
    plane(map, art.atlas, 0, 0, 0.05, 3.45, 1.9);
    station({ x: 0.42, z: -3.1, yaw: -right, room: 'macro', id: 1 });
    cabinets(-5.81, -3.8, 4, right);
    tree(f, 3.61, -5.13, 1.12);
    cabinets(11.72, -4.96, 5);
    books(f, 10.36, 1.1, -4.84, 9);
    tree(f, 12.86, -4.94, 0.43, 1.1);
    bookcase(f, 5.08, -3.81, 2.58, 2.16, right);
    tree(f, 13.29, -2.14, 1.06);

    for (const x of [-9.14, 0, 9.21]) {
      cabinets(x, 5.38, 5, Math.PI);
      books(f, x - 1.2, 1.1, 5.38, 8);
      tree(f, x + 1.16, 5.38, 0.4, 1.1);
    }
    // Analyst islands share a central spine, with meeting points between desks.
    for (const x of [-12.92, -4.52, 4.42]) {
      tree(f, x, 1.46, 0.88);
      cabinets(x, 3, 2, right);
      papers(f, x, 3.04, 1.1);
    }
    // Suspended display on posts, above the risk desks.
    const board = group(f, 12.33, 0, 0.91, -0.17);
    for (const x of [-0.87, 0.87]) box(board, ink, x, 0.61, 0, 0.08, 1.22, 0.08);
    box(board, dark, 0, 1.94, 0, 2.76, 1.56, 0.09);
    plane(board, art.matrix, 0, 1.94, 0.053, 2.64, 1.45);
    const outer = group(board, 0, 1.94, -0.053, Math.PI);
    plane(outer, art.risk, 0, 0, 0, 2.64, 1.45);
    tree(f, 13.19, 3.25, 0.97);
  }
}
