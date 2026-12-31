import { researchIntent } from './aos-research-intent.mjs';
import { dailyReadingGuide } from './display.mjs';
import { team, teamLinks } from './team.mjs';
import { monitorId } from './monitor.mjs';
import { stateName } from './office.mjs';
import { kinds, researchLink } from './research.mjs';
import { reportReader } from './review.mjs';
import { icon } from './icons.mjs';

function dailyGuideSection(node, open) {
  const spec = dailyReadingGuide(document.querySelector('a.terminal')?.getAttribute('href'));
  const section = node('section', 'daily-guide');
  const local = node('div', 'daily-route');
  const localAction = node('button', 'link daily-local', spec.local.action);
  localAction.onclick = () => open(spec.local.destination);
  local.append(node('b', '', spec.local.title), node('p', '', spec.local.body), localAction);
  const cloud = node('div', 'daily-route');
  const terminal = node('a', 'link daily-terminal');
  terminal.href = spec.cloud.href;
  terminal.target = '_blank';
  terminal.rel = 'noopener noreferrer';
  terminal.append(icon('chart'), spec.cloud.action);
  cloud.append(node('b', '', spec.cloud.title), node('p', '', spec.cloud.body), terminal);
  section.append(node('h3', '', spec.title), node('p', 'guide', spec.note), local, cloud);
  return section;
}

export function runStage(run) {
  const stages = {
    RUNNING: run.timeline.at(-1).type === 'SOURCE_CHECKED' ? '已查核來源' : '開始執行',
    COMPLETED: run.sourceStatus === 'PUBLISHED' ? '已發布' :
      run.reason === 'MARKET_CLOSED' ? '休市・無發布' : '僅交割・無發布',
    FAILED: '執行失敗',
    INTERRUPTED: '執行中斷',
  };
  return stages[run.status];
}

export function publicTask(monitor, lastLiveAt, now = Date.now()) {
  const { live, run, label, at, cloud } = monitor;
  if (cloud) {
    if (live && (monitor.status === 'PUBLISHED' || monitor.status === 'NO_PUBLICATION')) {
      return {
        source: 'live',
        label,
        at,
        cloud: true,
        stage: label + (monitor.day ? ' · 臺北 ' + monitor.day : ''),
      };
    }
    return { source: 'unknown', label, at: at ?? undefined, cloud: true, stage: label };
  }
  const stamp = live ? at : lastLiveAt;
  if ((live || label === '狀態未知') && stamp != null && now - stamp > 15000)
    return { source: 'stale', label: '同步逾時 · 狀態未知', at: stamp };
  if (!live && label !== '紀錄回放') return { source: 'unknown', label };
  const task = { source: live ? 'live' : 'stale', label, at, stage: '尚無執行紀錄' };
  if (!run) return task;
  return { ...task, stage: runStage(run), runId: run.runId };
}

export function simulationTasks(agents, filter = '') {
  return agents.filter(a => !a.monitor && (!filter || (filter === 'assigned' ? a.assigned != null : a.state === filter)))
    .sort((a, b) => (b.assignmentId ?? 0) - (a.assignmentId ?? 0));
}

const localPlans = new Map([
  ['holdings', ['三位 Agent 分析持倉', 'CIO、CRO、研究稽核', '一般模式需三份持倉研究授權。核對持倉權重與集中度，再由研究稽核重算。結果只顯示在本機終端機。', '前往授權與確認']],
  ['tw-close', ['台股盤後分析', 'CIO、CRO、研究稽核', '三位成員各需持倉與交易紀錄兩項個人研究授權，共六份。確認後核對兩個交易日的台股損益，明細只在私人終端機顯示。', '核對盤後分析授權']],
  ['daily', ['個人研究日報', 'CIO、CRO、研究稽核', '三位成員各需持倉與交易紀錄的個人研究授權，共六份。日報整合 Muse 晨報摘要、台股盤後行情與個人損益。台股風險提醒需另設門檻。日報只在私人終端機顯示。', '核對日報授權']],
]);

