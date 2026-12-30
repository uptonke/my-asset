const REPO_API = 'https://api.github.com/repos/uptonke/my-asset';
const OPS_RUNS_URLS = Object.freeze([
  REPO_API + '/actions/runs?branch=main&event=schedule&per_page=100',
  REPO_API + '/actions/runs?branch=main&event=workflow_dispatch&per_page=50',
  REPO_API + '/actions/runs?branch=main&event=workflow_run&per_page=50',
]);

export const OPS_SCHEDULE_CATALOG = Object.freeze([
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

const catalogNames = new Set(OPS_SCHEDULE_CATALOG.map(item => item.name));
const runStatuses = new Set(['queued', 'in_progress', 'completed']);
const runConclusions = new Set(['success', 'failure', 'cancelled', 'skipped', 'neutral', 'timed_out', 'action_required']);

function cleanText(value, max) {
  if (typeof value !== 'string') return '';
  return value.replace(/[\r\n\t]+/g, ' ').trim().slice(0, max);
}

function parseMs(value) {
  const ms = typeof value === 'string' ? Date.parse(value) : NaN;
  return Number.isSafeInteger(ms) && ms > 0 ? ms : null;
}

export async function readOpsStatus(fetchImpl = fetch) {
  try {
    const init = {
      headers: { Accept: 'application/vnd.github+json' },
      cache: 'no-store',
      ...(typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function'
        ? { signal: AbortSignal.timeout(10000) }
        : {}),
    };
    const responses = await Promise.all(OPS_RUNS_URLS.map(url => fetchImpl(url, init)));
    if (responses.some(res => !res?.ok)) return null;
    const bodies = await Promise.all(responses.map(res => res.json()));
    if (bodies.some(obj => !obj || !Array.isArray(obj.workflow_runs))) return null;

    const latestByName = new Map();
    const skippedFallback = new Map();
    for (const rawObj of bodies) {
      for (const row of rawObj.workflow_runs.slice(0, 100)) {
        const name = cleanText(row?.name, 80);
        if (!catalogNames.has(name)) continue;
        if (row?.event === 'pull_request') continue;
        const branch = cleanText(row?.head_branch, 80);
        if (branch && branch !== 'main') continue;
        const id = row?.id;
        const status = typeof row?.status === 'string' && runStatuses.has(row.status) ? row.status : null;
        const rawConclusion = row?.conclusion ?? null;
        const conclusion = rawConclusion === null ? null : (runConclusions.has(rawConclusion) ? rawConclusion : null);
        const at = parseMs(row?.updated_at ?? row?.created_at);
        if (!Number.isSafeInteger(id) || id <= 0 || !status || !at) continue;
        const projected = { id, name, status, conclusion, at };
        if (status === 'completed' && conclusion === 'skipped') {
          const prevSkip = skippedFallback.get(name);
          if (!prevSkip || at > prevSkip.at) skippedFallback.set(name, projected);
          continue;
        }
        const prev = latestByName.get(name);
        if (!prev || at > prev.at) latestByName.set(name, projected);
      }
    }

    const schedules = [];
    for (const item of OPS_SCHEDULE_CATALOG) {
      const picked = latestByName.get(item.name) ?? skippedFallback.get(item.name);
      if (picked) schedules.push(picked);
    }

    return {
      version: 'AOS_OPS_STATUS_V1',
      sent: Date.now(),
      schedules,
    };
  } catch {
    return null;
  }
}
