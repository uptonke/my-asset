import { team } from './team.mjs';

// Only explicit display choices survive a same-tab reload. Never store queries or DOM text.
const allowed = {
  mode: ['2d', '3d'],
  quality: ['Auto', 'High', 'Medium', 'Low'],
  resolution: ['1', '.85', '.7', '.5'],
  speed: [1, 2, 4],
  labels: [true, false],
  city: [true, false],
  reduced: [true, false],
  showSim: [true, false],
  theme: ['auto', 'light', 'dark'],
};
export function preferences(data) {
  return Object.fromEntries(
    Object.entries(allowed)
      .filter(([key, values]) => values.includes(data?.[key]))
      .map(([key]) => [key, data[key]])
  );
}
export function colorSchemeMeta(theme) {
  return theme === 'dark' ? 'dark' : theme === 'light' ? 'light' : 'light dark';
}

// Ignore context setup and the first two frame gaps. Sample only continuous animation.
export function frameMeter() {
  let warmup = 2,
    start,
    count = 0;
  return (now) => {
    if (warmup > 0) {
      warmup--;
      return;
    }
    if (start === undefined) {
      start = now;
      return;
    }
    count++;
    if (now - start < 1000 || count < 3) return;
    const ms = (now - start) / count;
    start = now;
    count = 0;
    return ms;
  };
}

// Lower one step at a time. No automatic up/down oscillation or changes to manual presets.
export function nextScale(scale, ms) {
  if (ms < 28) return scale;
  return scale === 1 ? 0.85 : scale === 0.85 ? 0.7 : 0.6;
}

const labelSides = [1, -1];
const iconSide = [1];

export function placeSignal(hit, monitor, view, pins, placed) {
  const { width, top, bottom, half, scale } = view;
  const y = Math.round(hit.y - scale * 0.72);
  if (y < top || y > bottom) return null;
  const radius = monitor ? 68 : 18;
  for (const side of monitor ? labelSides : iconSide) {
    const x = Math.round(hit.x + side * scale * 0.48);
    if (x < radius || x > width - radius) continue;
    if (pins.some(p => Math.abs(p.x - x) < half + radius && Math.abs(p.y - y) < 42)) continue;
    if (placed.some(p => Math.abs(p.x - x) < p.radius + radius && Math.abs(p.y - y) < 30)) continue;
    return { x, y, radius };
  }
  return null;
}

const quantOffline = '終端機未連線';
const cloudWeeklyBriefLabels = {
  DELIVERED: '已交付',
  PARTIAL: '部分交付',
  BLOCKED: '受阻',
  STALE: '已過期',
};
const cloudWeeklyAlertLabels = {
  ALERT: '有提醒',
  ALERT_UNVERIFIED: '有提醒，部分未核對',
  UNVERIFIED: '未核對',
  NORMAL: '正常',
};
function cloudWeeklyLines(cw) {
  if (!cw || typeof cw.brief !== 'string' || !Object.hasOwn(cloudWeeklyBriefLabels, cw.brief)) return [];
  if (!cw.fresh || cw.brief === 'STALE') return ['研究週報 · 已過期'];
  const alertLine = typeof cw.alert === 'string' && Object.hasOwn(cloudWeeklyAlertLabels, cw.alert)
    ? '週報提醒 · ' + cloudWeeklyAlertLabels[cw.alert]
    : '週報提醒 · 未附提醒欄位（不推斷正常）';
  return ['研究週報 · ' + cloudWeeklyBriefLabels[cw.brief], alertLine];
}
export function quantView(frame) {
  if (frame?.quant?.length) {
    const lines = frame.quant.slice(1);
    if (frame.cloudWeekly && !lines.some(line => line.startsWith('研究週報 · '))) {
      lines.push(...cloudWeeklyLines(frame.cloudWeekly));
    }
    return {
      source: 'live',
      live: true,
      label: frame.quant[0],
      badge: 'LIVE',
      lines,
      guide: lines.some(line => line.includes('明細未載入'))
        ? '計量明細未載入或無法核對。若需重試，請在投資終端機停止分享後重新開啟。'
        : null,
      note: '臺北時間 · 僅供研究。LIVE 僅表示終端機已連線，連線時自動載入有效期內的計量明細。成員活動為模擬。',
    };
  }
  if (frame?.expiredQuant?.length) {
    return {
      source: 'stale',
      live: false,
      label: frame.expiredQuant[0],
      badge: '已過期',
      lines: frame.expiredQuant.slice(1),
      guide: '報告已超過 7 日顯示期限，不顯示研究結論。請在投資終端機載入新報告後，停止分享再重新開啟。',
      note: '臺北時間 · 僅供研究。成員活動為模擬。',
    };
  }
  if (frame?.cloudWeekly && Object.hasOwn(cloudWeeklyBriefLabels, frame.cloudWeekly.brief)) {
    const cw = frame.cloudWeekly;
    const lines = cloudWeeklyLines(cw);
    if (!cw.fresh || cw.brief === 'STALE') {
      return {
        source: 'stale',
        live: false,
        label: '週報狀態已過期',
        badge: '已過期',
        lines,
        guide: '研究週報已超過 7 日效期，不顯示舊版提醒狀態。請至投資終端機更新報告後重新同步。',
        note: '僅同步雲端週報狀態（不含報告正文、日期、金額、標的或個別成員進度）。成員活動為模擬。',
      };
    }
    return {
      source: 'live',
      live: true,
      label: 'LIVE · 雲端週報狀態',
      badge: 'LIVE',
      lines,
      guide: null,
      note: '僅同步雲端週報狀態（不含報告正文、日期、金額、標的或個別成員進度）。詳細內容請至投資終端機查看週報。',
    };
  }
  if (frame?.cloudMode) {
    return {
      source: 'unknown',
      live: false,
      label: '雲端週報未核對',
      badge: '',
      lines: ['目前沒有可核對的週報狀態。'],
      guide: '週報隨私人績效報告發布。請查看頂列核對狀態，亦可按「重新連接」。',
      note: '量化成員活動為模擬。',
    };
  }
  return {
    source: 'unknown',
    live: false,
    label: quantOffline,
    badge: '',
    lines: ['請在投資終端機的「金融計量研究」按「開啟 HQ 量化研究部」，並保持原分頁開啟。連線後會由終端機自動載入有效期內的計量明細。'],
    guide: null,
    note: '僅供研究。成員活動為模擬。',
  };
}

const dailyMarker = ' · 自動日報｜';
const dailyOk = new Set(['待命，臺北時間 17:05 執行', '執行中', '今日休市', '已送至私人終端機']);
const dailyRetry = '行情缺件或逾時，18:35 補試';
export function dailyTaskView(department, fullText) {
  const cut = fullText.indexOf(dailyMarker);
  const team = cut === -1 ? fullText : fullText.slice(0, cut);
  if (!department || department.state === 'UNKNOWN') return { kind: 'none', team, daily: null, compact: team };
  if (department.daily === undefined) {
    return {
      kind: 'disabled',
      team,
      daily: '本機自動日報 · 未啟用（僅本機選用，非雲端排程）',
      compact: team,
    };
  }
  if (department.daily === null) {
    return {
      kind: 'unverified',
      team,
      daily: '本機自動日報 · 無法核對（僅本機狀態，非雲端回執）',
      compact: '本機日報無法核對 · ' + team,
    };
  }
  if (department.daily === dailyRetry) {
    return {
      kind: 'retry',
      team,
      daily: '本機自動日報 · 等待重試 · ' + department.daily,
      compact: '本機日報等待重試 · ' + department.daily,
    };
  }
  if (dailyOk.has(department.daily)) {
    const suffix = department.daily === '已送至私人終端機' ? '（僅本機通知，非雲端回執）' : '';
    return {
      kind: 'ok',
      team,
      daily: '本機自動日報 · ' + department.daily + suffix,
      compact: department.active ? team : '本機日報 · ' + department.daily,
    };
  }
  return {
    kind: 'alert',
    team,
    daily: '本機自動日報 · 異常 · ' + department.daily,
    compact: '本機日報異常 · ' + department.daily,
  };
}

