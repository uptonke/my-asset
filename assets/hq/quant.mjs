const alertLabels = new Map([['ALERT', '有提醒'], ['NORMAL', '正常'], ['UNVERIFIED', '未核對'],
  ['ALERT_UNVERIFIED', '有提醒，部分未核對']]);
const briefs = new Map([['DELIVERED', '已交付'], ['PARTIAL', '部分交付'], ['BLOCKED', '受阻'], ['STALE', '已過期']]);
const week = 7 * 86400000;
const expiredLabel = '資料已過期';
const detailStates = new Map([['LOADING', '明細載入中'], ['FAILED', '明細載入失敗']]);
const factors = new Map([
  ...detailStates,
  ['RESEARCH_ONLY', '已有研究結果'], ['FIT_FAILED', '估計失敗，待查'],
  ['INSUFFICIENT_DATA', '樣本不足，待查'], ['UNKNOWN', '明細未載入或結果無法核對'],
]);
const diagnostics = new Map([
  ...detailStates,
  ['FLAG', '有顯著落後期，待查'], ['CLEAR', '未標記顯著落後期'], ['UNKNOWN', '未核對'],
]);
const monteCarlo = new Map([
  ['STALE', '舊結果已過期，本期尚無新結果'], ['NOT_RUN', '本期尚未計算'], ['FAILED', '結果載入失敗'],
  ['RESEARCH_ONLY', '已有研究結果'], ['PARTIAL_RESEARCH', '部分完成，待查'],
  ['BLOCKED', '受阻，待查'], ['MISSING', '本期無有效結果'],
]);
const taipei = new Intl.DateTimeFormat('zh-TW', {
  timeZone: 'Asia/Taipei', dateStyle: 'short', timeStyle: 'short', hourCycle: 'h23',
});

export function quantSummary(item, now = Date.now(), includeExpired = false) {
  const valid = t => Number.isSafeInteger(t) && t > 0 && t <= item.sent;
  const hasAlert = item != null && Object.hasOwn(item, 'weeklyAlert');
  const hasBrief = item != null && Object.hasOwn(item, 'weeklyBrief');
  const hasLast = item != null && Object.hasOwn(item, 'mcLastSuccess');
  if (item?.version !== 'AOS_QUANT_STATUS_V1' || Object.keys(item).length !== 9 + Number(hasLast) + Number(hasBrief) + Number(hasAlert) ||
      (hasAlert && (!hasBrief || item.weeklyBrief === 'STALE' || !alertLabels.has(item.weeklyAlert) ||
        (item.weeklyBrief === 'BLOCKED' && item.weeklyAlert !== 'UNVERIFIED') ||
        (item.weeklyBrief === 'PARTIAL' && !item.weeklyAlert.endsWith('UNVERIFIED')))) ||
      (hasBrief && !briefs.has(item.weeklyBrief)) ||
      (hasLast && (!valid(item.mcLastSuccess) || item.mc === 'RESEARCH_ONLY' || item.mcLastSuccess >= (item.mcAt ?? item.sent))) ||
      (!detailStates.has(item.gmm) && !['OK', 'UNKNOWN'].includes(item.gmm)) || !['OK', 'CHECK', 'UNKNOWN'].includes(item.alignment) ||
      !Number.isSafeInteger(item.sent) || item.sent > now || now - item.sent > 15000 ||
      !valid(item.econ) || !factors.has(item.factor) || !diagnostics.has(item.acf) ||
      !monteCarlo.has(item.mc) || (['MISSING', 'NOT_RUN', 'STALE', 'FAILED'].includes(item.mc) ? item.mcAt !== null : !valid(item.mcAt))) return null;
  if ([item.gmm, item.factor, item.acf].some(value => detailStates.has(value)) &&
      (item.gmm !== item.factor || item.gmm !== item.acf || item.alignment !== 'UNKNOWN')) return null;
  const econFresh = now - item.econ <= week;
  const mcFresh = item.mcAt !== null && now - item.mcAt <= week;
  const fresh = econFresh || mcFresh;
  if (!fresh && !includeExpired) return null;
  const lines = [fresh ? 'LIVE · 終端機已連線' : expiredLabel];
  if (econFresh) {
    lines.push('ECON · 基礎報告 ' + taipei.format(item.econ));
    if (detailStates.has(item.gmm)) {
      lines.push('GMM、Fama–MacBeth、ACF · ' + detailStates.get(item.gmm));
      if (item.gmm === 'FAILED') lines.push('請在終端機停止分享後重新開啟。');
    } else lines.push(
      'GMM · ' + (item.gmm === 'OK' ? '已有定價檢定結果' : '未核對'),
      'Fama–MacBeth · ' + factors.get(item.factor),
      '週 Dietz 報酬 ACF · ' + diagnostics.get(item.acf));
    if (item.alignment === 'CHECK') lines.push('日期、報價或台幣報酬待查');
  } else lines.push('ECON · 基礎報告已過期 ' + taipei.format(item.econ));
  lines.push('Monte Carlo · ' + (mcFresh ? taipei.format(item.mcAt) + ' · ' + monteCarlo.get(item.mc)
    : item.mcAt === null ? monteCarlo.get(item.mc) : '已過期 ' + taipei.format(item.mcAt)));
  if (hasLast) lines[lines.length - 1] += ' · 上次成功 ' + taipei.format(item.mcLastSuccess);
  if (hasBrief) lines.push('研究週報 · ' + (econFresh ? briefs.get(item.weeklyBrief) : '已過期'));
  if (hasAlert && econFresh) lines.push('週報提醒 · ' + alertLabels.get(item.weeklyAlert));
  return lines;
}

export function quantWeeklyState(item, now = Date.now()) {
  const lines = quantSummary(item, now, true);
  if (!lines || !Object.hasOwn(item, 'weeklyBrief')) return null;
  const econFresh = now - item.econ <= week;
  if (!econFresh || item.weeklyBrief === 'STALE') {
    return Object.freeze({ brief: 'STALE', alert: null, fresh: false, econAt: item.econ });
  }
  return Object.freeze({
    brief: item.weeklyBrief,
    alert: Object.hasOwn(item, 'weeklyAlert') ? item.weeklyAlert : null,
    fresh: true,
    econAt: item.econ,
  });
}

export function connectQuant(update, initialKey = null) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!/^quant-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let last = 0, expiry;
  const poll = setInterval(() => channel.postMessage('READ'), 4000);
  function stop() {
    clearInterval(poll);
    clearTimeout(expiry);
    channel.close();
    update(null, null, null);
    window.removeEventListener('pagehide', stop);
  }
  channel.onmessage = ({ data }) => {
    const now = Date.now();
    const lines = quantSummary(data, now, true);
    if (!lines || data.sent <= last) return stop();
    const weekly = quantWeeklyState(data, now);
    last = data.sent;
    clearTimeout(expiry);
    expiry = setTimeout(stop, last + 15001 - Date.now());
    if (lines[0] === expiredLabel) update(null, lines, weekly);
    else update(lines, null, weekly);
  };
  expiry = setTimeout(stop, 15000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
