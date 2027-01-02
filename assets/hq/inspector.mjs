import { cloudRoleLabel, cloudRoleVisual, cloudTeamView, cloudReviewView, cloudTasksView, croResearchView, dailyTaskView, engMemberView, engRoomView, isRealFirstMode, macroCompassView, memberCloudResearchView, memberMatchesStatus, opsMemberView, opsRoomView, placeSignal, quantView, realMemberStatus, realPendingCounts, riskView, shadowResearchView, taskHistoryView, weeklyAlertView } from './display.mjs?v=0548';
import { debatePanel } from './debate.mjs?v=0549.22';
import { macroPanel } from './macro.mjs?v=0549.19';
import { departmentText } from './department.mjs';
import { memberResearch, team } from './team.mjs';
import { activity, speaker } from './activity.mjs';
import { icon } from './icons.mjs';
import { floors, floorOf, floorQueues, rooms, staff, clock, taipeiClock, meetings, stateName } from './office.mjs';
import { grantPanel } from './grants.mjs';
import { researchLink, researchPanel, taskSession } from './research.mjs';
import { eventLabels, reviewHistory } from './review.mjs';
import { meetingAgenda, publicTask, runStage, taskPanel } from './tasks.mjs?v=r5';
import { monitorId } from './monitor.mjs';
import { actions, reasons } from './workflow.mjs';

export const el = (id) => document.getElementById(id);
const node = (tag, cls = '', text = '') => {
  const item = document.createElement(tag);
  item.className = cls;
  item.textContent = text;
  return item;
};
function action(cls, key, id, ...children) {
  const button = node('button', cls);
  button.dataset.kind = key;
  button.dataset.id = id;
  button.append(...children);
  return button;
}
function roomButton(r, cls, title) {
  const button = action(cls, 'room', r.id, icon(r.icon), title);
  button.style.setProperty('--room', r.color);
  return button;
}
function avatar(a) {
  const badge = node(
    'span',
    'avatar',
    a.name
      .split(' ')
      .map((n) => n[0])
      .join('')
  );
  badge.style.setProperty('--jacket', '#' + a.jacket.toString(16).padStart(6, '0'));
  badge.setAttribute('aria-hidden', 'true');
  return badge;
}
function info(title, sub) {
  const text = node('span', 'row-info');
  text.append(node('b', '', title), node('small', '', sub));
  return text;
}
function simStamp(at, scene) {
  if (scene?.wall) {
    const ms = scene.wall.now - Math.max(0, scene.seconds - at) * 1000;
    const real = taipeiClock(ms);
    return { day: real.day, time: real.shortTime };
  }
  const c = clock(at);
  return { day: '第 ' + Number(c.day) + ' 天', time: c.time };
}
function updateMeetings(panel, { agents, scene }) {
  const { discussions, seconds, wall } = scene;
  const upcoming = wall ? null : meetings.find(m => m.start > seconds % 8640);
  const next = wall ? wall.nextMeeting : (upcoming ?? meetings[0]);
  const tomorrow = wall ? wall.nextTomorrow : (!upcoming && clock(seconds % 8640).day === '01');
  const nextTime = wall ? next.label : clock(next.start).time;
  const key = JSON.stringify([next.name, nextTime, tomorrow, discussions.map(g => [g.name, g.members, g.present, g.lead])]);
  if (panel.dataset.schedule === key) return;
  panel.dataset.schedule = key;
  const focus = panel.querySelector('button:focus')?.dataset.id;
  panel.replaceChildren(node('small', '', '模擬會議 · 1F'));
  if (!discussions.length) panel.append(node('strong', 'meeting-name', '目前沒有會議'));
  for (const group of discussions) {
    panel.append(node('strong', 'meeting-name', group.name),
      node('small', '', '已入座 ' + group.present.length + ' / ' + group.members.length + ' 人'));
    for (const id of group.members) {
      const member = agents[id];
      const label = group.present.includes(id) ? scene.people[id].label : '前往中';
      const button = action('meeting-person', 'agent', id, avatar(member), node('b', '', member.name), node('span', '', label));
      if (group.lead === id) button.classList.add('speaking');
      panel.append(button);
    }
  }
  panel.append(node('small', 'meeting-next', '下場例會 · ' + (tomorrow ? '明日 ' : '') + nextTime + ' ' + next.name));
  if (focus) (panel.querySelector('[data-id="' + focus + '"]') ?? el('heading')).focus({ preventScroll: true });
}
function updateMeetingStage(stage, frame) {
  const m = frame.cloudMeeting;
  const task = frame.cloudTasks?.tasks.find(row => row.request_id === frame.followedTask);
  const group = frame.scene.liveGroup;
  const key = [group?.present.join(','), frame.followedTask, task?.status, task?.phase, m?.task_id, m?.stepIndex, m?.playing].join('|');
  if (stage.dataset.key === key) return;
  stage.dataset.key = key;
  stage.hidden = !m && !frame.followedTask;
  stage.replaceChildren();
  if (stage.hidden) return;
  const item = task && cloudTasksView(frame.cloudTasks).items.find(row => row.requestId === task.request_id);
  const ref = (m?.task_id ?? frame.followedTask).slice(0,8);
  const phase = task?.status === 'RUNNING' ? task.phase : null;
  const status = m ? (m.playing ? '協作回放 · ' + m.currentEvent.text : '協作紀錄 · 已結束') :
    item ? item.kindLabel + ' · ' + item.stateLabel : '等待核對任務';
  stage.append(node('strong', '', status + ' · ' + ref));
  if (group) stage.append(node('div', '', phase === 'REPORTING' ? '報告生成中' : '前往 1F · 已入席 ' + group.present.length + ' / 3'));
  const seats = node('div', 'meeting-seats');
  for (const { actor, member } of team) {
    const seat = node('div', 'meeting-seat');
    const joined = m?.joined.includes(actor);
    const cue = m ? m.completed ? 'done' : m.submitting?.actor === actor ? 'submit' :
      m.handoff?.actor === actor ? 'send' : m.handoff?.toActor === actor ? 'receive' :
      joined ? 'joined' : 'waiting' : phase === actor ? 'working' : !group ? 'idle' :
      !group.present.includes(member.id) ? 'moving' : group.lead == null ? 'seated' : 'listening';
    seat.dataset.cue = cue;
    const label = { done:'已參與', submit:'提交結果', send:'交接 →', receive:'接收', joined:'已參與',
      moving:'前往中', seated:'已入席', listening:'聆聽中', waiting:'未加入', working:'執行中', idle:'—' }[cue];
    seat.append(avatar(member), node('b', '', actor === 'AUDITOR' ? '稽核' : actor), node('small', '', label));
    seats.append(seat);
  }
  stage.append(seats);
  if (!m && item && ['DELIVERED','PARTIAL'].includes(item.status))
    stage.append(node('small', '', '尚未取得可驗證的協作紀錄。'));
}

function updateMeetingReplay(panel, frame, show, selected, meetingActions) {
  if (!panel) return;
  const m = frame.cloudMeeting;
  const hasTasks = !!(frame.cloudTasks && Array.isArray(frame.cloudTasks.tasks));
  const terminalHref = document.querySelector('a.terminal')?.getAttribute('href') === './index.html' ? './index.html' : './index.html';
  const key = m
    ? ['live', m.task_id, m.kind, m.day, m.status, m.durationUs, m.stepIndex, m.playing, m.completed, m.events.length].join('|')
    : ['unknown', hasTasks].join('|');
  if (panel.dataset.key === key) return;
  panel.dataset.key = key;
  panel.dataset.source = m ? 'live' : 'unknown';
  panel.dataset.playing = m ? String(m.playing) : 'false';
  panel.replaceChildren(node('h3', '', '研究協作回放'));
  if (!m) {
    const head = node('strong', 'replay-head', '研究協作回放 · 尚無可驗證紀錄');
    head.setAttribute('role', 'status');
    head.dataset.source = 'unknown';
    panel.append(
      head,
      node('p', 'guide', '登入雲端 HQ 或由投資終端機分享雲端手動研究後，選取含有效協作紀錄（AOS_MEETING_V1）的已交付任務時顯示。不以報告文字、任務狀態或員工編制推測出席；此區為歷史協作回放，非即時會議。'),
    );
    if (hasTasks) {
      const go = node('button', 'link replay-pick', '前往 AOS 任務選取已交付任務');
      go.type = 'button';
      go.onclick = () => show({ kind: 'tasks', tab: 'aos', origin: selected });
      panel.append(go);
    }
    return;
  }
  const head = node('strong', 'replay-head', '研究協作回放 · ' + m.kindLabel + ' · 臺北 ' + m.day + ' · 請求 ' + m.task_id.slice(0, 8));
  head.setAttribute('role', 'status');
  head.dataset.source = 'live';
  panel.append(head);
  if (m.partial) panel.append(node('span', 'replay-partial', '部分交付 · 晨報缺件或過期'));
  const timing = node('div', 'replay-timing');
  timing.append(
    node('p', '', '實際紀錄耗時（相對時間）：' + m.durationText + '（無法推算絕對會議時刻）'),
    node('small', '', '回放動畫速度已放慢以便檢視，與實際耗時分開；發言動畫僅代表提交結果，不生成對話，非即時會議。'),
  );
  panel.append(timing);
  const controls = node('div', 'replay-controls');
  const toggle = node('button', 'replay-btn', m.playing ? '停止動畫' : '重新播放');
  toggle.type = 'button';
  toggle.onclick = () => (m.playing ? meetingActions?.stop() : meetingActions?.replay());
  const clearBtn = node('button', 'replay-btn', '清除回放');
  clearBtn.type = 'button';
  clearBtn.onclick = () => meetingActions?.clear();
  const reportJump = node('a', 'cloud-jump-link', '開啟此報告');
  reportJump.href = terminalHref + '#cloud-task-' + m.task_id;
  reportJump.target = '_blank';
  reportJump.rel = 'noopener noreferrer';
  controls.append(toggle, clearBtn, reportJump);
  panel.append(controls);
  const list = node('ol', 'replay-events');
  m.events.forEach((ev, idx) => {
    const li = node('li', 'replay-event');
    const isActive = m.playing && idx === m.stepIndex;
    const isDone = m.completed || idx < m.stepIndex;
    li.dataset.seq = String(ev.seq);
    li.dataset.type = ev.type;
    li.dataset.active = String(isActive);
    li.dataset.done = String(isDone);
    if (ev.isSubmit && isActive) li.dataset.submitting = 'true';
    const top = node('div', 'replay-event-row');
    top.append(node('span', 'replay-seq', '#' + ev.seq), node('span', 'replay-offset', ev.offsetText), node('b', 'replay-text', ev.text));
    if (ev.isSubmit && isActive) top.append(node('span', 'replay-cue', '提交結果'));
    li.append(top);
    if (ev.member) {
      const actorBtn = node('button', 'replay-actor', ev.member.name + ' · ' + ev.actorLabel);
      actorBtn.type = 'button';
      actorBtn.onclick = () => show({ kind: 'agent', id: ev.member.id, origin: selected });
      li.append(actorBtn);
    }
    list.append(li);
  });
  panel.append(list);
}
function updateMemberCloudResearch(section, role, frame, show, selected, meetingActions) {
  if (!section || !role) return;
  const cloudBox = section.querySelector('.member-cloud-research');
  const localBody = section.querySelector('.member-local-body');
  const localDetails = section.querySelector('.member-local-details');
  if (!cloudBox || !localBody || !localDetails) return;
  const localLive = !!(frame.department && frame.department.state !== 'UNKNOWN');
  const terminalHref = document.querySelector('a.terminal')?.getAttribute('href');
  const teamView = cloudTeamView(frame);
  const view = memberCloudResearchView(role, teamView ? teamView.tasks : frame.cloudTasks, frame.cloudReviews, terminalHref, frame.quantWeekly);
  if (teamView && !teamView.live) {
    if (section.dataset.cloudKey === 'unverified') return;
    section.dataset.cloud = 'false';
    section.dataset.cloudKey = 'unverified';
    cloudBox.hidden = false;
    cloudBox.dataset.source = 'unknown';
    cloudBox.replaceChildren(node('strong', 'member-cloud-head', teamView.head));
    if (localBody.parentElement !== localDetails) localDetails.append(localBody);
    localDetails.hidden = false;
    return;
  }
  const cloudVisual = cloudRoleVisual(frame);
  const handoff = cloudVisual?.handoff ?? null;
  const handoffPrev = handoff?.to.id === role.member.id;
  const handoffPeer = handoffPrev ? handoff.from : handoff?.from.id === role.member.id ? handoff.to : null;
  const handoffLabel = handoffPeer ? (handoffPrev ? '查看上一階段 · ' : '查看目前負責人 · ') + handoffPeer.name : '';
  if (teamView?.phase) {
    view.head = teamView.head;
    view.detail = role.label + ' · ' + cloudRoleLabel(teamView, role.actor) + ' · ' + role.focus;
  } else if (cloudVisual) {
    view.head = cloudVisual.head;
    view.detail = role.label + ' · ' + cloudRoleLabel({ phase: cloudVisual.phase }, role.actor) + ' · ' + role.focus;
  }
  const cloudFirst = view.source === 'live' && !localLive;
  const weeklyKey = view.weekly ? [view.weekly.status, view.weekly.alert ?? '', view.weekly.tone, view.weekly.label].join(':') : '';
  const key = [cloudFirst, view.source, view.active, view.head, view.detail, view.reportHref ?? '', view.replayTaskId ?? '', view.href, weeklyKey, handoffPeer?.id ?? '', handoffLabel].join('|');
  if (section.dataset.cloudKey === key) return;
  section.dataset.cloudKey = key;
  section.dataset.cloud = String(cloudFirst);
  if (cloudFirst) {
    cloudBox.hidden = false;
    cloudBox.dataset.source = 'live';
    const head = node('strong', 'member-cloud-head', view.head);
    head.setAttribute('role', 'status');
    const parts = [head, node('p', '', view.detail)];
    if (handoffPeer) {
      const peerBtn = node('button', 'link handoff-peer', handoffLabel);
      peerBtn.type = 'button';
      peerBtn.onclick = () => show({ kind: 'agent', id: handoffPeer.id, origin: selected?.origin });
      parts.push(peerBtn);
    }
    if (view.weekly && view.head !== view.weekly.label) {
      const weeklyBox = node('div', 'member-weekly-status');
      weeklyBox.dataset.tone = view.weekly.tone;
      weeklyBox.append(node('strong', '', view.weekly.label), node('p', '', view.weekly.detail));
      parts.push(weeklyBox);
    }
    parts.push(node('small', '', view.scope));
    const actionsBox = node('div', 'member-cloud-actions');
    if (view.replayTaskId && meetingActions) {
      const replayBtn = node('button', 'link member-cloud-replay', '查看研究協作回放（1F 會議室）');
      replayBtn.type = 'button';
      replayBtn.onclick = () => {
        meetingActions.select(view.replayTaskId);
        show({ kind: 'room', id: 'meeting', origin: selected });
      };
      actionsBox.append(replayBtn);
    }
    if (view.reportHref) {
      const reportJump = node('a', 'link member-cloud-report');
      reportJump.href = view.reportHref;
      reportJump.target = '_blank';
      reportJump.rel = 'noopener noreferrer';
      reportJump.append(icon('chart'), '開啟此筆報告正文');
      actionsBox.append(reportJump);
    }
    if (view.weekly?.briefHref) {
      const briefJump = node('a', 'link member-weekly-brief');
      briefJump.href = view.weekly.briefHref;
      briefJump.target = '_blank';
      briefJump.rel = 'noopener noreferrer';
      briefJump.append(icon('chart'), '至投資終端機查看週報');
      actionsBox.append(briefJump);
    }
    const terminalLink = node('a', 'link member-cloud-terminal');
    terminalLink.href = view.href;
    terminalLink.target = '_blank';
    terminalLink.rel = 'noopener noreferrer';
    terminalLink.append(icon('chart'), '開啟投資終端機（雲端研究）');
    actionsBox.append(terminalLink);
    parts.push(actionsBox);
    cloudBox.replaceChildren(...parts);
    if (localBody.parentElement !== localDetails) localDetails.append(localBody);
    localDetails.hidden = false;
  } else {
    cloudBox.hidden = true;
    delete cloudBox.dataset.source;
    cloudBox.replaceChildren();
    if (localBody.parentElement !== section) section.insertBefore(localBody, localDetails);
    localDetails.open = false;
    localDetails.hidden = true;
  }
}
function monitorPanel(connection) {
  const panel = node('section', 'monitor-panel');
  const status = node('strong', 'monitor-status');
  status.setAttribute('role', 'status');
  const connect = node('button', '', '連接本機監控');
  connect.hidden = !window.showOpenFilePicker;
  connect.onclick = connection.connect;
  const choose = node('button', '', '開啟紀錄回放');
  const picker = node('input');
  picker.type = 'file';
  picker.accept = '.json';
  picker.hidden = true;
  picker.onchange = () => {
    if (picker.files.length) connection.replay(picker.files[0]);
    picker.value = '';
  };
  choose.onclick = () => picker.click();
  const stop = node('button', '', '中斷連接');
  stop.onclick = connection.stop;
  const controls = node('div', 'monitor-buttons');
  controls.append(connect, choose, picker, stop);
  const localBody = node('div', 'monitor-local-body');
  localBody.append(controls, node('p', 'guide', connect.hidden ?
    '此瀏覽器支援紀錄回放。請選取可信執行端匯出的 hq.json。' :
    '請選取本機 AOS 執行端的 hq.json。中斷連接只會停止 HQ 讀取。'));
  const localDetails = node('details', 'local-fallback monitor-local-details');
  localDetails.append(node('summary', '', '本機 hq.json 監控（選用）'));
  localDetails.hidden = true;
  panel.append(node('h3', '', '證交所公開市場監控'), status, node('p', 'monitor-sync'),
    node('div', 'monitor-result'), localBody, localDetails);
  return panel;
}

