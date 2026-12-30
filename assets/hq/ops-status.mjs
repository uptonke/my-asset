const REPO_HTML = 'https://github.com/uptonke/my-asset';
const opsKeyRe = /^ops-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const runStatuses = new Set(['queued', 'in_progress', 'completed']);
const runConclusions = new Set(['success', 'failure', 'cancelled', 'skipped', 'neutral', 'timed_out', 'action_required']);
const failConclusions = new Set(['failure', 'timed_out', 'action_required']);
const TTL_MS = 900000;
const POLL_MS = 720000;

export const OPS_CATALOG = Object.freeze([
  Object.freeze({ name: 'Daily Quant Pipeline', file: 'daily_update.yml', label: '每日量化管線', cadence: 'daily', schedule: '週二～六 08:30', maxAgeHours: 84 }),
  Object.freeze({ name: 'AOS Taiwan close delivery', file: 'aos-tw-close-daily.yml', label: '台股盤後交付', cadence: 'daily', schedule: '每日 16:30／18:00', maxAgeHours: 36 }),
  Object.freeze({ name: 'AOS private daily research', file: 'aos-cloud-daily.yml', label: '雲端個人日報', cadence: 'daily', schedule: '每日 17:05／18:35', maxAgeHours: 36 }),
  Object.freeze({ name: 'Update Stock Quant Meta', file: 'update_stock_meta.yml.yml', label: '個股量化資料', cadence: 'daily', schedule: '週一～五 18:40', maxAgeHours: 84 }),
  Object.freeze({ name: 'Update Portfolio Holdings', file: 'update_holdings.yml.yml', label: '持倉與尾端風險', cadence: 'daily', schedule: '週二～六 21:30', maxAgeHours: 84 }),
  Object.freeze({ name: 'CRO Trade Observation Research', file: 'cro-trade-observation-v185.yml', label: 'CRO 交易觀察', cadence: 'daily', schedule: '每日 23:15', maxAgeHours: 36 }),
  Object.freeze({ name: 'CRO Trade Decision Research', file: 'cro-trade-research-v1856.yml', label: 'CRO 交易決策研究', cadence: 'daily', schedule: '每日 23:15 串接', maxAgeHours: 36 }),
  Object.freeze({ name: 'Capture Private NAV', file: 'capture-private-nav.yml', label: '私人 NAV 快照', cadence: 'weekly', schedule: '週六 10:15', maxAgeHours: 192 }),
  Object.freeze({ name: 'Update Private Performance Attribution', file: 'update-private-performance-attribution.yml', label: '私人績效歸因', cadence: 'weekly', schedule: '週日 08:30', maxAgeHours: 192 }),
  Object.freeze({ name: 'Private Counterfactual Research', file: 'private-counterfactual-research.yml', label: '反事實研究', cadence: 'weekly', schedule: '週日 10:30', maxAgeHours: 192 }),
  Object.freeze({ name: 'Private AI Shadow Research', file: 'private-agent-shadow-research.yml', label: 'AI 影子研究', cadence: 'weekly', schedule: '週日 11:15', maxAgeHours: 192 }),
  Object.freeze({ name: 'Off-site Data Backup', file: 'weekly_backup.yml.yml', label: '異地資料備份', cadence: 'weekly', schedule: '週日 12:00', maxAgeHours: 192 }),
  Object.freeze({ name: 'Weekly Macro Pipeline', file: 'weekly_macro_update.yml.yml', label: '每週景氣羅盤', cadence: 'weekly', schedule: '週一 00:30', maxAgeHours: 192 }),
]);

const catalogMap = new Map(OPS_CATALOG.map(item => [item.name, item]));

export function opsStatusSummary(data, now = Date.now()) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return null;
  if (Object.keys(data).sort().join() !== 'schedules,sent,version' || data.version !== 'AOS_OPS_STATUS_V1') return null;
  if (!Number.isSafeInteger(data.sent) || data.sent <= 0 || data.sent > now || now - data.sent > TTL_MS) return null;
  if (!Array.isArray(data.schedules) || data.schedules.length > OPS_CATALOG.length) return null;

  const byName = new Map();
  const seenIds = new Set();
  for (const row of data.schedules) {
    if (!row || typeof row !== 'object' || Array.isArray(row)) return null;
    if (Object.keys(row).sort().join() !== 'at,conclusion,id,name,status') return null;
    if (!Number.isSafeInteger(row.id) || row.id <= 0 || seenIds.has(row.id)) return null;
    if (typeof row.name !== 'string' || !catalogMap.has(row.name) || byName.has(row.name)) return null;
    if (!runStatuses.has(row.status)) return null;
    if (row.conclusion !== null && !runConclusions.has(row.conclusion)) return null;
    if (!Number.isSafeInteger(row.at) || row.at <= 0) return null;
    seenIds.add(row.id);
    byName.set(row.name, row);
  }

  let ok = 0, running = 0, failed = 0, overdue = 0, missing = 0;
  const items = OPS_CATALOG.map(entry => {
    const run = byName.get(entry.name) ?? null;
    let health;
    if (!run) {
      health = 'MISSING';
      missing++;
    } else if (run.status === 'in_progress' || run.status === 'queued') {
      health = 'RUNNING';
      running++;
    } else if (failConclusions.has(run.conclusion)) {
      health = 'FAILED';
      failed++;
    } else if (run.conclusion === 'cancelled' || now - run.at > entry.maxAgeHours * 3600000) {
      health = 'OVERDUE';
      overdue++;
    } else {
      health = 'OK';
      ok++;
    }
    return Object.freeze({
      name: entry.name,
      label: entry.label,
      cadence: entry.cadence,
      schedule: entry.schedule,
      health,
      id: run?.id ?? null,
      status: run?.status ?? null,
      conclusion: run?.conclusion ?? null,
      at: run?.at ?? null,
      href: run ? REPO_HTML + '/actions/runs/' + run.id : REPO_HTML + '/actions/workflows/' + entry.file,
    });
  });

  const overallState = failed > 0
    ? 'FAILED'
    : running > 0
      ? 'RUNNING'
      : overdue > 0
        ? 'OVERDUE'
        : ok > 0
          ? 'OK'
          : 'EMPTY';

  return Object.freeze({
    sent: data.sent,
    overallState,
    counts: Object.freeze({ total: OPS_CATALOG.length, ok, running, failed, overdue, missing }),
    items: Object.freeze(items),
    actionsHref: REPO_HTML + '/actions',
  });
}

export function connectOpsStatus(update, initialKey = null) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!opsKeyRe.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let active = true;
  let last = 0;
  let expiry;
  const poll = setInterval(() => {
    if (active) channel.postMessage('READ');
  }, POLL_MS);
  function stop() {
    if (!active) return;
    active = false;
    clearInterval(poll);
    clearTimeout(expiry);
    channel.close();
    update(null);
    window.removeEventListener('pagehide', stop);
  }
  channel.onmessage = ({ data }) => {
    if (!active) return;
    const now = Date.now();
    const summary = opsStatusSummary(data, now);
    if (!summary || summary.sent <= last) return stop();
    last = summary.sent;
    clearTimeout(expiry);
    expiry = setTimeout(stop, Math.max(1, last + TTL_MS + 1 - Date.now()));
    update(summary);
  };
  expiry = setTimeout(stop, 20000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