export function dailyReadingGuide(terminalHref = './index.html') {
  const href = terminalHref === './index.html' ? terminalHref : './index.html';
  return {
    title: '個人研究日報閱讀位置',
    note: 'HQ 不讀取、儲存或複製日報正文，也不假設已登入、雲端已啟用或今日已交付。',
    local: {
      title: '本機手動與自動日報',
      body: '正文只顯示於啟動本機服務（--tw-close 或 --auto-daily）的私人終端機。可在授權頁核對六份授權，開啟授權頁不會執行分析或變更授權。',
      action: '核對本機日報授權',
      destination: { kind: 'grants', plan: 'daily' },
    },
    cloud: {
      title: '雲端個人研究日報',
      body: '若已啟用雲端排程且持有人已登入，請在投資終端機依序開啟「AGENT → 研究工作台 → 查看最新日報」。缺件或失敗時不會以舊報告替代。',
      action: '開啟投資終端機（需登入）',
      href,
    },
  };
}

const riskStates = {
  ALERT: {
    tone: 'alert',
    badge: '有提醒',
    short: '本次研究 · 有提醒',
    head: '本次研究 · 個人風險提醒：有提醒',
    body: '本次研究至少有一項規則超界。詳細提醒只在啟動本機服務的私人終端機顯示。',
    task: '本次研究風險提醒 · 有提醒（詳情見私人終端機）',
  },
  UNVERIFIED: {
    tone: 'unverified',
    badge: '無法核對',
    short: '本次研究 · 無法核對',
    head: '本次研究 · 個人風險提醒：無法核對',
    body: '本次研究有項目無法核對（或收盤無台股持倉），且無已知超界。請於啟動本機服務的私人終端機查看。',
    task: '本次研究風險提醒 · 無法核對（詳情見私人終端機）',
  },
  NORMAL: {
    tone: 'normal',
    badge: '',
    short: '本次研究 · 正常',
    head: '本次研究 · 個人風險提醒：正常',
    body: '本次研究已設定的提醒規則皆已核對且未觸及。詳情留在啟動本機服務的私人終端機。',
    task: '本次研究風險提醒 · 正常（詳情見私人終端機）',
  },
  DISABLED: {
    tone: 'disabled',
    badge: '',
    short: '本次研究 · 未啟用',
    head: '本次研究 · 個人風險提醒：未啟用',
    body: '本次研究有可核對持倉，但未設定對應報告的本機提醒規則。',
    task: '本次研究風險提醒 · 未啟用',
  },
};

const riskShortLabels = {
  ALERT: '有提醒',
  UNVERIFIED: '無法核對',
  NORMAL: '正常',
  DISABLED: '未啟用',
};

const cloudRiskBodies = {
  ALERT: '此筆雲端手動研究至少有一項規則超界。詳細提醒與門檻只在私人投資終端機顯示。',
  UNVERIFIED: '此筆雲端手動研究有項目無法核對（或收盤無台股持倉），且無已知超界。請於私人投資終端機查看。',
  NORMAL: '此筆雲端手動研究已設定的提醒規則皆已核對且未觸及。詳情留在私人投資終端機。',
  DISABLED: '此筆雲端手動研究有可核對持倉，但未設定對應種類的雲端風險提醒門檻。',
};

const taskKindLabels = {
  HOLDINGS: '持倉分析',
  TW_CLOSE: '台股盤後分析',
  DAILY: '個人研究日報',
};

const uuid4Re = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const reportJumpHref = (href, taskId) => typeof taskId === 'string' && uuid4Re.test(taskId)
  ? href + '#cloud-task-' + taskId
  : null;
const alertsJumpHref = (href, kind) => kind === 'HOLDINGS' || kind === 'DAILY'
  ? href + '#cloud-alerts-' + kind
  : null;

export function riskView(department, terminalHref = './index.html', cloudTasks = null) {
  const href = terminalHref === './index.html' ? terminalHref : './index.html';
  const localStatus = department?.state === 'STANDBY' && department.phase === 'COMPLETE' &&
    typeof department.risk === 'string' && Object.hasOwn(riskStates, department.risk)
    ? department.risk
    : null;
  const localScope = '範圍僅限本次本機研究（不含現金），單純盤後歸因、雲端日報（定時）與模擬活動不提供此狀態。風險判定由 AOS 處理，成員活動仍為模擬。';
  if (localStatus) {
    return {
      origin: 'local',
      status: localStatus,
      source: 'live',
      ...riskStates[localStatus],
      scope: localScope,
      href,
      reportHref: null,
      alertsHref: null,
    };
  }
  const latestCloud = Array.isArray(cloudTasks?.tasks)
    ? cloudTasks.tasks.find(row => row && (row.kind === 'HOLDINGS' || row.kind === 'DAILY'))
    : null;
  const cloudStatus = latestCloud && (latestCloud.status === 'DELIVERED' || latestCloud.status === 'PARTIAL') &&
    typeof latestCloud.risk_status === 'string' && Object.hasOwn(riskStates, latestCloud.risk_status)
    ? latestCloud.risk_status
    : null;
  if (cloudStatus) {
    const base = riskStates[cloudStatus];
    const label = riskShortLabels[cloudStatus];
    const kindLabel = taskKindLabels[latestCloud.kind] ?? latestCloud.kind;
    const shortId = typeof latestCloud.request_id === 'string' ? latestCloud.request_id.slice(0, 8) : '';
    const refText = kindLabel + ' · 臺北 ' + latestCloud.day + (shortId ? ' · 請求 ' + shortId : '');
    return {
      origin: 'cloud',
      status: cloudStatus,
      source: 'live',
      tone: base.tone,
      badge: base.badge,
      short: '雲端手動研究 · ' + label + '（' + kindLabel + '）',
      head: '雲端手動研究 · 個人風險提醒：' + label,
      body: refText + '。' + cloudRiskBodies[cloudStatus],
      task: '雲端手動研究風險提醒 · ' + label + '（' + kindLabel + ' · 詳情見投資終端機）',
      scope: '此狀態僅對應該筆雲端手動研究（不含現金），非即時持倉或目前授權狀態；單純盤後歸因、雲端日報（定時）與模擬活動不提供此狀態。風險判定由 AOS 處理，成員活動仍為模擬。',
      href,
      reportHref: reportJumpHref(href, latestCloud.request_id),
      alertsHref: alertsJumpHref(href, latestCloud.kind),
    };
  }
  return {
    origin: null,
    status: null,
    source: 'unknown',
    tone: 'none',
    badge: '',
    short: '尚無本次研究狀態',
    head: '個人風險提醒 · 尚無本次研究狀態',
    body: '目前沒有本次本機或雲端手動研究的有效風險提醒狀態。完成持倉分析或個人研究日報（本機服務或終端機雲端手動研究分享）後才會顯示，斷線、撤銷、跨日或切換研究後立即清除。提醒正文只在私人終端機顯示。',
    task: null,
    scope: localScope,
    href,
    reportHref: null,
    alertsHref: null,
  };
}

const livePhaseLabels = {
  PREPARING: '準備資料',
  CIO: 'Noah Kim · CIO',
  CRO: 'Aria Roy · CRO',
  AUDITOR: 'Ravi Sen · 研究稽核',
  REPORTING: '產出報告',
};