const examples = [
  ['投資組合研究報告', 'CIO 投資長', '整理配置重點、主要假設與待查證項目。'],
  ['集中度風險檢視', 'CRO 風控長', '檢視集中度與風險來源，列出需追蹤的項目。'],
  ['研究證據複核', '研究稽核', '逐項核對研究結論、證據來源與資料日期。'],
];

const cloudKinds = new Map([['holdings', 'HOLDINGS'], ['tw-close', 'TW_CLOSE'], ['daily', 'DAILY']]);

function confirmCloudPlan(plan, meeting = false) {
  const kind = cloudKinds.get(plan);
  if (kind) window.parent.postMessage((meeting ? 'AOS_MEETING_PLAN_' : 'AOS_PLAN_') + kind, location.origin);
}

function meetingQuestion(text) {
  if (text.length > 96) return null;
  const query = text.replace(/[ 　]/g, '').replace(/臺/g, '台').replace(/[？?。]$/, '');
  if (/^(?:如果|假設|若)?(?:我的)?(?:全部|所有)(?:持倉|持股)(?:一起|同步|同時)?(?:下跌|跌)(?:20[%％]|兩成)[，,]?(?:會)?(?:損失|少|虧損|減少)多少(?:錢)?$/.test(query) ||
      /^(?:我的)?持倉風險集中在哪裡$/.test(query)) return 'holdings';
  if (/^(?:今天的?)?台股(?:盤後)?損益(?:來自哪裡|有(?:互相)?抵銷嗎|如何拆解)$/.test(query)) return 'tw-close';
  if (/^(?:晨報(?:新聞)?(?:能|可以)解釋今天的?(?:台股)?損益嗎|今天有哪些風險值得留意)$/.test(query)) return 'daily';
  return researchIntent(text);
}

export function meetingAgenda(node, cloudMode) {
  const agendas = [
    ['holdings', '持倉風險集中在哪裡？', '檢視配置與幣別', '分析集中度與單檔下跌情境'],
    ['tw-close', '台股盤後損益來自哪裡？', '拆解價格與買賣損益', '檢視負貢獻與全體下跌 1% 的情境'],
    ['daily', '今天有哪些風險值得留意？', '彙整晨報與盤後損益', '檢視風險與已設定的提醒'],
  ];
  const section = node('section', 'meeting-agenda');
  const input = node('textarea', 'research-intent');
  input.setAttribute('aria-label', '自訂研究問題');
  input.placeholder = '例如「全部持倉跌兩成會損失多少？」';
  input.rows = 2;
  input.autocomplete = 'off';
  input.spellcheck = false;
  const choice = node('select');
  choice.setAttribute('aria-label', '研究議題');
  for (const [plan, question] of agendas) choice.add(new Option(question, plan));
  choice.add(new Option('選擇可查證的議題', ''));
  choice.lastElementChild.disabled = true;
  const roles = node('div', 'agenda-roles');
  roles.setAttribute('aria-live', 'polite');
  const action = cloudMode ? node('button', 'primary', '確認研究議題') : node('a', 'link', '登入雲端 HQ 確認議題');
  if (cloudMode) action.onclick = () => confirmCloudPlan(choice.value, true);
  else action.target = '_top';
  function preview() {
    action.hidden = !choice.value;
    if (action.hidden) {
      action.removeAttribute('href');
      roles.textContent = '無法核對這個問題。可問全部持倉同步下跌 20%、台股損益或晨報與損益的關係。無法從持倉推算美股指數衝擊或提供買賣指示。';
      return;
    }
    const [plan, , cio, cro] = agendas[choice.selectedIndex];
    roles.replaceChildren(
      node('strong', '', localPlans.get(plan)[0] + ' · 預計分工'),
      node('span', '', 'CIO · ' + cio),
      node('span', '', 'CRO · ' + cro),
      node('span', '', '研究稽核 · 獨立重算與核對結果'),
      node('span', '', '交叉質詢 · ' + {
        holdings:'最大單檔與全部持倉下跌 20% 有何差異？',
        'tw-close':'淨額是否掩蓋個別虧損？',
        daily:'晨報能解釋今天的損益嗎？',
      }[plan]),
    );
    if (!cloudMode) action.href = './weekly-hq.html#meeting-' + cloudKinds.get(plan);
  }
  input.oninput = () => {
    choice.value = input.value.trim() ? meetingQuestion(input.value) ?? '' : 'holdings';
    preview();
  };
  choice.onchange = () => {
    input.value = '';
    preview();
  };
  preview();
  section.append(node('h3', '', '發起研究會議'), input,
    node('small', '', '本機辨識問題，只送出任務類型。請勿輸入私人資料。'), choice, roles, action,
    node('small', '', '確認後才送出。有協作紀錄時，交付後自動回放。質詢與驗算請看私人審閱。'));
  return section;
}

