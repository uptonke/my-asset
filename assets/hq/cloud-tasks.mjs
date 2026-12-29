const kinds = new Map([['HOLDINGS', '持倉研究'], ['TW_CLOSE', '台股盤後'], ['DAILY', '個人日報']]);
const states = new Map([
  ['QUEUED', '排隊中'], ['RUNNING', '執行中'], ['INTERRUPTED', '已中斷'], ['BLOCKED', '受阻'],
  ['UNAVAILABLE', '資料不可用'], ['DELIVERED', '已交付'], ['PARTIAL', '部分交付']
]);
const taipei = t => new Date(t + 28800000).toISOString();

export function taskSnapshot(frame, now) {
  if (frame?.version !== 'AOS_CLOUD_TASKS_V1' || Object.keys(frame).sort().join() !== 'sent,tasks,version' ||
      !Number.isSafeInteger(frame.sent) || frame.sent > now || now - frame.sent > 60000 ||
      !Array.isArray(frame.tasks) || !frame.tasks.length || frame.tasks.length > 20) return null;
  const lines = ['雲端研究快照 · 臺北 ' + taipei(frame.sent).slice(11, 19) + ' 核對，未自動更新'];
  for (const item of frame.tasks) {
    if (!item || Object.keys(item).sort().join() !== 'day,kind,status' || !kinds.has(item.kind) ||
        !states.has(item.status) || (item.status === 'PARTIAL' && item.kind !== 'DAILY') ||
        typeof item.day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(item.day) ||
        !Number.isFinite(Date.parse(item.day)) || new Date(item.day).toISOString().slice(0, 10) !== item.day ||
        item.day > taipei(frame.sent).slice(0, 10)) return null;
    lines.push(item.day + ' · ' + kinds.get(item.kind) + ' · ' + states.get(item.status));
  }
  return lines.join('\n');
}

export function connectCloudTasks(update) {
  const key = location.hash.slice(1);
  if (!/^cloud-tasks-[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(key)) return false;
  history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let timer = setTimeout(stop, 10000);
  function stop() {
    clearTimeout(timer);
    channel.close();
    window.removeEventListener('pagehide', stop);
    update('雲端快照已失效，請回投資終端機重新查詢並分享。');
  }
  channel.onmessage = ({ data }) => {
    const text = taskSnapshot(data, Date.now());
    if (!text) return stop();
    clearTimeout(timer);
    timer = setTimeout(stop, data.sent + 60000 - Date.now());
    update(text);
  };
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
