const REPO_HTML = 'https://github.com/uptonke/my-asset';
const engKeyRe = /^eng-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const prStates = new Set(['open', 'merged', 'closed']);
const runStatuses = new Set(['queued', 'in_progress', 'completed']);
const runConclusions = new Set(['success', 'failure', 'cancelled', 'skipped', 'neutral', 'timed_out', 'action_required']);
const failConclusions = new Set(['failure', 'timed_out', 'action_required']);
const auditWorkflowRe = /audit|security|gate|safety|governance|validate|baseline/i;
const TTL_MS = 300000;
const POLL_MS = 240000;

export function engStatusSummary(data, now = Date.now()) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return null;
  if (Object.keys(data).sort().join() !== 'prs,runs,sent,version' || data.version !== 'AOS_ENG_STATUS_V1') return null;
  if (!Number.isSafeInteger(data.sent) || data.sent <= 0 || data.sent > now || now - data.sent > TTL_MS) return null;
  if (!Array.isArray(data.prs) || data.prs.length > 5 || !Array.isArray(data.runs) || data.runs.length > 10) return null;

  const prs = [];
  const seenPrs = new Set();
  for (const row of data.prs) {
    if (!row || typeof row !== 'object' || Array.isArray(row)) return null;
    if (Object.keys(row).sort().join() !== 'at,number,state,title') return null;
    if (!Number.isSafeInteger(row.number) || row.number <= 0 || seenPrs.has(row.number) ||
        !prStates.has(row.state) || typeof row.title !== 'string' || !row.title.trim() || row.title.length > 120 ||
        !Number.isSafeInteger(row.at) || row.at <= 0) return null;
    seenPrs.add(row.number);
    prs.push(Object.freeze({
      number: row.number,
      state: row.state,
      title: row.title,
      at: row.at,
      href: REPO_HTML + '/pull/' + row.number,
    }));
  }

  const runs = [];
  const seenRuns = new Set();
  for (const row of data.runs) {
    if (!row || typeof row !== 'object' || Array.isArray(row)) return null;
    if (Object.keys(row).sort().join() !== 'at,branch,conclusion,id,name,status') return null;
    if (!Number.isSafeInteger(row.id) || row.id <= 0 || seenRuns.has(row.id) ||
        typeof row.name !== 'string' || !row.name.trim() || row.name.length > 80 ||
        typeof row.branch !== 'string' || !row.branch.trim() || row.branch.length > 80 ||
        !runStatuses.has(row.status) ||
        (row.conclusion !== null && !runConclusions.has(row.conclusion)) ||
        !Number.isSafeInteger(row.at) || row.at <= 0) return null;
    seenRuns.add(row.id);
    runs.push(Object.freeze({
      id: row.id,
      name: row.name,
      branch: row.branch,
      status: row.status,
      conclusion: row.conclusion,
      at: row.at,
      audit: auditWorkflowRe.test(row.name),
      href: REPO_HTML + '/actions/runs/' + row.id,
    }));
  }

  const latestByWorkflow = [];
  const seenWorkflows = new Set();
  for (const run of runs) {
    if (seenWorkflows.has(run.name)) continue;
    seenWorkflows.add(run.name);
    latestByWorkflow.push(run);
  }

  const runningRuns = latestByWorkflow.filter(r => r.status === 'in_progress' || r.status === 'queued');
  const failedRuns = latestByWorkflow.filter(r => r.status === 'completed' && failConclusions.has(r.conclusion));
  const auditRuns = latestByWorkflow.filter(r => r.audit);
  const ciState = runningRuns.length ? 'RUNNING' : failedRuns.length ? 'FAILED' : latestByWorkflow.length ? 'PASS' : 'EMPTY';
  const auditState = auditRuns.some(r => r.status === 'in_progress' || r.status === 'queued')
    ? 'RUNNING'
    : auditRuns.some(r => r.status === 'completed' && failConclusions.has(r.conclusion))
      ? 'FAILED'
      : auditRuns.length
        ? 'PASS'
        : 'EMPTY';

  return Object.freeze({
    sent: data.sent,
    ciState,
    auditState,
    openPrCount: prs.filter(p => p.state === 'open').length,
    prs: Object.freeze(prs),
    runs: Object.freeze(latestByWorkflow),
    auditRuns: Object.freeze(auditRuns),
    repoHref: REPO_HTML,
    actionsHref: REPO_HTML + '/actions',
    pullsHref: REPO_HTML + '/pulls',
  });
}

export function connectEngStatus(update, initialKey = null) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!engKeyRe.test(key)) return false;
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
    const summary = engStatusSummary(data, now);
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
