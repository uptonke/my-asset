// Floor coordinates are metres. The clock is local simulated time, never wall time.
const frozen = (rows) => Object.freeze(rows.map((row) => Object.freeze(row)));
export const floors = frozen([
  {
    id: 1,
    name: '1F 接待與協作',
    width: 26,
    depth: 14,
    angle: 0.36,
    portraitAngle: 1.48,
    elevation: 0.66,
    rooms: Object.freeze(['reception', 'meeting', 'ops', 'eng']),
  },
  {
    id: 2,
    name: '2F 研究與治理',
    width: 28,
    depth: 12,
    angle: -0.23,
    portraitAngle: 1.64,
    elevation: 0.74,
    rooms: Object.freeze(['cio', 'quant', 'macro', 'risk', 'audit', 'chair']),
  },
]);
export const floorOf = (roomId) => floors.find((floor) => floor.rooms.includes(roomId));

// Shared landing for the lift on both floors, in metres.
export const liftLanding = Object.freeze({ x: -6.1, z: 1.15 });

// Count the full simulation queue, including people whose 3D signals are hidden.
export function floorQueues(agents) {
  const queues = new Map(floors.map((floor) => [floor, { pending: [], blocked: [] }]));
  for (const a of agents) {
    const queue = queues.get(floorOf(a.room));
    if (a.state === 'Awaiting approval') queue.pending.push(a);
    if (a.state === 'Blocked') queue.blocked.push(a);
  }
  return queues;
}

export const rooms = frozen(
  [
    // id, map label, full name, colour, pictogram, bounds
    ['chair', '董事長室', '董事長辦公室', '#b27529', 'crown', -14, -6.5, -6, -0.5],
    ['meeting', '會議室', '主管會議室', '#8058ce', 'people', -13, 0, -7, -2],
    ['cio', '投資研究', '投資研究部', '#3863d9', 'chart', -14, -5, -0.5, 6],
    ['risk', '風險管理', '風險管理部', '#d76040', 'shield', 5, 14, -0.5, 6],
    ['ops', '營運支援', '共用營運區', '#38748d', 'layers', -13, 13, -2, 0.5],
    ['quant', '量化研究', '量化研究部', '#5257d4', 'sigma', -5, 5, -0.5, 6],
    ['macro', '總體經濟', '總體經濟研究部', '#157f85', 'globe', -6.5, 4.5, -6, -0.5],
    ['reception', '接待區', '接待與公共區', '#296dcb', 'bell', -13, 13, 0.5, 7],
    ['audit', '獨立稽核', '獨立稽核與法遵部', '#ad4e88', 'checklist', 4.5, 14, -6, -0.5],
    ['eng', '工程部', '工程部', '#087b5d', 'code', 0, 13, -7, -2],
  ].map(([id, label, name, color, icon, x0, x1, z0, z1]) => ({ id, label, name, color, icon, x0, x1, z0, z1 }))
);