function monitorResult(panel, monitor) {
  const { run, live, at, label, cloud } = monitor;
  const status = panel.querySelector('.monitor-status');
  const title = (live ? '● LIVE · ' : '◇ ') + label;
  if (status.textContent !== title) status.textContent = title;
  panel.dataset.live = String(live);
  const localBody = panel.querySelector('.monitor-local-body');
  const localDetails = panel.querySelector('.monitor-local-details');
  if (localBody && localDetails) {
    const cloudFirst = !!(cloud && live);
    if (cloudFirst) {
      if (localBody.parentElement !== localDetails) localDetails.append(localBody);
      localDetails.hidden = false;
    } else {
      if (localBody.parentElement !== panel) panel.insertBefore(localBody, localDetails);
      localDetails.open = false;
      localDetails.hidden = true;
    }
  }
  const stamp = at ? new Date(at).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false }) : '—';
  const sync = panel.querySelector('.monitor-sync');
  const text = (cloud ? '雲端入庫' : live ? '最後同步' : '紀錄時間') + '（臺北） ' + stamp;
  if (sync.textContent !== text) sync.textContent = text;
  const result = panel.querySelector('.monitor-result');
  const key = run ? monitor.pin + run.status : cloud ? [label, monitor.day ?? '', monitor.pin ?? '', monitor.status ?? ''].join(':') : label;
  if (result.dataset.key === key) return;
  result.dataset.key = key;
  result.replaceChildren();
  if (!run) {
    if (cloud) {
      const heading = monitor.status === 'PUBLISHED' ? '雲端公開盤後監控 · 已發布' :
        monitor.status === 'NO_PUBLICATION' ? '雲端公開盤後監控 · 休市・無發布' :
        monitor.status === 'PENDING_CLOSE' ? '雲端公開盤後監控 · 等待今日盤後（每日 16:30／18:00 更新）' :
        '雲端公開盤後監控 · ' + label;
      result.append(
        node('h3', '', heading),
        node('p', '', (monitor.status === 'PENDING_CLOSE' ? '最近盤後日期（臺北） ' : '市場日期（臺北） ') + (monitor.day ?? '—')),
      );
      if (monitor.pin) {
        const pin = node('code', '', 'manifest ' + monitor.pin.slice(0, 12));
        pin.title = monitor.pin;
        result.append(pin);
      }
      result.append(node('p', 'guide', '由雲端 HQ 或投資終端機同步 Supabase 公開盤後狀態（aos_close.reports），不含私人持倉；下方本機 hq.json 為選用。'));
      return;
    }
    result.append(node('p', '', live ? '本次連線尚無執行紀錄' : '尚無可查驗的執行結果'));
    return;
  }
  const outcome = run.status === 'RUNNING' ? '擷取中' : runStage(run);
  result.append(node('h3', '', '最近執行 · ' + outcome),
    node('p', '', '市場日期 ' + (run.marketDate ?? '—')),
    node('code', '', run.runId));
  if (run.status === 'FAILED') result.append(node('p', '', run.reason));
  const list = node('ol');
  for (const item of run.timeline) list.append(node('li', '', eventLabels[item.type] + ' · ' + item.at.slice(11, 19) + ' UTC'));
  result.append(list);
  if (run.brief) {
    const details = node('details');
    details.append(node('summary', '', '查看已驗證簡報'), node('pre', '', run.brief));
    result.append(details);
  }
}

const memberSources = {
  '': '全部來源',
  live: 'LIVE 即時',
  sim: '模擬活動',
  stale: '紀錄回放或逾時',
  unknown: '未知或無法驗證',
};

function stateText(a) {
  if (!a.monitor) return stateName[a.state];
  return (a.monitor.live ? '● LIVE ' : '◇ ') + a.monitor.label;
}

function state(a) {
  const label = node('span', 'state', stateText(a));
  if (a.monitor) label.dataset.live = String(a.monitor.live);
  label.dataset.state = a.state;
  label.dataset.person = a.id;
  return label;
}
function roleText(a) {
  const source = a.department ? '私人研究' : a.monitor ? '公開監控' : '模擬活動';
  return source + ' · ' + a.role + ' · ' + floorOf(a.room).id + 'F';
}
function roster(agents) {
  const list = node('div', 'list');
  for (const a of agents) {
    const role = roleText(a);
    list.append(action('row', 'agent', a.id, avatar(a), info(a.name, role), state(a)));
  }
  return list;
}
const eventTitle = (event) =>
  ({
    approve: '已核准',
    return: '退回修改',
    assign: '已指派',
    resolve: '已排除障礙',
    submit: '已送審',
  })[event.kind] || stateName[event.state];

function rows(events, personal, scene) {
  const list = node('div', 'list');
  for (const e of events) {
    const a = staff[e.id];
    const stamp = node('time', '', simStamp(e.at, scene).time);
    const title = personal ? eventTitle(e) : a.name + ' · ' + eventTitle(e);
    const sub = personal ? (['assign', 'approve'].includes(e.kind) ? e.task : e.note) : e.task;
    if (!personal) list.append(action('row', 'agent', a.id, stamp, info(title, sub), icon('next')));
    else {
      const row = node('div', 'row');
      row.append(stamp, info(title, sub));
      list.append(row);
    }
  }
  return list;
}

function taskButton(kind, label, symbol, cls = '') {
  const control = node('button', cls);
  control.dataset.command = kind;
  if (symbol) control.append(icon(symbol));
  control.append(label);
  return control;
}

function taskControls(a) {
  const buttons = node('div', 'commands');
  for (const kind of actions(a)) {
    const [title, symbol, cls] = {
      approve: ['核准', 'check', 'confirm'],
      return: ['退回', 'left', 'return'],
      assign: ['指派任務', 'plus', 'link'],
      resolve: [a.block?.remedy, 'check', 'confirm'],
      submit: ['送交核准', 'checklist', 'confirm'],
    }[kind];
    buttons.append(taskButton(kind, title, symbol, cls));
  }
  return buttons;
}

function choose(a, kind) {
  const assign = kind === 'assign';
  const editor = node('fieldset', 'choices');
  editor.dataset.edit = kind;
  editor.append(node('legend', '', assign ? '指派任務給 ' + a.name : '選擇退回原因'));
  if (assign && a.state !== 'Completed') editor.append(node('p', '', '確認後會替換目前的模擬任務。'));
  const options = assign ? a.jobs : reasons;
  options.forEach((option, index) => {
    if (assign && index === a.job) return;
    const item = node('label');
    const input = node('input');
    input.type = 'radio';
    input.name = 'choice';
    input.value = index;
    input.checked = !editor.querySelector('input');
    item.append(input, assign ? info(option.title, option.check) : option);
    editor.append(item);
  });
  const buttons = node('div', 'commands');
  buttons.append(
    taskButton('commit', assign ? '確認指派' : '確認退回', null, assign ? 'confirm' : 'return'),
    taskButton('cancel', '取消')
  );
  editor.append(buttons);
  return editor;
}