export function taskHistoryView(department, dispatch = null) {
  const scope = '僅限本次連線臺北當日最近 20 筆（非跨連線或永久歷史）。完成僅代表本機報告完成，不代表風險正常或獲得批准；先前紀錄僅為歷史，不觸發動畫或授權操作。';
  if (!department || department.state === 'UNKNOWN') {
    return { source: 'unknown', pending: null, items: [], scope };
  }
  const seenRuns = new Set();
  const seenRequests = new Set();
  const rows = [];
  for (const row of Array.isArray(department.tasks) ? department.tasks : []) {
    if (!row || typeof row.run_id !== 'string' || seenRuns.has(row.run_id)) continue;
    if (row.request_id !== null && (typeof row.request_id !== 'string' || seenRequests.has(row.request_id))) continue;
    seenRuns.add(row.run_id);
    if (row.request_id !== null) seenRequests.add(row.request_id);
    const kindLabel = taskKindLabels[row.kind] ?? row.kind;
    const activePhase = row.run_id === department.run_id ? livePhaseLabels[department.phase] : null;
    const stateLabel = row.state === 'RUNNING'
      ? '已受理・執行中' + (activePhase ? ' · ' + activePhase : '')
      : row.state === 'COMPLETE'
        ? '已完成（本機報告完成）'
        : '受阻';
    rows.push({
      runId: row.run_id,
      requestId: row.request_id,
      kind: row.kind,
      kindLabel,
      origin: row.request_id === null ? '自動日報' : '手動派送',
      startedAt: row.started_at,
      finishedAt: row.finished_at,
      state: row.state,
      tone: row.state === 'RUNNING' ? 'running' : row.state === 'COMPLETE' ? 'complete' : 'blocked',
      historical: row.run_id !== department.run_id,
      stateLabel,
    });
  }
  const items = rows.reverse();
  let pending = null;
  if (dispatch && typeof dispatch.id === 'string' && Object.hasOwn(taskKindLabels, dispatch.kind) &&
      ['submitted', 'unconfirmed'].includes(dispatch.status) && !seenRequests.has(dispatch.id)) {
    const kindLabel = taskKindLabels[dispatch.kind];
    const shortId = dispatch.id.slice(0, 8);
    pending = {
      status: dispatch.status,
      requestId: dispatch.id,
      kind: dispatch.kind,
      kindLabel,
      text: dispatch.status === 'submitted'
        ? '已送出 · ' + kindLabel + '（等待持有人服務受理 · 請求 ' + shortId + '）'
        : '送出逾時 · 結果未確認（原請求 ' + shortId + '），請先核對當日歷史，不自動補送，亦不視為成功。',
    };
  }
  return { source: 'live', pending, items, scope };
}

const cloudTaskStates = {
  QUEUED: { label: '已受理排隊', tone: 'running' },
  RUNNING: { label: '執行中', tone: 'running' },
  DELIVERED: { label: '已交付（正文見終端機）', tone: 'complete' },
  PARTIAL: { label: '部分交付（晨報缺件或過期）', tone: 'warn' },
  BLOCKED: { label: '資料驗證未通過', tone: 'blocked' },
  UNAVAILABLE: { label: '休市或行情缺件，未產生報告', tone: 'warn' },
  INTERRUPTED: { label: '已中斷（逾時、跨日或授權異動）', tone: 'blocked' },
};

const cloudReviewMeta = {
  AWAITING_REVIEW: { tone: 'awaiting', shortLabel: '審閱 · 待審閱', label: '待審閱（請至終端機確認）' },
  APPROVED: { tone: 'approved', shortLabel: '審閱 · 已核准', label: '已核准（僅限研究）' },
  RETURNED: { tone: 'returned', shortLabel: '審閱 · 已退回', label: '已退回（僅限研究）' },
};

function reviewStateMap(cloudReviews) {
  const map = new Map();
  if (!cloudReviews || !Array.isArray(cloudReviews.reviews)) return map;
  for (const row of cloudReviews.reviews) {
    if (!row || typeof row.task_id !== 'string' || !Object.hasOwn(cloudReviewMeta, row.state)) continue;
    map.set(row.task_id, row.state);
  }
  return map;
}

export function cloudTasksView(cloudTasks, terminalHref = './index.html', cloudReviews = null) {
  const href = terminalHref === './index.html' ? terminalHref : './index.html';
  const scope = '由雲端 HQ 或投資終端機分享最近 20 筆雲端手動研究狀態，正文只留在私人終端機；HQ 維持離線（connect-src \'none\'），不送出雲端任務。';
  if (!cloudTasks || !Array.isArray(cloudTasks.tasks)) {
    return {
      source: 'unknown',
      head: '雲端手動研究 · 未連線',
      scope,
      items: [],
      href,
    };
  }
  const reviewsByTask = reviewStateMap(cloudReviews);
  const items = cloudTasks.tasks.map(row => {
    const stateInfo = cloudTaskStates[row.status] ?? { label: row.status, tone: 'blocked' };
    const delivered = row.status === 'DELIVERED' || row.status === 'PARTIAL';
    const validRisk = (row.kind === 'HOLDINGS' || row.kind === 'DAILY') &&
      delivered &&
      typeof row.risk_status === 'string' && Object.hasOwn(riskStates, row.risk_status)
      ? row.risk_status
      : null;
    const reviewState = delivered ? (reviewsByTask.get(row.request_id) ?? null) : null;
    const reviewInfo = reviewState ? cloudReviewMeta[reviewState] : null;
    return {
      requestId: row.request_id,
      kind: row.kind,
      kindLabel: taskKindLabels[row.kind] ?? row.kind,
      day: row.day,
      status: row.status,
      stateLabel: stateInfo.label,
      tone: stateInfo.tone,
      riskStatus: validRisk,
      riskTone: validRisk ? riskStates[validRisk].tone : null,
      riskLabel: validRisk ? '風險提醒 · ' + riskShortLabels[validRisk] : null,
      reviewState,
      reviewTone: reviewInfo ? reviewInfo.tone : null,
      reviewLabel: reviewInfo ? reviewInfo.shortLabel : null,
      reportHref: delivered ? reportJumpHref(href, row.request_id) : null,
      meetingEligible: row.status === 'DELIVERED' || (row.status === 'PARTIAL' && row.kind === 'DAILY'),
    };
  });
  return {
    source: 'live',
    head: items.length ? 'LIVE · 雲端手動研究（最近 ' + items.length + ' 筆）' : 'LIVE · 雲端手動研究（尚無紀錄）',
    scope,
    items,
    href,
  };
}

export function cloudReviewView(cloudTasks, cloudReviews, terminalHref = './index.html') {
  const href = terminalHref === './index.html' ? terminalHref : './index.html';
  const scope = '僅投影雲端 HQ 或投資終端機核對後的 {task_id, state} 唯讀狀態，不含正文、指紋、原因或回執 ID；核准與退回一律於私人終端機確認，HQ 不會以模擬按鈕送出決定。';
  const emptyCounts = { awaiting: 0, approved: 0, returned: 0 };
  if (!cloudTasks || !Array.isArray(cloudTasks.tasks) || !cloudReviews || !Array.isArray(cloudReviews.reviews)) {
    return {
      source: 'unknown',
      head: '雲端手動研究審閱 · 未連線',
      counts: emptyCounts,
      items: [],
      scope,
      href,
    };
  }
  const deliveredById = new Map(
    cloudTasks.tasks
      .filter(row => row && (row.status === 'DELIVERED' || row.status === 'PARTIAL') && typeof row.request_id === 'string')
      .map(row => [row.request_id, row]),
  );
  const counts = { awaiting: 0, approved: 0, returned: 0 };
  const items = [];
  const seen = new Set();
  for (const row of cloudReviews.reviews) {
    if (!row || typeof row.task_id !== 'string' || seen.has(row.task_id) || !Object.hasOwn(cloudReviewMeta, row.state)) continue;
    const task = deliveredById.get(row.task_id);
    if (!task) continue;
    seen.add(row.task_id);
    if (row.state === 'AWAITING_REVIEW') counts.awaiting++;
    else if (row.state === 'APPROVED') counts.approved++;
    else if (row.state === 'RETURNED') counts.returned++;
    const info = cloudReviewMeta[row.state];
    items.push({
      taskId: row.task_id,
      kindLabel: taskKindLabels[task.kind] ?? task.kind,
      day: task.day,
      deliveryStatus: task.status,
      partial: task.status === 'PARTIAL',
      state: row.state,
      tone: info.tone,
      label: info.label,
      shortLabel: info.shortLabel,
      reportHref: reportJumpHref(href, row.task_id),
    });
  }
  return {
    source: 'live',
    head: items.length
      ? 'LIVE · 雲端手動研究審閱（待審閱 ' + counts.awaiting + ' · 已核准 ' + counts.approved + ' · 已退回 ' + counts.returned + '）'
      : 'LIVE · 雲端手動研究審閱（目前無已交付可審閱項目）',
    counts,
    items,
    scope,
    href,
  };
}

