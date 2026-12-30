const REPO_API = 'https://api.github.com/repos/uptonke/my-asset';
const PULLS_URL = REPO_API + '/pulls?state=all&sort=updated&direction=desc&per_page=5';
const RUNS_URL = REPO_API + '/actions/runs?per_page=10';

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

export async function readEngStatus(fetchImpl = fetch) {
  try {
    const init = {
      headers: { Accept: 'application/vnd.github+json' },
      cache: 'no-store',
      ...(typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function'
        ? { signal: AbortSignal.timeout(10000) }
        : {}),
    };
    const [prRes, runRes] = await Promise.all([fetchImpl(PULLS_URL, init), fetchImpl(RUNS_URL, init)]);
    if (!prRes?.ok || !runRes?.ok) return null;
    const [rawPrs, rawRunsObj] = await Promise.all([prRes.json(), runRes.json()]);
    if (!Array.isArray(rawPrs) || !rawRunsObj || !Array.isArray(rawRunsObj.workflow_runs)) return null;

    const prs = [];
    for (const row of rawPrs.slice(0, 5)) {
      const number = row?.number;
      const title = cleanText(row?.title, 120);
      const at = parseMs(row?.updated_at ?? row?.merged_at);
      const state = row?.merged_at ? 'merged' : row?.state === 'open' ? 'open' : row?.state === 'closed' ? 'closed' : null;
      if (!Number.isSafeInteger(number) || number <= 0 || !title || !at || !state) continue;
      prs.push({ number, state, title, at });
    }

    const runs = [];
    for (const row of rawRunsObj.workflow_runs.slice(0, 10)) {
      const id = row?.id;
      const name = cleanText(row?.name, 80);
      const branch = cleanText(row?.head_branch, 80) || 'main';
      const status = typeof row?.status === 'string' && runStatuses.has(row.status) ? row.status : null;
      const rawConclusion = row?.conclusion ?? null;
      const conclusion = rawConclusion === null ? null : (runConclusions.has(rawConclusion) ? rawConclusion : null);
      const at = parseMs(row?.updated_at ?? row?.created_at);
      if (!Number.isSafeInteger(id) || id <= 0 || !name || !status || !at) continue;
      runs.push({ id, name, status, conclusion, branch, at });
    }

    return {
      version: 'AOS_ENG_STATUS_V1',
      sent: Date.now(),
      prs,
      runs,
    };
  } catch {
    return null;
  }
}
