const allowedStatus = new Set(['LIVE', 'ATTENTION', 'STALE', 'EMPTY']);
const allowedTelemetry = new Set(['PASS', 'UNCHANGED', 'BLOCKED', 'FAILED']);
const allowedObservation = new Set(['BASELINE_ONLY', 'OBSERVED', 'NEW_LEDGER_OBSERVATION', 'NO_CHANGE', 'UNAVAILABLE']);
const allowedResearch = new Set(['NOT_REQUESTED', 'READY', 'CALLING', 'PASS', 'UNCONFIRMED', 'SKIPPED', 'BLOCKED']);
const isoStampRe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;
const croKeyRe = /^cro-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const TTL_MS = 300000;
const POLL_MS = 240000;
const expectedKeys = [
  'counterfactualLatestAt',
  'counterfactualPublished',
  'counterfactualRegistered',
  'observationAt',
  'observationStatus',
  'researchAt',
  'researchCount',
  'researchStatus',
  'status',
  'tradeTelemetryAt',
  'tradeTelemetryStatus',
  'version',
].join();

function validNullableStamp(value) {
  if (value === null) return true;
  return typeof value === 'string' && isoStampRe.test(value) && Number.isFinite(Date.parse(value));
}

function validCount(value) {
  return Number.isSafeInteger(value) && value >= 0 && value <= 1000000;
}

export function croStatusState(msg, now = Date.now()) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return null;
  if (Object.keys(msg).sort().join() !== 'sent,status') return null;
  if (!Number.isSafeInteger(msg.sent) || msg.sent <= 0 || msg.sent > now || now - msg.sent > TTL_MS) return null;
  const status = msg.status;
  if (!status || typeof status !== 'object' || Array.isArray(status)) return null;
  if (status.version !== 'AOS_CRO_RESEARCH_STATUS_V1' || Object.keys(status).sort().join() !== expectedKeys) return null;
  if (!allowedStatus.has(status.status)) return null;
  if (status.tradeTelemetryStatus !== null && !allowedTelemetry.has(status.tradeTelemetryStatus)) return null;
  if (status.observationStatus !== null && !allowedObservation.has(status.observationStatus)) return null;
  if (status.researchStatus !== null && !allowedResearch.has(status.researchStatus)) return null;
  if (!validNullableStamp(status.tradeTelemetryAt) ||
      !validNullableStamp(status.observationAt) ||
      !validNullableStamp(status.researchAt) ||
      !validNullableStamp(status.counterfactualLatestAt)) return null;
  if (!validCount(status.researchCount) ||
      !validCount(status.counterfactualRegistered) ||
      !validCount(status.counterfactualPublished)) return null;
  return Object.freeze({
    version: status.version,
    status: status.status,
    tradeTelemetryStatus: status.tradeTelemetryStatus,
    tradeTelemetryAt: status.tradeTelemetryAt,
    observationStatus: status.observationStatus,
    observationAt: status.observationAt,
    researchStatus: status.researchStatus,
    researchAt: status.researchAt,
    researchCount: status.researchCount,
    counterfactualRegistered: status.counterfactualRegistered,
    counterfactualPublished: status.counterfactualPublished,
    counterfactualLatestAt: status.counterfactualLatestAt,
    fresh: status.status !== 'STALE',
    source: 'cloud-cro',
    sent: msg.sent,
  });
}

export function connectCroStatus(update, initialKey = null, recover = false) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!croKeyRe.test(key)) return false;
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
    const state = croStatusState(data, now);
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
