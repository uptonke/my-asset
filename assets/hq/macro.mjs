const day = ms => new Date(ms + 8 * 3600000).toISOString().slice(0, 10);
const stamp = new Intl.DateTimeFormat('zh-TW', { timeZone: 'Asia/Taipei', timeStyle: 'short', hourCycle: 'h23' });
const version = 'AOS_MACRO_BRIEF_V1';
const titleOK = s => typeof s === 'string' && s.trim() && s.length <= 180 && !/[<>\p{Cc}\p{Cf}]/u.test(s);

export function projectBrief(text, at) {
  const lines = text.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  const titles = [];
  function need(ok) {
    if (!ok) throw new Error('INVALID_MORNING_BRIEF');
  }
  need(lines.shift() === '【今日日期】');
  const date = lines.shift();
  need(date === day(at));
  for (const section of ['【地緣政治】', '【其他重要國際新聞】']) {
    need(lines.shift() === section);
    if (/^過去\s*24\s*小時未發現符合門檻的事件，因此不補項。$/.test(lines[0])) {
      lines.shift();
      continue;
    }
    let n = 0;
    while (lines.length && !lines[0].startsWith('【')) {
      const match = lines.shift().replaceAll('**', '').match(/^(\d+)\.\s*(.*)$/);
      need(match && Number(match[1]) === ++n);
      const title = (match[2] || lines.shift()).replace(/^標題：/, '').split('🔍')[0].trim();
      need(titleOK(title) && !titles.includes(title));
      titles.push(title);
      for (const key of ['核心事實：', '背景／影響：', '來源：', '地區：']) {
        const field = lines.shift();
        need(field?.startsWith(key) && field.slice(key.length).trim());
      }
    }
    need(n > 0);
  }
  need(lines.shift() === '【今日總覽】' && lines.length);
  return { version, date, at, count: titles.length, headline: titles[0] ?? null, limited: /查核限制|未通過完整來源覆蓋/.test(text) };
}

function expired(date) {
  return { live: false, label: '今日晨報未交付 · 已過期 ' + date };
}

export function cloudState(row, now = Date.now()) {
  if (row === null) return { live: false, label: '今日晨報未交付' };
  if (typeof row?.expired === 'string' && Object.keys(row).length === 1) {
    const date = row.expired;
    const time = Date.parse(date + 'T00:00:00+08:00');
    return Number.isFinite(time) && day(time) === date && date < day(now) ? expired(date) : null;
  }
  const state = macroState(row, false, now);
  if (!state?.detail) return state;
  return { ...state, delivered: true, label: '已交付 · 今日晨報 ' + row.count + ' 則' };
}

export function macroState(row, connected, now = Date.now()) {
  if (row?.version !== version || Object.keys(row).length !== 6 || typeof row.limited !== 'boolean' ||
      !Number.isSafeInteger(row.at) || row.at <= 0 || row.at > now || row.date !== day(row.at) ||
      !Number.isSafeInteger(row.count) || row.count < 0 || (row.count ? !titleOK(row.headline) : row.headline !== null)) return null;
  if (day(now) !== row.date) return expired(row.date);
  return {
    live: connected,
    label: (connected ? 'LIVE' : '回放') + ' · 今日晨報 ' + row.count + ' 則',
    detail: [row.date + ' ' + stamp.format(row.at) + '（臺北）', row.headline && '首則 · ' + row.headline,
      row.limited ? '來源查核受限，請參閱原文。' : '僅顯示發布狀態。'].filter(Boolean).join(' ｜ '),
  };
}

