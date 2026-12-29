const agents = { CIO: 'CIO 投資長', CRO: 'CRO 風控長', AUDITOR: '研究稽核' };
const fields = {
  positions: '持倉', cash: '現金', nav: '資產淨值', transactions: '交易紀錄',
  returns: '損益與報酬率', allocation: '資產配置', risk: '風險指標',
};
const purposes = { research: '個人研究', monitor: '定期監控' };
const states = { active: '持續有效', revoking: '撤銷中・已暫停', revoked: '已撤銷' };
const stamp = value => new Date(value).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false });

function check(ok) {
  if (!ok) throw new Error('授權服務回覆無法驗證');
}

async function read(directory, name) {
  const file = await (await directory.getFileHandle(name)).getFile();
  check(file.size <= 65536);
  return JSON.parse(await file.text());
}

function researchTeam(grants, field = 'positions') {
  return Object.fromEntries(grants.filter(g => g.status === 'active' && g.field === field &&
    g.purpose === 'research').map(g => [g.agent, g.id]));
}

async function request(directory, portfolio, action, args, onWrite) {
  const id = crypto.randomUUID();
  const { nonce } = await read(directory, 'reply.json');
  check(typeof nonce === 'string' && /^[a-f0-9-]{36}$/.test(nonce));
  const expires = Date.now() + 6000;
  const deadline = Date.now() + (action === 'analyze' ? 60000 : action === 'verify' ? 20000 : 6000);
  const handle = await directory.getFileHandle('request.json', { create: true });
  const output = await handle.createWritable();
  await output.write(JSON.stringify({ id, nonce, expires, action, portfolio, ...args }));
  await output.close();
  onWrite?.(id);
  while (Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 250));
    const result = await read(directory, 'reply.json');
    if (result.id !== id) continue;
    if (result.ok === false && args.transactions && result.twClose === true) {
      if (result.closeIssue === 'NOT_SESSION') throw new Error('今日休市，不產生台股盤後報告。');
      if (result.closeIssue === 'MISSING_BATCH') throw new Error('今日或前一交易日的盤後資料尚未齊備。請待兩日資料到齊後重試。');
    }
    if (result.ok === false && args.daily)
      throw new Error('日報未完成，請核對登入、授權、晨報、行情及台股風險設定。');
    if (result.ok === false && action === 'analyze')
      throw new Error('分析未完成，請核對三位成員的持倉／交易紀錄授權、登入、估值及本機終端機。');
    if (result.ok === false && action === 'verify') throw new Error('讀取未通過，請核對登入、授權與最新自動估值。');
    if (result.ok === false) throw new Error('服務拒絕操作，請確認持有人工作階段');
    check(result.ok === true && result.nonce !== nonce && Number.isSafeInteger(result.checked) &&
      Math.abs(Date.now() - result.checked) <= 6000 && Array.isArray(result.grants) && result.grants.length <= 42);
    const ids = new Set();
    for (const row of result.grants) {
      check(row.portfolio === portfolio && Object.hasOwn(agents, row.agent) && Object.hasOwn(fields, row.field) &&
        Object.hasOwn(purposes, row.purpose) && Object.hasOwn(states, row.status) &&
        typeof row.id === 'string' && /^[a-f0-9-]{36}$/.test(row.id) && !ids.has(row.id) &&
        Number.isSafeInteger(row.granted) && row.granted <= result.checked &&
        (row.status === 'revoked' ? Number.isSafeInteger(row.revoked) &&
          row.revoked >= row.granted && row.revoked <= result.checked : row.revoked === null));
      ids.add(row.id);
    }
    if (result.terminal !== undefined)
      check(Array.isArray(result.terminal) && result.terminal.every(f => ['positions', 'cash', 'nav', 'transactions'].includes(f)));
    check(result.daily === args.daily);
    if (result.autoDaily !== undefined) check(result.autoDaily === true && result.dailyAvailable === true);
    if (result.dailyAvailable !== undefined)
      check(result.dailyAvailable === true && result.twClose === true);
    if (args.daily) check(result.dailyAvailable && args.transactions);
    if (!args.transactions) check(result.sessions === undefined);
    if (result.twClose !== undefined)
      check(result.twClose === true && result.terminal?.includes('positions') && result.terminal.includes('transactions'));
    if (action === 'analyze') {
      check(Boolean(args.transactions) === Boolean(result.twClose));
      if (result.twClose) {
        const transactions = researchTeam(result.grants, 'transactions');
        check(Object.keys(agents).every(role => transactions[role] && transactions[role] === args.transactions[role]));
        check(Array.isArray(result.sessions) && result.sessions.length === 2 &&
          result.sessions.every(day => typeof day === 'string' && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(day) &&
            Number.isFinite(Date.parse(day)) && new Date(day).toISOString().slice(0, 10) === day) &&
          result.sessions[0] < result.sessions[1]);
      }
      const current = researchTeam(result.grants);
      check(result.terminal?.includes('positions') && Object.keys(agents).every(role =>
        current[role] && current[role] === args.targets[role] && result.analyzed?.[role] === current[role]));
    } else check(result.analyzed === undefined);
    if (action === 'verify') {
      check(result.verified === args.target && result.terminal?.includes(args.field) &&
        result.grants.some(g => g.id === args.target && g.status === 'active' &&
          g.agent === args.agent && g.field === args.field && g.purpose === args.purpose));
    } else check(result.verified === undefined);
    if (action === 'revoke') check(result.grants.some(g => g.id === args.target && g.status === 'revoked'));
    if (action === 'revoke_all') check(result.grants.every(g => g.status === 'revoked'));
    if (action === 'grant') check(result.grants.some(g =>
      g.status === 'active' && Object.entries(args).every(([k, v]) => g[k] === v)));
    return result;
  }
  const timeout = new Error(action === 'analyze'
    ? '持有人服務未回覆，操作結果尚未確認（原請求 ' + id.slice(0, 8) + '）。請先核對當日歷史，切勿視為成功，系統不會自動補送。'
    : '持有人服務未回覆，操作結果尚未確認');
  timeout.timedOut = true;
  timeout.requestId = id;
  throw timeout;
}