export function inspector(invalidate, read, decide, connection, deptConnection, locate, initialMorningKey = null, meetingActions = null) {
  let selected = null,
    prior = null,
    restore = null,
    changeKey;
  const stage = el('stage'),
    panel = el('panel'),
    detail = el('detail'),
    menu = el('rooms');
  const session = taskSession();
  const research = researchPanel(node, session);
  let board, lastLiveAt, dispatch = null;
  let currentFloor = floors[0];
  let lastFrame, used;
  const options = node('div', 'floor-options');
  options.setAttribute('role', 'group');
  options.setAttribute('aria-label', '選擇樓層');
  for (const floor of floors) options.append(action('', 'floor', floor.id, floor.name, node('span', 'floor-alerts')));
  function updateAlerts(queues, realFirst = false) {
    function render(button, floor) {
      const { pending, blocked } = realFirst ? { pending: [], blocked: [] } : queues.get(floor);
      const key = [floor.id, realFirst ? 'real' : 'sim', pending.length, blocked.length].join('/');
      if (button.dataset.counts === key) return;
      button.dataset.counts = key;
      const badges = button.querySelector('.floor-alerts');
      badges.replaceChildren();
      const label = [floor.name];
      for (const [title, count, cls] of [
        ['待核准', pending.length, 'approval'],
        ['受阻', blocked.length, 'blockage'],
      ]) {
        if (!count) continue;
        badges.append(node('b', cls, title + ' ' + count));
        label.push(floor.id + 'F ' + title + ' ' + count + ' 件');
      }
      button.setAttribute('aria-label', label.join('，'));
    }
    render(el('floor'), currentFloor);
    floors.forEach((floor, i) => render(options.children[i], floor));
  }
  menu.append(options);
  const pins = [];
  for (const roomId of floors.flatMap((floor) => floor.rooms)) {
    const r = rooms.find((room) => room.id === roomId);
    const num = staff.filter((a) => a.room === r.id).length;
    const entry = roomButton(r, '', r.name);
    entry.append(node('span', '', '編制 ' + num + ' 人'));
    if (r.id === 'quant') entry.append(node('b', 'quant-badge'));
    if (r.id === 'macro') entry.append(node('b', 'macro-badge'));
    if (r.id === 'risk') entry.append(node('b', 'risk-badge'));
    if (r.id === 'eng') entry.append(node('b', 'eng-badge'));
    if (r.id === 'meeting') entry.append(node('b', 'replay-badge'));
    menu.append(entry);
    const pin = roomButton(r, 'pin', r.label);
    pin.tabIndex = -1;
    pin.title = r.name;
    el('labels').append(pin);
    pins.push({ r, pin, entry });
  }
  // Keep the long shared lane flexible after allocating the desk labels.
  pins.sort((a, b) => Number(a.r.id === 'ops') - Number(b.r.id === 'ops'));
  const macro = pins.find(({ r }) => r.id === 'macro');
  let morning;
  function updateMorning() {
    const mode = morning.delivered ? '已交付' : morning.live ? 'LIVE' : morning.detail ? '回放' : '';
    for (const badge of stage.querySelectorAll('.macro-badge')) {
      if (badge.textContent !== mode) badge.textContent = mode;
      badge.classList.toggle('replay', mode === '回放');
      badge.classList.toggle('delivered', !!morning.delivered);
    }
    if (board && board.morning.textContent !== morning.label) {
      board.morning.textContent = morning.label;
      board.morning.dataset.live = String(morning.live);
      board.morning.classList.toggle('delivered', !!morning.delivered);
    }
  }
  const cloudGuide = node('p', 'guide cloud-guide', 'Muse 晨報由投資終端機每分鐘更新狀態。請保留終端機分頁。HQ 只顯示摘要，全文留在 Muse。');
  const fileGuide = node('p', 'guide file-guide');
  const briefToggle = node('button', 'brief-toggle');
  const briefBody = node('div', 'brief-body');
  briefBody.id = 'morning-summary';
  briefToggle.setAttribute('aria-controls', briefBody.id);
  function showBrief(visible) {
    briefBody.hidden = !visible;
    briefToggle.setAttribute('aria-expanded', String(visible));
    briefToggle.textContent = visible ? '收起晨報摘要' : '查看晨報摘要';
  }
  briefToggle.onclick = () => showBrief(briefBody.hidden);
  const briefPanel = macroPanel(node, state => {
    if (state.detail !== morning?.detail || state.label !== morning?.label) showBrief(false);
    briefToggle.hidden = !state.detail;
    fileGuide.hidden = !state.detail || !!state.delivered;
    fileGuide.textContent = fileGuide.hidden ? '' : state.live
      ? '本機連線每 30 秒重讀所選檔案。LIVE 代表檔案連線狀態。'
      : '目前顯示所選檔案的內容。要查看新版，請重新選檔。';
    macro.pin.classList.toggle('delivered', !!state.delivered);
    morning = state;
    updateMorning();
    macro.pin.classList.toggle('macro-live', state.live);
    macro.pin.title = macro.r.name + ' · ' + state.label;
    macro.pin.setAttribute('aria-label', macro.pin.title);
    macro.entry.setAttribute('aria-label', macro.pin.title);
    if (selected?.id === 'macro' && panel.classList.contains('compact')) updateCompact(read());
  }, initialMorningKey);
  const briefText = briefPanel.querySelector('p:not(.guide)');
  briefText.before(cloudGuide, fileGuide, briefToggle, briefBody);
  briefBody.append(briefText);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) showBrief(false);
  });
  const chair = pins.find(({ r }) => r.id === 'chair');
  const quant = pins.find(({ r }) => r.id === 'quant');
  const riskRoom = pins.find(({ r }) => r.id === 'risk');
  function updateQuant(frame, rebuilt = false) {
    const view = quantView(frame);
    const title = quant.r.name + ' · ' + view.label;
    if (rebuilt || quant.pin.title !== title || quant.pin.dataset.source !== view.source) {
      quant.pin.title = title;
      quant.pin.setAttribute('aria-label', title);
      quant.pin.dataset.source = view.source;
      quant.pin.classList.toggle('quant-live', view.live);
      quant.entry.setAttribute('aria-label', title);
      quant.entry.dataset.source = view.source;
      const heading = el('directory').querySelector('.room[data-id="quant"]');
      if (heading) heading.dataset.source = view.source;
      for (const badge of stage.querySelectorAll('.quant-badge')) {
        badge.textContent = view.badge;
        badge.classList.toggle('stale', view.source === 'stale');
      }
    }
    if (board && (board.connection.textContent !== view.label || board.connection.dataset.source !== view.source)) {
      board.connection.textContent = view.label;
      board.connection.dataset.live = String(view.live);
      board.connection.dataset.source = view.source;
      board.connection.parentElement.dataset.source = view.source;
    }
  }
  function updateRisk(frame, rebuilt = false) {
    const terminalHref = document.querySelector('a.terminal')?.getAttribute('href');
    const view = riskView(frame.department, terminalHref, frame.cloudTasks);
    const weekly = weeklyAlertView(frame.quantWeekly ?? frame.cloudWeekly, terminalHref);
    const active = view.status ? view : (weekly.status ? weekly : view);
    const title = riskRoom.r.name + ' · ' + active.short;
    if (rebuilt || riskRoom.pin.title !== title || riskRoom.pin.dataset.risk !== active.tone) {
      riskRoom.pin.title = title;
      riskRoom.pin.setAttribute('aria-label', title);
      riskRoom.pin.dataset.risk = active.tone;
      riskRoom.pin.classList.toggle('risk-alert', active.tone === 'alert');
      riskRoom.entry.setAttribute('aria-label', title);
      riskRoom.entry.dataset.risk = active.tone;
      const heading = el('directory').querySelector('.room[data-id="risk"]');
      if (heading) heading.dataset.risk = active.tone;
      for (const badge of stage.querySelectorAll('.risk-badge')) {
        badge.textContent = active.badge;
        badge.dataset.risk = active.tone;
      }
    }
    if (board) {
      if (board.risk.textContent !== active.short || board.risk.dataset.risk !== active.tone) {
        board.risk.textContent = active.short;
        board.risk.dataset.risk = active.tone;
        board.risk.parentElement.dataset.risk = active.tone;
      }
      board.updateRisk(view);
    }
  }
  function updateMeetingBadge(frame, rebuilt = false) {
    const label = frame.generating?.autoRunning
      ? frame.generating.step
        ? '自動 #' + frame.generating.step + '/6'
        : '自動辯論中'
      : frame.generating
        ? '辯論中'
        : frame.debate?.state.playing
          ? '辯論回放'
          : frame.liveSession
            ? '研究中'
            : frame.cloudMeeting
              ? '回放'
              : frame.debate?.autoStatus?.status === 'UNCONFIRMED'
                ? '未確認'
                : frame.debate?.unreadCount > 0
                  ? '新成果 ' + frame.debate.unreadCount
                  : '';
    for (const badge of stage.querySelectorAll('.replay-badge')) {
      if (rebuilt || badge.textContent !== label) badge.textContent = label;
    }
  }
  const engRoom = pins.find(({ r }) => r.id === 'eng');
  function updateEng(frame, rebuilt = false) {
    const view = engRoomView(frame.engStatus);
    const title = view.source === 'live' ? engRoom.r.name + ' · ' + view.short : engRoom.r.name;
    if (rebuilt || engRoom.pin.title !== title || engRoom.pin.dataset.eng !== view.tone) {
      engRoom.pin.title = title;
      engRoom.pin.setAttribute('aria-label', title);
      engRoom.pin.dataset.eng = view.tone;
      engRoom.pin.classList.toggle('eng-running', view.tone === 'running');
      engRoom.pin.classList.toggle('eng-alert', view.tone === 'alert');
      engRoom.entry.setAttribute('aria-label', title);
      engRoom.entry.dataset.eng = view.tone;
      const heading = el('directory').querySelector('.room[data-id="eng"]');
      if (heading) heading.dataset.eng = view.tone;
      for (const badge of stage.querySelectorAll('.eng-badge')) {
        badge.textContent = view.badge;
        badge.dataset.eng = view.tone;
      }
    }
  }
  let activeRole, activeRoleSource;
  function updateResearchRoom(role, rebuilt = false, cloud = false) {
    const source = role ? (cloud ? 'cloud' : 'local') : null;
    if (!rebuilt && role === activeRole && source === activeRoleSource) return;
    activeRole = role;
    activeRoleSource = source;
    signalOrder = signals;
    for (const marker of stage.querySelectorAll('.active-research')) marker.remove();
    if (!role) return;
    const { member } = role;
    const lead = signals.find(signal => Number(signal.dataset.id) === member.id);
    if (lead) signalOrder = [lead, ...signals.filter(signal => signal !== lead)];
    const { pin, entry } = pins.find(({ r }) => r.id === member.room);
    const heading = el('directory').querySelector('.room[data-id="' + member.room + '"]');
    for (const target of [pin, entry, heading]) {
      if (!target) continue;
      const marker = node('b', 'active-research', 'LIVE');
      marker.title = (cloud ? '雲端研究執行中 · ' : '私人研究執行中 · ') + member.name;
      marker.setAttribute('aria-label', marker.title);
      if (cloud) marker.dataset.source = 'cloud';
      target.insertBefore(marker, target === heading ? heading.lastElementChild : null);
    }
  }
  const peer = node('button', 'link handoff-peer');
  function updatePeer(handoff) {
    const previous = handoff?.to.id === selected.id;
    const member = previous ? handoff.from : handoff?.from.id === selected.id ? handoff.to : null;
    const label = member ? (previous ? '查看上一階段 · ' : '查看目前負責人 · ') + member.name : '';
    if (peer.textContent === label && peer.hidden === !member) return;
    if (peer === document.activeElement) el('heading').focus({ preventScroll: true });
    peer.hidden = !member;
    peer.textContent = label;
    peer.onclick = member ? () => show({ kind: 'agent', id: member.id, origin: selected.origin }) : null;
  }
  const transfer = node('div', 'research-transfer');
  transfer.hidden = true;
  transfer.setAttribute('aria-hidden', 'true');
  el('labels').prepend(transfer);
  let lastHandoff;
  function drawHandoff(handoff, hits, inside) {
    const from = handoff && hits[handoff.from.id];
    const to = handoff && hits[handoff.to.id];
    const visible = from?.visible && to.visible && inside(from.x, from.y) && inside(to.x, to.y);
    if (transfer.hidden === !!visible) transfer.hidden = !visible;
    if (visible) {
      const dx = to.x - from.x, dy = to.y - from.y;
      const length = Math.hypot(dx, dy);
      const transform = 'translate(' + Math.round(from.x) + 'px, ' + Math.round(from.y) + 'px) rotate(' +
        Math.round(Math.atan2(dy, dx) * 180 / Math.PI) + 'deg)';
      if (transfer.style.transform !== transform) transfer.style.transform = transform;
      const width = Math.max(0, Math.round(length) - 48) + 'px';
      if (transfer.style.width !== width) transfer.style.width = width;
      if (handoff !== lastHandoff && !el('reduced').checked)
        transfer.animate([{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0)' }], { duration: 480 });
    }
    lastHandoff = handoff;
  }
  const signals = staff
    .filter((a) => !a.route || a.id === monitorId)
    .sort((a, b) => Number(b.id === monitorId) - Number(a.id === monitorId))
    .map((a) => {
      const signal = action('signal', 'agent', a.id);
      signal.tabIndex = -1;
      signal.hidden = true;
      signal.setAttribute('aria-label', a.name);
      el('labels').append(signal);
      return signal;
    });
  let signalOrder = signals;
  function updateFloorMenu() {
    el('floorName').textContent = currentFloor.name;
    updateAlerts(floorQueues(read().agents));
    for (const button of options.children)
      button.setAttribute('aria-pressed', Number(button.dataset.id) === currentFloor.id);
    for (const { r, entry, pin } of pins) {
      entry.hidden = !currentFloor.rooms.includes(r.id);
      pin.hidden = true;
    }
  }
  updateFloorMenu();
  refresh(read());
  function switchFloor(floor, locate = false) {
    if (!el('directory').hidden && (locate || floor !== currentFloor))
      el('directory-floor-' + floor.id)?.scrollIntoView({ block: 'start' });
    if (floor === currentFloor) return;
    currentFloor = floor;
    used = null;
    updateFloorMenu();
    transfer.hidden = true;
    for (const signal of signals) signal.hidden = true;
  }
  function toggleMenu(open) {
    menu.hidden = !open;
    el('floor').setAttribute('aria-expanded', open);
  }
  el('count').textContent = staff.length;
  function edit(kind) {
    const a = read().agents[selected.id];
    const controls = detail.querySelector('.controls');
    detail.querySelector('.feedback').textContent = '';
    controls.replaceChildren(choose(a, kind));
    controls.querySelector('input').focus();
  }
  function cancel() {
    const editor = detail.querySelector('.choices');
    if (!editor) return false;
    const a = read().agents[selected.id];
    const buttons = taskControls(a);
    editor.replaceWith(buttons);
    buttons.querySelector('[data-command="' + editor.dataset.edit + '"]').focus();
    return true;
  }
  detail.addEventListener('click', (e) => {
    const control = e.target.closest('[data-command]');
    if (!control || selected?.kind !== 'agent') return;
    let kind = control.dataset.command;
    if (kind === 'cancel') return cancel();
    if (kind === 'assign' || kind === 'return') return edit(kind);
    const a = read().agents[selected.id];
    let choice;
    if (kind === 'commit') {
      kind = detail.querySelector('.choices').dataset.edit;
      choice = Number(detail.querySelector('input:checked').value);
    }
    const ok = decide(a, kind, choice);
    const message = {
      approve: '已核准，任務結案。',
      return: '已退回修改，完成後會再次送審。',
      assign: '已指派給 ' + a.name + '，完成後會自動送審。',
      submit: '已送審，等待核准或退回。',
      resolve: '已排除障礙，完成後會自動送審。',
    }[kind];
    const feedback = detail.querySelector('.feedback');
    feedback.textContent = ok ? message : '任務狀態已變更，請重新確認。';
    detail.querySelector('.controls').replaceChildren();
    refresh(read());
    feedback.focus({ preventScroll: true });
    feedback.scrollIntoView({ block: 'nearest' });
  });
  el('floor').onclick = () => {
    toggleMenu(menu.hidden);
    if (!menu.hidden) {
      menu.scrollTop = 0;
      options.querySelector('[aria-pressed=true]').focus();
    }
  };
  document.addEventListener('pointerdown', (e) => {
    if (!e.target.closest('#floor,#rooms')) toggleMenu(false);
  });
  stage.addEventListener('click', (e) => {
    const b = e.target.closest('[data-kind]');
    if (!b) return;
    const { kind, id } = b.dataset;
    if (kind === 'floor') {
      switchFloor(
        floors.find((floor) => floor.id === Number(id)),
        true
      );
      show(null);
      el('floor').focus();
    } else if (kind === 'agent') show({ kind, id: Number(id) });
    else show({ kind, id });
  });
  function filters(selection, realFirst = false) {
    const bar = node('div', 'filters');
    const query = node('input');
    query.type = 'search';
    query.maxLength = 60;
    query.placeholder = '搜尋姓名、樓層、職稱或任務';
    query.setAttribute('aria-label', query.placeholder);
    query.value = selection.query ?? '';
    const status = node('select');
    status.setAttribute('aria-label', selection.kind === 'agents' ? '成員狀態' : '事件發生時的狀態');
    status.add(new Option('全部狀態', 'ALL'));
    if (selection.kind === 'agents' && realFirst) {
      for (const [value, title] of [
        ['Idle', '待命中'],
        ['Working', '執行中'],
        ['Awaiting approval', '待審閱'],
        ['Blocked', '異常／受阻'],
        ['Completed', '已交付／正常'],
        ['狀態未知', '狀態未知'],
      ]) status.add(new Option(title, value));
    } else {
      for (const [state, title] of Object.entries(stateName)) status.add(new Option(title, state));
      if (selection.kind === 'agents')
        for (const label of ['真實待命', '真實執行中', '狀態未知', '紀錄回放', '資料不可驗證'])
          status.add(new Option(label, label));
    }
    const normalizeStatus = value => (!value || value === 'ALL' || value === '全部狀態') ? '' : value;
    status.value = selection.status || 'ALL';
    const syncFilters = () => {
      selection.query = query.value;
      selection.status = normalizeStatus(status.value);
      changeKey = null;
      refresh(read());
    };
    query.oninput = syncFilters;
    status.addEventListener('change', syncFilters);
    status.addEventListener('input', syncFilters);
    bar.append(query, status);
    if (selection.kind !== 'agents') return [bar];
    const label = node('label', 'line', '活動來源');
    const source = node('select', 'member-source');
    for (const [value, title] of Object.entries(memberSources)) source.add(new Option(title, value));
    source.value = selection.source ?? '';
    const syncSource = () => {
      selection.source = source.value;
      changeKey = null;
      refresh(read());
    };
    source.addEventListener('change', syncSource);
    source.addEventListener('input', syncSource);
    label.append(source);
    return [bar, label];
  }
  function matches(entry, frame = null, realFirst = false) {
    const activeStatus = (!selected.status || selected.status === 'ALL' || selected.status === '全部狀態') ? '' : selected.status;
    if (selected.kind === 'agents') {
      if (!memberMatchesStatus(entry, frame, realFirst, activeStatus)) return false;
    } else if (activeStatus && activeStatus !== (entry.monitor ? entry.monitor.label : entry.state)) {
      return false;
    }
    if (!selected.query) return true;
    const a = staff[entry.id];
    const role = team.find(r => r.member.id === a.id);
    const visibleStatus = selected.kind === 'agents' && realFirst
      ? realMemberStatus(entry, frame).text
      : (entry.monitor?.label ?? stateName[entry.state]);
    const extraTask = selected.kind === 'agents' && realFirst ? '' : entry.task;
    return [a.name, a.role, role?.label, floorOf(a.room).name, extraTask, visibleStatus, entry.department ? '私人研究' : entry.monitor ? '公開監控' : eventTitle(entry)]
      .join(' ')
      .toLowerCase()
      .includes(selected.query.trim().toLowerCase());
  }
  function inboxSummary(department, cloudTasks = null, cloudReviews = null) {
    if (department?.inbox) {
      const pending = Number(department.inbox === 'AWAITING_REVIEW');
      const blocked = Number(department.inbox === 'BLOCKED');
      return '本機研究 · 待閱 ' + pending + ' 件 · 受阻 ' + blocked + ' 件';
    }
    const cloud = cloudReviewView(cloudTasks, cloudReviews, document.querySelector('a.terminal')?.getAttribute('href'));
    if (cloud.source === 'live' && cloud.items.length) {
      return cloud.counts.awaiting
        ? '雲端研究待審閱 ' + cloud.counts.awaiting + (read().cloudMode ? ' 件' : ' 件（至終端機確認）')
        : '雲端研究審閱 · 已核准 ' + cloud.counts.approved + ' · 已退回 ' + cloud.counts.returned;
    }
    return '真實 AOS 審核狀態未知';
  }

  function reviewCenter(next, realFirst = false) {
    const tabs = node('div', 'task-switch');
    const feedback = node('p', 'feedback');
    feedback.setAttribute('role', 'status');
    feedback.tabIndex = -1;
    const content = node('div', 'reviews');
    next.section = realFirst ? 'aos' : (next.section ?? 'queue');
    for (const [name, label] of [['queue', '模擬待辦'], ['history', '審核紀錄'], ['aos', 'AOS 審核']]) {
      const button = node('button', '', label);
      button.dataset.section = name;
      if (name !== 'aos') {
        button.dataset.simTab = 'true';
        button.hidden = realFirst;
      }
      button.setAttribute('aria-pressed', next.section === name);
      button.onclick = () => {
        next.section = name;
        for (const tab of tabs.children) tab.setAttribute('aria-pressed', tab === button);
        feedback.textContent = '';
        refresh(read());
      };
      tabs.append(button);
    }
    detail.append(tabs, feedback, content);
  }
  function reviewItem(a) {
    const item = node('section', 'review-item');
    item.dataset.task = a.id + '-' + a.revision;
    const editor = node('details');
    const reason = node('select');
    reason.setAttribute('aria-label', a.name + ' 退回原因');
    reason.add(new Option('選擇退回原因', ''));
    reasons.forEach((label, i) => reason.add(new Option(label, i)));
    const buttons = node('div', 'commands');
    const approve = node('button', 'confirm', '模擬核准');
    const sendBack = node('button', 'return', '模擬退回');
    sendBack.disabled = true;
    reason.onchange = () => {
      sendBack.disabled = !reason.value;
      approve.disabled = !!reason.value;
    };
    function commit(kind, choice) {
      const ok = decide(a, kind, choice);
      const result = kind === 'approve' ? '已核准' : '已退回 · ' + reasons[choice];
      const feedback = detail.querySelector('.feedback');
      feedback.textContent = ok ? '模擬 · ' + a.name + ' · ' + result : '任務已變更，請重新確認。';
      refresh(read());
      feedback.focus();
    }
    approve.onclick = () => commit('approve');
    sendBack.onclick = () => commit('return', Number(reason.value));
    buttons.append(approve, sendBack);
    editor.append(node('summary', '', '核對與決定'), node('p', '', '驗收重點 · ' + a.jobs[a.job].check), reason, buttons);
    item.append(action('row', 'agent', a.id, avatar(a), info(a.name + ' · ' + a.role, a.task), icon('next')), editor);
    return item;
  }
  function updateReviews(agents, pending, blocked, department, cloudTasks = null, cloudReviews = null, realFirst = false) {
    const tabs = detail.querySelector('.task-switch');
    if (tabs) {
      for (const tab of tabs.querySelectorAll('[data-sim-tab="true"]')) tab.hidden = realFirst;
      if (realFirst && selected.section !== 'aos') {
        selected.section = 'aos';
        for (const tab of tabs.children) tab.setAttribute('aria-pressed', tab.dataset.section === 'aos');
      }
    }
    const content = detail.querySelector('.reviews');
    const section = selected.section;
    const history = section === 'history' ? reviewHistory(agents) : [];
    const terminalHref = document.querySelector('a.terminal')?.getAttribute('href');
    const cloudView = section === 'aos' ? cloudReviewView(cloudTasks, cloudReviews, terminalHref) : null;
    const key = section + '/' + (section === 'history' ? history.map(e => e.serial).join(',') :
      section === 'queue' ? [...pending, ...blocked].map(a => [a.id, a.state, a.revision].join(':')).join(',') :
        [
          department?.inbox, department?.run_id, department?.phase, department?.changed_at,
          cloudView.source, cloudView.head,
          cloudView.items.map(i => [i.taskId, i.state, i.partial, i.reportHref ?? ''].join(':')).join(','),
        ].join('|'));
    if (changeKey === key) return;
    changeKey = key;
    const focused = content.querySelector(':focus');
    const items = new Map([...content.querySelectorAll('.review-item')].map(item => [item.dataset.task, item]));
    content.replaceChildren();
    content.dataset.source = section === 'aos' ? 'unknown' : 'sim';
    if (section === 'aos') {
      const cloudMode = read().cloudMode;
      const inbox = department?.inbox;
      const cloudFirst = !inbox && cloudView.source === 'live';
      content.dataset.source = (inbox || cloudView.source === 'live') ? 'live' : 'unknown';
      content.append(node('strong', '', inboxSummary(department, cloudTasks, cloudReviews)));
      const cloudBox = node('section', 'cloud-review-box');
      cloudBox.dataset.source = cloudView.source;
      const cloudHead = node('strong', 'cloud-review-head', cloudView.head);
      cloudHead.dataset.source = cloudView.source;
      cloudHead.setAttribute('role', 'status');
      cloudBox.append(node('h3', '', '雲端手動研究審閱'), cloudHead);
      if (cloudView.items.length) {
        const list = node('ol', 'task-history-list');
        for (const item of cloudView.items) {
          const li = node('li', 'task-history-row');
          li.dataset.tone = item.tone === 'approved' ? 'complete' : item.tone === 'returned' ? 'blocked' : 'warn';
          const top = node('div', 'task-history-head');
          top.append(node('b', '', item.kindLabel), node('span', 'task-origin', item.day + '（臺北）'));
          const canReview = cloudMode && item.state === 'AWAITING_REVIEW';
          const badge = node('span', 'cloud-task-review', canReview ? '待審閱' : item.label);
          badge.dataset.review = item.tone;
          const meta = node('div', 'task-history-meta');
          const ref = node('code', 'task-ref', '請求 ' + item.taskId.slice(0, 8));
          ref.title = item.taskId;
          meta.append(ref);
          if (item.partial) meta.append(node('span', 'task-origin', '部分交付 · 晨報缺件或過期'));
          if (cloudMode) {
            const review = node('button', 'cloud-jump-link', canReview ? '私人審閱' : '追蹤決議');
            const feedback = node('span', 'task-history-scope');
            feedback.setAttribute('role', 'status');
            review.onclick = () => {
              review.disabled = true;
              feedback.textContent = '正在核對研究狀態…';
              const { port1, port2 } = new MessageChannel();
              const timeout = setTimeout(() => {
                port1.close();
                review.disabled = false;
                feedback.textContent = '雲端 HQ 未回應，請重新登入後再試。';
                const login = node('a', 'cloud-jump-link', '重新登入最新版雲端 HQ');
                login.href = './weekly-hq.html?v=q15b';
                login.target = '_top';
                feedback.append(login);
              }, 2500);
              port1.onmessage = ({ data }) => {
                clearTimeout(timeout);
                port1.close();
                review.disabled = false;
                feedback.textContent = data === 'OPEN' ? '' : '無法核對待審項目，請按上方「重新連接」更新清單。';
              };
              window.parent.postMessage('AOS_REVIEW_' + item.taskId, location.origin, [port2]);
            };
            meta.append(review, feedback);
          }
          if (!canReview && item.reportHref) {
            const jump = node('a', 'cloud-jump-link', item.state === 'AWAITING_REVIEW' ? '至終端機審閱' : '開啟此報告');
            jump.href = item.reportHref;
            jump.target = '_blank';
            jump.rel = 'noopener noreferrer';
            meta.append(jump);
          }
          li.append(top, badge, meta);
          list.append(li);
        }
        cloudBox.append(list);
      }
      const terminalLink = node('a', 'link cloud-review-terminal');
      terminalLink.href = cloudView.href;
      terminalLink.target = '_blank';
      terminalLink.rel = 'noopener noreferrer';
      terminalLink.append(icon('chart'), '前往投資終端機確認審閱');
      if (cloudMode) {
        cloudBox.append(node('small', 'task-history-scope', '待審項目可開啟私人審閱。已核准或退回後，可追蹤決議並另行確認後續研究。'));
        content.append(cloudBox);
        return;
      }
      cloudBox.append(node('small', 'task-history-scope', cloudView.scope), terminalLink);
      if (cloudFirst) {
        const localNote = node('details', 'local-fallback');
        localNote.append(
          node('summary', '', '本機持有人服務（選用）'),
          node('p', '', '若改用本機持有人服務，請從設定連接本機目錄以同步本機待審清單。'),
        );
        content.append(cloudBox, localNote, node('p', 'guide', '此頁唯讀，模擬決定不會送到 AOS；雲端審閱一律於私人終端機確認。'), researchLink(node, show));
        return;
      }
      if (!inbox) {
        content.append(node('p', '', '請從設定連接本機持有人服務，確認待審清單已同步。'));
      } else {
        const item = node('div', 'review-record');
        const stamp = new Date(department.changed_at).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false });
        const message = inbox === 'AWAITING_REVIEW' ? '持倉報告待閱。請至本機終端機查看三位成員的研究與複核結果。' :
          inbox === 'BLOCKED' ? '研究受阻，沒有可審閱的報告。請在本機檢查資料與授權。' :
          department.state === 'RUNNING' ? '研究進行中，尚未送審。' : '本機服務待命。';
        item.append(node('p', '', message), node('time', '', '狀態更新（臺北）' + stamp));
        const grants = node('button', 'link', '核對私人授權');
        grants.onclick = () => show({ kind: 'grants' });
        content.append(item, grants);
      }
      content.append(cloudBox, node('p', 'guide', '此頁唯讀，模擬決定不會送到 AOS；雲端審閱一律於私人終端機確認。'), researchLink(node, show));
      return;
    }
    if (section === 'history') {
      const { scene } = read();
      content.append(node('p', 'guide', '僅列出每位成員最近四筆模擬動態中的核准與退回。'));
      if (!history.length) content.append(node('p', '', '近期沒有模擬審核紀錄。'));
      for (const e of history) {
        const stamp = simStamp(e.at, scene);
        const record = node('div', 'review-record');
        record.append(node('time', '', stamp.day + ' · ' + stamp.time),
          info(staff[e.id].name + ' · ' + eventTitle(e), e.task), node('p', '', e.note));
        content.append(record);
      }
      return;
    }
    const list = node('div', 'list queue');
    for (const a of pending) list.append(items.get(a.id + '-' + a.revision) ?? reviewItem(a));
    content.append(node('p', 'guide', '展開「核對與決定」可直接核准或退回模擬任務。點選成員查看詳情。'),
      node('h3', '', pending.length ? pending.length + ' 項模擬任務待核准' : '目前沒有待核准的模擬任務'), list);
    if (blocked.length) content.append(node('h3', '', blocked.length + ' 項受阻 · 選取成員查看原因'), roster(blocked));
    if (focused?.isConnected) focused.focus({ preventScroll: true });
  }
  const narrow = matchMedia('(max-width: 680px)');
  const fold = el('foldPanel');
  const foldLabel = el('foldLabel');
  let scrollBeforeFold = 0;
  function compactSummary(frame) {
    if (board) return board.compactSummary(frame.department);
    const realFirst = isRealFirstMode(frame, Boolean(frame.showSimTasks));
    const { id, kind } = selected;
    if (kind === 'agent') {
      const agent = frame.agents[id];
      if (realFirst) return [agent.name, realMemberStatus(agent, frame).text];
      const person = frame.scene.people[id];
      const status = person.discussion ? (person.sitting ? person.label : '前往會議室') : stateText(agent);
      return [agent.name, (agent.monitor ? '' : '模擬 · ') + status];
    }
    const name = el('heading').textContent;
    if (activeRole?.member.room === id) {
      const cloudVisual = cloudRoleVisual(frame);
      return [name, frame.department?.active ? departmentText(frame.department) : (cloudVisual?.head ?? departmentText(frame.department))];
    }
    if (id === 'macro') return [name, morning.label];
    if (id === 'chair') return [name, inboxSummary(frame.department, frame.cloudTasks, frame.cloudReviews)];
    if (id === 'quant') return [name, quantView(frame).label];
    if (id === 'risk') {
      const risk = riskView(frame.department, './index.html', frame.cloudTasks);
      if (risk.status) return [name, risk.head];
      const weekly = weeklyAlertView(frame.quantWeekly ?? frame.cloudWeekly, './index.html');
      if (weekly.status) return [name, weekly.head];
      const cro = croResearchView(frame.croStatus, './index.html');
      if (cro.source !== 'unknown') return [name, cro.head];
    }
    if (id === 'audit') {
      const sv = shadowResearchView(frame.shadowStatus, './index.html');
      if (sv.source !== 'unknown') return [name, sv.head];
    }
    if (id === 'ops') {
      const ov = opsRoomView(frame.opsStatus);
      if (ov.source === 'live') return [name, ov.short];
    }
    if (id === 'eng') {
      const ev = engRoomView(frame.engStatus);
      if (ev.source === 'live') return [name, ev.short];
    }
    if (id === 'meeting') {
      if (frame.generating?.autoRunning) {
        return [
          name,
          frame.generating.step
            ? '自動三模型 · 第 ' + frame.generating.step + '/6 步' + (frame.generating.model ? '（' + frame.generating.model + '）' : '')
            : '自動三模型辯論 · 進行中',
        ];
      }
      if (frame.generating) return [name, (frame.generating.panel ? '三模型' : 'Gemini') + ' · 生成中'];
      if (frame.debate?.state.playing) return [name, (frame.debate.state.models ? '三模型' : 'Gemini') + ' · 辯論回放'];
      if (frame.liveSession) return [name, '雲端研究中 · 已入席 ' + frame.scene.liveGroup.present.length + ' / 3'];
      if (frame.debate?.autoStatus?.status === 'UNCONFIRMED') return [name, '自動研究 · 結果未確認（已停止動畫）'];
      if (frame.debate?.unreadCount > 0) return [name, '自動研究 · ' + frame.debate.unreadCount + ' 筆未讀成果'];
      if (realFirst) return [name, frame.cloudMeeting ? '研究協作回放' : '待命中'];
      const group = frame.scene.discussions[0];
      const status = group ? '入座 ' + group.present.length + '/' + group.members.length + ' · ' + group.name : '目前沒有會議';
      return [name, '模擬 · ' + status + (frame.cloudMeeting ? ' · 研究協作回放' : '')];
    }
    const members = frame.agents.filter(a => a.room === id);
    if (realFirst) return [name, '編制 ' + members.length + ' 人 · 真實優先'];
    const pending = members.filter(a => a.state === 'Awaiting approval').length;
    const blocked = members.filter(a => a.state === 'Blocked').length;
    return [name, '編制 ' + members.length + ' 人 · 模擬待核准 ' + pending + ' · 受阻 ' + blocked];
  }
  function updateCompact(frame) {
    const [name, status] = compactSummary(frame);
    const source = selected?.kind === 'room' && selected.id === 'quant' ? quantView(frame).source : null;
    if (source) fold.dataset.source = source;
    else delete fold.dataset.source;
    const daily = board ? board.dailyTone : null;
    if (daily) fold.dataset.daily = daily;
    else delete fold.dataset.daily;
    const risk = selected?.kind === 'room' && selected.id === 'risk'
      ? (() => {
        const personal = riskView(frame.department, './index.html', frame.cloudTasks);
        if (personal.status) return personal;
        const weekly = weeklyAlertView(frame.quantWeekly ?? frame.cloudWeekly, './index.html');
        return weekly.status ? weekly : personal;
      })()
      : null;
    if (risk?.status) fold.dataset.risk = risk.tone;
    else delete fold.dataset.risk;
    const label = name + '，' + status + '，展開詳情';
    if (fold.getAttribute('aria-label') === label) return;
    fold.setAttribute('aria-label', label);
    foldLabel.replaceChildren(node('b', '', name), node('small', '', status));
  }
  function setCompact(compact) {
    if (compact) {
      if (selected.id === 'macro') showBrief(false);
      scrollBeforeFold = panel.scrollTop;
    }
    panel.classList.toggle('compact', compact);
    fold.setAttribute('aria-expanded', String(!compact));
    detail.hidden = compact;
    el('heading').hidden = compact;
    if (compact) updateCompact(read());
    else {
      foldLabel.textContent = '收合';
      fold.removeAttribute('aria-label');
      delete fold.dataset.source;
      delete fold.dataset.daily;
      delete fold.dataset.risk;
      panel.scrollTop = scrollBeforeFold;
    }
  }
  function locateMember() {
    const person = read().scene.people[selected.id];
    if (person.floorId == null || !el('directory').hidden) return;
    switchFloor(floors.find(floor => floor.id === person.floorId));
    if (narrow.matches) {
      setCompact(true);
      fold.focus({ preventScroll: true });
    }
    locate(currentFloor, person, narrow.matches ? 0 : stage.clientWidth - panel.offsetLeft);
  }
  function updateLocator(frame) {
    const button = detail.querySelector('.locate-person');
    const floor = frame.scene.people[selected.id].floorId;
    const text = floor == null ? '搭梯中' : '定位 ' + floor + 'F';
    if (button.textContent === text) return;
    button.textContent = text;
    button.disabled = floor == null;
    button.setAttribute('aria-label', floor == null ? '搭梯中，抵達後可定位' : '定位成員至 ' + floor + 'F');
  }
  function syncFold() {
    if (panel.classList.contains('compact')) setCompact(false);
    fold.hidden = !narrow.matches || !el('directory').hidden || !['agent', 'room', 'tasks'].includes(selected?.kind);
    if (fold.hidden && document.activeElement === fold) el('heading').focus({ preventScroll: true });
  }
  fold.onclick = () => setCompact(!panel.classList.contains('compact'));
  narrow.addEventListener('change', syncFold);
  function show(next, back = false) {
    if (selected?.id === 'macro') showBrief(false);
    if (!selected && next) restore = menu.hidden ? document.activeElement : el('floor');
    if (next?.kind === 'agent') {
      const physical = read().scene.people[next.id].floorId;
      const home = floorOf(staff[next.id].room);
      switchFloor(el('directory').hidden ? (floors.find((f) => f.id === physical) ?? home) : home);
    }
    if (next?.kind === 'room') switchFloor(floorOf(next.id));
    toggleMenu(false);
    if (!back && next?.kind === 'agent' && selected?.kind !== 'agent') next.origin = selected;
    prior = next?.origin ?? null;
    if (next?.kind === 'research') prior = selected;
    if (next?.kind === 'grants') prior = next.role || ['tasks', 'pending', 'room'].includes(selected?.kind) ? selected : { kind: 'settings' };
    board = null;
    selected = next;
    syncFold();
    const kind = next?.kind;
    for (const id of ['office', 'agents', 'tasks', 'pending', 'activity', 'settings']) {
      el(id).setAttribute('aria-pressed', id === 'office' ? !next || kind === 'room' || kind === 'agent' : id === kind);
    }
    for (const { pin, r } of pins) pin.classList.toggle('selected', kind === 'room' && next.id === r.id);
    el('tooltip').hidden = true;
    panel.hidden = !next;
    el('preferences').hidden = kind !== 'settings';
    invalidate();
    if (!next) {
      detail.replaceChildren();
      el('preferences').hidden = true;
      if (restore?.isConnected && !restore.closest('[hidden]')) restore.focus({ preventScroll: true });
      else el('office').focus();
      restore = null;
      return;
    }
    el('back').hidden = !prior;
    detail.hidden = kind === 'settings';
    detail.replaceChildren();
    panel.scrollTop = 0;
    const frame = read();
    const realFirst = isRealFirstMode(frame, Boolean(frame.showSimTasks));
    const room = rooms.find((r) => r.id === next.id);
    const heading = {
      agents: '總部成員',
      tasks: '任務中心',
      research: '模擬研究與審閱',
      pending: realFirst ? 'AOS 審核中心' : '核准與退回中心',
      activity: realFirst ? '辦公室動態 · 真實優先' : '辦公室動態 · 模擬活動',
      room: room?.name,
      agent: '成員資料',
      settings: '設定',
      grants: '私人資產授權',
    };
    el('heading').textContent = heading[kind];
    if (kind === 'research') {
      research.show(next.role?.kind);
      detail.append(research.panel);
    }
    if (kind === 'pending') reviewCenter(next, realFirst);
    if (kind === 'tasks') {
      board = taskPanel(node, next, session, show, taskId => meetingActions?.select(taskId), frame.cloudMode);
      board.setRealMode(realFirst);
      updateMorning();
      detail.append(board.panel);
    }
    if (kind === 'grants') {
      if (next.plan === 'daily') detail.append(node('p', 'guide grant-context',
        '請連接以 --tw-close 啟動的持有人服務，在「台股盤後分析」核對六份授權，再按「產生個人研究日報」並確認。若沒有此按鈕，請核對服務版本與模式。開啟此頁不會授權或產生日報。'));
      if (next.plan === 'tw-close') detail.append(node('p', 'guide grant-context',
        '請連接以 --tw-close 啟動的持有人服務，確認出現「台股盤後分析」。若只看到一般持倉分析，請先核對服務模式。開啟此頁不會授權或執行分析。'));
      if (next.role) detail.append(node('p', 'guide grant-context', next.role.member.name + ' · ' + next.role.label +
        '。請在共用授權面板核對成員、持倉與個人研究用途。開啟此頁不會授權或執行分析。'));
      const disconnect = node('button', 'link dept-disconnect', '中斷團隊狀態連線');
      disconnect.onclick = () => {
        dispatch = null;
        deptConnection.stop();
      };
      const schedule = node('p', 'dept-status');
      schedule.setAttribute('role', 'status');
      detail.append(schedule, disconnect, grantPanel(node, deptConnection, nextDispatch => {
        dispatch = nextDispatch;
        invalidate();
      }));
    }
    if (kind === 'agents' || kind === 'activity') {
      if (kind === 'activity') {
        const note = node('section', 'real-activity-note');
        note.hidden = !realFirst;
        const actions = node('div', 'real-activity-actions');
        const goTasks = node('button', 'link', '開啟 AOS 任務');
        goTasks.onclick = () => show({ kind: 'tasks', tab: 'aos', origin: next });
        const goReviews = node('button', 'link', '開啟 AOS 審核');
        goReviews.onclick = () => show({ kind: 'pending', section: 'aos', origin: next });
        actions.append(goTasks, goReviews);
        note.append(
          node('strong', '', '真實優先模式 · 已隱藏模擬動態'),
          node('p', '', '連線至雲端 HQ 或投資終端機時，辦公室僅保留 3D 走動氛圍，不顯示假任務與模擬核准紀錄。若需檢視練習動態，可在「設定」開啟「連線時仍顯示模擬假任務與核准」。'),
          actions
        );
        detail.append(note);
      }
      detail.append(...filters(next, realFirst), node('h3', 'summary'), node('div', kind === 'agents' ? 'members' : 'timeline'));
    }
    if (kind === 'room') {
      const agents = frame.agents.filter((a) => a.room === room.id);
      if (room.id === 'macro') {
        const compass = node('section', 'macro-compass-status');
        compass.setAttribute('role', 'status');
        detail.append(briefPanel, compass);
      }
      if (room.id === 'quant') {
        const status = node('section', 'quant-status');
        status.setAttribute('role', 'status');
        detail.append(status);
      }
      if (room.id === 'risk') {
        const status = node('section', 'risk-status');
        status.setAttribute('role', 'status');
        const weekly = node('section', 'weekly-alert-status');
        weekly.setAttribute('role', 'status');
        const cro = node('section', 'cro-research-status');
        cro.setAttribute('role', 'status');
        detail.append(status, weekly, cro);
      }
      if (room.id === 'audit') {
        const shadow = node('section', 'shadow-research-status');
        shadow.setAttribute('role', 'status');
        detail.append(shadow);
      }
      if (room.id === 'chair') {
        const inbox = node('button', 'link chair-inbox');
        inbox.onclick = () => show({ kind: 'pending', section: 'aos', origin: next });
        detail.append(inbox);
      }
      if (room.id === 'meeting') {
        const meetingStage = node('section', 'meeting-stage');
        meetingStage.hidden = true;
        detail.append(meetingStage);
        if (frame.debate) detail.append(debatePanel(node, frame.debate));
        const replay = node('section', 'meeting-replay');
        replay.dataset.source = 'unknown';
        const panel = node('section', 'meeting-panel');
        panel.dataset.source = 'sim';
        panel.hidden = realFirst;
        const agenda = meetingAgenda(node, frame.cloudMode);
        if (next.origin?.kind === 'tasks') detail.append(replay, agenda, panel);
        else detail.append(agenda, replay, panel);
      }
      if (room.id === 'ops') {
        const opsBox = node('section', 'ops-status');
        opsBox.setAttribute('role', 'status');
        detail.append(opsBox);
      }
      if (room.id === 'eng') {
        const eng = node('section', 'eng-status');
        eng.setAttribute('role', 'status');
        detail.append(eng);
      }
      detail.append(node('h3', 'summary'), roster(agents));
    }
    if (kind === 'agent') {
      const a = frame.agents[next.id];
      const home = rooms.find((r) => r.id === a.room);
      const identity = node('div', 'identity'),
        line = node('div', 'line'),
        progress = node('progress');
      progress.max = 100;
      progress.setAttribute('aria-label', '模擬任務進度');
      identity.append(avatar(a), info(a.name, a.role + ' · ' + home.name + ' · ' + floorOf(a.room).name));
      const locator = node('button', 'locate-person');
      locator.onclick = locateMember;
      identity.append(locator);
      if (a.department) {
        const research = memberResearch(node, team.find(r => r.member.id === a.id), session, show, true);
        research.querySelector('.dept-status').after(peer);
        detail.append(identity, state(a), research, roomButton(home, 'link', '查看部門'));
        refresh(frame);
        el('heading').focus({ preventScroll: true });
        return;
      }
      if (a.monitor) {
        detail.append(identity, monitorPanel(connection), roomButton(home, 'link', '查看部門'));
        refresh(frame);
        el('heading').focus({ preventScroll: true });
        return;
      }
      line.append(state(a), node('span', 'task-action'), node('b', 'percent'));
      const feedback = node('p', 'feedback');
      feedback.setAttribute('role', 'status');
      feedback.tabIndex = -1;
      const task = node('section', 'assignment');
      task.append(
        node('h3', '', '模擬任務'),
        node('div', 'task'),
        node('p', 'check'),
        line,
        progress,
        node('p', 'blocker')
      );
      detail.append(identity);
      const role = team.find(r => r.member.id === a.id);
      if (role) detail.append(memberResearch(node, role, session, show));
      if (a.id === 7) {
        const croCard = node('section', 'cro-member-status');
        croCard.hidden = true;
        detail.append(croCard);
      }
      if (a.id === 10) {
        const macroCard = node('section', 'macro-member-status');
        macroCard.hidden = true;
        detail.append(macroCard);
      }
      if (a.id === 11 || a.id === 13) {
        const engCard = node('section', 'eng-member-status');
        engCard.hidden = true;
        detail.append(engCard);
      }
      if (a.id === 12) {
        const shadowCard = node('section', 'shadow-member-status');
        shadowCard.hidden = true;
        detail.append(shadowCard);
      }
      if (a.id === 15) {
        const opsCard = node('section', 'ops-member-status');
        opsCard.hidden = true;
        detail.append(opsCard);
      }
      const realCard = node('section', 'real-member-card');
      realCard.dataset.source = 'real-first';
      realCard.hidden = !realFirst;
      detail.append(
        realCard,
        task,
        node('div', 'controls'),
        feedback,
        node('h3', 'sim-timeline-head', '近期模擬動態'),
        node('div', 'timeline'),
        roomButton(home, 'link', '查看部門')
      );
    }
    changeKey = null;
    refresh(frame);
    el('heading').focus({ preventScroll: true });
  }
  function syncPersonChip(label, frame, realFirst) {
    const a = frame.agents[label.dataset.person];
    if (!a) return;
    if (a.department && !label.dataset.live) {
      const role = label.closest('.row')?.querySelector('small');
      if (role) role.textContent = roleText(a);
    }
    if (realFirst) {
      const st = realMemberStatus(a, frame);
      if (label.textContent !== st.text || label.dataset.realTone !== st.tone || label.dataset.state !== 'RealFirst') {
        label.dataset.state = 'RealFirst';
        label.dataset.realTone = st.tone;
        label.textContent = st.text;
        if (a.monitor) label.dataset.live = String(a.monitor.live);
      }
      return;
    }
    if (label.dataset.realTone) delete label.dataset.realTone;
    if (label.dataset.state !== a.state || (a.monitor && label.textContent !== stateText(a))) {
      label.dataset.state = a.state;
      label.textContent = stateText(a);
      if (a.monitor) label.dataset.live = String(a.monitor.live);
    }
  }
  function refresh(frame) {
    const realFirst = isRealFirstMode(frame, Boolean(frame.showSimTasks));
    const queues = floorQueues(frame.agents);
    updateAlerts(queues, realFirst);
    updateQuant(frame);
    updateRisk(frame);
    updateEng(frame);
    updateMeetingBadge(frame);
    const pending = floors.flatMap((floor) => queues.get(floor).pending);
    const blocked = floors.flatMap((floor) => queues.get(floor).blocked);
    const terminalHref = document.querySelector('a.terminal')?.getAttribute('href');
    const cloudReview = cloudReviewView(frame.cloudTasks, frame.cloudReviews, terminalHref);
    const localAttention = ['AWAITING_REVIEW', 'BLOCKED'].includes(frame.department?.inbox);
    const attention = localAttention || cloudReview.counts.awaiting > 0;
    if (chair.pin.classList.contains('attention') !== attention) chair.pin.classList.toggle('attention', attention);
    const summary = inboxSummary(frame.department, frame.cloudTasks, frame.cloudReviews);
    if (board && board.inbox.textContent !== summary) {
      board.inbox.textContent = summary;
      board.inbox.classList.toggle('attention', attention);
    }
    const localRole = team.find(r => r.actor === frame.department?.active);
    const cloudVisual = cloudRoleVisual(frame);
    const role = localRole ?? cloudVisual?.role ?? null;
    updateResearchRoom(role, false, !localRole && !!cloudVisual?.role);
    if (board) {
      board.setRealMode(realFirst);
      if (frame.department) board.updateHistory(frame.department.history);
      const label = role ? '查看負責人 · ' + role.member.name :
        localAttention ? (frame.department.inbox === 'BLOCKED' ? '查看受阻研究' : '查看待閱研究') : '核對私人授權';
      if (board.teamAction.textContent !== label) {
        board.teamAction.textContent = label;
        board.teamAction.onclick = () => show(role ? { kind: 'agent', id: role.member.id } :
          localAttention ? { kind: 'pending', section: 'aos', origin: selected } : { kind: 'grants' });
      }
    }
    const chairTitle = chair.r.name + ' · ' + summary;
    if (chair.pin.title !== chairTitle) {
      chair.pin.title = chairTitle;
      chair.pin.setAttribute('aria-label', chairTitle);
      chair.entry.setAttribute('aria-label', chairTitle);
    }
    const counter = el('pendingCount');
    const warning = el('blockedCount');
    const realCounts = realFirst ? realPendingCounts(frame) : null;
    const pendCount = realFirst ? realCounts.pending : pending.length;
    const blockCount = realFirst ? realCounts.blocked : blocked.length;
    const badgeKey = [realFirst ? 'r' : 's', pendCount, blockCount].join(':');
    if (counter.dataset.key !== badgeKey) {
      counter.dataset.key = badgeKey;
      counter.textContent = pendCount;
      counter.hidden = realFirst && !pendCount;
      warning.textContent = blockCount;
      warning.hidden = !blockCount;
      warning.title = realFirst ? '異常或受阻 ' + blockCount + ' 件' : '受阻 ' + blockCount + ' 件';
      el('pending').setAttribute('aria-label', (realFirst ? 'AOS 待審閱 ' : '待核准 ') + pendCount + ' 件，' + warning.title);
    }
    for (const label of stage.querySelectorAll('[data-person]')) syncPersonChip(label, frame, realFirst);
    const teamView = cloudTeamView(frame);
    const fullDept = departmentText(frame.department);
    const dailyView = dailyTaskView(frame.department, fullDept);
    for (const line of detail.querySelectorAll('.dept-status')) {
      const cloud = line.closest('.research-team') && teamView;
      const message = cloud ? cloud.head : line.dataset.splitDaily ? dailyView.team : fullDept;
      if (line.textContent !== message) line.textContent = message;
      const live = String(cloud ? cloud.live : !!frame.department && frame.department.state !== 'UNKNOWN');
      if (line.dataset.live !== live) line.dataset.live = live;
    }
    if (!frame.department || frame.department.state === 'UNKNOWN') dispatch = null;
    else if (dispatch && Array.isArray(frame.department.tasks) && frame.department.tasks.some(t => t.request_id === dispatch.id))
      dispatch = null;
    if (board) {
      board.updateDaily(dailyView);
      board.updateTasks(taskHistoryView(frame.department, dispatch));
      board.updateCloudTasks(
        cloudTasksView(frame.cloudTasks, terminalHref, frame.cloudReviews),
        !!(frame.department && frame.department.state !== 'UNKNOWN'),
      );
    }
    for (const line of detail.querySelectorAll('.dept-member')) {
      const a = frame.agents[line.dataset.member];
      const message = teamView ? cloudRoleLabel(teamView, line.dataset.actor) : a.department ? stateText(a) : realFirst ? '待命中' : '模擬活動';
      if (line.textContent !== message) line.textContent = message;
    }
    const disconnect = detail.querySelector('.dept-disconnect');
    if (disconnect && disconnect.hidden === deptConnection.connected) disconnect.hidden = !deptConnection.connected;
    const monitor = frame.agents[monitorId].monitor;
    if (monitor.live) lastLiveAt = monitor.at;
    else if (lastLiveAt != null && (monitor.label !== '狀態未知' || Date.now() - lastLiveAt <= 15000))
      lastLiveAt = undefined;
    if (!selected) return;
    if (selected.kind === 'agent') updateLocator(frame);
    if (board) board.update(frame.agents, lastLiveAt);
    if (panel.classList.contains('compact')) updateCompact(frame);
    if (board) return;
    if (selected.kind === 'agent' && frame.agents[selected.id].department) return updatePeer(frame.department?.handoff);
    if (selected.kind === 'agent' && selected.id === monitorId) {
      monitorResult(detail.querySelector('.monitor-panel'), frame.agents[monitorId].monitor);
      return;
    }
    if (selected.kind === 'room') {
      if (selected.id === 'macro') {
        const compassBox = detail.querySelector('.macro-compass-status');
        if (compassBox) {
          const mView = macroCompassView(frame.macroCompass, terminalHref);
          const mKey = [mView.source, mView.tone, mView.head, mView.summary, mView.href].join('|');
          if (compassBox.dataset.key !== mKey) {
            compassBox.dataset.key = mKey;
            compassBox.dataset.source = mView.source;
            compassBox.dataset.compass = mView.tone;
            const head = node('strong', 'macro-compass-head', mView.head);
            head.dataset.compass = mView.tone;
            const jump = node('a', 'link macro-compass-jump');
            jump.href = mView.href;
            jump.target = '_blank';
            jump.rel = 'noopener noreferrer';
            jump.append(icon('chart'), '至投資終端機查看景氣羅盤（需登入）');
            compassBox.replaceChildren(head, node('p', '', mView.summary), jump, node('small', '', mView.scope));
          }
        }
      }
      if (selected.id === 'quant') {
        const status = detail.querySelector('.quant-status');
        const view = quantView(frame);
        const key = [view.source, view.label, ...view.lines, view.guide ?? '', view.note].join('|');
        if (status.dataset.key !== key) {
          status.dataset.key = key;
          status.dataset.source = view.source;
          const title = node('strong', 'quant-head', view.label);
          title.dataset.live = String(view.live);
          title.dataset.source = view.source;
          const parts = [title, ...view.lines.map(text => node('p', '', text))];
          if (view.lines.some(line => line.startsWith('研究週報 · '))) {
            const jump = node('a', 'link', '至投資終端機查看週報');
            jump.href = './index.html#aos-weekly-brief';
            jump.target = '_blank';
            jump.rel = 'noopener noreferrer';
            parts.push(jump);
          }
          if (view.guide) parts.push(node('p', 'guide', view.guide));
          parts.push(node('small', '', view.note));
          status.replaceChildren(...parts);
        }
      }
      if (selected.id === 'risk') {
        const status = detail.querySelector('.risk-status');
        const view = riskView(frame.department, terminalHref, frame.cloudTasks);
        const key = [view.source, view.tone, view.head, view.body, view.scope, view.href, view.reportHref ?? '', view.alertsHref ?? ''].join('|');
        if (status.dataset.key !== key) {
          status.dataset.key = key;
          status.dataset.source = view.source;
          status.dataset.risk = view.tone;
          const title = node('strong', 'risk-head', view.head);
          title.dataset.risk = view.tone;
          const actionsBox = node('div', 'risk-actions');
          if (view.reportHref) {
            const reportJump = node('a', 'link risk-jump-report');
            reportJump.href = view.reportHref;
            reportJump.target = '_blank';
            reportJump.rel = 'noopener noreferrer';
            reportJump.append(icon('chart'), '開啟此筆報告正文');
            actionsBox.append(reportJump);
          }
          if (view.alertsHref) {
            const alertsJump = node('a', 'link risk-jump-alerts');
            alertsJump.href = view.alertsHref;
            alertsJump.target = '_blank';
            alertsJump.rel = 'noopener noreferrer';
            alertsJump.append(icon('shield'), '開啟風險提醒設定');
            actionsBox.append(alertsJump);
          }
          const grants = node('button', 'link risk-grants', '核對私人授權');
          grants.onclick = () => show({ kind: 'grants' });
          const terminal = node('a', 'link risk-terminal');
          terminal.href = view.href;
          terminal.target = '_blank';
          terminal.rel = 'noopener noreferrer';
          terminal.append(icon('chart'), '開啟投資終端機（需登入）');
          if (view.origin === 'cloud') {
            actionsBox.append(terminal);
            const localGrants = node('details', 'local-fallback');
            localGrants.append(node('summary', '', '本機私人授權（選用）'), grants);
            status.replaceChildren(title, node('p', '', view.body), node('small', '', view.scope), actionsBox, localGrants);
          } else {
            actionsBox.append(grants, terminal);
            status.replaceChildren(title, node('p', '', view.body), node('small', '', view.scope), actionsBox);
          }
        }
        const weeklyBox = detail.querySelector('.weekly-alert-status');
        if (weeklyBox) {
          const wView = weeklyAlertView(frame.quantWeekly ?? frame.cloudWeekly, terminalHref);
          const wKey = [wView.source, wView.status ?? '', wView.tone, wView.head, wView.body, wView.briefHref ?? ''].join('|');
          if (weeklyBox.dataset.key !== wKey) {
            weeklyBox.dataset.key = wKey;
            weeklyBox.dataset.source = wView.source;
            weeklyBox.dataset.risk = wView.tone;
            weeklyBox.dataset.alert = wView.status ?? '';
            const wTitle = node('strong', 'weekly-alert-head', wView.head);
            wTitle.dataset.risk = wView.tone;
            const wParts = [node('h3', '', '研究週報異常提醒（Q-7／Q-8）'), wTitle, node('p', '', wView.body), node('small', '', wView.scope)];
            if (wView.briefHref) {
              const briefLink = node('a', 'link weekly-alert-brief');
              briefLink.href = wView.briefHref;
              briefLink.target = '_blank';
              briefLink.rel = 'noopener noreferrer';
              briefLink.append(icon('chart'), '至投資終端機查看週報');
              wParts.push(briefLink);
            }
            weeklyBox.replaceChildren(...wParts);
          }
        }
        const croBox = detail.querySelector('.cro-research-status');
        if (croBox) {
          const cView = croResearchView(frame.croStatus, terminalHref);
          const cKey = [
            cView.source, cView.tone, cView.head, cView.summary, cView.href,
            ...cView.metrics.map(m => m.label + ':' + m.value),
          ].join('|');
          if (croBox.dataset.key !== cKey) {
            croBox.dataset.key = cKey;
            croBox.dataset.source = cView.source;
            croBox.dataset.cro = cView.tone;
            const cHead = node('strong', 'cro-head', cView.head);
            cHead.dataset.cro = cView.tone;
            const cParts = [node('h3', '', 'CRO 交易觀察與反事實研究（Leo Scott · 風險分析）'), cHead, node('p', '', cView.summary)];
            if (cView.metrics.length) {
              const dl = node('dl', 'cro-grid');
              for (const m of cView.metrics) {
                dl.append(node('dt', '', m.label), node('dd', '', m.value));
              }
              cParts.push(dl);
            }
            const cJump = node('a', 'link cro-terminal');
            cJump.href = cView.href;
            cJump.target = '_blank';
            cJump.rel = 'noopener noreferrer';
            cJump.append(icon('shield'), '至投資終端機查看 CRO 研究詳情（需登入）');
            cParts.push(cJump, node('small', '', cView.scope));
            croBox.replaceChildren(...cParts);
          }
        }
      }
      if (selected.id === 'audit') {
        const shadowBox = detail.querySelector('.shadow-research-status');
        if (shadowBox) {
          const sView = shadowResearchView(frame.shadowStatus, terminalHref);
          const sKey = [
            sView.source, sView.tone, sView.head, sView.summary, sView.href,
            ...sView.metrics.map(m => m.label + ':' + m.value),
          ].join('|');
          if (shadowBox.dataset.key !== sKey) {
            shadowBox.dataset.key = sKey;
            shadowBox.dataset.source = sView.source;
            shadowBox.dataset.shadow = sView.tone;
            const sHead = node('strong', 'shadow-head', sView.head);
            sHead.dataset.shadow = sView.tone;
            const sParts = [node('h3', '', 'AI 影子研究與樣本外稽核（Ravi Sen · 統計稽核）'), sHead, node('p', '', sView.summary)];
            if (sView.metrics.length) {
              const dl = node('dl', 'shadow-grid');
              for (const m of sView.metrics) {
                dl.append(node('dt', '', m.label), node('dd', '', m.value));
              }
              sParts.push(dl);
            }
            const sJump = node('a', 'link shadow-terminal');
            sJump.href = sView.href;
            sJump.target = '_blank';
            sJump.rel = 'noopener noreferrer';
            sJump.append(icon('checklist'), '至投資終端機查看影子研究詳情（需登入）');
            sParts.push(sJump, node('small', '', sView.scope));
            shadowBox.replaceChildren(...sParts);
          }
        }
      }
      if (selected.id === 'chair') {
        const button = detail.querySelector('.chair-inbox');
        const label = inboxSummary(frame.department, frame.cloudTasks, frame.cloudReviews) + ' · 查看 AOS 審核';
        if (button.textContent !== label) button.textContent = label;
      }
      if (selected.id === 'meeting') {
        detail.querySelector('.debate')?.render(frame);
        const simMeeting = detail.querySelector('.meeting-panel');
        if (simMeeting) simMeeting.hidden = realFirst || Boolean(frame.liveSession);
        detail.querySelector('.meeting-replay').hidden = Boolean(frame.liveSession);
        updateMeetingStage(detail.querySelector('.meeting-stage'), frame);
        updateMeetingReplay(detail.querySelector('.meeting-replay'), frame, show, selected, meetingActions);
        if (!realFirst) updateMeetings(simMeeting, frame);
      }
      if (selected.id === 'ops') {
        const opsBox = detail.querySelector('.ops-status');
        if (opsBox) {
          const oView = opsRoomView(frame.opsStatus);
          const oKey = [
            oView.source, oView.tone, oView.head, oView.summary,
            ...oView.items.map(i => i.name + ':' + i.health + ':' + i.timeText),
          ].join('|');
          if (opsBox.dataset.key !== oKey) {
            opsBox.dataset.key = oKey;
            opsBox.dataset.source = oView.source;
            opsBox.dataset.ops = oView.tone;
            const oHead = node('strong', 'ops-head', oView.head);
            oHead.dataset.ops = oView.tone;
            const oParts = [node('h3', '', '排程健康看板（Max Cole · 研究協調）'), oHead, node('p', '', oView.summary)];
            if (oView.items.length) {
              for (const [cadence, prefix] of [['daily', '每日／平日排程'], ['weekly', '每週例行排程']]) {
                const subset = oView.items.filter(item => item.cadence === cadence);
                if (!subset.length) continue;
                oParts.push(node('h4', '', prefix + '（' + subset.length + ' 項）'));
                const list = node('ul', 'ops-list');
                for (const item of subset) {
                  const li = node('li');
                  const a = node('a', '');
                  a.href = item.href;
                  a.target = '_blank';
                  a.rel = 'noopener noreferrer';
                  a.append(node('b', '', item.label), node('small', '', item.schedule + ' · ' + item.timeText));
                  const pill = node('span', 'ops-pill', item.healthLabel);
                  pill.dataset.tone = item.tone;
                  li.append(a, pill);
                  list.append(li);
                }
                oParts.push(list);
              }
            }
            const actionsLink = node('a', 'link ops-actions-link', '開啟 GitHub Actions 排程總覽');
            actionsLink.href = oView.actionsHref;
            actionsLink.target = '_blank';
            actionsLink.rel = 'noopener noreferrer';
            oParts.push(actionsLink, node('small', '', oView.scope));
            opsBox.replaceChildren(...oParts);
          }
        }
      }
      if (selected.id === 'eng') {
        const engBox = detail.querySelector('.eng-status');
        if (engBox) {
          const eView = engRoomView(frame.engStatus);
          const eKey = [
            eView.source, eView.tone, eView.head, eView.summary,
            ...eView.prs.map(p => p.number + ':' + p.state),
            ...eView.runs.map(r => r.id + ':' + r.resultLabel),
          ].join('|');
          if (engBox.dataset.key !== eKey) {
            engBox.dataset.key = eKey;
            engBox.dataset.source = eView.source;
            engBox.dataset.eng = eView.tone;
            const eParts = [node('strong', 'eng-head', eView.head), node('p', '', eView.summary)];
            if (eView.prs.length) {
              eParts.push(node('h4', '', '近期 PR（Kai Wong · 軟體工程）'));
              const prList = node('ul', 'eng-list');
              for (const pr of eView.prs) {
                const li = node('li');
                const a = node('a', '', '#' + pr.number + ' ' + pr.title);
                a.href = pr.href;
                a.target = '_blank';
                a.rel = 'noopener noreferrer';
                const pill = node('span', 'eng-pill', pr.stateLabel);
                pill.dataset.tone = pr.state === 'open' ? 'running' : pr.state === 'merged' ? 'ok' : 'muted';
                li.append(a, pill);
                prList.append(li);
              }
              eParts.push(prList);
            }
            if (eView.runs.length) {
              eParts.push(node('h4', '', 'CI 與資安驗證閘門（Elle Reed · 資安稽核）'));
              const runList = node('ul', 'eng-list');
              for (const run of eView.runs) {
                const li = node('li');
                const a = node('a', '', run.name + ' · ' + run.branch);
                a.href = run.href;
                a.target = '_blank';
                a.rel = 'noopener noreferrer';
                const pill = node('span', 'eng-pill', run.resultLabel);
                pill.dataset.tone = run.tone;
                li.append(a, pill);
                runList.append(li);
              }
              eParts.push(runList);
            }
            const actions = node('div', 'eng-actions');
            for (const [label, href] of [['開啟 GitHub PR', eView.pullsHref], ['開啟 Actions CI', eView.actionsHref]]) {
              const link = node('a', 'link', label);
              link.href = href;
              link.target = '_blank';
              link.rel = 'noopener noreferrer';
              actions.append(link);
            }
            eParts.push(actions, node('small', '', eView.scope));
            engBox.replaceChildren(...eParts);
          }
        }
      }
      const members = frame.agents.filter((a) => a.room === selected.id);
      const simulated = members.filter(a => !a.monitor);
      const count = status => simulated.filter(a => a.state === status).length;
      const parts = ['編制 ' + members.length + ' 人'];
      if (role?.member.room === selected.id) {
        parts.unshift(localRole ? departmentText(frame.department) : cloudVisual.head);
      }
      if (realFirst) {
        parts.push('真實優先模式（無模擬待審）');
      } else if (simulated.length) {
        parts.push('模擬活動', '已完成 ' + count('Completed'),
          '待核准 ' + count('Awaiting approval'), '受阻 ' + count('Blocked'));
      }
      const summary = parts.join(' · ');
      if (summary !== changeKey) detail.querySelector('.summary').textContent = changeKey = summary;
      return;
    }
    if (selected.kind === 'agents') {
      const statusEl = detail.querySelector('.filters select');
      const queryEl = detail.querySelector('.filters input');
      const sourceEl = detail.querySelector('.member-source');
      if (statusEl) {
        const domStatus = (!statusEl.value || statusEl.value === 'ALL' || statusEl.value === '全部狀態') ? '' : statusEl.value;
        if ((selected.status ?? '') !== domStatus) selected.status = domStatus;
      }
      if (queryEl && (selected.query ?? '') !== queryEl.value) selected.query = queryEl.value;
      if (sourceEl && (selected.source ?? '') !== sourceEl.value) selected.source = sourceEl.value;
      const counts = { '': frame.agents.length, live: 0, sim: 0, stale: 0, unknown: 0 };
      const publicSource = publicTask(monitor, lastLiveAt).source;
      const members = frame.agents.filter(a => {
        const source = a.id === monitorId ? publicSource : !a.monitor ? 'sim' : a.monitor.live ? 'live' : 'unknown';
        counts[source]++;
        return (!selected.source || selected.source === source) && matches(a, frame, realFirst);
      });
      const key = [
        realFirst ? 'r' : 's',
        selected.status ?? '',
        selected.source ?? '',
        selected.query ?? '',
        Object.values(counts).join(','),
        members.map(a => a.id).join(','),
      ].join('|');
      if (changeKey === key) return;
      changeKey = key;
      for (const option of detail.querySelector('.member-source').options) {
        const title = memberSources[option.value] + '（' + counts[option.value] + '）';
        if (option.text !== title) option.text = title;
      }
      const list = detail.querySelector('.members');
      const focused = list.querySelector('button:focus')?.dataset.id;
      detail.querySelector('.summary').textContent = members.length
        ? '符合條件的成員 ' + members.length + ' 人'
        : selected.source === 'live' && !counts.live
          ? '目前沒有成員即時訊號。部門報告連線只提供報告狀態。'
          : '找不到符合條件的成員';
      list.replaceChildren(roster(members));
      for (const label of list.querySelectorAll('[data-person]')) syncPersonChip(label, frame, realFirst);
      if (focused)
        (list.querySelector('[data-id="' + focused + '"]') ?? detail.querySelector('input')).focus({
          preventScroll: true,
        });
      return;
    }
    if (selected.kind === 'pending') return updateReviews(frame.agents, pending, blocked, frame.department, frame.cloudTasks, frame.cloudReviews, realFirst);
    const t = detail.querySelector('.timeline');
    if (!t) return;
    const a = selected.kind === 'agent' && frame.agents[selected.id];
    if (!a && selected.kind === 'activity') {
      const headingText = realFirst ? '辦公室動態 · 真實優先' : '辦公室動態 · 模擬活動';
      if (el('heading').textContent !== headingText) el('heading').textContent = headingText;
      const note = detail.querySelector('.real-activity-note');
      const filtersEl = detail.querySelector('.filters');
      const summaryEl = detail.querySelector('.summary');
      if (note) note.hidden = !realFirst;
      if (filtersEl) filtersEl.hidden = realFirst;
      if (summaryEl) summaryEl.hidden = realFirst;
      t.hidden = realFirst;
      if (realFirst) return;
    }
    if (a) {
      const memberRole = team.find(r => r.member.id === a.id);
      if (memberRole) {
        updateMemberCloudResearch(detail.querySelector('.member-research'), memberRole, frame, show, selected, meetingActions);
      }
      const shadowCard = detail.querySelector('.shadow-member-status');
      if (shadowCard) {
        if (frame.shadowStatus) {
          const sView = shadowResearchView(frame.shadowStatus, terminalHref);
          const sKey = [sView.source, sView.tone, sView.head, sView.summary, sView.href].join('|');
          if (shadowCard.dataset.key !== sKey) {
            shadowCard.dataset.key = sKey;
            shadowCard.hidden = false;
            shadowCard.dataset.source = sView.source;
            shadowCard.dataset.shadow = sView.tone;
            const head = node('strong', 'shadow-head', sView.head);
            head.dataset.shadow = sView.tone;
            const jump = node('a', 'link shadow-terminal');
            jump.href = sView.href;
            jump.target = '_blank';
            jump.rel = 'noopener noreferrer';
            jump.append(icon('checklist'), '至投資終端機查看影子研究（需登入）');
            shadowCard.replaceChildren(head, node('p', '', sView.summary), jump, node('small', '', sView.scope));
          }
        } else if (shadowCard.dataset.key !== 'offline') {
          shadowCard.dataset.key = 'offline';
          shadowCard.hidden = true;
          shadowCard.dataset.source = 'unknown';
          shadowCard.replaceChildren();
        }
      }
      const croCard = detail.querySelector('.cro-member-status');
      if (croCard) {
        if (frame.croStatus) {
          const cView = croResearchView(frame.croStatus, terminalHref);
          const cKey = [cView.source, cView.tone, cView.head, cView.summary, cView.href].join('|');
          if (croCard.dataset.key !== cKey) {
            croCard.dataset.key = cKey;
            croCard.hidden = false;
            croCard.dataset.source = cView.source;
            croCard.dataset.cro = cView.tone;
            const head = node('strong', 'cro-head', cView.head);
            head.dataset.cro = cView.tone;
            const jump = node('a', 'link cro-terminal');
            jump.href = cView.href;
            jump.target = '_blank';
            jump.rel = 'noopener noreferrer';
            jump.append(icon('shield'), '至投資終端機查看 CRO 研究（需登入）');
            croCard.replaceChildren(head, node('p', '', cView.summary), jump, node('small', '', cView.scope));
          }
        } else if (croCard.dataset.key !== 'offline') {
          croCard.dataset.key = 'offline';
          croCard.hidden = true;
          croCard.dataset.source = 'unknown';
          croCard.replaceChildren();
        }
      }
      const macroCard = detail.querySelector('.macro-member-status');
      if (macroCard) {
        if (frame.macroCompass) {
          const mView = macroCompassView(frame.macroCompass, terminalHref);
          const mKey = [mView.source, mView.tone, mView.head, mView.summary, mView.href].join('|');
          if (macroCard.dataset.key !== mKey) {
            macroCard.dataset.key = mKey;
            macroCard.hidden = false;
            macroCard.dataset.source = mView.source;
            macroCard.dataset.compass = mView.tone;
            const head = node('strong', 'macro-compass-head', mView.head);
            head.dataset.compass = mView.tone;
            const jump = node('a', 'link macro-compass-jump');
            jump.href = mView.href;
            jump.target = '_blank';
            jump.rel = 'noopener noreferrer';
            jump.append(icon('chart'), '至投資終端機查看景氣羅盤（需登入）');
            macroCard.replaceChildren(head, node('p', '', mView.summary), jump, node('small', '', mView.scope));
          }
        } else if (macroCard.dataset.key !== 'offline') {
          macroCard.dataset.key = 'offline';
          macroCard.hidden = true;
          macroCard.dataset.source = 'unknown';
          macroCard.replaceChildren();
        }
      }
      const engCard = detail.querySelector('.eng-member-status');
      if (engCard) {
        const mView = engMemberView(a.id, frame.engStatus);
        const mKey = mView ? [mView.tone, mView.head, mView.detail, mView.href].join('|') : 'offline';
        if (engCard.dataset.key !== mKey) {
          engCard.dataset.key = mKey;
          if (mView) {
            engCard.hidden = false;
            engCard.dataset.source = 'live';
            engCard.dataset.eng = mView.tone;
            const link = node('a', 'link', mView.linkLabel);
            link.href = mView.href;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            engCard.replaceChildren(node('strong', 'eng-head', mView.head), node('p', '', mView.detail), link, node('small', '', mView.scope));
          } else {
            engCard.hidden = true;
            engCard.dataset.source = 'unknown';
            engCard.replaceChildren();
          }
        }
      }
      const opsCard = detail.querySelector('.ops-member-status');
      if (opsCard) {
        const oView = opsMemberView(frame.opsStatus);
        const oKey = oView ? [oView.tone, oView.head, oView.detail, oView.href].join('|') : 'offline';
        if (opsCard.dataset.key !== oKey) {
          opsCard.dataset.key = oKey;
          if (oView) {
            opsCard.hidden = false;
            opsCard.dataset.source = 'live';
            opsCard.dataset.ops = oView.tone;
            const head = node('strong', 'ops-head', oView.head);
            head.dataset.ops = oView.tone;
            const link = node('a', 'link', oView.linkLabel);
            link.href = oView.href;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            opsCard.replaceChildren(head, node('p', '', oView.detail), link, node('small', '', oView.scope));
          } else {
            opsCard.hidden = true;
            opsCard.dataset.source = 'unknown';
            opsCard.replaceChildren();
          }
        }
      }
      const realCard = detail.querySelector('.real-member-card');
      const assignment = detail.querySelector('.assignment');
      const controls = detail.querySelector('.controls');
      const feedback = detail.querySelector('.feedback');
      const simHead = detail.querySelector('.sim-timeline-head');
      if (realCard) {
        realCard.hidden = !realFirst;
        if (assignment) assignment.hidden = realFirst;
        if (controls) controls.hidden = realFirst;
        if (feedback) feedback.hidden = realFirst;
        if (simHead) simHead.hidden = realFirst;
        t.hidden = realFirst;
        if (realFirst) {
          const st = realMemberStatus(a, frame);
          const rKey = [st.text, st.tone, st.live].join('|');
          if (realCard.dataset.key !== rKey) {
            realCard.dataset.key = rKey;
            realCard.dataset.tone = st.tone;
            realCard.replaceChildren(
              node('strong', '', '目前狀態 · ' + st.text),
              node('p', '', '目前為真實優先模式：未執行真實 AOS 或 CI 任務時顯示為待命中；3D 走動僅為辦公室視覺氛圍，不會觸發模擬待審或改動真實任務。')
            );
          }
          return;
        }
      }
      const key = a.state + '-' + a.revision;
      if (assignment.dataset.key !== key || !controls.childElementCount) {
        assignment.dataset.key = key;
        assignment.dataset.status = a.state;
        assignment.querySelector('.task').textContent = a.task;
        assignment.querySelector('.check').textContent = '驗收重點 · ' + a.jobs[a.job].check;
        assignment.querySelector('.blocker').textContent = a.state === 'Blocked' ? a.block.reason : '';
        if (controls.childElementCount) feedback.textContent = '';
        if (!controls.querySelector('.choices')) {
          const focused = controls.querySelector('button:focus')?.dataset.command;
          controls.replaceChildren(taskControls(a));
          if (focused)
            (controls.querySelector('[data-command="' + focused + '"]') || controls.querySelector('button')).focus({
              preventScroll: true,
            });
        }
      }
      const cue = assignment.querySelector('.task-action');
      const [label] = activity(a, speaker(frame));
      const p = frame.scene.people[a.id];
      const location = p.floorId && p.floorId !== floorOf(a.room).id ? ' · ' + p.floorId + 'F' : '';
      const text = p.discussion
        ? (p.discussion.replay ? '' : '模擬會議 · ') + (p.sitting ? p.label : '前往中') + location
        : label + (p.label ? ' · ' + p.label : '') + location;
      if (cue.textContent !== text) cue.textContent = text;
      detail.querySelector('progress').value = a.progress;
      detail.querySelector('.percent').textContent = a.progress + '%';
    }
    const events = a ? a.recent : frame.events;
    const key = events[0].at + '-' + events[0].serial + '-' + events[0].id;
    if (key !== changeKey && !t.contains(document.activeElement)) {
      changeKey = key;
      const visible = a ? events : events.filter(matches);
      if (!a)
        detail.querySelector('.summary').textContent = visible.length
          ? '最近 ' + events.length + ' 筆動態中符合 ' + visible.length + ' 筆'
          : '找不到符合條件的動態';
      t.replaceChildren(rows(visible, a, frame.scene));
    }
  }
  function directory(message) {
    const directory = el('directory');
    const { agents } = read();
    directory.replaceChildren();
    if (message) directory.append(node('p', '', message));
    directory.append(node('p', '', '選取部門或成員查看任務。前往「待核准」練習審核與排除障礙。'));
    for (const floor of floors) {
      const title = node('h2', '', floor.name);
      title.id = 'directory-floor-' + floor.id;
      const grid = node('div', 'grid');
      for (const id of floor.rooms) {
        const room = rooms.find((r) => r.id === id);
        const tile = node('section');
        const members = agents.filter((a) => a.room === id);
        const heading = roomButton(room, 'room', room.name);
        heading.append(node('small', '', '編制 ' + members.length + ' 人'), icon('next'));
        if (id === 'quant') heading.lastElementChild.before(node('b', 'quant-badge'));
        if (id === 'macro') heading.lastElementChild.before(node('b', 'macro-badge'));
        if (id === 'risk') heading.lastElementChild.before(node('b', 'risk-badge'));
        if (id === 'eng') heading.lastElementChild.before(node('b', 'eng-badge'));
        if (id === 'meeting') heading.lastElementChild.before(node('b', 'replay-badge'));
        tile.append(heading, roster(members));
        grid.append(tile);
      }
      directory.append(title, grid);
    }
    updateMorning();
    updateQuant(read(), true);
    updateRisk(read(), true);
    updateEng(read(), true);
    updateMeetingBadge(read(), true);
    const currentFrame = read();
    const realFirst = isRealFirstMode(currentFrame, Boolean(currentFrame.showSimTasks));
    for (const label of directory.querySelectorAll('[data-person]')) syncPersonChip(label, currentFrame, realFirst);
    const localRole = team.find(r => r.actor === currentFrame.department?.active);
    const cloudVisual = cloudRoleVisual(currentFrame);
    updateResearchRoom(localRole ?? cloudVisual?.role ?? null, true, !localRole && !!cloudVisual?.role);
    directory.scrollTop = 0;
    if (currentFloor !== floors[0]) switchFloor(currentFloor, true);
  }
  function labels(project, hits, scale, width, height, portrait, cameraChanged) {
    if (el('labels').hidden) {
      used = null;
      return;
    }
    const frame = read();
    if (!cameraChanged && used && lastFrame === frame && !frame.scene.people.some((p) => p.marker || p.ride)) return;
    lastFrame = frame;
    // Pins use the same dimensions as the CSS breakpoints, with space for their pointers.
    const half = width <= 420 ? 33 : width <= 680 ? 42 : width <= 1080 ? 43 : width >= 1750 ? 60 : 54;
    const top = width <= 1080 ? 95 : 111,
      bottom = height - (width <= 680 ? 136 : 101);
    const inside = (x, y) => x >= 0 && x <= width && y > 0 && y < height;
    const activeHandoff = frame.department?.handoff ?? frame.cloudMeeting?.handoff ?? cloudRoleVisual(frame)?.handoff ?? null;
    if (activeHandoff || lastHandoff) drawHandoff(activeHandoff, hits, inside);
    if (cameraChanged || !used) {
      used = [];
      for (const { r, pin } of pins) {
        if (!currentFloor.rooms.includes(r.id)) continue;
        const suite = r.z0 === -currentFloor.depth / 2;
        const x = portrait && r.id !== 'ops' ? r.x0 + (r.x1 - r.x0) * 0.18 : (r.x0 + r.x1) / 2;
        const z = portrait || r.id === 'ops' ? (r.z0 + r.z1) / 2 : r.z0 + 0.5;
        const p = project(x, portrait ? 2.1 : suite ? 3.49 : 1.6, z);
        let best;
        if (inside(p.x, p.y)) {
          // Search close to the anchor first. A lateral shift can fit an aisle
          // label between the two desk rows on a narrow portrait screen.
          let cost = Infinity;
          for (const dx of [0, -20, 20, -40, 40]) {
            const px = Math.round(Math.max(half + 5, Math.min(width - half - 5, p.x + dx)));
            for (const dy of [0, -20, 20, -40, 40, -60, 60, -80, 80]) {
              const py = Math.round(p.y + dy);
              const distance = dx * dx + dy * dy;
              if (
                distance >= cost ||
                py < top ||
                py > bottom ||
                used.some((o) => Math.abs(o.x - px) < 2 * half && Math.abs(o.y - py) < 38)
              )
                continue;
              const coversFace = hits.some(
                (h) =>
                  h.visible &&
                  !staff[h.id].route &&
                  Math.abs(h.x - px) < half &&
                  Math.abs(h.y - scale * 0.39 - py + 15) < scale * 0.37 + 10
              );
              const score = distance + (coversFace ? 3600 : 0);
              if (score < cost) {
                cost = score;
                best = { x: px, y: py };
              }
            }
          }
        }
        if (pin.hidden !== !best) pin.hidden = !best;
        if (best) {
          used.push(best);
          const transform = 'translate(' + best.x + 'px, ' + best.y + 'px)';
          if (pin.style.transform !== transform) pin.style.transform = transform;
        }
      }
    }
    const realFirst = isRealFirstMode(frame, Boolean(frame.showSimTasks));
    const bounds = { width, top, bottom, half, scale };
    const placed = [];
    for (const b of signalOrder) {
      const a = frame.agents[b.dataset.id];
      if (!hits[a.id].visible) {
        if (!b.hidden) b.hidden = true;
        continue;
      }
      const symbol = a.monitor ? 'activity' : realFirst ? null : { 'Awaiting approval': 'clock', Blocked: 'blocked', Completed: 'check' }[a.state];
      const position = symbol && placed.length < 4 && scale >= 25 &&
        placeSignal(hits[a.id], !!a.monitor, bounds, used, placed);
      if (b.hidden !== !position) b.hidden = !position;
      if (!position) continue;
      placed.push(position);
      if (a.monitor && b.textContent !== stateText(a)) {
        b.dataset.live = String(a.monitor.live);
        b.textContent = stateText(a);
        b.title = a.name + ' · ' + stateText(a);
        b.setAttribute('aria-label', b.title);
      } else if (!a.monitor && b.dataset.state !== a.state) {
        b.dataset.state = a.state;
        b.replaceChildren(icon(symbol));
        b.title = a.name + ' · 模擬活動 · ' + stateName[a.state];
        b.setAttribute('aria-label', b.title);
      }
      const transform = 'translate(' + position.x + 'px, ' + position.y + 'px)';
      if (b.style.transform !== transform) b.style.transform = transform;
    }
  }
  for (const kind of ['agents', 'tasks', 'pending', 'activity', 'settings'])
    el(kind).onclick = () => show(selected?.kind === kind ? null : { kind });
  el('privateGrants').onclick = () => show({ kind: 'grants' });
  el('office').onclick = el('close').onclick = () => show(null);
  el('back').onclick = () => show(prior, true);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (e.target.type === 'search' && e.target.value) return;
      if (!menu.hidden) {
        toggleMenu(false);
        el('floor').focus();
      } else if (panel.classList.contains('compact')) setCompact(false);
      else if (selected && !cancel()) show(null);
    }
  });
  return {
    refresh,
    syncFold,
    show,
    labels,
    directory,
    get morningLive() {
      return Boolean(morning?.live || morning?.delivered);
    },
    get floor() {
      return currentFloor;
    },
    get selection() {
      return selected;
    },
  };
}