export function macroPanel(node, update, initialKey = null) {
  const panel = node('section', 'monitor-panel macro-panel');
  const label = node('strong', 'monitor-status');
  label.setAttribute('role', 'status');
  const detail = node('p');
  const replay = node('input');
  replay.type = 'file';
  replay.accept = '.json';
  replay.setAttribute('aria-label', '回放晨報狀態檔');
  const stop = node('button', 'link', '中斷晨報連線');
  const pairing = node('div', 'morning-pair');
  const launch = node('button', 'link', '連接雲端晨報');
  const help = node('p', 'guide');
  const supported = !!window.BroadcastChannel && !!window.crypto?.randomUUID;
  launch.hidden = !supported;
  pairing.append(launch, help);
  let generation = 0, timer, expiry, cloud, terminal;
  function render(state) {
    panel.dataset.live = String(state.live);
    label.textContent = state.label;
    detail.textContent = state.detail ?? '';
    update(state);
  }
  function reset() {
    generation++;
    terminal = null;
    window.removeEventListener('message', receive);
    pairing.hidden = false;
    launch.disabled = false;
    help.textContent = supported ? '開啟投資終端機，登入後自動更新。請保留兩個分頁。' :
      '此瀏覽器不支援跨分頁連線，可使用本機檔案回放。';
    cloud?.close();
    cloud = null;
    delete panel.dataset.cloud;
    clearTimeout(timer);
    clearTimeout(expiry);
    stop.hidden = true;
    render({ live: false, label: '待命 · 未連接晨報' });
  }
  async function read(source, connected, id) {
    let state;
    try {
      const file = connected ? await source.getFile() : source;
      if (file.size <= 2048) state = macroState(JSON.parse(await file.text()), connected);
    } catch {
      state = null;
    }
    if (id !== generation) return;
    present(state);
    if (connected) timer = setTimeout(() => read(source, true, id), 30000);
  }
  function present(state) {
    clearTimeout(expiry);
    render(state ?? { live: false, label: '待命 · 晨報無法核對' });
    if (state?.detail) {
      const date = day(Date.now());
      const midnight = Date.parse(date + 'T16:00:00Z');
      expiry = setTimeout(() => render(expired(date)), midnight - Date.now());
    }
  }
  replay.onchange = () => {
    const file = replay.files[0];
    if (!file) return;
    replay.value = '';
    reset();
    stop.hidden = false;
    read(file, false, generation);
  };
  panel.append(node('h3', '', '國際新聞晨報'), label, detail, pairing, stop,
    node('p', 'guide', '本機檔案（選用） · 單檔回放不會自動更新。下方成員活動為模擬。'));
  if (window.showOpenFilePicker) {
    const connect = node('button', 'link', '連接 macro.json');
    connect.onclick = async () => {
      try {
        const [handle] = await window.showOpenFilePicker({ types: [{ description: '晨報狀態', accept: { 'application/json': ['.json'] } }] });
        reset();
        stop.hidden = false;
        read(handle, true, generation);
      } catch (error) {
        if (error.name !== 'AbortError') reset();
      }
    };
    panel.append(connect);
  }
  stop.onclick = reset;
  panel.append(replay);
  const validKey = key => typeof key === 'string' &&
    /^morning-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key);
  function receive(event) {
    if (!terminal || event.source !== terminal || event.origin !== location.origin || !validKey(event.data)) return;
    connectCloud(event.data);
  }
  function disconnect() {
    reset();
    render({ live: false, label: '晨報連線已中斷' });
  }
  launch.onclick = () => {
    reset();
    window.addEventListener('message', receive);
    terminal = window.open('./index.html#hq-morning', '_blank');
    if (!terminal) {
      reset();
      help.textContent = '請允許開啟新分頁，或登入投資終端機後按「HQ 晨報」。';
      return;
    }
    stop.hidden = false;
    launch.disabled = true;
    render({ live: false, label: '等待投資終端機連線' });
    help.textContent = '請在新分頁完成登入，再回到這裡。若無法連線，可在終端機按「HQ 晨報」。';
    timer = setTimeout(disconnect, 120000);
  };
  function connectCloud(key) {
    reset();
    const channel = new BroadcastChannel(key);
    cloud = channel;
    pairing.hidden = true;
    panel.dataset.cloud = 'true';
    stop.hidden = false;
    function request() {
      channel.postMessage('READ');
      timer = setTimeout(disconnect, 20000);
    }
    channel.onmessage = ({ data }) => {
      if (cloud !== channel) return;
      if (!data) return disconnect();
      clearTimeout(timer);
      const state=cloudState(data.row);
      const results=data.verification;
      if (state?.delivered && Array.isArray(results) && results.length===6 && results[0]===day(Date.now()-86400000) &&
          results.slice(1).every(n=>Number.isSafeInteger(n) && n>=0)) {
        const [date,hits,misses,flat,pending,missing]=results;
        state.detail+='\n昨日美股驗證 · '+date+' 紐約 · '+(hits+misses+flat+pending+missing
          ? '符合 '+hits+' · 相反 '+misses+' · 持平 '+flat+' · 待結算 '+pending+' · 缺資料 '+missing
          : '無到期假說');
      }
      present(state);
      timer = setTimeout(request, 60000);
    };
    render({ live: false, label: '正在讀取雲端晨報' });
    request();
  }
  window.addEventListener('pagehide', reset);
  reset();
  const key = initialKey === null ? location.hash.slice(1).replace(/^office-/, '') : initialKey;
  if (validKey(key)) {
    if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
    if (supported) connectCloud(key);
  }
  return panel;
}