function assignment(node, selection, session, open, cloudMode) {
  const { drafts } = session;
  const section = node('section', 'research-plan');
  const cloudLogin = node('a', 'link', '登入雲端 HQ 指派');
  const instruction = node('textarea', 'research-intent');
  instruction.rows = 2;
  instruction.autocomplete = 'off';
  instruction.spellcheck = false;
  instruction.placeholder = '試著輸入「幫我分析持倉」';
  instruction.setAttribute('aria-label', '用中文選擇研究任務');
  const hint = node('small', 'intent-hint');
  hint.setAttribute('role', 'status');
  const choices = node('select');
  choices.setAttribute('aria-label', '研究任務');
  for (const [value, [title]] of localPlans) choices.add(new Option(title, value));
  examples.forEach(([title], i) => choices.add(new Option('範例 · ' + title, i + 1)));
  choices.value = selection.plan ?? 'holdings';
  const owner = node('strong');
  const description = node('p');
  const note = node('p', 'draft-note', '合成範例 · 僅保留在此頁面，不會送到 AOS 或讀取資產。');
  const submit = node('button', 'primary');
  const list = node('div', 'draft-list');
  list.setAttribute('role', 'status');
  function render() {
    const local = localPlans.get(choices.value);
    const index = Number(choices.value) - 1;
    const [, role, scope, action] = local ?? examples[index] ?? [];
    const unresolved = choices.value === '';
    hint.textContent = unresolved ? '無法確認單一任務。請改寫，或從下方選擇。' :
      instruction.value && local ? '已選擇「' + local[0] + '」 · 尚未送出' : '本機辨識，請勿輸入標的、金額或私人資料。';
    owner.hidden = description.hidden = unresolved;
    owner.textContent = role ?? '';
    cloudLogin.hidden = cloudMode || !local;
    if (!cloudLogin.hidden) cloudLogin.href = './weekly-hq.html#assign-' + cloudKinds.get(choices.value);
    submit.hidden = !!local && !cloudMode && typeof window.showDirectoryPicker !== 'function';
    description.textContent = scope ?? '';
    if (local) description.textContent = cloudMode || submit.hidden
      ? '依既有雲端授權研究，確認後才派送。僅傳送任務代碼、請求編號與效期。'
      : '本機模式 · ' + scope;
    note.hidden = !!local || unresolved;
    submit.disabled = unresolved || (!local && drafts.has(kinds[index]));
    submit.textContent = unresolved ? '請選擇研究任務' : action ?? (submit.disabled ? '已加入草稿' : '加入範例草稿');
    if (cloudMode && local) submit.textContent = '確認雲端指派';
    list.replaceChildren();
    for (const kind of drafts.keys()) {
      const [title, name] = examples[kinds.indexOf(kind)];
      const row = node('div');
      const text = node('span', '', title);
      text.append(node('small', '', name + ' · 範例草稿 · 未送出'));
      const remove = node('button', '', '移除');
      remove.setAttribute('aria-label', '移除' + title);
      remove.onclick = () => {
        drafts.delete(kind);
        render();
        choices.focus();
      };
      row.append(text, remove);
      list.append(row);
    }
  }
  instruction.oninput = () => {
    choices.value = researchIntent(instruction.value) ?? '';
    selection.plan = choices.value;
    render();
  };
  choices.onchange = () => {
    instruction.value = '';
    selection.plan = choices.value;
    render();
  };
  submit.onclick = () => {
    if (submit.disabled) return;
    if (cloudMode && cloudKinds.has(choices.value)) {
      confirmCloudPlan(choices.value);
      return;
    }
    if (localPlans.has(choices.value)) return open({ kind: 'grants', plan: choices.value });
    session.assign(kinds[Number(choices.value) - 1]);
    render();
    choices.focus();
  };
  render();
  section.append(node('h3', '', '指派研究任務'), instruction, hint, choices, owner, cloudLogin, description, note, submit, list);
  return section;
}