const weeklyAlertStates = {
  ALERT: {
    tone: 'alert',
    badge: '有提醒',
    short: '週報異常提醒 · 有提醒',
    head: '每週異常提醒：有提醒',
    body: '本期研究週報檢出可核對之組合或預測變化。詳細證據請至投資終端機查看週報。',
  },
  ALERT_UNVERIFIED: {
    tone: 'alert',
    badge: '有提醒',
    short: '週報異常提醒 · 有提醒，部分未核對',
    head: '每週異常提醒：有提醒，部分未核對',
    body: '本期研究週報檢出變化項目，且部分跨週、基準或政策項目未完成核對。請至投資終端機查看週報。',
  },
  UNVERIFIED: {
    tone: 'unverified',
    badge: '未核對',
    short: '週報異常提醒 · 未核對',
    head: '每週異常提醒：未核對',
    body: '本期研究週報因缺資料、無生效核准政策或受阻而未完成核對，不推斷為正常。請至投資終端機查看週報。',
  },
  NORMAL: {
    tone: 'normal',
    badge: '',
    short: '週報異常提醒 · 正常',
    head: '每週異常提醒：正常',
    body: '本期已核對之研究週報變化項目皆未觸及異常提醒。詳細摘要請至投資終端機查看週報。',
  },
};

export function weeklyAlertView(quantWeekly, terminalHref = './index.html') {
  const href = terminalHref === './index.html' ? terminalHref : './index.html';
  const briefHref = quantWeekly?.brief ? href + '#aos-weekly-brief' : null;
  const scope = '沿用 Q-7／Q-8 weeklyAlert 契約（僅研究變化提示，不影響既有個人風險門檻、排程、交易或授權）；HQ 不顯示私人金額、標的、門檻或報告正文，詳細證據請至投資終端機查看週報。';
  if (!quantWeekly || typeof quantWeekly.brief !== 'string') {
    return {
      source: 'unknown',
      status: null,
      tone: 'none',
      badge: '',
      short: '尚無週報提醒狀態',
      head: '每週異常提醒 · 尚無週報狀態',
      body: '請從設定登入雲端 HQ，或在投資終端機同步量化研究。若為舊版週報或未附提醒欄位，不推斷為正常。',
      briefHref: null,
      scope,
    };
  }
  if (!quantWeekly.fresh || quantWeekly.brief === 'STALE') {
    return {
      source: 'stale',
      status: null,
      tone: 'none',
      badge: '',
      short: '週報提醒 · 已過期',
      head: '每週異常提醒 · 週報已過期',
      body: '研究週報已超過 7 日效期，不顯示舊版提醒狀態。請至投資終端機載入新報告後重新分享。',
      briefHref,
      scope,
    };
  }
  if (typeof quantWeekly.alert !== 'string' || !Object.hasOwn(weeklyAlertStates, quantWeekly.alert)) {
    return {
      source: 'unknown',
      status: null,
      tone: 'none',
      badge: '',
      short: '週報未附提醒欄位',
      head: '每週異常提醒 · 未附提醒欄位',
      body: '此份研究週報未包含 weeklyAlert 欄位，不推斷為正常。詳細內容請至投資終端機查看週報。',
      briefHref,
      scope,
    };
  }
  return {
    source: 'live',
    status: quantWeekly.alert,
    ...weeklyAlertStates[quantWeekly.alert],
    briefHref,
    scope,
  };
}

function memberWeeklySummary(quantWeekly, href) {
  if (!quantWeekly || typeof quantWeekly.brief !== 'string' || quantWeekly.source === 'cloud-weekly') return null;
  const briefHref = href + '#aos-weekly-brief';
  const alert = typeof quantWeekly.alert === 'string' && Object.hasOwn(weeklyAlertStates, quantWeekly.alert)
    ? quantWeekly.alert
    : null;
  if (!quantWeekly.fresh || quantWeekly.brief === 'STALE') {
    return {
      status: 'STALE',
      alert: null,
      fresh: false,
      tone: 'stale',
      label: '每週研究週報 · 已過期',
      detail: '研究週報已超過 7 日效期，不視為本期完成。請至投資終端機更新報告後重新分享。',
      briefHref,
    };
  }
  if (quantWeekly.brief === 'DELIVERED') {
    if (alert === 'ALERT') {
      return {
        status: 'DELIVERED', alert, fresh: true, tone: 'alert',
        label: '每週研究週報 · 研究完成（有提醒）',
        detail: '本期多 Agent 週報已通過稽核並交付，且週報提醒標記「有提醒」。詳細內容請至投資終端機查看週報。',
        briefHref,
      };
    }
    if (alert === 'ALERT_UNVERIFIED') {
      return {
        status: 'DELIVERED', alert, fresh: true, tone: 'alert',
        label: '每週研究週報 · 已交付（有提醒，部分待核對）',
        detail: '本期多 Agent 週報已交付，但部分跨週或基準項目未完成核對且有提醒。詳細內容請至投資終端機查看週報。',
        briefHref,
      };
    }
    if (alert === 'UNVERIFIED') {
      return {
        status: 'DELIVERED', alert, fresh: true, tone: 'unverified',
        label: '每週研究週報 · 已交付（待核對）',
        detail: '本期多 Agent 週報已交付，但週報提醒為未核對，不推斷為正常。詳細內容請至投資終端機查看週報。',
        briefHref,
      };
    }
    return {
      status: 'DELIVERED', alert, fresh: true, tone: 'normal',
      label: '每週研究週報 · 研究完成（已交付）',
      detail: '本期多 Agent 週報已通過 CIO、CRO 與研究稽核重算並交付。詳細內容請至投資終端機查看週報。',
      briefHref,
    };
  }
  if (quantWeekly.brief === 'PARTIAL') {
    return {
      status: 'PARTIAL', alert, fresh: true,
      tone: alert === 'ALERT_UNVERIFIED' ? 'alert' : 'unverified',
      label: '每週研究週報 · 部分交付（缺件待核對）',
      detail: '本期週報基礎核對完成，但缺少跨週比較、基準或尾部風險項目' +
        (alert === 'ALERT_UNVERIFIED' ? '，且另有變化提醒' : '') + '。請至投資終端機查看週報。',
      briefHref,
    };
  }
  if (quantWeekly.brief === 'BLOCKED') {
    return {
      status: 'BLOCKED', alert, fresh: true, tone: 'blocked',
      label: '每週研究週報 · 受阻待核對（未交付）',
      detail: '本期估值或稽核核對未通過，週報未交付且標記為未核對。請至投資終端機檢查。',
      briefHref,
    };
  }
  return null;
}

const roleStages = {
  CIO: 'CIO 分析中',
  CRO: 'CIO → CRO · 風險檢查中',
  AUDITOR: 'CRO → 研究稽核 · 複核中',
  REPORTING: '研究稽核已完成 · 正在產出報告',
};

const cloudPhaseMeta = Object.freeze({
  CIO: Object.freeze({
    phase: 'CIO',
    role: team.find(r => r.actor === 'CIO') ?? null,
    handoff: null,
    head: 'LIVE · 雲端手動研究 · ' + roleStages.CIO,
    cue: '雲端研究 · 持倉分析中',
  }),
  CRO: Object.freeze({
    phase: 'CRO',
    role: team.find(r => r.actor === 'CRO') ?? null,
    handoff: Object.freeze({
      from: team.find(r => r.actor === 'CIO')?.member,
      to: team.find(r => r.actor === 'CRO')?.member,
    }),
    head: 'LIVE · 雲端手動研究 · ' + roleStages.CRO,
    cue: '雲端研究 · 風險檢查中',
  }),
  AUDITOR: Object.freeze({
    phase: 'AUDITOR',
    role: team.find(r => r.actor === 'AUDITOR') ?? null,
    handoff: Object.freeze({
      from: team.find(r => r.actor === 'CRO')?.member,
      to: team.find(r => r.actor === 'AUDITOR')?.member,
    }),
    head: 'LIVE · 雲端手動研究 · ' + roleStages.AUDITOR,
    cue: '雲端研究 · 獨立複核中',
  }),
  REPORTING: Object.freeze({
    phase: 'REPORTING',
    role: null,
    handoff: null,
    head: 'LIVE · 雲端手動研究 · ' + roleStages.REPORTING,
    cue: null,
  }),
});

export function cloudRoleVisual(frame) {
  if (!frame || (frame.department && frame.department.state !== 'UNKNOWN')) return null;
  const rows = frame.cloudTasks?.tasks;
  if (!Array.isArray(rows)) return null;
  const task = rows.find(t => t && (t.kind === 'HOLDINGS' || t.kind === 'DAILY') && t.status === 'RUNNING');
  if (!task || typeof task.phase !== 'string' || !Object.hasOwn(cloudPhaseMeta, task.phase)) return null;
  return cloudPhaseMeta[task.phase];
}