const right = Math.PI / 2;
const shifts = {
  desk: [
    ['Idle', 5, 0],
    ['Researching', 31, 0],
    ['Working', 26, 38],
    ['Reviewing', 20, 75],
    ['Awaiting approval', 11, 98],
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
    ['Working', 42, 0],
    ['Reviewing', 17, 55],
    ['Researching', 22, 75],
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
    // Name, home, role, task catalog, blocker/remedy, chair x/z and heading, routine and phase,
    // jacket, skin, hair and style. Runners travel in separate reserved lanes.
    [
      'Ada Chen',
      'chair',
      '董事長',
      [
        ['擬定季度研究議程', '列出本季三大議題與提案負責人'],
        ['決定跨部門提案的討論順序', '註明先後順序與相依事項'],
        ['追蹤董事會決議', '確認每項決議的主責部門與期限'],
      ],
      null,
      -10.9,
      -4.27,
      0,
      'desk',
      39,
      0x263750,
      0xf6bb84,
      0x373044,
      'bun',
    ],
    [
      'Sam Rivera',
      'meeting',
      '策略主管',
      [
        ['主持年度策略工作坊', '彙整各組優先事項與歧見'],
        ['協調研究資源分配', '列出人力缺口與協調方案'],
        ['規劃跨部門專案時程', '標出里程碑、相依工作與負責人'],
      ],
      null,
      -11.95,
      -5.9,
      right,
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
      '研究總監',
      [
        ['向主管會議簡報研究計畫', '說明研究假設與驗收方式'],
        ['審閱研究提案的可行性', '核對樣本範圍與所需資源'],
        ['安排同儕審查', '列出審查人與利益衝突迴避方式'],
      ],
      null,
      -11.95,
      -4.5,
      right,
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
      '研究分析師',
      [
        ['整理策略會議紀錄', '標示議案結論與待辦事項'],
        ['比對各組研究假設', '標記定義衝突與待釐清問題'],
        ['整理會前研究摘要', '附上每項論點的參考來源'],
      ],
      null,
      -11.95,
      -3.1,
      right,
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
      '投資長',
      [
        ['覆核季度投資研究簡報', '確認基準情境與下行情境的差異'],
        ['擬定投資委員會議程', '區分研究提案與待討論風險'],
        ['彙整產業研究分歧', '列出各組相反觀點與關鍵假設'],
      ],
      null,
      -10.8,
      2.5,
      right,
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
      '金融研究分析師',
      [
        ['彙整半導體產業供需摘要', '區分庫存變化與終端需求'],
        ['比對同業財報口徑', '核對會計期間與幣別'],
        ['整理法說會研究筆記', '區分管理層說法與分析推論'],
      ],
      null,
      -7.48,
      2.5,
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
      '風險長',
      [
        ['檢視壓力測試情境', '覆核極端情境的假設與涵蓋範圍'],
        ['審查風險限額例外', '確認例外原因與到期日'],
        ['主持流動性風險演練', '記錄應變層級與通報順序'],
      ],
      ['尚缺流動性衝擊情境', '補齊情境假設'],
      7.55,
      2.5,
      right,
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
      '風險分析師',
      [
        ['核對集中度風險警示', '標示超過門檻的模擬部位與原因'],
        ['整理匯率敏感度表', '核對基準幣別與衝擊方向'],
        ['檢查流動性風險清單', '註明變現天數與估計依據'],
      ],
      null,
      10.87,
      2.5,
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
      '量化研究員',
      [
        ['檢查因子回測的前視偏誤', '核對訊號發布日與可用時間'],
        ['比較因子樣本外表現', '分開訓練期與驗證期'],
        ['檢驗換手率假設', '列出再平衡頻率與成本口徑'],
      ],
      null,
      -1.66,
      2.5,
      right,
      'desk',
      2,
      0x555bd2,
      0xffcd98,
      0x292135,
      'bob',
    ],
    [
      'Nico Reed',
      'quant',
      '資料科學家',
      [
        ['標記時間序列中的缺漏值', '區分休市日與資料缺漏'],
        ['檢查研究資料重複列', '按日期與識別碼列出重複項目'],
        ['建立資料品質報表', '註明欄位範圍與異常筆數'],
      ],
      null,
      1.66,
      2.5,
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
      '總體經濟分析師',
      [
        ['撰寫通膨情境摘要', '區分核心通膨與整體物價變化'],
        ['整理央行利率會議重點', '標出政策措辭的前後差異'],
        ['更新經濟指標發布日曆', '確認發布時區與資料修訂日期'],
      ],
      null,
      -2.9,
      -3.1,
      right,
      'desk',
      25,
      0x188f8c,
      0xe8aa73,
      0x362135,
      'bun',
    ],
    [
      'Elle Reed',
      'eng',
      '資安稽核員',
      [
        ['核對部門權限異動紀錄', '確認申請人、核准人與授權範圍'],
        ['查核到期的臨時權限', '列出逾期項目與撤銷紀錄'],
        ['檢查稽核日誌遮罩', '確認敏感欄位均已遮蔽'],
      ],
      ['權限異動單缺少覆核紀錄', '補附覆核紀錄'],
      8.32,
      -4.42,
      -right,
      'review',
      57,
      0xbe5e48,
      0xefad7e,
      0x71392a,
      'puff',
    ],
    [
      'Ravi Sen',
      'audit',
      '統計稽核員',
      [
        ['複核統計檢定的樣本紀錄', '確認樣本期間與排除條件一致'],
        ['查核多重檢定調整', '確認比較次數與校正方法'],
        ['核對預先登錄的研究假設', '列出分析計畫與報告之間的差異'],
      ],
      ['樣本排除紀錄尚未附上', '補附排除紀錄'],
      8.9,
      -4.25,
      0,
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
      '軟體工程師',
      [
        ['修正任務面板並補上回歸測試', '驗證切換成員後，進度與按鈕同步更新'],
        ['修復手機版選單遮擋問題', '確認窄螢幕也能操作最後一個選項'],
        ['新增鍵盤操作測試', '驗證焦點移動與退出面板的行為'],
      ],
      null,
      5,
      -4.42,
      right,
      'desk',
      82,
      0x088676,
      0xf7b889,
      0x302b36,
      'phones',
    ],
    [
      'Sofia Diaz',
      'ops',
      '營運專員',
      [
        ['巡查共用設備並登記耗材', '核對各站耗材與補給數量'],
        ['分發會議室設備檢查表', '確認各會議室的簽收紀錄'],
        ['收回部門資產盤點表', '核對設備標籤與填表日期'],
      ],
      null,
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
    [
      'Max Cole',
      'ops',
      '研究協調員',
      [
        ['分送研究工作坊會議紀錄', '逐一核對收件部門與文件版本'],
        ['收齊各組研究提案', '核對提案編號與附件清單'],
        ['遞送同儕審查意見', '確認每組都收到對應的審查表'],
      ],
      null,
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
  ].map(([name, room, role, catalog, block, x, z, yaw, routine, phase, jacket, skin, hair, style], id) => ({
    id,
    name,
    room,
    role,
    task: catalog[0][0],
    jobs: frozen(catalog.map(([title, check]) => ({ title, check }))),
    block: block && Object.freeze({ reason: block[0], remedy: block[1] }),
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
  // Normalized speed is the slope of the eased distance above.
  const stride = Math.max(0, Math.min(1, seconds, 16 - seconds));
  return { x: dir * (distance / 15 - 0.5) * 21, z: a.z, yaw: dir * right * Math.cos(Math.PI * turn), stride };
}

export const stateName = Object.freeze({
  Idle: '待命',
  Working: '執行中',
  Walking: '移動中',
  Researching: '研究中',
  'Attending meeting': '開會中',
  Reviewing: '覆核中',
  'Awaiting approval': '待核准',
  Completed: '已完成',
  Blocked: '受阻',
});

// The first step describes the inputs each specialist actually needs.
const preparation = {
  董事長: '徵集各部門的季度研究提案',
  投資長: '比對各組的景氣與估值假設',
  金融研究分析師: '整理供應鏈庫存與出貨紀錄',
  風險分析師: '彙整各產業的模擬曝險',
  量化研究員: '整理因子資料的原始發布時間',
  資料科學家: '比對交易日曆與資料時間戳記',
  總體經濟分析師: '彙整主要物價指標與權重',
  軟體工程師: '重現切換成員時進度未更新的問題',
};
function routineNote(person, state) {
  switch (state) {
    case 'Researching':
      return preparation[person.role] ?? person.jobs[0].check;
    case 'Blocked':
      return person.block.reason;
    case 'Reviewing':
      return person.jobs[0].check;
    case 'Awaiting approval':
      return '已送審，等待核准或退回';
    case 'Idle':
      return '等待下一項任務';
    case 'Completed':
      return '完成本輪工作';
    default:
      return person.task;
  }
}

export const meetings = frozen([
  { name: '總經晨會', start: 90, duration: 84, minute: 570, span: 14, label: '09:30', members: Object.freeze([1, 2, 3]) },
  { name: '風控檢討', start: 2070, duration: 96, minute: 900, span: 16, label: '15:00', members: Object.freeze([1, 2, 3]) },
]);
export const scheduled = (t) => meetings.find((m) => t % 8640 >= m.start && t % 8640 < m.start + m.duration);
export function sample(person, t, wall = null) {
  const session = wall ? wall.meeting : scheduled(t);
  const attending = session?.members.includes(person.id);
  // Offset the work/rest rhythm without changing held approvals or walking lanes.
  const seq =
    person.routine === 'meeting'
      ? shifts.meeting.map(([state, duration, progress], i) => [
          state,
          duration + ((person.id * 7 + i * 3) % 5) - 2,
          progress,
        ])
      : shifts[person.routine];
  const length = seq.reduce((n, step) => n + step[1], 0);
  // A pending decision or a missing prerequisite must never resolve on the clock.
  const hold = seq.findIndex(([state]) => state === 'Awaiting approval' || state === 'Blocked');
  if (hold >= 0) {
    const start = seq.slice(0, hold).reduce((n, step) => n + step[1], 0);
    t = Math.min(t, Math.max(0, start - person.phase));
  }
  let age = (t + person.phase) % length;
  let i = 0;
  while (age >= seq[i][1]) age -= seq[i++][1];
  const [state, duration, start] = seq[i];
  const end = Math.max(start, seq[(i + 1) % seq.length][2]);
  const progress = Math.floor(start + ((end - start) * age) / duration);
  let at = Math.floor(t - age + 0.00001);
  const recent = [];
  for (let j = 0; j < 4; j++) {
    const state = seq[i][0];
    recent.push({ id: person.id, at, state, task: person.task, note: routineNote(person, state), serial: 0 });
    i = (i + seq.length - 1) % seq.length;
    at -= seq[i][1];
  }
  if (attending) {
    recent.unshift({
      id: person.id,
      at: wall ? t : t - (t % 8640) + session.start,
      state: 'Attending meeting',
      task: person.task,
      note: session.name,
      serial: 0,
    });
    recent.length = 4;
  }
  const { x, z, yaw } = position(person, t);
  const meetingProgress = attending
    ? wall
      ? Math.max(0, Math.min(99, Math.floor((100 * (wall.minute - session.minute + wall.second / 60)) / session.span)))
      : Math.floor((100 * ((t % 8640) - session.start)) / session.duration)
    : progress;
  return Object.freeze({
    ...person,
    x,
    z,
    yaw,
    state: attending ? 'Attending meeting' : state,
    progress: meetingProgress,
    job: 0,
    revision: 0,
    recent: frozen(recent),
  });
}

// Future read-only seam: the presentation consumes a detached immutable projection.
// Only the local fixture can construct it. No history grows with session duration.
export function snapshot(t, project = sample) {
  if (!Number.isFinite(t) || t < 0) throw new RangeError('Invalid simulation time');
  const agents = Object.freeze(staff.map((a) => project(a, t)));
  const events = agents
    .flatMap((a) => a.recent)
    .sort((a, b) => b.at - a.at || b.serial - a.serial)
    .slice(0, 40);
  return Object.freeze({ synthetic: true, agents, events: Object.freeze(events) });
}

export function clock(t) {
  const min = 9 * 60 + 15 + Math.floor(t / 6);
  const pad = (x) => String(x).padStart(2, '0');
  return { day: pad(1 + Math.floor(min / 1440)), time: pad(Math.floor(min / 60) % 24) + ':' + pad(min % 60) };
}

const taipeiParts = new Intl.DateTimeFormat('en-US', {
  timeZone: 'Asia/Taipei',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
});

export function taipeiClock(now = Date.now()) {
  const parts = Object.fromEntries(
    taipeiParts.formatToParts(now).filter((p) => p.type !== 'literal').map((p) => [p.type, p.value])
  );
  const minute = Number(parts.hour) * 60 + Number(parts.minute);
  const second = Number(parts.second);
  const meeting = meetings.find((m) => minute >= m.minute && minute < m.minute + m.span) ?? null;
  const upcoming = meetings.find((m) => m.minute > minute) ?? null;
  return Object.freeze({
    now,
    day: '臺北 ' + parts.month + '/' + parts.day,
    date: parts.month + '/' + parts.day,
    time: parts.hour + ':' + parts.minute + ':' + parts.second,
    shortTime: parts.hour + ':' + parts.minute,
    minute,
    second,
    night: minute >= 1080 || minute < 420,
    meeting,
    nextMeeting: upcoming ?? meetings[0],
    nextTomorrow: !upcoming,
  });
}
