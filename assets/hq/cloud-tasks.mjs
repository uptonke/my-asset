import { meetingReplay } from './aos-meeting.mjs';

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
    const hasPhase = Object.hasOwn(row, 'phase');
    if (hasPhase && (!hasRisk || row.risk_status !== null || row.status !== 'RUNNING' || row.kind === 'TW_CLOSE' ||
        row.day !== today || row.started_at === null || !['CIO', 'CRO', 'AUDITOR', 'REPORTING'].includes(row.phase))) return null;
    const expectedKeys = hasPhase ? 'day,finished_at,kind,phase,queued_at,request_id,risk_status,started_at,status'
      : hasRisk ? 'day,finished_at,kind,queued_at,request_id,risk_status,started_at,status'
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
    tasks.push({ request_id, kind, day, queued_at, started_at, finished_at, status, risk_status,
      ...(hasPhase ? { phase: row.phase } : {}) });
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

export function cloudMeetingSummary(data, tasks, now = Date.now()) {
  if (!data || typeof data !== 'object' || Array.isArray(data) ||
      Object.keys(data).sort().join() !== 'meeting,sent,version' ||
      data.version !== 'AOS_CLOUD_MEETINGS_V1' ||
      !Number.isSafeInteger(data.sent) || data.sent > now || now - data.sent > 15000 ||
      !tasks || !Array.isArray(tasks.tasks)) return null;
  if (data.meeting === null) {
    return { sent: data.sent, meeting: null, task_id: null, events: null };
  }
  if (!data.meeting || typeof data.meeting !== 'object' || Array.isArray(data.meeting)) return null;
  const task = tasks.tasks.find(row => row && row.request_id === data.meeting.task_id);
  if (!task) return null;
  const rawEvents = meetingReplay(task, data.meeting);
  if (!rawEvents) return null;
  const seenSeq = new Set();
  const events = [];
  for (const ev of rawEvents) {
    const key = ev.task_id + ':' + ev.seq;
    if (seenSeq.has(key)) continue;
    seenSeq.add(key);
    events.push(ev);
  }
  events.sort((a, b) => a.seq - b.seq);
  return {
    sent: data.sent,
    task_id: data.meeting.task_id,
    kind: data.meeting.kind,
    day: data.meeting.day,
    status: task.status,
    offsets_us: [...data.meeting.offsets_us],
    events,
  };
}

export function connectCloudTasks(update, initialKey = null, onControl = null, recover = false) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!/^cloud-tasks-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let lastTask = 0, lastReview = 0, lastMeeting = 0;
  let currentTasks = null, currentReviews = null, currentMeeting = null;
  let expiry, reviewExpiry, meetingExpiry;
  let active = true;
  const poll = setInterval(() => channel.postMessage('READ'), 5000);
  function clearReviews() {
    clearTimeout(reviewExpiry);
    reviewExpiry = null;
    if (currentReviews !== null) {
      currentReviews = null;
      update(currentTasks, null, currentMeeting);
    }
  }
  function clearMeeting() {
    clearTimeout(meetingExpiry);
    meetingExpiry = null;
    if (currentMeeting !== null) {
      currentMeeting = null;
      update(currentTasks, currentReviews, null);
    }
  }
  function selectMeeting(taskId) {
    if (!active) return false;
    if (taskId !== null && (typeof taskId !== 'string' || !uuid4.test(taskId))) return false;
    clearMeeting();
    channel.postMessage({ version: 'AOS_CLOUD_MEETING_SELECT_V1', task_id: taskId });
    return true;
  }
  function expire() {
    if (!recover) return stop();
    clearTimeout(expiry);
    clearTimeout(reviewExpiry);
    clearTimeout(meetingExpiry);
    currentTasks = currentReviews = currentMeeting = null;
    update(null, null, null);
  }
  function stop() {
    active = false;
    clearInterval(poll);
    clearTimeout(expiry);
    clearTimeout(reviewExpiry);
    clearTimeout(meetingExpiry);
    channel.close();
    currentTasks = null;
    currentReviews = null;
    currentMeeting = null;
    onControl?.(null);
    update(null, null, null);
    window.removeEventListener('pagehide', stop);
  }
  channel.onmessage = ({ data }) => {
    if (recover && data === 'UNVERIFIED') return expire();
    const now = Date.now();
    if (data?.version === 'AOS_CLOUD_REVIEWS_V1') {
      const parsed = cloudReviewsSummary(data, currentTasks, now);
      if (!parsed || parsed.sent <= lastReview) return stop();
      lastReview = parsed.sent;
      currentReviews = parsed;
      clearTimeout(reviewExpiry);
      reviewExpiry = setTimeout(clearReviews, lastReview + 15001 - Date.now());
      update(currentTasks, currentReviews, currentMeeting);
      return;
    }
    if (data?.version === 'AOS_CLOUD_MEETINGS_V1') {
      const parsed = cloudMeetingSummary(data, currentTasks, now);
      if (!parsed || parsed.sent <= lastMeeting) return stop();
      lastMeeting = parsed.sent;
      clearTimeout(meetingExpiry);
      meetingExpiry = null;
      if (parsed.task_id === null) {
        currentMeeting = null;
      } else {
        currentMeeting = parsed;
        meetingExpiry = setTimeout(clearMeeting, lastMeeting + 15001 - Date.now());
      }
      update(currentTasks, currentReviews, currentMeeting);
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
    if (currentMeeting) {
      const task = parsed.tasks.find(row => row.request_id === currentMeeting.task_id);
      const stillValid = task && now - currentMeeting.sent <= 15000 && meetingReplay(task, {
        schema_version: 'AOS_MEETING_V1',
        task_id: currentMeeting.task_id,
        kind: currentMeeting.kind,
        day: currentMeeting.day,
        offsets_us: currentMeeting.offsets_us,
      });
      if (!stillValid) {
        clearTimeout(meetingExpiry);
        meetingExpiry = null;
        currentMeeting = null;
      }
    }
    clearTimeout(expiry);
    expiry = setTimeout(expire, lastTask + 15001 - Date.now());
    update(currentTasks, currentReviews, currentMeeting);
  };
  expiry = setTimeout(expire, 15000);
  window.addEventListener('pagehide', stop);
  onControl?.({ selectMeeting });
  channel.postMessage('READ');
  return true;
}