export function applyCloudPhaseCues(sample, scene, visual, replayPlaying = false) {
  if (replayPlaying || !visual?.role || !sample?.agents || !scene?.people) return;
  const id = visual.role.member.id;
  const person = scene.people[id];
  if (!person || sample.agents[id]?.department || person.discussion) return;
  person.active = true;
  person.marker = true;
  if (visual.cue) person.label = visual.cue;
}

export function cloudRoleLabel(view, actor) {
  if (!view.phase) return view.member;
  const order = ['CIO', 'CRO', 'AUDITOR', 'REPORTING'];
  if (actor === view.phase) return { CIO: '持倉分析中', CRO: '風險檢查中', AUDITOR: '獨立複核中' }[actor];
  return order.indexOf(actor) < order.indexOf(view.phase) ? '本次已完成' : '等待交接';
}

export function cloudTeamView(frame) {
  if (!frame.cloudMode || (frame.department && frame.department.state !== 'UNKNOWN')) return null;
  const rows = frame.cloudTasks?.tasks;
  if (!rows) return { live: false, head: '雲端手動研究未核對', member: '團隊狀態未知', tasks: null };
  const personal = rows.filter(t => t.kind === 'HOLDINGS' || t.kind === 'DAILY');
  const task = personal.find(t => t.status === 'RUNNING') ?? personal.find(t => t.status === 'QUEUED') ?? personal[0];
  if (!task) return { live: true, head: 'LIVE · 雲端手動研究待命（近期無私人研究紀錄）', member: '團隊待命', tasks: { tasks: [] } };
  const phase = task.status === 'RUNNING' ? task.phase : null;
  const label = phase ? roleStages[phase] : cloudTaskStates[task.status].label;
  const active = task.status === 'RUNNING' || task.status === 'QUEUED';
  return {
    live: true,
    phase,
    head: 'LIVE · 雲端手動研究 · ' + task.day + '（臺北）· ' + taskKindLabels[task.kind] + ' · ' + label,
    member: phase ? null : '團隊' + label.split('（')[0] + (active ? ' · 個人進度未提供' : ' · 最近任務'),
    tasks: { tasks: [task] },
  };
}

export function memberCloudResearchView(role, cloudTasks, cloudReviews = null, terminalHref = './index.html', quantWeekly = null) {
  const href = terminalHref === './index.html' ? terminalHref : './index.html';
  const scope = '唯讀投影自投資終端機研究狀態（不含私人金額、標的、門檻或報告正文）；詳細內容與操作均導向投資終端機。';
  const weekly = memberWeeklySummary(quantWeekly, href);
  const focusText = role?.focus ? '此角色負責：' + role.focus + '。' : '';
  if (!cloudTasks || !Array.isArray(cloudTasks.tasks)) {
    if (weekly?.fresh) {
      return {
        source: 'live',
        active: false,
        head: weekly.label,
        detail: weekly.detail + focusText,
        scope,
        href,
        reportHref: null,
        replayTaskId: null,
        weekly,
      };
    }
    return {
      source: 'unknown',
      active: false,
      head: '',
      detail: '',
      scope,
      href,
      reportHref: null,
      replayTaskId: null,
      weekly,
    };
  }
  const active = cloudTasks.tasks.find(row => row && (row.status === 'QUEUED' || row.status === 'RUNNING')) ?? null;
  const delivered = cloudTasks.tasks.find(row => row && (row.status === 'DELIVERED' || (row.status === 'PARTIAL' && row.kind === 'DAILY'))) ?? null;
  const latest = delivered ?? cloudTasks.tasks[0] ?? null;
  const reviewsByTask = reviewStateMap(cloudReviews);
  const reportHref = delivered ? reportJumpHref(href, delivered.request_id) : null;
  const replayTaskId = delivered && uuid4Re.test(delivered.request_id) ? delivered.request_id : null;

  if (active) {
    const kindLabel = taskKindLabels[active.kind] ?? active.kind;
    const stateLabel = cloudTaskStates[active.status]?.label ?? active.status;
    return {
      source: 'live',
      active: true,
      head: 'LIVE · 雲端手動研究進行中（' + kindLabel + ' · ' + stateLabel + '）',
      detail: '雲端研究由 CIO、CRO、研究稽核依序協作，交付後可於 1F 主管會議室查看研究協作回放。' + focusText,
      scope,
      href,
      reportHref,
      replayTaskId,
      weekly,
    };
  }

  if (delivered) {
    const kindLabel = taskKindLabels[delivered.kind] ?? delivered.kind;
    const stateLabel = cloudTaskStates[delivered.status]?.label ?? delivered.status;
    const reviewState = reviewsByTask.get(delivered.request_id) ?? null;
    const reviewLabel = reviewState ? cloudReviewMeta[reviewState].shortLabel : null;
    const riskStatus = (delivered.kind === 'HOLDINGS' || delivered.kind === 'DAILY') &&
      typeof delivered.risk_status === 'string' && Object.hasOwn(riskStates, delivered.risk_status)
      ? delivered.risk_status
      : null;
    const riskLabel = riskStatus ? '風險提醒 · ' + riskShortLabels[riskStatus] : null;
    const meta = ['請求 ' + delivered.request_id.slice(0, 8), stateLabel, reviewLabel, riskLabel].filter(Boolean).join(' · ');
    return {
      source: 'live',
      active: false,
      head: 'LIVE · 最近雲端研究已交付（' + kindLabel + ' · 臺北 ' + delivered.day + '）',
      detail: meta + '。' + focusText,
      scope,
      href,
      reportHref,
      replayTaskId,
      weekly,
    };
  }

  if (latest) {
    const kindLabel = taskKindLabels[latest.kind] ?? latest.kind;
    const stateLabel = cloudTaskStates[latest.status]?.label ?? latest.status;
    return {
      source: 'live',
      active: false,
      head: 'LIVE · 最近雲端研究未交付（' + kindLabel + ' · ' + stateLabel + '）',
      detail: '請求 ' + latest.request_id.slice(0, 8) + ' · 臺北 ' + latest.day + '。未交付任務不提供協作回放。' + focusText,
      scope,
      href,
      reportHref: null,
      replayTaskId: null,
      weekly,
    };
  }

  return {
    source: 'live',
    active: false,
    head: 'LIVE · 雲端手動研究待命（尚無紀錄）',
    detail: '請於投資終端機送出持倉分析、台股盤後分析或個人研究日報。' + focusText,
    scope,
    href,
    reportHref: null,
    replayTaskId: null,
    weekly,
  };
}

const engStateMeta = {
  RUNNING: { tone: 'running', badge: 'CI 執行中', head: 'LIVE · GitHub 工程與 CI 執行中', short: 'GitHub CI 執行中' },
  FAILED: { tone: 'alert', badge: 'CI 異常', head: 'LIVE · GitHub CI 檢出失敗項目', short: 'GitHub CI 異常' },
  PASS: { tone: 'ok', badge: 'CI 正常', head: 'LIVE · GitHub 工程與 CI 正常', short: 'GitHub CI 正常' },
  EMPTY: { tone: 'none', badge: '', head: 'LIVE · 尚無近期 CI 紀錄', short: '尚無近期 CI 紀錄' },
};
const prStateLabels = { open: '開啟中', merged: '已合併', closed: '已關閉' };
const runResultLabel = run => {
  if (run.status === 'in_progress') return { text: '執行中', tone: 'running' };
  if (run.status === 'queued') return { text: '排隊中', tone: 'running' };
  if (run.conclusion === 'success') return { text: '通過', tone: 'ok' };
  if (run.conclusion === 'failure' || run.conclusion === 'timed_out' || run.conclusion === 'action_required')
    return { text: '失敗', tone: 'alert' };
  if (run.conclusion === 'cancelled') return { text: '已取消', tone: 'muted' };
  return { text: '略過', tone: 'muted' };
};