const phaseLabels = {
  PREPARING: '準備資料',
  ...Object.fromEntries(team.map(role => [role.actor, role.member.name + ' · ' + role.label])),
  REPORTING: '產出報告',
  COMPLETE: '研究完成',
  BLOCKED: '研究受阻',
};
const phaseTime = new Intl.DateTimeFormat('zh-TW', {
  timeZone: 'Asia/Taipei', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

export function taskPanel(node, selection, session, open, onSelectMeeting = null, cloudMode = false) {
  const panel = node('section', 'task-board');
  const switches = node('div', 'task-switch');
  const aos = node('button', '', 'AOS 任務');
  const sim = node('button', '', '模擬任務');
  const reports = node('button', '', '研究成果');
  const reader = reportReader(node, open);
  const entries = node('div', 'report-entries');
  const dailyGuide = dailyGuideSection(node, open);
  function entry(cls, title, destination) {
    const button = node('button', cls);
    const status = node('small');
    button.append(node('b', '', title), status, icon('next'));
    button.onclick = () => open({ ...destination, origin: selection });
    entries.append(button);
    return status;
  }
  const inbox = entry('inbox-entry', '董事長室 · AOS 審核', { kind: 'pending', section: 'aos' });
  const risk = entry('risk-entry', '1F 風險管理部 · 個人風險提醒', { kind: 'room', id: 'risk' });
  const connection = entry('quant-entry', '1F 量化研究部', { kind: 'room', id: 'quant' });
  const morning = entry('macro-entry', '1F 總體經濟研究部', { kind: 'room', id: 'macro' });
  switches.append(aos, reports, sim);
  const research = node('div');
  const monitor = node('button', 'public-task');
  monitor.onclick = () => open({ kind: 'agent', id: monitorId });
  const status = node('strong');
  status.setAttribute('role', 'status');
  const stage = node('span');
  const time = node('small');
  const run = node('code');
  const title = node('b');
  title.append('證交所公開市場監控', icon('next'));
  monitor.append(title, status, stage, time, run);
  reader.article.append(researchLink(node, open), teamLinks(node, open));
  const teamTask = node('section', 'team-task');
  const teamAction = node('button', 'link');
  const teamStatus = node('p', 'dept-status');
  teamStatus.setAttribute('role', 'status');
  teamStatus.dataset.splitDaily = 'true';
  const dailyStatus = node('p', 'daily-status');
  dailyStatus.setAttribute('role', 'status');
  dailyStatus.hidden = true;
  const riskStatus = node('button', 'risk-task-line');
  riskStatus.hidden = true;
  riskStatus.onclick = () => open({ kind: 'room', id: 'risk', origin: selection });
  let dailyCompact = null, dailyTone = null;
  function updateDaily(view) {
    dailyCompact = view.compact;
    dailyTone = ['alert', 'retry', 'unverified', 'ok'].includes(view.kind) ? view.kind : null;
    const text = view.daily ?? '';
    if (dailyStatus.hidden !== !text) dailyStatus.hidden = !text;
    if (dailyStatus.textContent !== text) dailyStatus.textContent = text;
    if (text) {
      if (dailyStatus.dataset.state !== view.kind) dailyStatus.dataset.state = view.kind;
    } else delete dailyStatus.dataset.state;
  }
  function updateRisk(view) {
    const text = view.task ?? '';
    if (riskStatus.hidden !== !text) riskStatus.hidden = !text;
    if (riskStatus.textContent !== text) riskStatus.textContent = text;
    if (text) {
      if (riskStatus.dataset.risk !== view.tone) riskStatus.dataset.risk = view.tone;
    } else delete riskStatus.dataset.risk;
  }
  const dispatchStatus = node('p', 'dispatch-status');
  dispatchStatus.setAttribute('role', 'status');
  dispatchStatus.hidden = true;
  const liveHistory = node('details', 'live-task-history');
  const liveSummary = node('summary');
  const liveScope = node('small', 'task-history-scope');
  const liveList = node('ol', 'task-history-list');
  liveHistory.append(liveSummary, liveScope, liveList);
  liveHistory.hidden = true;
  let liveHistoryKey = '';
  const clockOnly = new Intl.DateTimeFormat('zh-TW', {
    timeZone: 'Asia/Taipei', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  });
  function updateTasks(view) {
    const pendingText = view.pending?.text ?? '';
    if (dispatchStatus.hidden !== !pendingText) dispatchStatus.hidden = !pendingText;
    if (dispatchStatus.textContent !== pendingText) dispatchStatus.textContent = pendingText;
    if (view.pending) {
      if (dispatchStatus.dataset.status !== view.pending.status) dispatchStatus.dataset.status = view.pending.status;
    } else delete dispatchStatus.dataset.status;
    const key = view.source + '|' + view.items.map(item =>
      [item.runId, item.requestId ?? 'auto', item.kind, item.state, item.stateLabel, item.startedAt, item.finishedAt ?? '', item.historical].join(':')
    ).join('|');
    if (liveHistoryKey === key) return;
    liveHistoryKey = key;
    liveHistory.hidden = !view.items.length;
    if (!view.items.length) {
      liveHistory.open = false;
      liveList.replaceChildren();
      return;
    }
    liveSummary.textContent = '本機研究當日歷史（' + view.items.length + '）';
    liveScope.textContent = view.scope;
    liveList.replaceChildren(...view.items.map(item => {
      const li = node('li', 'task-history-row');
      li.dataset.tone = item.tone;
      li.dataset.historical = String(item.historical);
      const top = node('div', 'task-history-head');
      const origin = node('span', 'task-origin', item.origin + (item.historical ? ' · 歷史' : ' · 本次'));
      const state = node('strong', 'task-state', item.stateLabel);
      state.dataset.tone = item.tone;
      top.append(node('b', '', item.kindLabel), origin);
      const meta = node('div', 'task-history-meta');
      const stamp = item.finishedAt != null
        ? '臺北 ' + clockOnly.format(item.startedAt) + ' → ' + clockOnly.format(item.finishedAt)
        : '臺北 ' + clockOnly.format(item.startedAt) + ' 開始';
      const ref = node('code', 'task-ref', item.requestId ? '請求 ' + item.requestId.slice(0, 8) : '自動排程');
      if (item.requestId) ref.title = item.requestId;
      meta.append(node('time', '', stamp), ref);
      li.append(top, state, meta);
      return li;
    }));
  }
  const history = node('details', 'phase-history');
  const summary = node('summary');
  const phases = node('ol');
  history.append(summary, node('small', '', '臺北時間 · 僅列出 HQ 此分頁收到的階段，非完整歷史'), phases);
  history.hidden = true;
  let shown;
  function updateHistory(events) {
    if (shown === events) return;
    if (shown?.[0] !== events[0]) history.open = false;
    shown = events;
    history.hidden = !events.length;
    summary.textContent = '本次研究紀錄（' + events.length + '）';
    phases.replaceChildren(...events.map(({ phase, at }) => {
      const item = node('li');
      const time = node('time', '', phaseTime.format(at));
      time.dateTime = new Date(at).toISOString();
      item.append(time, node('span', '', phaseLabels[phase]));
      return item;
    }));
  }
  const teamTitle = node('h3', '', '私人研究進度');
  const teamLocalBody = node('div', 'team-local-body');
  teamLocalBody.append(teamStatus, dailyStatus, dispatchStatus, liveHistory, history, teamAction);
  const teamLocalDetails = node('details', 'local-fallback team-local-details');
  teamLocalDetails.append(node('summary', '', '本機私人研究服務（選用）'));
  teamLocalDetails.hidden = true;
  teamTask.append(teamTitle, riskStatus, teamLocalBody, teamLocalDetails);
  const cloudBox = node('section', 'cloud-task-box');
  cloudBox.dataset.source = 'unknown';
  const cloudHead = node('strong', 'cloud-task-head');
  cloudHead.setAttribute('role', 'status');
  const cloudScope = node('small', 'task-history-scope');
  const cloudList = node('ol', 'task-history-list');
  const cloudLink = node('a', 'link cloud-task-terminal');
  cloudLink.target = '_blank';
  cloudLink.rel = 'noopener noreferrer';
  cloudLink.append(icon('chart'), '開啟投資終端機（雲端研究與報告）');
  cloudBox.append(node('h3', '', '雲端手動研究狀態'), cloudHead, cloudScope, cloudList, cloudLink);
  let cloudKey = '';
  function updateCloudTasks(view, localLive = false) {
    const cloudFirst = view.source === 'live' && !localLive;
    const key = String(cloudFirst) + '|' + view.source + '|' + view.head + '|' + view.href + '|' + view.items.map(i =>
      [i.requestId, i.kindLabel, i.day, i.status, i.riskStatus ?? '', i.reviewState ?? '', i.reportHref ?? ''].join(':')
    ).join('|');
    if (cloudKey === key) return;
    cloudKey = key;
    if (cloudFirst) {
      research.dataset.cloud = 'true';
      teamTitle.textContent = '風險提醒與本機服務';
      if (teamLocalBody.parentElement !== teamLocalDetails) teamLocalDetails.append(teamLocalBody);
      teamLocalDetails.hidden = false;
    } else {
      delete research.dataset.cloud;
      teamTitle.textContent = '私人研究進度';
      if (teamLocalBody.parentElement !== teamTask) teamTask.insertBefore(teamLocalBody, teamLocalDetails);
      teamLocalDetails.open = false;
      teamLocalDetails.hidden = true;
    }
    cloudBox.dataset.source = view.source;
    cloudHead.dataset.source = view.source;
    cloudHead.textContent = view.head;
    cloudScope.textContent = cloudMode ? '在「指派研究任務」確認送出，這裡顯示最近 20 筆狀態。待審報告可至「待核准」開啟私人審閱。' : view.scope;
    cloudLink.href = view.href;
    cloudList.hidden = !view.items.length;
    cloudList.replaceChildren(...view.items.map(item => {
      const li = node('li', 'task-history-row');
      li.dataset.tone = item.tone;
      const top = node('div', 'task-history-head');
      top.append(node('b', '', item.kindLabel), node('span', 'task-origin', item.day + '（臺北）'));
      const state = node('strong', 'task-state', item.stateLabel);
      state.dataset.tone = item.tone;
      const meta = node('div', 'task-history-meta');
      const ref = node('code', 'task-ref', '請求 ' + item.requestId.slice(0, 8));
      ref.title = item.requestId;
      meta.append(ref);
      if (item.riskLabel) {
        const chip = node('span', 'cloud-task-risk', item.riskLabel);
        chip.dataset.risk = item.riskTone;
        meta.append(chip);
      }
      if (item.reviewLabel) {
        const chip = node('span', 'cloud-task-review', item.reviewLabel);
        chip.dataset.review = item.reviewTone;
        meta.append(chip);
      }
      if (item.reportHref) {
        const jump = node('a', 'cloud-jump-link', '開啟此報告');
        jump.href = item.reportHref;
        jump.target = '_blank';
        jump.rel = 'noopener noreferrer';
        meta.append(jump);
      }
      if (item.meetingEligible && onSelectMeeting) {
        const replay = node('button', 'cloud-replay-btn', '協作回放');
        replay.type = 'button';
        replay.onclick = () => {
          onSelectMeeting(item.requestId);
          open({ kind: 'room', id: 'meeting', origin: selection });
        };
        meta.append(replay);
      }
      li.append(top, state, meta);
      return li;
    }));
  }
  research.className = 'aos-research-stack';
  research.append(monitor, teamTask, cloudBox, researchLink(node, open), assignment(node, selection, session, open, cloudMode));
  const simulation = node('div', 'sim-tasks');
  simulation.dataset.source = 'sim';
  const filter = node('select');
  filter.setAttribute('aria-label', '模擬任務篩選');
  filter.add(new Option('全部任務', ''));
  filter.add(new Option('我指派的', 'assigned'));
  for (const [state, label] of Object.entries(stateName)) filter.add(new Option(label, state));
  filter.value = selection.filter ?? '';
  const count = node('small');
  const bar = node('div', 'line');
  bar.append(count, filter);
  const list = node('div', 'list');
  simulation.append(bar, node('p', '', '選取任務可查看成員或改派模擬工作。'), list);
  panel.append(switches, research, entries, dailyGuide, reader.article, simulation);
  let current, stamp, lastMonitor, key;
  function update(agents, lastLiveAt) {
    current = agents;
    stamp = lastLiveAt;
    if (selection.tab !== 'sim') {
      const a = agents[monitorId];
      const task = publicTask(a.monitor, lastLiveAt);
      if (selection.tab === 'reports') return reader.update(a.monitor, task);
      if (lastMonitor === a.monitor && task.source === monitor.dataset.source) return;
      lastMonitor = a.monitor;
      monitor.dataset.source = task.source;
      const label = (task.source === 'live' ? '● LIVE · ' : '◇ ') + task.label;
      if (status.textContent !== label) status.textContent = label;
      const prefix = task.runId && a.monitor.run.status !== 'RUNNING' ? ' · 最近執行 · ' : ' · ';
      stage.textContent = a.name + (task.stage ? prefix + task.stage : '');
      run.hidden = !task.runId;
      run.textContent = task.runId ?? '';
      time.textContent = task.at == null ? '查看連線與紀錄' :
        (task.cloud ? '雲端入庫' : task.label === '紀錄回放' ? '紀錄' : '最後同步') + '（臺北）' +
        new Date(task.at).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false });
      return;
    }
    const tasks = simulationTasks(agents, selection.filter);
    const next = tasks.map(a => a.id + '/' + a.task).join('|');
    if (key !== next) {
      key = next;
      count.textContent = tasks.length ? tasks.length + ' 項模擬任務' : '無符合任務';
      const focus = list.querySelector(':focus')?.dataset.id;
      list.replaceChildren();
      for (const a of tasks) {
        const row = node('button', 'row');
        row.dataset.id = a.id;
        row.onclick = () => open({ kind: 'agent', id: a.id });
        const text = node('span', 'row-info');
        const progress = node('progress');
        progress.max = 100;
        progress.setAttribute('aria-label', a.name + ' 模擬進度');
        text.append(node('b', '', a.task), node('small'), progress);
        row.append(text, icon('next'));
        list.append(row);
      }
      if (focus) (list.querySelector('[data-id="' + focus + '"]') ?? filter).focus({ preventScroll: true });
    }
    tasks.forEach((a, i) => {
      const text = list.children[i].firstElementChild;
      const label = a.name + ' · ' + stateName[a.state] + ' · ' + a.progress + '%';
      if (text.children[1].textContent === label) return;
      text.children[1].textContent = label;
      text.lastElementChild.value = a.progress;
    });
  }
  function compactSummary(department) {
    if (selection.tab === 'sim') return [sim.textContent, filter.selectedOptions[0].text + ' · ' + count.textContent];
    if (selection.tab === 'reports') return [reports.textContent, inbox.textContent];
    return [aos.textContent, department ? (dailyCompact ?? teamStatus.textContent) : '公開監控 · ' + status.textContent];
  }
  function select(tab) {
    if (selection.tab === 'reports' && tab !== 'reports') reader.clear();
    selection.tab = tab;
    entries.hidden = dailyGuide.hidden = tab !== 'reports';
    for (const [name, button, content] of tabs) {
      button.setAttribute('aria-pressed', tab === name);
      content.hidden = tab !== name;
    }
    if (current) update(current, stamp);
  }
  function setRealMode(realFirst) {
    sim.hidden = Boolean(realFirst);
    if (realFirst && selection.tab === 'sim') select('aos');
  }
  const tabs = [['aos', aos, research], ['reports', reports, reader.article], ['sim', sim, simulation]];
  for (const [name, button] of tabs) button.onclick = () => select(name);
  filter.onchange = () => {
    selection.filter = filter.value;
    update(current, stamp);
  };
  select(selection.tab ?? 'aos');
  return {
    panel, update, connection, inbox, risk, morning, teamAction, updateHistory, updateDaily, updateRisk, updateTasks, updateCloudTasks, compactSummary, setRealMode,
    get dailyTone() { return selection.tab === 'aos' ? dailyTone : null; },
  };
}
