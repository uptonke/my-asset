// Floor coordinates are metres. The clock is local simulated time, never wall time.
const frozen = (rows) => Object.freeze(rows.map((row) => Object.freeze(row)));
export const rooms = frozen(
  [
    // id, map label, full name, colour, pictogram, bounds
    ['chair', 'Chairman', 'Chairman’s office', '#b27529', 'crown', -14, -8, -8, -2.1],
    ['meeting', 'Meeting room', 'Executive meeting room', '#8058ce', 'people', -8, -0.5, -8, -2.1],
    ['cio', 'CIO Research', 'CIO research', '#3863d9', 'chart', -0.5, 6.8, -8, -2.1],
    ['risk', 'Risk', 'CRO risk management', '#d76040', 'shield', 6.8, 14, -8, -2.1],
    ['ops', 'Operations', 'Shared operations', '#38748d', 'layers', -14, 14, -2.1, 0.6],
    ['quant', 'Quant', 'Quantitative research', '#5257d4', 'sigma', -14, -8.3, 0.6, 8],
    ['macro', 'Macro', 'Macroeconomic research', '#157f85', 'globe', -8.3, -3, 0.6, 8],
    ['reception', 'Reception', 'Reception & common area', '#296dcb', 'bell', -3, 3.5, 0.6, 8],
    ['audit', 'Audit', 'Independent audit & compliance', '#ad4e88', 'checklist', 3.5, 8.7, 0.6, 8],
    ['eng', 'Engineering', 'Engineering', '#087b5d', 'code', 8.7, 14, 0.6, 8],
  ].map(([id, label, name, color, icon, x0, x1, z0, z1]) => ({ id, label, name, color, icon, x0, x1, z0, z1 }))
);

const right = Math.PI / 2;
const shifts = {
  desk: [
    ['Idle', 5, 0],
    ['Researching', 31, 0],
    ['Working', 26, 38],
    ['Reviewing', 20, 75],
    ['Awaiting approval', 11, 94],
    ['Completed', 9, 100],
  ],
  review: [
    ['Working', 23, 0],
    ['Reviewing', 31, 40],
    ['Blocked', 12, 78],
    ['Working', 18, 78],
    ['Completed', 8, 100],
    ['Idle', 6, 0],
  ],
  meeting: [
    ['Attending meeting', 42, 0],
    ['Reviewing', 17, 55],
    ['Attending meeting', 22, 75],
    ['Completed', 8, 100],
  ],
  route: [
    ['Walking', 16, 0],
    ['Working', 5, 50],
    ['Walking', 16, 50],
    ['Completed', 5, 100],
  ],
};

