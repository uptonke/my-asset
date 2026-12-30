const allowedStatus = new Set(['LIVE', 'DEGRADED', 'STALE']);
const allowedFred = new Set(['ON', 'PARTIAL', 'OFF']);
const allowedRegime = new Set([
  '系統性警戒',
  '脆弱 Risk-On / 窄基礎上漲',
  '強勢但窄基礎',
  '偏空防守',
  '觀望',
  '觀望偏多',
  'Risk-on',
  '強勢過熱',
]);
const allowedLabel = new Set([
  '系統性危機',
  '偏空防守',
  '觀望',
  '脆弱偏多',
  'Risk-on',
  '強勢過熱',
]);
const isoDateRe = /^\d{4}-\d{2}-\d{2}$/;
const isoStampRe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;
const compassKeyRe = /^compass-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const TTL_MS = 300000;
const POLL_MS = 240000;

function validDate(value) {
  if (typeof value !== 'string' || !isoDateRe.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export function macroStatusState(msg, now = Date.now()) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return null;
  if (Object.keys(msg).sort().join() !== 'sent,status') return null;
  if (!Number.isSafeInteger(msg.sent) || msg.sent <= 0 || msg.sent > now || now - msg.sent > TTL_MS) return null;
  const status = msg.status;
  if (!status || typeof status !== 'object' || Array.isArray(status)) return null;
  if (status.version !== 'AOS_MACRO_STATUS_V1' ||
      Object.keys(status).sort().join() !== 'asOf,fredStatus,label,regime,score,status,updatedAt,version') return null;
  if (!allowedStatus.has(status.status) ||
      !allowedFred.has(status.fredStatus) ||
      !allowedRegime.has(status.regime) ||
      !allowedLabel.has(status.label)) return null;
  if (!validDate(status.asOf) ||
      typeof status.updatedAt !== 'string' || !isoStampRe.test(status.updatedAt) ||
      !Number.isFinite(Date.parse(status.updatedAt))) return null;
  if (typeof status.score !== 'number' || !Number.isFinite(status.score) || status.score < 0 || status.score > 100) return null;
  return Object.freeze({
    version: status.version,
    status: status.status,
    asOf: status.asOf,
    updatedAt: status.updatedAt,
    score: Math.round(status.score * 100) / 100,
    regime: status.regime,
    label: status.label,
    fredStatus: status.fredStatus,
    fresh: status.status !== 'STALE',
    source: 'cloud-macro',
    sent: msg.sent,
  });
}

export function connectMacroStatus(update, initialKey = null, recover = false) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!compassKeyRe.test(key)) return false;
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
    const state = macroStatusState(data, now);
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
