const taipeiDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });
const uuid4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const kinds = new Set(['HOLDINGS', 'TW_CLOSE', 'DAILY']);
const statuses = new Set(['QUEUED', 'RUNNING', 'DELIVERED', 'PARTIAL', 'BLOCKED', 'UNAVAILABLE', 'INTERRUPTED']);
const parseIso = value => typeof value === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? Date.parse(value) : NaN;

export function cloudTasksSummary(data, now = Date.now()) {
  if (!data || typeof data !== 'object' || Array.isArray(data) ||
      Object.keys(data).sort().join() !== 'sent,tasks,version' ||
      data.version !== 'AOS_CLOUD_TASKS_V1' ||
      !Number.isSafeInteger(data.sent) || data.sent > now || now - data.sent > 15000 ||
      !Array.isArray(data.tasks) || data.tasks.length > 20) return null;
  const today = taipeiDay.format(now);
  const seen = new Set();
  const tasks = [];
  for (const row of data.tasks) {
    if (!row || typeof row !== 'object' || Array.isArray(row)) return null;
    const hasRisk = Object.hasOwn(row, 'risk_status');
    const risk_status = hasRisk ? row.risk_status : null;
    const expectedKeys = hasRisk ? 'day,finished_at,kind,queued_at,request_id,risk_status,started_at,status'
      : 'day,finished_at,kind,queued_at,request_id,started_at,status';
    if (Object.keys(row).sort().join() !== expectedKeys) return null;
    const { request_id, kind, day, queued_at, started_at, finished_at, status } = row;
    const queuedMs = parseIso(queued_at);
    const startedMs = started_at === null ? null : parseIso(started_at);
    const finishedMs = finished_at === null ? null : parseIso(finished_at);
    const unfinished = status === 'QUEUED' || status === 'RUNNING' || status === 'INTERRUPTED';
    if (!uuid4.test(request_id) || seen.has(request_id) || !kinds.has(kind) || !statuses.has(status) ||
        (status === 'PARTIAL' && kind !== 'DAILY') ||
        (risk_status !== null && (kind === 'TW_CLOSE' || !['DELIVERED', 'PARTIAL'].includes(status) ||
          !['ALERT', 'NORMAL', 'DISABLED', 'UNVERIFIED'].includes(risk_status))) ||
        typeof day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(day) || day > today ||
        new Date(day).toISOString().slice(0, 10) !== day ||
        !Number.isFinite(queuedMs) ||
        (started_at !== null && (!Number.isFinite(startedMs) || startedMs < queuedMs)) ||
        (unfinished ? finished_at !== null : (!Number.isFinite(finishedMs) || finishedMs < (startedMs ?? queuedMs)))) {
      return null;
    }
    seen.add(request_id);
    tasks.push({ request_id, kind, day, queued_at, started_at, finished_at, status, risk_status });
  }
  return { sent: data.sent, tasks };
}

const reviewStates = new Set(['AWAITING_REVIEW', 'APPROVED', 'RETURNED']);

export function cloudReviewsSummary(data, tasks, now = Date.now()) {
  if (!data || typeof data !== 'object' || Array.isArray(data) ||
      Object.keys(data).sort().join() !== 'reviews,sent,version' ||
      data.version !== 'AOS_CLOUD_REVIEWS_V1' ||
      !Number.isSafeInteger(data.sent) || data.sent > now || now - data.sent > 15000 ||
      !Array.isArray(data.reviews) || data.reviews.length > 20 ||
      !tasks || !Array.isArray(tasks.tasks)) return null;
  const delivered = new Set(
    tasks.tasks
      .filter(row => row && (row.status === 'DELIVERED' || row.status === 'PARTIAL') && uuid4.test(row.request_id))
      .map(row => row.request_id),
  );
  const seen = new Set();
  const reviews = [];
  for (const row of data.reviews) {
    if (!row || typeof row !== 'object' || Array.isArray(row) ||
        Object.keys(row).sort().join() !== 'state,task_id') return null;
    const { task_id, state } = row;
    if (!uuid4.test(task_id) || seen.has(task_id) || !reviewStates.has(state) || !delivered.has(task_id)) {
      return null;
    }
    seen.add(task_id);
    reviews.push({ task_id, state });
  }
  return { sent: data.sent, reviews };
}

export function connectCloudTasks(update, initialKey = null) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!/^cloud-tasks-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let lastTask = 0, lastReview = 0, currentTasks = null, currentReviews = null, expiry, reviewExpiry;
  const poll = setInterval(() => channel.postMessage('READ'), 5000);
  function clearReviews() {
    clearTimeout(reviewExpiry);
    reviewExpiry = null;
    if (currentReviews !== null) {
      currentReviews = null;
      update(currentTasks, null);
    }
  }
  function stop() {
    clearInterval(poll);
    clearTimeout(expiry);
    clearTimeout(reviewExpiry);
    channel.close();
    currentTasks = null;
    currentReviews = null;
    update(null, null);
    window.removeEventListener('pagehide', stop);
  }
  channel.onmessage = ({ data }) => {
    const now = Date.now();
    if (data?.version === 'AOS_CLOUD_REVIEWS_V1') {
      const parsed = cloudReviewsSummary(data, currentTasks, now);
      if (!parsed || parsed.sent <= lastReview) return stop();
      lastReview = parsed.sent;
      currentReviews = parsed;
      clearTimeout(reviewExpiry);
      reviewExpiry = setTimeout(clearReviews, lastReview + 15001 - Date.now());
      update(currentTasks, currentReviews);
      return;
    }
    const parsed = cloudTasksSummary(data, now);
    if (!parsed || parsed.sent <= lastTask) return stop();
    lastTask = parsed.sent;
    currentTasks = parsed;
    if (currentReviews) {
      const delivered = new Set(
        parsed.tasks
          .filter(row => row.status === 'DELIVERED' || row.status === 'PARTIAL')
          .map(row => row.request_id),
      );
      currentReviews = now - currentReviews.sent <= 15000
        ? { sent: currentReviews.sent, reviews: currentReviews.reviews.filter(r => delivered.has(r.task_id)) }
        : null;
    }
    clearTimeout(expiry);
    expiry = setTimeout(stop, lastTask + 15001 - Date.now());
    update(currentTasks, currentReviews);
  };
  expiry = setTimeout(stop, 15000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
