const allowed = new Map([
  ['DELIVERED', new Set([null, 'NORMAL', 'ALERT', 'UNVERIFIED', 'ALERT_UNVERIFIED'])],
  ['PARTIAL', new Set([null, 'UNVERIFIED', 'ALERT_UNVERIFIED'])],
  ['BLOCKED', new Set(['UNVERIFIED'])],
  ['STALE', new Set([null])],
]);

const weeklyKeyRe = /^weekly-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

export function weeklyStatusState(msg, now = Date.now()) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return null;
  if (Object.keys(msg).sort().join() !== 'sent,status') return null;
  if (!Number.isSafeInteger(msg.sent) || msg.sent <= 0 || msg.sent > now || now - msg.sent > 15000) return null;
  const status = msg.status;
  if (!status || typeof status !== 'object' || Array.isArray(status)) return null;
  if (status.version !== 'AOS_WEEKLY_STATUS_V1' ||
      Object.keys(status).sort().join() !== 'version,weeklyAlert,weeklyBrief' ||
      !allowed.get(status.weeklyBrief)?.has(status.weeklyAlert)) return null;
  if (status.weeklyBrief === 'STALE') {
    return Object.freeze({
      brief: 'STALE',
      alert: null,
      fresh: false,
      source: 'cloud-weekly',
      sent: msg.sent,
    });
  }
  return Object.freeze({
    brief: status.weeklyBrief,
    alert: status.weeklyAlert,
    fresh: true,
    source: 'cloud-weekly',
    sent: msg.sent,
  });
}

export function connectWeeklyStatus(update, initialKey = null, recover = false) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!weeklyKeyRe.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let active = true;
  let last = 0;
  let expiry;
  const poll = setInterval(() => {
    if (active) channel.postMessage('READ');
  }, 8000);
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
    const state = weeklyStatusState(data, now);
    if (!state || state.sent <= last) return stop();
    last = state.sent;
    clearTimeout(expiry);
    expiry = setTimeout(expire, Math.max(1, last + 15001 - Date.now()));
    update(state);
  };
  expiry = setTimeout(expire, 15000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