export function engRoomView(eng) {
  const scope = '唯讀投影自公開 GitHub 儲存庫 uptonke/my-asset（不含私人程式碼、對話或金鑰）；HQ 維持離線（connect-src \'none\'），不執行推送或合併。';
  if (!eng || !Object.hasOwn(engStateMeta, eng.ciState)) {
    return {
      source: 'unknown',
      tone: 'none',
      badge: '',
      head: 'GitHub 工程與 CI 狀態 · 未連線',
      short: '未連線工程狀態',
      summary: '請透過「投資終端機 → HQ 研究總部」或「獨立登入雲端 HQ」開啟，即可同步公開儲存庫 PR 與 CI／資安檢查狀態。',
      prs: [],
      runs: [],
      scope,
      repoHref: 'https://github.com/uptonke/my-asset',
      actionsHref: 'https://github.com/uptonke/my-asset/actions',
      pullsHref: 'https://github.com/uptonke/my-asset/pulls',
    };
  }
  const meta = engStateMeta[eng.ciState];
  const latestPr = eng.prs[0];
  const summaryParts = [
    eng.openPrCount ? '開啟中 PR ' + eng.openPrCount + ' 件' : '目前無待合併 PR',
    latestPr ? '最新 #' + latestPr.number + '（' + prStateLabels[latestPr.state] + '）' : null,
    eng.auditState === 'RUNNING'
      ? '資安與驗證閘門執行中'
      : eng.auditState === 'FAILED'
        ? '資安與驗證閘門有失敗項'
        : eng.auditState === 'PASS'
          ? '資安與驗證閘門通過'
          : null,
  ].filter(Boolean);
  return {
    source: 'live',
    tone: meta.tone,
    badge: meta.badge,
    head: meta.head,
    short: meta.short,
    summary: summaryParts.join(' · '),
    prs: eng.prs.map(pr => ({
      number: pr.number,
      state: pr.state,
      stateLabel: prStateLabels[pr.state] ?? pr.state,
      title: pr.title,
      href: pr.href,
    })),
    runs: eng.runs.slice(0, 6).map(run => {
      const res = runResultLabel(run);
      return {
        id: run.id,
        name: run.name,
        branch: run.branch,
        audit: run.audit,
        resultLabel: res.text,
        tone: res.tone,
        href: run.href,
      };
    }),
    scope,
    repoHref: eng.repoHref,
    actionsHref: eng.actionsHref,
    pullsHref: eng.pullsHref,
  };
}

export function engMemberView(memberId, eng) {
  if (!eng || !Object.hasOwn(engStateMeta, eng.ciState)) return null;
  const scope = '唯讀投影自公開 GitHub 儲存庫 uptonke/my-asset，成員走動與模擬任務仍為模擬。';
  if (memberId === 13) {
    // Kai Wong — 軟體工程師（PR 與 CI 建置交付）
    const meta = engStateMeta[eng.ciState];
    const latestPr = eng.prs[0];
    const detail = [
      eng.openPrCount ? '開啟中 PR ' + eng.openPrCount + ' 件' : '目前無待合併 PR',
      latestPr ? '最近 #' + latestPr.number + ' ' + latestPr.title + '（' + prStateLabels[latestPr.state] + '）' : '尚無 PR 紀錄',
    ].join(' · ');
    return {
      source: 'live',
      tone: meta.tone,
      head: 'LIVE · 軟體工程 · ' + (meta.badge || meta.short),
      detail,
      href: latestPr ? latestPr.href : eng.pullsHref,
      linkLabel: latestPr ? '檢視 PR #' + latestPr.number : '檢視 GitHub PR',
      scope,
    };
  }
  if (memberId === 11) {
    // Elle Reed — 資安稽核員（資安、驗證與架構閘門）
    const auditMeta = engStateMeta[eng.auditState] ?? engStateMeta.EMPTY;
    const latestAudit = eng.auditRuns[0];
    const detail = latestAudit
      ? latestAudit.name + '（' + runResultLabel(latestAudit).text + ' · 分支 ' + latestAudit.branch + '），近期檢核 ' + eng.auditRuns.length + ' 項工作流程。'
      : '近期無資安或驗證閘門工作流程紀錄。';
    return {
      source: 'live',
      tone: auditMeta.tone,
      head: 'LIVE · 資安與驗證閘門 · ' + (eng.auditState === 'RUNNING' ? '檢查中' : eng.auditState === 'FAILED' ? '檢出失敗' : eng.auditState === 'PASS' ? '通過' : '待命'),
      detail,
      href: latestAudit ? latestAudit.href : eng.actionsHref,
      linkLabel: latestAudit ? '檢視 ' + latestAudit.name : '檢視 GitHub Actions',
      scope,
    };
  }
  return null;
}

export function applyEngPhaseCues(sample, scene, eng) {
  if (!eng || eng.ciState !== 'RUNNING' || !sample?.agents || !scene?.people) return;
  const kai = scene.people[13];
  if (kai && !sample.agents[13]?.department && !kai.discussion) {
    kai.active = true;
    kai.marker = true;
    kai.label = 'GitHub CI · 執行中';
  }
  if (eng.auditState === 'RUNNING') {
    const elle = scene.people[11];
    if (elle && !sample.agents[11]?.department && !elle.discussion) {
      elle.active = true;
      elle.marker = true;
      elle.label = '資安與驗證閘門 · 執行中';
    }
  }
}

export function macroCompassView(compass, terminalHref = './index.html') {
  const baseHref = typeof terminalHref === 'string' && terminalHref.trim() ? terminalHref.split('#')[0] : './index.html';
  const href = baseHref + '#macro';
  if (!compass || typeof compass !== 'object') {
    return {
      source: 'unknown',
      tone: 'idle',
      head: '每週景氣羅盤尚未核對',
      summary: '請由雲端 HQ 或投資終端機連線以讀取每週總經景氣狀態。',
      scope: '唯讀公開總經指標（Yahoo／FRED），不含個人組合數據或研究正文。',
      href,
    };
  }
  const stale = compass.status === 'STALE' || compass.fresh === false;
  const degraded = compass.status === 'DEGRADED';
  const alert = compass.regime === '系統性警戒' || compass.label === '系統性危機';
  const tone = alert ? 'alert' : (stale || degraded || compass.regime === '偏空防守') ? 'warn' : 'ok';
  const statusTag = stale ? '已過期' : degraded ? '來源部分缺件' : 'LIVE';
  const scoreText = Number.isFinite(compass.score) ? Number(compass.score).toFixed(2) : '—';
  return {
    source: stale ? 'stale' : 'live',
    tone,
    head: '每週景氣羅盤 · ' + statusTag + ' · ' + compass.regime,
    summary: '調整後分數 ' + scoreText + ' / 100（' + compass.label + '）· FRED ' + compass.fredStatus + ' · 基準日 ' + compass.asOf,
    scope: '每週一自動更新；僅投影公開總經燈號與新鮮度，完整 FRED 指標與深度分析請至投資終端機查看。',
    href,
  };
}