export const staff = frozen(
  [
    // Name, home, role, fictional assignment, chair x/z and heading, routine and phase,
    // jacket, skin, hair and style. Runners travel in separate reserved lanes.
    [
      'Ada Chen',
      'chair',
      'Chairman',
      'Outline the quarterly research agenda',
      -11.25,
      -5.95,
      0,
      'desk',
      81,
      0x263750,
      0xf6bb84,
      0x373044,
      'bun',
    ],
    [
      'Sam Rivera',
      'meeting',
      'Strategy Lead',
      'Discuss workshop priorities',
      -5.75,
      -5.9,
      0,
      'meeting',
      18,
      0x337786,
      0xc88254,
      0x302633,
      'curl',
    ],
    [
      'Theo Park',
      'meeting',
      'Research Director',
      'Present sample scenarios',
      -4.15,
      -4.05,
      Math.PI,
      'meeting',
      21,
      0xe78639,
      0xffc996,
      0x282137,
      'part',
    ],
    [
      'Mia Brooks',
      'meeting',
      'Research Analyst',
      'Prepare minutes for the team',
      -2.72,
      -5.9,
      0,
      'meeting',
      8,
      0x7354bd,
      0x985237,
      0x301f2c,
      'puff',
    ],
    [
      'Noah Kim',
      'cio',
      'Chief Investment Officer',
      'Review a mock investment brief',
      1.26,
      -5.96,
      0,
      'desk',
      34,
      0x365175,
      0xeab58a,
      0x201e2d,
      'spec',
    ],
    [
      'Jules King',
      'cio',
      'Financial Research Analyst',
      'Organize example sector notes',
      5.38,
      -4.27,
      -right,
      'desk',
      48,
      0x479be3,
      0xffcc9d,
      0xb96b31,
      'bob',
    ],
    [
      'Aria Roy',
      'risk',
      'Chief Risk Officer',
      'Check scenario assumptions',
      9.02,
      -5.85,
      0,
      'review',
      40,
      0xbb5142,
      0xbd7046,
      0x382536,
      'bob',
    ],
    [
      'Leo Scott',
      'risk',
      'Risk Analyst',
      'Annotate sample limits',
      12.49,
      -4.17,
      -right,
      'desk',
      86,
      0x455275,
      0xffcb9a,
      0xf0ae50,
      'part',
    ],
    [
      'Ivy Lin',
      'quant',
      'Quantitative Researcher',
      'Compare two synthetic factor sets',
      -12.6,
      2.64,
      right,
      'desk',
      16,
      0x555bd2,
      0xffcd98,
      0x292135,
      'bob',
    ],
    [
      'Nico Reed',
      'quant',
      'Data Scientist',
      'Label sample distributions',
      -9.54,
      5.75,
      -right,
      'desk',
      58,
      0x446c8d,
      0x955436,
      0x261c29,
      'curl',
    ],
    [
      'Zoe Tan',
      'macro',
      'Macroeconomic Analyst',
      'Draft a fictional outlook',
      -6.98,
      3.03,
      right,
      'desk',
      25,
      0x188f8c,
      0xe8aa73,
      0x362135,
      'bun',
    ],
    [
      'Liv Smith',
      'reception',
      'Office Coordinator',
      'Prepare guest passes',
      0.11,
      3.73,
      0,
      'review',
      19,
      0x2c6cc0,
      0xf4ae7c,
      0x874331,
      'bob',
    ],
    [
      'Ravi Sen',
      'audit',
      'Statistical Auditor',
      'Check a sample evidence log',
      4.88,
      3.66,
      right,
      'review',
      37,
      0x90528a,
      0xb4693a,
      0x261d28,
      'spec',
    ],
    [
      'Kai Wong',
      'eng',
      'Software Engineer',
      'Build a sample office layout',
      10.02,
      2.57,
      right,
      'desk',
      44,
      0x088676,
      0xf7b889,
      0x302b36,
      'phones',
    ],
    [
      'Elle Reed',
      'eng',
      'Security Auditor',
      'Review mock access records',
      12.72,
      5.6,
      -right,
      'review',
      57,
      0xbe5e48,
      0xefad7e,
      0x71392a,
      'puff',
    ],
    [
      'Max Cole',
      'ops',
      'Research Coordinator',
      'Deliver workshop notes',
      0,
      -1.26,
      0,
      'route',
      5,
      0x307edd,
      0x80432f,
      0x211a24,
      'curl',
    ],
    [
      'Sofia Diaz',
      'ops',
      'Operations Specialist',
      'Collect sample briefs',
      0,
      -0.22,
      0,
      'route',
      25,
      0xe99a29,
      0xe4a577,
      0x66352c,
      'bun',
    ],
  ].map(([name, room, role, task, x, z, yaw, routine, phase, jacket, skin, hair, style], id) => ({
    id,
    name,
    room,
    role,
    task,
    x,
    z,
    yaw,
    routine,
    phase,
    jacket,
    skin,
    hair,
    style,
    route: routine === 'route',
  }))
);

// The two 1.04 m separated lanes stop before the copy/coffee stations. Ease into each turn.
export function position(a, t) {
  if (!a.route) return a;
  const leg = (t + a.phase) % 42;
  const seconds = leg % 21;
  const dir = leg < 21 ? 1 : -1;
  const distance =
    seconds < 1 ? seconds ** 2 / 2 : seconds < 15 ? seconds - 0.5 : 15 - Math.max(0, 16 - seconds) ** 2 / 2;
  const turn = Math.max(0, Math.min(1, seconds - 20));
  return { x: dir * (distance / 15 - 0.5) * 21, z: a.z, yaw: dir * right * Math.cos(Math.PI * turn) };
}

function sample(person, t) {
  const seq = shifts[person.routine];
  const length = seq.reduce((n, step) => n + step[1], 0);
  let age = (t + person.phase) % length;
  let i = 0;
  while (age >= seq[i][1]) age -= seq[i++][1];
  const [state, duration, start] = seq[i];
  const end = Math.max(start, seq[(i + 1) % seq.length][2]);
  const progress = Math.floor(start + ((end - start) * age) / duration);
  let at = Math.floor(t - age + 0.00001);
  const recent = [];
  for (let j = 0; j < 4; j++) {
    recent.push({ id: person.id, at, state: seq[i][0] });
    i = (i + seq.length - 1) % seq.length;
    at -= seq[i][1];
  }
  return Object.freeze({ ...person, ...position(person, t), state, progress, recent: frozen(recent) });
}

// Future read-only seam: the presentation consumes a detached immutable projection.
// Only the local fixture can construct it. No history grows with session duration.
export function snapshot(t) {
  if (!Number.isFinite(t) || t < 0) throw new RangeError('Invalid simulation time');
  const agents = Object.freeze(staff.map((a) => sample(a, t)));
  const events = agents
    .flatMap((a) => a.recent)
    .sort((a, b) => b.at - a.at)
    .slice(0, 40);
  return Object.freeze({ synthetic: true, agents, events: Object.freeze(events) });
}

export function clock(t) {
  const min = 9 * 60 + 15 + Math.floor(t / 6);
  const pad = (x) => String(x).padStart(2, '0');
  return { day: pad(1 + Math.floor(min / 1440)), time: pad(Math.floor(min / 60) % 24) + ':' + pad(min % 60) };
}
