const week = 7 * 86400000;
const factors = new Map([
  ['RESEARCH_ONLY', '已有研究結果'], ['FIT_FAILED', '估計失敗，待查'],
  ['INSUFFICIENT_DATA', '樣本不足，待查'], ['UNKNOWN', '明細未載入或無法核對'],
]);
const diagnostics = new Map([
  ['FLAG', '有顯著落後期，待查'], ['CLEAR', '未標記顯著落後期'], ['UNKNOWN', '未核對'],
]);
const monteCarlo = new Map([
  ['RESEARCH_ONLY', '已有研究結果'], ['PARTIAL_RESEARCH', '部分完成，待查'],
  ['BLOCKED', '受阻，待查'], ['MISSING', '本期無有效結果'],
]);
const taipei = new Intl.DateTimeFormat('zh-TW', {
  timeZone: 'Asia/Taipei', dateStyle: 'short', timeStyle: 'short', hourCycle: 'h23',
});

export function quantSummary(item, now = Date.now()) {
  const valid = t => Number.isSafeInteger(t) && t > 0 && t <= item.sent;
  if (item?.version !== 'AOS_QUANT_STATUS_V1' || Object.keys(item).length !== 9 ||
      !['OK', 'UNKNOWN'].includes(item.gmm) || !['OK', 'CHECK', 'UNKNOWN'].includes(item.alignment) ||
      !Number.isSafeInteger(item.sent) || item.sent > now || now - item.sent > 15000 ||
      !valid(item.econ) || !factors.has(item.factor) || !diagnostics.has(item.acf) ||
      !monteCarlo.has(item.mc) || (item.mc === 'MISSING' ? item.mcAt !== null : !valid(item.mcAt))) return null;
  const econFresh = now - item.econ <= week;
  const mcFresh = item.mcAt !== null && now - item.mcAt <= week;
  if (!econFresh && !mcFresh) return null;
  const lines = ['LIVE · 終端機已連線'];
  if (econFresh) {
    lines.push('ECON · 基礎報告 ' + taipei.format(item.econ),
      'GMM · ' + (item.gmm === 'OK' ? '已有定價檢定結果' : '未核對'),
      'Fama–MacBeth · ' + factors.get(item.factor),
      '週 Dietz 報酬 ACF · ' + diagnostics.get(item.acf));
    if (item.alignment === 'CHECK') lines.push('日期、報價或台幣報酬待查');
  } else lines.push('ECON · 基礎報告已過期');
  lines.push('Monte Carlo · ' + (mcFresh ? taipei.format(item.mcAt) + ' · ' + monteCarlo.get(item.mc)
    : item.mcAt === null ? monteCarlo.get(item.mc) : '已過期'));
  return lines;
}

export function connectQuant(update) {
  const key = location.hash.slice(1);
  if (!/^quant-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key)) return false;
  history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let last = 0, expiry;
  const poll = setInterval(() => channel.postMessage('READ'), 4000);
  function stop() {
    clearInterval(poll);
    clearTimeout(expiry);
    channel.close();
    update(null);
    window.removeEventListener('pagehide', stop);
  }
  channel.onmessage = ({ data }) => {
    const lines = quantSummary(data);
    if (!lines || data.sent <= last) return stop();
    last = data.sent;
    clearTimeout(expiry);
    expiry = setTimeout(stop, last + 15001 - Date.now());
    update(lines);
  };
  expiry = setTimeout(stop, 15000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