const opsOverallMeta = {
  OK: { tone: 'ok', head: '排程健康 · 運作正常', short: '排程正常' },
  RUNNING: { tone: 'running', head: '排程健康 · 執行中', short: '排程執行中' },
  OVERDUE: { tone: 'warn', head: '排程健康 · 有逾時項', short: '排程逾時' },
  FAILED: { tone: 'alert', head: '排程健康 · 有失敗項', short: '排程失敗' },
  EMPTY: { tone: 'none', head: '排程健康 · 近期無紀錄', short: '近期無紀錄' },
};
const opsHealthMeta = {
  OK: { label: '正常', tone: 'ok' },
  RUNNING: { label: '執行中', tone: 'running' },
  FAILED: { label: '失敗', tone: 'alert' },
  OVERDUE: { label: '逾時', tone: 'warn' },
  MISSING: { label: '待觀察', tone: 'muted' },
};
function formatTaipeiShort(msOrIso) {
  const ms = typeof msOrIso === 'number' ? msOrIso : Date.parse(msOrIso);
  if (!Number.isFinite(ms)) return '—';
  return new Date(ms).toLocaleString('zh-TW', {
    timeZone: 'Asia/Taipei',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

export function opsRoomView(ops) {
  const scope = '唯讀投影自公開 GitHub Actions（uptonke/my-asset）最近 100 筆 main 分支紀錄，監控 13 條啟用中每日／每週排程；不含私人報告或金鑰。';
  if (!ops || !Object.hasOwn(opsOverallMeta, ops.overallState)) {
    return {
      source: 'unknown',
      tone: 'none',
      head: '全站排程健康看板 · 未連線',
      short: '排程未連線',
      summary: '請透過「投資終端機 → HQ 研究總部」或「獨立登入雲端 HQ」開啟，即可即時查看 13 條啟用中排程（每日 7 條、每週 6 條）的執行健康度。',
      items: [],
      actionsHref: 'https://github.com/uptonke/my-asset/actions',
      scope,
    };
  }
  const meta = opsOverallMeta[ops.overallState];
  const c = ops.counts;
  const parts = [
    '正常 ' + c.ok + '／' + c.total,
    c.running ? '執行中 ' + c.running : null,
    c.failed ? '失敗 ' + c.failed : null,
    c.overdue ? '逾時 ' + c.overdue : null,
    c.missing ? '百筆外 ' + c.missing : null,
  ].filter(Boolean);
  return {
    source: 'live',
    tone: meta.tone,
    head: 'LIVE · ' + meta.head,
    short: meta.short,
    summary: parts.join(' · '),
    items: ops.items.map(item => {
      const hm = opsHealthMeta[item.health] ?? opsHealthMeta.MISSING;
      return {
        name: item.name,
        label: item.label,
        cadence: item.cadence,
        schedule: item.schedule,
        health: item.health,
        healthLabel: hm.label,
        tone: hm.tone,
        timeText: item.at ? formatTaipeiShort(item.at) : '未在近 100 筆',
        href: item.href,
      };
    }),
    actionsHref: ops.actionsHref,
    scope,
  };
}

export function opsMemberView(ops) {
  if (!ops || !Object.hasOwn(opsOverallMeta, ops.overallState)) return null;
  const meta = opsOverallMeta[ops.overallState];
  const c = ops.counts;
  const failedItem = ops.items.find(item => item.health === 'FAILED');
  const overdueItem = ops.items.find(item => item.health === 'OVERDUE');
  const focus = failedItem ?? overdueItem ?? ops.items.find(item => item.health === 'RUNNING') ?? null;
  const detail = [
    '已監控 13 條排程：正常 ' + c.ok + ' 項',
    c.failed ? '失敗 ' + c.failed + ' 項（' + failedItem.label + '）' : null,
    c.overdue ? '逾時 ' + c.overdue + ' 項（' + overdueItem.label + '）' : null,
    c.running ? '執行中 ' + c.running + ' 項' : null,
  ].filter(Boolean).join(' · ');
  return {
    source: 'live',
    tone: meta.tone,
    head: 'LIVE · 排程營運協調 · ' + meta.short,
    detail,
    href: focus ? focus.href : ops.actionsHref,
    linkLabel: focus ? '檢視 ' + focus.label : '檢視 GitHub Actions 排程',
    scope: '唯讀投影自公開 GitHub Actions 排程狀態，不含私人持倉、交易或報告內容；成員走動仍為模擬。',
  };
}

const croTelLabels = { PASS: '通過', UNCHANGED: '無變動', BLOCKED: '受阻', FAILED: '失敗' };
const croObsLabels = {
  BASELINE_ONLY: '僅基準線',
  OBSERVED: '已觀察',
  NEW_LEDGER_OBSERVATION: '發現新帳本觀察',
  NO_CHANGE: '無變更',
  UNAVAILABLE: '資料不可用',
};
const croResLabels = {
  NOT_REQUESTED: '未送 AI 研判',
  READY: '待研判',
  CALLING: 'AI 研判中',
  PASS: '已研判通過',
  UNCONFIRMED: '未確認',
  SKIPPED: '略過',
  BLOCKED: '受阻',
};

export function croResearchView(cro, terminalHref = './index.html') {
  const baseHref = typeof terminalHref === 'string' && terminalHref.trim() ? terminalHref.split('#')[0] : './index.html';
  const href = baseHref + '#risk';
  const scope = '僅同步唯讀狀態、時間戳與件數（不含標的、價位、張數、候選清單或研究正文）；詳細交易觀察與反事實分析請至投資終端機查看。';
  if (!cro || typeof cro !== 'object') {
    return {
      source: 'unknown',
      tone: 'idle',
      head: 'CRO 交易觀察與反事實研究 · 尚未核對',
      summary: '請由雲端 HQ 或投資終端機連線以讀取每日 CRO 交易觀察／研究與每週反事實研究狀態。',
      metrics: [],
      scope,
      href,
    };
  }
  const stale = cro.status === 'STALE' || cro.fresh === false;
  const attention = cro.status === 'ATTENTION';
  const empty = cro.status === 'EMPTY';
  const tone = attention ? 'alert' : stale ? 'warn' : empty ? 'idle' : 'ok';
  const tag = attention ? '需留意' : stale ? '遙測過期' : empty ? '尚無紀錄' : 'LIVE';
  const telText = cro.tradeTelemetryStatus ? (croTelLabels[cro.tradeTelemetryStatus] ?? cro.tradeTelemetryStatus) : '尚無';
  const obsText = cro.observationStatus ? (croObsLabels[cro.observationStatus] ?? cro.observationStatus) : '尚無';
  const resText = cro.researchStatus ? (croResLabels[cro.researchStatus] ?? cro.researchStatus) : '尚無';
  return {
    source: empty ? 'empty' : stale ? 'stale' : 'live',
    tone,
    head: 'CRO 交易觀察與反事實研究 · ' + tag,
    summary: '交易遙測 ' + telText + ' · 交易觀察 ' + obsText + ' · 反事實已登記 ' + cro.counterfactualRegistered + '／已發布 ' + cro.counterfactualPublished + ' 件',
    metrics: [
      { label: '每日交易遙測（23:15）', value: telText + (cro.tradeTelemetryAt ? ' · ' + formatTaipeiShort(cro.tradeTelemetryAt) : '') },
      { label: '交易觀察／決策研究', value: obsText + '／' + resText + '（累計 ' + cro.researchCount + ' 筆）' },
      { label: '每週反事實研究（週日 10:30）', value: '登記 ' + cro.counterfactualRegistered + ' 件 · 已發布 ' + cro.counterfactualPublished + ' 件' + (cro.counterfactualLatestAt ? ' · ' + formatTaipeiShort(cro.counterfactualLatestAt) : '') },
    ],
    scope,
    href,
  };
}

const shadowRunLabels = {
  READY: '待呼叫',
  CALLING: '執行中',
  PASS: '已通過',
  FAIL: '失敗',
  UNCONFIRMED: '未確認',
};

export function shadowResearchView(shadow, terminalHref = './index.html') {
  const baseHref = typeof terminalHref === 'string' && terminalHref.trim() ? terminalHref.split('#')[0] : './index.html';
  const href = baseHref + '#agent';
  const scope = '僅同步獨立 AI 影子研究的唯讀遙測狀態、基準日與預登記／事後驗證件數（不含模型選擇、標的、權重或正文）；詳細稽核資料請至投資終端機查看。';
  if (!shadow || typeof shadow !== 'object') {
    return {
      source: 'unknown',
      tone: 'idle',
      head: 'AI 影子研究與樣本外稽核 · 尚未核對',
      summary: '請由雲端 HQ 或投資終端機連線以讀取每週獨立 AI 影子研究遙測與預登記／結果驗證狀態。',
      metrics: [],
      scope,
      href,
    };
  }
  const stale = shadow.status === 'STALE' || shadow.fresh === false;
  const attention = shadow.status === 'ATTENTION';
  const empty = shadow.status === 'EMPTY';
  const tone = attention ? 'alert' : stale ? 'warn' : empty ? 'idle' : 'ok';
  const tag = attention ? '需留意' : stale ? '遙測過期' : empty ? '尚無紀錄' : 'LIVE';
  const telText = shadow.telemetryStatus ? (croTelLabels[shadow.telemetryStatus] ?? shadow.telemetryStatus) : '尚無';
  const runText = shadow.runStatus ? (shadowRunLabels[shadow.runStatus] ?? shadow.runStatus) : '尚無';
  return {
    source: empty ? 'empty' : stale ? 'stale' : 'live',
    tone,
    head: 'AI 影子研究與樣本外稽核 · ' + tag,
    summary: '影子遙測 ' + telText + ' · 最新樣本 ' + runText + ' · 預登記 ' + shadow.registeredCount + '／已驗證 ' + shadow.outcomeCount + ' 件',
    metrics: [
      { label: '每週影子遙測（週六／日）', value: telText + (shadow.telemetryAt ? ' · ' + formatTaipeiShort(shadow.telemetryAt) : '') },
      { label: '獨立 Shadow Run（v1.8.3）', value: runText + (shadow.runNavDate ? ' · 基準日 ' + shadow.runNavDate : '') + '（累計 ' + shadow.runCount + ' 次）' },
      { label: '樣本外預登記與事後驗證（v1.8.7）', value: '登記 ' + shadow.registeredCount + ' 件 · 已發布 ' + shadow.outcomeCount + ' 件' + (shadow.outcomeLatestAt ? ' · ' + formatTaipeiShort(shadow.outcomeLatestAt) : '') },
    ],
    scope,
    href,
  };
}

export function isRealFirstMode(frame, showSimTasks = false) {
  if (showSimTasks === true) return false;
  if (!frame || typeof frame !== 'object') return false;
  return Boolean(
    frame.cloudTasks ||
    frame.cloudReviews ||
    frame.cloudWeekly ||
    frame.engStatus ||
    frame.macroCompass ||
    frame.opsStatus ||
    frame.croStatus ||
    frame.shadowStatus ||
    frame.quant ||
    frame.quantWeekly ||
    frame.cloudMonitor?.live ||
    frame.morningLive ||
    (frame.department && frame.department.state !== 'UNKNOWN')
  );
}

export function realPendingCounts(frame) {
  if (!frame || typeof frame !== 'object') return { pending: 0, blocked: 0 };
  const cloudReview = cloudReviewView(frame.cloudTasks, frame.cloudReviews, './index.html');
  const pending = (cloudReview?.counts?.awaiting ?? 0) + (frame.department?.inbox === 'AWAITING_REVIEW' ? 1 : 0);
  const blocked = (frame.department?.inbox === 'BLOCKED' ? 1 : 0)
    + (frame.engStatus?.ciState === 'FAILED' ? 1 : 0)
    + (frame.opsStatus?.overallState === 'FAILED' ? 1 : 0)
    + (frame.croStatus?.status === 'ATTENTION' ? 1 : 0)
    + (frame.shadowStatus?.status === 'ATTENTION' ? 1 : 0);
  return { pending, blocked };
}

export function realMemberStatus(agent, frame) {
  if (!agent) return { text: '待命中', live: false, tone: 'idle' };
  if (agent.monitor) {
    return {
      text: agent.monitor.label || '狀態未知',
      live: Boolean(agent.monitor.live),
      tone: agent.monitor.live ? 'ok' : 'idle',
    };
  }
  if (agent.department) {
    const active = agent.department === 'active';
    return {
      text: active ? '本機研究執行中' : '本機研究待命',
      live: active,
      tone: active ? 'running' : 'idle',
    };
  }
  const cloudVisual = cloudRoleVisual(frame);
  if (cloudVisual?.role?.member.id === agent.id && cloudVisual.cue) {
    return { text: cloudVisual.cue, live: true, tone: 'running' };
  }
  const role = team.find(r => r.member.id === agent.id);
  if (role) {
    const cr = memberCloudResearchView(role, frame?.cloudTasks, frame?.cloudReviews, './index.html', frame?.quantWeekly ?? frame?.cloudWeekly);
    if (agent.id === 12 && frame?.shadowStatus?.status === 'ATTENTION') {
      return { text: '影子研究異常', live: true, tone: 'alert' };
    }
    if (cr.source === 'live') {
      if (cr.active) return { text: '雲端研究進行中', live: true, tone: 'running' };
      if (/受阻/.test(cr.head)) return { text: '雲端受阻', live: true, tone: 'alert' };
      if (/待審閱/.test(cr.head)) return { text: '雲端待審閱', live: true, tone: 'warn' };
      if (/已交付/.test(cr.head)) return { text: '雲端已交付', live: true, tone: 'ok' };
      if (cr.weekly?.fresh) return { text: '週報已交付', live: true, tone: 'ok' };
    }
    if (agent.id === 12 && frame?.shadowStatus) {
      const st = frame.shadowStatus.status;
      if (st === 'STALE' || frame.shadowStatus.fresh === false) return { text: '影子遙測過期', live: true, tone: 'warn' };
      if (st === 'LIVE') return { text: '影子稽核正常', live: true, tone: 'ok' };
      if (st === 'EMPTY') return { text: '影子尚無紀錄', live: false, tone: 'idle' };
    }
    return { text: '待命中', live: false, tone: 'idle' };
  }
  if (agent.id === 13 && frame?.engStatus) {
    const st = frame.engStatus.ciState;
    if (st === 'RUNNING') return { text: 'CI 執行中', live: true, tone: 'running' };
    if (st === 'FAILED') return { text: 'CI 異常', live: true, tone: 'alert' };
    if (st === 'PASS') return { text: 'CI 正常', live: true, tone: 'ok' };
  }
  if (agent.id === 11 && frame?.engStatus) {
    const st = frame.engStatus.auditState;
    if (st === 'RUNNING') return { text: '驗證執行中', live: true, tone: 'running' };
    if (st === 'FAILED') return { text: '驗證異常', live: true, tone: 'alert' };
    if (st === 'PASS') return { text: '驗證通過', live: true, tone: 'ok' };
  }
  if (agent.id === 15 && frame?.opsStatus) {
    const st = frame.opsStatus.overallState;
    const c = frame.opsStatus.counts;
    if (st === 'FAILED') return { text: '排程異常 ' + c.failed + ' 項', live: true, tone: 'alert' };
    if (st === 'RUNNING') return { text: '排程執行中', live: true, tone: 'running' };
    if (st === 'OVERDUE') return { text: '排程逾時 ' + c.overdue + ' 項', live: true, tone: 'warn' };
    if (st === 'OK') return { text: '排程正常 ' + c.ok + '/' + c.total, live: true, tone: 'ok' };
  }
  if (agent.id === 7 && frame?.croStatus) {
    const st = frame.croStatus.status;
    if (st === 'ATTENTION') return { text: 'CRO 研究異常', live: true, tone: 'alert' };
    if (st === 'STALE' || frame.croStatus.fresh === false) return { text: 'CRO 遙測過期', live: true, tone: 'warn' };
    if (st === 'LIVE') return { text: 'CRO 觀察正常', live: true, tone: 'ok' };
    if (st === 'EMPTY') return { text: 'CRO 尚無紀錄', live: false, tone: 'idle' };
  }
  if (agent.id === 0) {
    const counts = realPendingCounts(frame);
    if (counts.pending > 0) return { text: '有待審閱研究', live: true, tone: 'warn' };
    return { text: '待命中', live: false, tone: 'idle' };
  }
  if ((agent.id === 8 || agent.id === 9) && quantView(frame).source === 'live') {
    return { text: '量化連線中', live: true, tone: 'ok' };
  }
  if (agent.id === 10) {
    if (frame?.macroCompass) {
      const mv = macroCompassView(frame.macroCompass);
      if (mv.tone === 'alert') return { text: '景氣系統性警戒', live: true, tone: 'alert' };
      if (mv.source === 'stale') return { text: '景氣羅盤過期', live: true, tone: 'warn' };
      if (mv.tone === 'warn') return { text: '景氣 · ' + frame.macroCompass.regime, live: true, tone: 'warn' };
      return { text: frame.morningLive ? '晨報＋景氣連線中' : '景氣 · ' + frame.macroCompass.regime, live: true, tone: 'ok' };
    }
    if (frame?.morningLive) return { text: '晨報已連線', live: true, tone: 'ok' };
  }
  return { text: '待命中', live: false, tone: 'idle' };
}

export function memberMatchesStatus(agent, frame, realFirst, statusFilter) {
  if (!statusFilter || statusFilter === 'ALL' || statusFilter === '全部狀態') return true;
  if (!agent) return false;
  if (!realFirst) {
    return statusFilter === (agent.monitor ? agent.monitor.label : agent.state);
  }
  const rs = realMemberStatus(agent, frame);
  if (statusFilter === rs.text) return true;
  if (statusFilter === 'Idle' || statusFilter === '待命中' || statusFilter === '真實待命') {
    return !rs.live && rs.tone === 'idle' && rs.text !== '狀態未知';
  }
  if (statusFilter === 'Working' || statusFilter === '真實執行中') {
    return rs.live && rs.tone === 'running';
  }
  if (statusFilter === 'Awaiting approval') {
    return rs.live && rs.tone === 'warn';
  }
  if (statusFilter === 'Blocked') {
    return rs.live && rs.tone === 'alert';
  }
  if (statusFilter === 'Completed') {
    return rs.live && rs.tone === 'ok';
  }
  return false;
}
