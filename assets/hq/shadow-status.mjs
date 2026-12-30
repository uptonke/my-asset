const allowedStatus = new Set(['LIVE', 'ATTENTION', 'STALE', 'EMPTY']);
const allowedTelemetry = new Set(['PASS', 'UNCHANGED', 'BLOCKED', 'FAILED']);
const allowedRunStatus = new Set(['READY', 'CALLING', 'PASS', 'FAIL', 'UNCONFIRMED']);
const isoDateRe = /^\d{4}-\d{2}-\d{2}$/;
const isoStampRe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;
const shadowKeyRe = /^shadow-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const TTL_MS = 300000;
const POLL_MS = 240000;
const expectedKeys = [
  'outcomeCount',
  'outcomeLatestAt',
  'registeredCount',
  'runCount',
  'runNavDate',
  'runStatus',
  'status',
  'telemetryAt',
  'telemetryStatus',
  'version',
].join();

function validNullableDate(value) {
  if (value === null) return true;
  if (typeof value !== 'string' || !isoDateRe.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function validNullableStamp(value) {
  if (value === null) return true;
  return typeof value === 'string' && isoStampRe.test(value) && Number.isFinite(Date.parse(value));
}

function validCount(value) {
  return Number.isSafeInteger(value) && value >= 0 && value <= 1000000;
}

export function shadowStatusState(msg, now = Date.now()) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return null;
  if (Object.keys(msg).sort().join() !== 'sent,status') return null;
  if (!Number.isSafeInteger(msg.sent) || msg.sent <= 0 || msg.sent > now || now - msg.sent > TTL_MS) return null;
  const status = msg.status;
  if (!status || typeof status !== 'object' || Array.isArray(status)) return null;
  if (status.version !== 'AOS_SHADOW_RESEARCH_STATUS_V1' || Object.keys(status).sort().join() !== expectedKeys) return null;
  if (!allowedStatus.has(status.status)) return null;
  if (status.telemetryStatus !== null && !allowedTelemetry.has(status.telemetryStatus)) return null;
  if (status.runStatus !== null && !allowedRunStatus.has(status.runStatus)) return null;
  if (!validNullableStamp(status.telemetryAt) ||
      !validNullableDate(status.runNavDate) ||
      !validNullableStamp(status.outcomeLatestAt)) return null;
  if (!validCount(status.runCount) ||
      !validCount(status.registeredCount) ||
      !validCount(status.outcomeCount)) return null;
  return Object.freeze({
    version: status.version,
    status: status.status,
    telemetryStatus: status.telemetryStatus,
    telemetryAt: status.telemetryAt,
    runStatus: status.runStatus,
    runNavDate: status.runNavDate,
    runCount: status.runCount,
    registeredCount: status.registeredCount,
    outcomeCount: status.outcomeCount,
    outcomeLatestAt: status.outcomeLatestAt,
    fresh: status.status !== 'STALE',
    source: 'cloud-shadow',
    sent: msg.sent,
  });
}

export function connectShadowStatus(update, initialKey = null, recover = false) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!shadowKeyRe.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let active = true;
  let last = 0;
  let expiry;
  const poll = setInterval(() => {
    if (active) channel.postMessage('READ');
  }, POLL_MS);
  function expire() {
    if (!recover) return stop();
    clearTimeout(expiry);
    update(null);
  }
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
    if (recover && data === 'UNVERIFIED') return expire();
    const now = Date.now();
    const state = shadowStatusState(data, now);
    if (!state || state.sent <= last) return stop();
    last = state.sent;
    clearTimeout(expiry);
    expiry = setTimeout(expire, Math.max(1, last + TTL_MS + 1 - Date.now()));
    update(state);
  };
  expiry = setTimeout(expire, 25000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