export function grantPanel(node, deptConnection, onDispatch = () => {}) {
  const panel = node('section', 'grants');
  let directory, portfolio, expiry, connecting = false;
  const status = node('p', 'grant-status', '授權狀態未知');
  status.setAttribute('role', 'status');
  const content = node('div');
  function button(text, handler, cls = '') {
    const item = node('button', cls, text);
    item.onclick = handler;
    return item;
  }
  const connect = button('連接持有人服務', async () => {
    try {
      const folder = await window.showDirectoryPicker({ mode: 'readwrite' });
      if (!panel.isConnected) return;
      deptConnection.stop();
      onDispatch(null);
      directory = null;
      check(/^hq-owner-[a-z0-9_-]{8}$/.test(folder.name));
      const owner = await read(folder, 'owner.json');
      check(owner.version === 'HQ_OWNER_V1' && typeof owner.portfolio === 'string' &&
        /^[A-Za-z0-9_-]{1,48}$/.test(owner.portfolio));
      if (!panel.isConnected) return;
      directory = folder;
      connecting = true;
      portfolio = owner.portfolio;
      await refresh();
    } catch (error) {
      if (error.name !== 'AbortError') unknown('無法連接，請確認授權目錄及檔案權限。');
    }
  }, 'grant-connect');
  connect.disabled = !window.showDirectoryPicker;
  panel.append(status, node('p', 'guide', '只允許本機研究讀取。禁止下單、寫入及傳送給外部模型。'),
    connect, content, node('p', '', window.showDirectoryPicker ?
      '請只選取持有人服務建立的專用目錄。HQ 會在其中送出查詢及授權操作。' :
      '此瀏覽器不支援本機授權目錄。請改用支援目錄選取的桌面瀏覽器。'));

  function unknown(message) {
    clearTimeout(expiry);
    status.textContent = '授權狀態未知';
    content.replaceChildren(node('p', '', message));
    if (directory) content.append(button('重試查詢', () => refresh(), 'link'));
  }

  async function refresh(action = 'list', args = {}) {
    clearTimeout(expiry);
    const reconnect = action.startsWith('revoke') && deptConnection.connected;
    if (reconnect) deptConnection.stop();
    if (action.startsWith('revoke')) onDispatch(null);
    const kind = action === 'analyze' ? (args.daily ? 'DAILY' : args.transactions ? 'TW_CLOSE' : 'HOLDINGS') : null;
    connect.disabled = true;
    status.textContent = action.startsWith('revoke') ? '撤銷中・等待服務確認' : '正在核對授權';
    if (action === 'analyze') status.textContent = args.transactions ?
      '已送出本機研究請求，正在核對六份授權、回放兩日行情與重算盤後損益' : '已送出本機研究請求，正在核對三份授權、分析持倉與重算結果';
    if (args.daily) status.textContent = '已送出本機研究請求，正在核對晨報、盤後行情、持倉與風險門檻';
    if (action === 'verify') status.textContent = '正在核對持有人與估值資料';
    content.replaceChildren();
    try {
      const result = await request(directory, portfolio, action, args, kind ? id => onDispatch({ id, kind, status: 'submitted' }) : null);
      if (!panel.isConnected) return;
      if (!result.terminal?.includes('positions')) {
        deptConnection.stop();
        onDispatch(null);
      } else if (connecting || reconnect) deptConnection.start(directory, result.autoDaily);
      if (action === 'analyze') onDispatch(null);
      connecting = false;
      display(result);
      expiry = setTimeout(() => unknown('上次核對已逾時，請重新查詢。'), 60000);
    } catch (error) {
      if (action === 'list' && panel.isConnected) {
        deptConnection.stop();
        onDispatch(null);
      }
      if (action === 'analyze') {
        onDispatch(error?.timedOut && error.requestId ? { id: error.requestId, kind, status: 'unconfirmed' } : null);
      }
      unknown(error.name === 'Error' ? error.message : '無法核對服務回覆，請確認連線。');
    } finally {
      connect.disabled = false;
    }
  }

  function select(title, options) {
    const label = node('label', '', title);
    const input = node('select');
    for (const [key, text] of Object.entries(options)) input.add(new Option(text, key));
    label.append(input);
    content.append(label);
    return input;
  }

  function closePanel(grants, sessions, dailyAvailable, daily) {
    const targets = researchTeam(grants);
    const transactions = researchTeam(grants, 'transactions');
    const box = node('section', 'close-panel');
    const roles = { CIO: '逐檔損益', CRO: '下跌情境', AUDITOR: '獨立重算' };
    const ready = Object.keys(roles).every(key => targets[key] && transactions[key]);
    box.append(node('h3', '', '台股盤後分析'), node('p', 'grant-time', sessions ?
      sessions.join(' → ') + ' · 交易日（臺北）' : '以今日與前一交易日收盤價，核對已入帳的買賣。'));
    for (const [key, task] of Object.entries(roles)) {
      const row = node('div', 'close-role');
      const missing = [!targets[key] && '持倉', !transactions[key] && '交易紀錄'].filter(Boolean);
      row.append(node('strong', '', key === 'AUDITOR' ? '研究稽核' : key),
        node('span', '', task), node('span', missing.length ? 'close-needed' : 'close-ready',
          missing.length ? '缺' + missing.join('、') : sessions ? '已完成' : '已授權'));
      box.append(row);
    }
    box.append(node('p', 'grant-time', !ready ? '請在下方新增缺少的「個人研究」授權。' :
      '金額與明細只在私人終端機顯示。未調整除權息或分割。'));
    const run = button(sessions ? '重新分析盤後損益' : '執行盤後分析', () => {
      if (confirm('允許 CIO、CRO 與研究稽核讀取持倉及交易紀錄，核對兩個交易日的台股損益？結果只顯示在私人終端機。'))
        refresh('analyze', { targets, transactions });
    }, 'grant-connect grant-close');
    run.disabled = !ready;
    box.append(run);
    if (dailyAvailable) {
      const create = button('產生個人研究日報', () => {
        if (confirm('以六份個人研究授權核對台股持倉與交易，整合 Muse 晨報、盤後行情及台股風險提醒？日報只在私人終端機顯示。'))
          refresh('analyze', { targets, transactions, daily: true });
      }, 'grant-connect grant-daily');
      create.disabled = !ready;
      box.append(node('p', 'grant-time', '日報整合 Muse 晨報摘要、盤後行情與台股部位。個人提醒須另設台股門檻。'), create);
    }
    content.append(box);
    if (sessions) {
      status.textContent = daily ? '個人研究日報已產生，請查看私人終端機。' :
        '盤後損益已重算通過，請查看私人終端機。';
      status.scrollIntoView({ block: 'nearest' });
    }
  }

  function display({ checked, grants, terminal, verified, analyzed, twClose, sessions, dailyAvailable, daily }) {
    const active = grants.filter(g => g.status === 'active');
    const pending = grants.filter(g => g.status === 'revoking');
    status.textContent = portfolio + ' · ' + active.length + ' 項有效授權';
    content.append(node('p', 'grant-time', '最後核對（臺北） ' + stamp(checked)),
      button('重新核對', () => refresh(), 'link'));
    if (terminal) content.append(node('p', 'grant-time',
      'Portfolio Terminal · 本機查驗帳本與估值紀錄，僅將授權欄位交給讀取端。HQ 不顯示金額。'));
    if (active.length || pending.length) {
      content.append(button('全部撤銷', () => {
        if (confirm('撤銷 ' + portfolio + ' 所有 Agent 的唯讀授權？')) refresh('revoke_all');
      }, 'grant-danger'));
    }
    if (twClose) closePanel(grants, sessions, dailyAvailable, daily);
    else if (terminal?.includes('positions')) {
      const targets = researchTeam(grants);
      const missing = Object.keys(agents).filter(key => !targets[key]).map(key => agents[key]);
      const run = button('三位 Agent 分析持倉', () => {
        if (confirm('以三位成員的個人研究授權讀取持倉？明細將顯示在本機終端機，請確認螢幕隱私。'))
          refresh('analyze', { targets });
      }, 'grant-connect grant-analyze');
      run.disabled = missing.length > 0;
      const note = missing.length ? '尚需授權「持倉 · 個人研究」給 ' + missing.join('、') :
        'CIO 分析權重，CRO 檢視集中度，研究稽核逐項重算。結果只顯示在本機終端機。';
      content.append(node('p', 'grant-time', note), run);
      if (analyzed) {
        status.textContent = '持倉分析與重算完成，請查看本機終端機。';
        status.scrollIntoView({ block: 'nearest' });
      }
    }
    for (const [key, title] of Object.entries(agents)) {
      const group = node('section', 'grant-group');
      const entries = grants.filter(g => g.agent === key);
      group.append(node('h3', '', title));
      if (!entries.length) group.append(node('p', '', '未授權'));
      for (const row of entries) {
        const scope = fields[row.field] + ' · ' + purposes[row.purpose];
        const item = node('div', 'grant-item');
        item.dataset.status = row.status;
        item.append(node('strong', '', scope), node('span', '', states[row.status]),
          node('small', '', '授權 ' + stamp(row.granted)));
        if (row.revoked !== null) item.append(node('small', '', '撤銷 ' + stamp(row.revoked)));
        else {
          const revoke = button(row.status === 'active' ? '撤銷' : '重試撤銷', () => {
            if (confirm('撤銷 ' + portfolio + ' / ' + title + ' / ' + scope + '？'))
              refresh('revoke', { target: row.id });
          }, 'grant-danger');
          revoke.setAttribute('aria-label', revoke.textContent + ' ' + title + ' ' + scope);
          item.append(revoke);
          if (row.status === 'active' && terminal?.includes(row.field)) {
            const verify = button('驗證唯讀接入', () => {
              refresh('verify', { target: row.id, agent: key, field: row.field, purpose: row.purpose });
            }, 'link grant-verify');
            verify.setAttribute('aria-label', '驗證唯讀接入 ' + title + ' ' + scope);
            item.append(verify);
            if (verified === row.id) item.append(node('span', '', '本次唯讀驗證通過'));
          }
        }
        group.append(item);
      }
      content.append(group);
    }
    content.append(node('h3', '', '新增唯讀授權'));
    const agent = select('Agent', agents);
    const field = select('資料欄位', terminal ? Object.fromEntries(terminal.map(k => [k, fields[k]])) : fields);
    const purpose = select('用途', purposes);
    content.append(button('確認授權範圍', () => {
      const scope = [portfolio, agents[agent.value], fields[field.value], purposes[purpose.value]].join(' / ');
      if (confirm(scope + '\n允許持續唯讀，直到你撤銷為止？'))
        refresh('grant', { portfolio, agent: agent.value, field: field.value, purpose: purpose.value });
    }, 'grant-connect'));
  }
  return panel;
}
