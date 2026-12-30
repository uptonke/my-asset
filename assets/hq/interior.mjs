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
  const lift = group(f, liftDoor.x, 0, liftDoor.z, right);
  box(lift, ink, 0, 1.28, 0, 1.53, 2.56, 0.16);
  for (const sign of [-1, 1]) {
    box(lift, trim, sign * 0.327, 1.1, 0.09, 0.63, 2.2, 0.06);
    box(lift, steel, sign * 0.327, 1.1, -0.09, 0.63, 2.2, 0.06);
  }
  box(lift, 0x5af6c7, 0, 2.37, 0, 0.14, 0.1, 0.19, 'lit');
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
  function partition(x, z, length, yaw = 0, height = 1.62, color = 0x8d9aa6) {
    const g = group(f, x, 0, z, yaw);
    box(g, color, 0, height / 2, 0, length, height, 0.11);
    box(g, oak, 0, height + 0.035, 0, length + 0.04, 0.06, 0.14);
    box(g, steel, 0, 0.06, 0, length, 0.12, 0.13);
  }
  function drywall(x, z, length, yaw = 0, height = 2.25) {
    const g = group(f, x, 0, z, yaw);
    box(g, 0xe6e8e4, 0, height / 2, 0, length, height, 0.16);
    box(g, white, 0, height + 0.035, 0, length + 0.04, 0.07, 0.19);
    box(g, 0x98a7b6, 0, 0.09, 0, length, 0.18, 0.19);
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
  function glass(x, z, length, yaw = 0, height = 2.35) {
    const g = group(f, x, 0, z, yaw);
    box(g, trim, 0, 0.13, 0, length, 0.26, 0.105);
    box(g, 0x91c5db, 0, height * 0.5, 0, length, height, 0.055, 'glass');
    box(g, 0x5e798d, 0, height, 0, length, 0.065, 0.084);
    // Venetian blind slats along the upper third (classic Dunder Mifflin office glass).
    for (let j = 0; j < 4; j++)
      box(g, white, 0, height - 0.18 - j * 0.12, 0.045, length - 0.06, 0.045, 0.04);
    box(g, 0xffffff, 0, height * 0.52, 0, length, 0.1, 0.065, 'glass');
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
    const w = a.room === 'meeting' ? 1.24 : chief ? 2.95 : triple ? 2.66 : 2.46;
    if (k.live && staff[a.id] === a) {
      const lamp = group(k.live, a.x, 0, a.z, a.yaw);
      lamp.userData.floorId = floor.id;
      box(lamp, 0x7deaff, 0, 1.405, 1.26, 0.78, 0.42, 0.03, 'lit');
      (k.screens ??= new Map()).set(a.id, lamp);
    }
    chair(g, 0, 0, 0, chief ? 0x693c2d : ink);
    shadow(g, 0, 0.043, 1.03, w * 1.5, 2.12);
    for (const sign of [-1, 1]) {
      const x = sign * (w / 2 - 0.18);
      box(g, chief ? walnut : white, x, 0.44, 1.01, 0.115, 0.8, 0.91);
      box(g, chief ? dark : steel, x, 0.081, 1.01, 0.145, 0.076, 1.01);
    }
    box(g, chief ? walnut : trim, 0, 0.64, 1.52, w - 0.22, 0.43, 0.074);
    pad(g, chief ? walnut : 0xe5e3dc, 0, 0.835, 1.025, w, 0.13, 1.11);
    pad(g, 0x405471, 0, 0.908, 0.796, 1.02, 0.021, 0.564);
    box(g, 0xd6e0e7, -0.05, 0.933, 0.716, 0.58, 0.047, 0.22);
    ball(g, white, -0.4, 0.96, 0.69, 0.12, 0.085, 0.17);
    const screen = { eng: art.code, risk: art.matrix, macro: art.atlas, quant: art.big }[a.room] ?? art.chart;
    box(g, steel, 0, 1.09, 1.54, w - 0.08, 0.35, 0.06);
    if (triple) {
      monitor(g, 0, 1.35, screen, 0.8);
      for (const sign of [-1, 1]) {
        const arm = group(g, sign * 0.82, 0, 1.25, sign * 0.24);
        monitor(arm, 0, 0, sign === 1 ? art.risk : art.chart, 0.72);
      }
    } else if (!chief && a.room !== 'meeting') {
      monitor(g, -0.48, 1.32, screen, 0.84);
      monitor(g, 0.48, 1.32, art.chart, 0.8);
    } else monitor(g, 0.08, 1.29, screen, a.room === 'meeting' ? 0.82 : 1);
    // Paper notes and a lockable pedestal.
    for (let i = 0; i < 2; i++) box(g, i ? 0xffd280 : 0x8ac5ce, 0.5 + i * 0.15, 0.91, 0.65, 0.13, 0.01, 0.14);
    box(g, trim, w / 2 - 0.46, 0.41, 1.08, 0.44, 0.74, 0.79);
    for (let i = 0; i < 3; i++) box(g, steel, w / 2 - 0.46, 0.22 + i * 0.22, 0.68, 0.18, 0.025, 0.025);
    if (a.id % 2 || chief) papers(g, -w * 0.34, 1.068);
    else tree(g, -w * 0.36, 0.93, 0.26, 0.9);
    mug(g, w * 0.34, 0.71);
    if (chief) lamp(g, 1.12, 1.22, 0.61, 0.9);
  }
  function sofa(parent, x, z, yaw, w, c) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.05, 0, w * 1.48, 1.85);
    pad(g, c, 0, 0.346, 0, w, 0.47, 0.96);
    pad(g, c, 0, 0.811, -0.39, w, 0.74, 0.3).rotation.x = -0.13;
    pad(g, c, 0, 0.59, 0.09, w - 0.25, 0.17, 0.75);
    for (const s of [-1, 1]) pad(g, c, s * (w / 2 - 0.1), 0.67, 0.007, 0.25, 0.485, 0.98);
    if (w > 1.8) pad(g, 0xffcd7b, -w * 0.25, 0.856, -0.07, 0.42, 0.42, 0.18).rotation.z = 0.23;
  }
  function roundTable(x, z, r = 0.58, stools = 0) {
    shadow(f, x, 0.05, z, r * 2.8, r * 2.8);
    drum(f, ink, x, 0.36, z, 0.24, 0.72, 0.24);
    drum(f, steel, x, 0.05, z, 0.56, 0.07, 0.56);
    drum(f, oak, x, 0.74, z, r * 2, 0.09, r * 2);
    mug(f, x + 0.16, z - 0.08, 0.79);
    for (let i = 0; i < stools; i++) {
      const a = (i * Math.PI * 2) / stools + 0.45;
      const sx = x + Math.cos(a) * (r + 0.34);
      const sz = z + Math.sin(a) * (r + 0.34);
      pole(f, ink, sx, 0.24, sz, 0.11, 0.48, 0.11);
      drum(f, steel, sx, 0.06, sz, 0.42, 0.06, 0.42);
      drum(f, teal, sx, 0.5, sz, 0.52, 0.13, 0.52);
    }
  }
  function cabinets(x, z, count, yaw = 0, tall = false) {
    const g = group(f, x, 0, z, yaw);
    const w = count * 0.66;
    const h = tall ? 1.72 : 1;
    box(g, tall ? 0x6c7986 : steel, 0, h / 2 + 0.03, 0, w, h, 0.58);
    box(g, tall ? 0x8996a3 : oak, 0, h + 0.06, 0, w + 0.05, 0.065, 0.62);
    const rows = tall ? [0.28, 0.7, 1.12, 1.52] : [0.29, 0.78];
    for (let n = 0; n < count; n++) {
      const dx = (n + 0.5 - count / 2) * 0.66;
      for (const y of rows) {
        box(g, 0xd3dce1, dx, y, 0.3, 0.62, 0.36, 0.035);
        box(g, ink, dx, y + 0.07, 0.326, 0.17, 0.032, 0.03);
      }
    }
  }
  function copier(x, z, yaw = 0) {
    const g = group(f, x, 0, z, yaw);
    shadow(g, 0, 0.045, 0, 1.5, 1.1);
    box(g, 0xdce2e7, 0, 0.46, 0, 1.18, 0.92, 0.72);
    box(g, ink, 0, 0.8, 0.37, 0.88, 0.14, 0.05);
    box(g, white, 0, 0.98, 0, 1.06, 0.12, 0.62);
    box(g, steel, 0.36, 0.62, 0.44, 0.48, 0.03, 0.22);
    papers(g, -0.25, 0.04, 1.04);
  }
  function vendingMachine(x, z, bodyColor, accentColor) {
    const g = group(f, x, 0, z);
    shadow(g, 0, 0.045, 0, 1.6, 1.35);
    box(g, bodyColor, 0, 1.06, 0, 1.14, 2.12, 0.88);
    box(g, dark, -0.1, 1.24, 0.45, 0.74, 1.28, 0.04);
    for (let r = 0; r < 4; r++) {
      const y = 0.82 + r * 0.29;
      box(g, 0xdfe8ee, -0.1, y - 0.09, 0.47, 0.68, 0.025, 0.03);
      for (let c = 0; c < 3; c++) {
        box(g, [accentColor, 0xffd166, 0x64d2c6, 0xf27d63][(r + c) % 4], -0.32 + c * 0.22, y, 0.475, 0.14, 0.16, 0.035, 'lit');
      }
    }
    box(g, 0xe8eef2, 0.41, 1.28, 0.45, 0.18, 0.56, 0.05);
    box(g, dark, -0.1, 0.34, 0.45, 0.74, 0.34, 0.05);
  }

  // Desks follow the seat coordinates used by animation and hit testing.
  for (const a of staff) {
    if (floor.rooms.includes(a.room) && !['reception', 'ops'].includes(a.room)) station(a);
  }
  officeFloor();

  function officeFloor() {
    // ── Floor surfaces (28m × 17m single-floor Dunder Mifflin Scranton plan) ──
    plane(f, art.carpet, 0, 0, 0, width, depth, true);
    plane(f, art.wood, -11.1, 0.009, -5.5, 5.8, 6.0, true);      // Michael's Office (chair)
    plane(f, art.tile, -11.1, 0.009, 0.35, 5.8, 5.7, true);      // Entry Foyer & Reception
    plane(f, art.tile, 5.0, 0.009, 1.6, 5.2, 4.0, true);         // Kitchen
    plane(f, art.tile, 5.0, 0.009, 6.05, 5.2, 4.9, true);        // Men's & Women's Restrooms
    plane(f, art.wood, 10.8, 0.009, -5.75, 6.4, 5.5, true);      // Back-Right Breakroom
    // Central East–West spine runner (ops corridor connecting Reception, Bullpen, Kitchen & Annex)
    box(f, 0x5c7285, -0.3, 0.008, -1.45, 15.8, 0.012, 2.02);
    for (const z of [-2.4, -0.5]) box(f, 0xb6c5ce, -0.3, 0.017, z, 15.8, 0.005, 0.04);

    // ── Outer Perimeter Cutaway Walls ──
    // Left wall (x = -14; side local +x maps to world -z)
    wall(side, 5.5, 0, 6.0);            // Chair left wall (z = -8.5 .. -2.5)
    wall(side, -0.35, 0, 5.7);          // Entry foyer / Reception left wall (z = -2.5 .. 3.2)
    windows(side, -5.85, 0, 5.3, 3);    // Accounting front-left windows (z = 3.2 .. 8.5)
    // Back wall (z = -8.5)
    windows(f, -11.1, -8.5, 5.8, 4);    // Michael's Office back windows
    windows(f, -6.5, -8.5, 3.4, 2);     // Conference Room left windows
    wall(f, -3.3, -8.5, 3.0);           // Conference Room presentation wall
    windows(f, -1.2, -8.5, 1.2, 1);     // Conference Room right window
    wall(f, 3.5, -8.5, 8.2);            // Stairwell & back core solid wall
    wall(f, 10.8, -8.5, 6.4);           // Breakroom back wall (behind vending machines)
    // Front low cutaway sill (z = +8.5)
    box(f, white, 0, 0.095, depth / 2, width, 0.19, 0.16);

    // ── 1. Michael's Office / Chairman (chair: x -14..-8.2, z -8.5..-2.5) ──
    glass(-12.15, -2.5, 3.7, 0, 2.35);  // Front glass+blinds wall (door at x=-10.3..-8.2)
    glass(-8.2, -5.5, 6.0, right, 2.5); // Divider between Chair & Conference Room
    chair(f, -11.8, -3.9, Math.PI, 0x8d5738);
    chair(f, -10.4, -3.9, Math.PI, 0x8d5738);
    bookcase(side, 5.4, 0.42, 2.6, 2.05);
    artwork(side, 7.3, 1.85, 0.16, 1.05);
    lamp(f, -13.1, -7.5);
    tree(f, -9.0, -7.6, 1.05);

    // ── 2. Conference Room (meeting: x -8.2..-0.6, z -8.5..-2.5) ──
    glass(-5.4, -2.5, 5.6, 0, 2.35);    // Front glass+blinds wall (door at x=-2.6..-0.6)
    glass(-0.6, -5.5, 6.0, right, 2.5); // East glass wall
    for (let i = 0; i < 16; i++) box(f, walnut, -4.75 + i * 0.193, 1.62, -8.35, 0.12, 3.16, 0.12);
    box(f, dark, -3.3, 1.88, -8.22, 2.86, 1.65, 0.095);
    if (k.live) {
      const screen = group(k.live);
      screen.userData.floorId = 1;
      plane(screen, art.big, -3.3, 1.88, -8.16, 2.72, 1.52);
      box(screen, 0xffe5ae, -3.3, 2.82, -8.16, 3.2, 0.08, 0.12, 'lit');
      k.conferenceScreen = screen;
    }
    shadow(f, -3.3, 0.034, -5.3, 5.6, 2.8);
    for (const x of [-4.6, -2.0]) box(f, ink, x, 0.43, -5.3, 0.24, 0.84, 0.96);
    pad(f, oak, -3.3, 0.86, -5.3, 4.2, 0.14, 1.24);
    box(f, walnut, -3.3, 0.94, -5.3, 3.4, 0.02, 0.2);
    for (const x of [-4.9, -4.1, -3.3, -2.5, -1.7]) {
      chair(f, x, -6.35, 0, teal);
      chair(f, x, -4.25, Math.PI, teal);
      papers(f, x, -5.52, 0.94);
      mug(f, x + 0.22, -5.06, 0.94);
    }
    tree(f, -1.15, -7.65, 0.9);

    // ── 3. Entry Foyer & Iconic Curved Reception (reception: x -14..-8.2, z -2.5..3.2) ──
    // AOS Wall Brand Plaque mounted above the reception waiting sofa (left wall)
    box(side, ink, -1.5, 2.08, 0.16, 2.24, 0.78, 0.09);
    plane(side, art.brand, -1.5, 2.08, 0.215, 1.82, 0.6);
    sofa(f, -13.0, 1.5, right, 2.25, 0x587488);
    tree(f, -13.15, 2.95, 0.76);
    // Iconic Pam Beesly half-moon curved walnut/oak reception desk wrapping around Liv Smith (-9.3, 0.5)
    chair(f, -9.3, 0.5, -right, 0x2c445c);
    const deskCenter = group(f, -9.15, 0, 0.5);
    shadow(deskCenter, -0.75, 0.042, 0, 2.35, 2.95);
    const segs = 5;
    for (let i = 0; i < segs; i++) {
      const a = Math.PI * (0.62 + (i / (segs - 1)) * 0.76);
      const r = 1.15;
      const sx = Math.cos(a) * r;
      const sz = Math.sin(a) * r;
      const seg = group(deskCenter, sx, 0, sz, -a + right);
      pad(seg, walnut, 0, 0.54, 0, 0.74, 1.04, 0.56);
      for (let s = -2; s <= 2; s++) box(seg, oak, s * 0.13, 0.55, 0.29, 0.055, 0.96, 0.05);
      pad(seg, white, 0, 1.09, 0, 0.78, 0.13, 0.66);
    }
    // Reception desktop gear on the middle front arc
    const recGear = group(f, -10.18, 0, 0.5, -right);
    monitor(recGear, 0, 0.04, art.chart, 0.72, 1.16);
    papers(recGear, 0.42, 0.05, 1.16);
    tree(recGear, -0.48, 0.04, 0.28, 1.16);
    // Partition & copier separating Reception from front-left Accounting (quant)
    partition(-11.95, 3.5, 4.1, 0, 1.48, 0x8d9aa6);
    copier(-11.3, 2.95, Math.PI);

    // ── 4. Main Bullpen & Front Window Desks (quant, cio, risk, macro) ──
    // Companion facing desk in Macro (Zoe Tan at -4.2, companion at -0.88)
    station({ x: -0.88, z: 6.1, yaw: -right, room: 'macro', id: 99 });
    // Risk Matrix double-sided freestanding display next to Risk Management clump
    const riskBoard = group(f, 1.92, 0, 3.25, -0.25);
    for (const x of [-0.55, 0.55]) box(riskBoard, ink, x, 0.56, 0, 0.07, 1.12, 0.07);
    box(riskBoard, dark, 0, 1.66, 0, 1.85, 1.18, 0.08);
    plane(riskBoard, art.matrix, 0, 1.66, 0.048, 1.74, 1.08);
    const riskBack = group(riskBoard, 0, 1.66, -0.048, Math.PI);
    plane(riskBack, art.risk, 0, 0, 0, 1.74, 1.08);
    // Macro World Atlas display standing at the east side of Macro research (double-sided for isometric clarity)
    const atlasBoard = group(f, 1.45, 0, 6.1, -right);
    for (const x of [-0.62, 0.62]) box(atlasBoard, ink, x, 0.56, 0, 0.07, 1.12, 0.07);
    box(atlasBoard, dark, 0, 1.68, 0, 2.1, 1.24, 0.08);
    plane(atlasBoard, art.atlas, 0, 1.68, 0.048, 1.98, 1.14);
    const atlasBack = group(atlasBoard, 0, 1.68, -0.048, Math.PI);
    plane(atlasBack, art.atlas, 0, 0, 0, 1.98, 1.14);
    // Front bullpen filing cabinets & greenery
    cabinets(-10.8, 8.05, 4, Math.PI);
    cabinets(-2.55, 8.05, 4, Math.PI);
    tree(f, -13.3, 7.8, 0.9);
    tree(f, -6.5, 7.8, 0.92);
    tree(f, 1.8, 7.8, 0.85);

    // ── 5. Middle Spine: Stairwell, Kitchen & Men's/Women's Restrooms (x 2.4..7.6) ──
    // Back Stairwell enclosure (x 2.4..5.2, z -8.5..-2.7)
    drywall(2.4, -5.6, 5.8, right, 2.55);
    drywall(5.2, -5.6, 5.8, right, 2.55);
    drywall(3.8, -2.7, 2.8, 0, 2.55);
    box(f, 0x3b8a5a, 3.8, 2.34, -2.58, 0.58, 0.2, 0.05, 'lit'); // EXIT sign
    for (let s = 0; s < 8; s++) {
      box(f, 0xb7c0c7, 3.8, 0.14 + s * 0.24, -3.5 - s * 0.56, 2.4, 0.22, 0.54);
    }
    box(f, steel, 2.75, 1.35, -5.5, 0.06, 0.06, 4.4).rotation.x = 0.4;
    // Coat & supply alcove east of stairwell (x 5.2..7.6)
    cabinets(6.4, -7.95, 3, 0, true);
    // Kitchen (x 2.4..7.6, z -0.4..3.6)
    drywall(2.4, 1.9, 3.4, right, 1.75);
    drywall(5.0, 3.6, 5.2, 0, 2.15);
    const bar = group(f, 5.55, 0, 0.62);
    box(bar, ink, 0, 0.5, 0, 3.3, 1.0, 0.88);
    for (let i = 0; i < 4; i++) {
      const x = -1.2 + i * 0.8;
      box(bar, oak, x, 0.52, 0.45, 0.76, 0.86, 0.05);
      box(bar, ink, x + 0.24, 0.74, 0.49, 0.03, 0.2, 0.05);
    }
    box(bar, white, 0, 1.06, 0, 3.38, 0.11, 0.96);
    box(bar, steel, 0, 1.44, -0.42, 3.34, 0.62, 0.08);
    // Microwave & espresso machine on kitchen counter
    box(bar, trim, 1.0, 1.44, 0.02, 0.96, 0.56, 0.58);
    box(bar, ink, 0.92, 1.44, 0.32, 0.66, 0.38, 0.05);
    pad(bar, ink, -0.95, 1.5, 0, 0.7, 0.76, 0.48);
    box(bar, steel, -0.95, 1.42, 0.25, 0.52, 0.34, 0.05);
    for (const x of [-0.95, -0.35, -0.05]) mug(bar, x, 0.3, 1.12);
    // Stainless fridge next to counter
    box(f, steel, 3.35, 1.08, 0.62, 0.98, 2.16, 0.92);
    box(f, 0xd8e0e5, 3.35, 0.72, 1.1, 0.94, 1.38, 0.06);
    box(f, 0xd8e0e5, 3.35, 1.82, 1.1, 0.94, 0.64, 0.06);
    box(f, ink, 3.0, 1.02, 1.16, 0.04, 0.58, 0.06);
    box(f, ink, 3.0, 1.82, 1.16, 0.04, 0.34, 0.06);
    // Round kitchen lunch table
    roundTable(4.9, 2.55, 0.58, 3);

    // Men's & Women's Restrooms (x 2.4..7.6, z 3.6..8.5)
    drywall(2.4, 6.05, 4.9, right, 1.65);
    drywall(5.0, 6.05, 4.9, right, 1.65);
    drywall(7.6, 6.05, 4.9, right, 1.65);
    // Men's vanity & 2 stalls (left: x 2.4..5.0)
    box(f, white, 3.7, 0.84, 4.02, 2.1, 0.12, 0.56);
    box(f, trim, 3.7, 0.42, 4.02, 2.04, 0.78, 0.52);
    box(f, 0xa8d0e4, 3.7, 1.48, 3.74, 1.9, 0.74, 0.04, 'glass');
    for (const sx of [3.2, 4.2]) drum(f, 0xd6e1e8, sx, 0.91, 4.02, 0.42, 0.04, 0.36);
    partition(3.7, 7.2, 1.6, right, 1.42, 0x5c7084);
    for (const tx of [3.05, 4.35]) {
      box(f, white, tx, 0.36, 7.92, 0.44, 0.52, 0.24);
      drum(f, white, tx, 0.28, 7.56, 0.42, 0.42, 0.48);
    }
    // Women's vanity, stall & iconic pink/coral lounge armchair (right: x 5.0..7.6)
    box(f, white, 6.3, 0.84, 4.02, 2.1, 0.12, 0.56);
    box(f, trim, 6.3, 0.42, 4.02, 2.04, 0.78, 0.52);
    box(f, 0xa8d0e4, 6.3, 1.48, 3.74, 1.9, 0.74, 0.04, 'glass');
    for (const sx of [5.8, 6.8]) drum(f, 0xd6e1e8, sx, 0.91, 4.02, 0.42, 0.04, 0.36);
    partition(6.5, 7.2, 1.6, right, 1.42, 0x5c7084);
    box(f, white, 7.05, 0.36, 7.92, 0.44, 0.52, 0.24);
    drum(f, white, 7.05, 0.28, 7.56, 0.42, 0.42, 0.48);
    sofa(f, 5.78, 6.35, right, 1.12, 0xe28a9b); // Iconic Women's Room pink armchair!

    // ── 6. Right Wing: Breakroom, Annex (eng) & Toby's Audit Nook (audit) ──
    // Breakroom (x 7.6..14.0, z -8.5..-3.0)
    drywall(7.6, -5.75, 5.5, right, 2.15);
    drywall(11.9, -3.0, 4.2, 0, 2.15); // Doorway open at x = 7.6..9.8
    vendingMachine(9.1, -7.82, 0x2e64a8, 0x76d6ff);
    vendingMachine(10.6, -7.82, 0xb53c3c, 0xffb766);
    vendingMachine(12.1, -7.82, 0x2f3c4e, 0x7be0a5);
    roundTable(9.5, -5.1, 0.56, 2);
    roundTable(12.2, -5.1, 0.56, 2);
    tree(f, 13.3, -3.75, 0.85);

    // Annex Engineering (eng: x 7.6..14.0, z -3.0..3.8)
    for (const x of [10.65, 11.6, 12.55]) {
      const rack = group(f, x, 0, -2.4, 0);
      box(rack, ink, 0, 1.05, 0, 0.88, 2.1, 0.86);
      for (let j = 0; j < 8; j++) {
        const y = 0.24 + j * 0.225;
        box(rack, dark, 0, y, 0.44, 0.78, 0.18, 0.05);
        box(rack, j % 3 ? 0x66ded8 : 0xffbc6c, -0.22, y, 0.47, 0.15, 0.04, 0.025, 'lit');
        box(rack, steel, 0.16, y, 0.47, 0.28, 0.038, 0.025);
      }
    }
    bookcase(f, 13.5, -0.8, 2.1, 1.85, -right);

    // Far-Right Audit Nook / Toby's Corner (audit: x 7.6..14.0, z 3.8..8.5)
    partition(11.9, 3.8, 4.2, 0, 1.65, 0x8996a3); // Cubicle divider (open entry at x = 7.6..9.8)
    cabinets(13.5, 6.0, 4, -right, true);
    tree(f, 8.35, 7.65, 0.96);
  }
}
