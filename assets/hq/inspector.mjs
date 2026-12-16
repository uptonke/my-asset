import { icon } from './icons.mjs';
import { rooms, staff, clock, stateName } from './office.mjs';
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
function state(a) {
  const label = node('span', 'state', stateName[a.state]);
  label.dataset.state = a.state;
  label.dataset.person = a.id;
  return label;
}
function roster(agents) {
  const list = node('div', 'list');
  for (const a of agents) list.append(action('row', 'agent', a.id, avatar(a), info(a.name, a.role), state(a)));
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

function rows(events, personal) {
  const list = node('div', 'list');
  for (const e of events) {
    const a = staff[e.id];
    const stamp = node('time', '', clock(e.at).time);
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

export function inspector(invalidate, read, decide) {
  let selected = null,
    prior = null,
    restore = null,
    changeKey;
  const stage = el('stage'),
    panel = el('panel'),
    detail = el('detail'),
    menu = el('rooms');
  const pins = [];
  for (const r of rooms) {
    const num = staff.filter((a) => a.room === r.id).length;
    const entry = roomButton(r, '', r.name);
    entry.append(node('span', '', num));
    menu.append(entry);
    if (['ops', 'reception'].includes(r.id)) continue;
    const pin = roomButton(r, 'pin', r.label);
    pin.tabIndex = -1;
    pin.title = r.name;
    el('labels').append(pin);
    pins.push({ r, pin });
  }
  const signals = staff
    .filter((a) => !a.route)
    .map((a) => {
      const signal = action('signal', 'agent', a.id);
      signal.tabIndex = -1;
      signal.hidden = true;
      signal.setAttribute('aria-label', a.name);
      el('labels').append(signal);
      return signal;
    });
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
    if (!menu.hidden) menu.firstChild.focus();
  };
  document.addEventListener('pointerdown', (e) => {
    if (!e.target.closest('#floor,#rooms')) toggleMenu(false);
  });
  stage.addEventListener('click', (e) => {
    const b = e.target.closest('[data-kind]');
    if (!b) return;
    const { kind, id } = b.dataset;
    if (kind === 'agent') show({ kind, id: Number(id) });
    else show({ kind, id });
  });
  function show(next, back = false) {
    if (!selected && next) restore = menu.hidden ? document.activeElement : el('floor');
    toggleMenu(false);
    prior = !back && next?.kind === 'agent' && selected?.kind !== 'agent' ? selected : null;
    selected = next;
    const kind = next?.kind;
    for (const id of ['office', 'agents', 'pending', 'activity', 'settings']) {
      el(id).setAttribute('aria-pressed', id === 'office' ? !next || kind === 'room' || kind === 'agent' : id === kind);
    }
    for (const { pin, r } of pins) pin.classList.toggle('selected', kind === 'room' && next.id === r.id);
    el('tooltip').hidden = true;
    panel.hidden = !next;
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
    el('preferences').hidden = kind !== 'settings';
    detail.hidden = kind === 'settings';
    detail.replaceChildren();
    panel.scrollTop = 0;
    const frame = read();
    const room = rooms.find((r) => r.id === next.id);
    const heading = {
      agents: '總部成員',
      pending: '待核准任務',
      activity: '辦公室動態',
      room: room?.name,
      agent: '成員資料',
      settings: '設定',
    };
    el('heading').textContent = heading[kind];
    if (kind === 'agents') detail.append(roster(frame.agents));
    if (kind === 'room') {
      const agents = frame.agents.filter((a) => a.room === room.id);
      detail.append(node('h3', '', agents.length + ' 位模擬成員'), roster(agents));
    }
    if (kind === 'agent') {
      const a = frame.agents[next.id];
      const home = rooms.find((r) => r.id === a.room);
      const identity = node('div', 'identity'),
        line = node('div', 'line'),
        progress = node('progress');
      progress.max = 100;
      progress.setAttribute('aria-label', '模擬任務進度');
      identity.append(avatar(a), info(a.name, a.role + ' · ' + home.name + ' · 第 1 層'));
      line.append(state(a), node('b', 'percent'));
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
      detail.append(
        identity,
        task,
        node('div', 'controls'),
        feedback,
        node('h3', '', '近期模擬動態'),
        node('div', 'timeline'),
        roomButton(home, 'link', '查看部門')
      );
    }
    if (kind === 'activity') {
      detail.append(node('h3', '', '模擬活動紀錄'), node('div', 'timeline'));
    }
    changeKey = null;
    refresh(frame);
    el('heading').focus({ preventScroll: true });
  }
  function refresh(frame) {
    const pending = frame.agents.filter((a) => a.state === 'Awaiting approval');
    const counter = el('pendingCount');
    if (counter.textContent !== String(pending.length)) counter.textContent = pending.length;
    for (const label of stage.querySelectorAll('[data-person]')) {
      const a = frame.agents[label.dataset.person];
      if (label.dataset.state !== a.state) {
        label.dataset.state = a.state;
        label.textContent = stateName[a.state];
      }
    }
    if (!selected) return;
    if (selected.kind === 'pending') {
      const key = pending.map((a) => a.id).join(',');
      if (key === changeKey) return;
      changeKey = key;
      const focused = detail.querySelector('button:focus')?.dataset.id;
      const list = node('div', 'list queue');
      for (const a of pending) {
        list.append(action('row', 'agent', a.id, avatar(a), info(a.name + ' · ' + a.role, a.task), icon('next')));
      }
      detail.replaceChildren(
        node('h3', '', pending.length ? pending.length + ' 項模擬任務待核准' : '目前沒有待核准的任務'),
        list
      );
      if (focused) list.querySelector('[data-id="' + focused + '"]')?.focus({ preventScroll: true });
      return;
    }
    const t = detail.querySelector('.timeline');
    if (!t) return;
    const a = selected.kind === 'agent' && frame.agents[selected.id];
    if (a) {
      const assignment = detail.querySelector('.assignment');
      const controls = detail.querySelector('.controls');
      const key = a.state + '-' + a.revision;
      if (assignment.dataset.key !== key || !controls.childElementCount) {
        assignment.dataset.key = key;
        assignment.dataset.status = a.state;
        assignment.querySelector('.task').textContent = a.task;
        assignment.querySelector('.check').textContent = '驗收重點 · ' + a.jobs[a.job].check;
        assignment.querySelector('.blocker').textContent = a.state === 'Blocked' ? a.block.reason : '';
        const feedback = detail.querySelector('.feedback');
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
      detail.querySelector('progress').value = a.progress;
      detail.querySelector('.percent').textContent = a.progress + '%';
    }
    const events = a ? a.recent : frame.events;
    const key = events[0].at + '-' + events[0].serial + '-' + events[0].id;
    if (key !== changeKey && !t.contains(document.activeElement)) {
      changeKey = key;
      t.replaceChildren(rows(events, a));
    }
  }
  function directory(message) {
    const grid = node('div', 'grid');
    for (const room of rooms) {
      const tile = node('section');
      tile.append(roomButton(room, 'room', room.name), roster(read().agents.filter((a) => a.room === room.id)));
      grid.append(tile);
    }
    el('directory').replaceChildren(node('h2', '', '辦公室概況'), node('p', '', message), grid);
  }
  function labels(project, hits, scale) {
    if (el('labels').hidden) return;
    const frame = read();
    const used = [];
    for (const { r, pin } of pins) {
      const front = r.z0 > 0;
      const x = (r.x0 + r.x1) / 2 + (front ? 0.3 : 0),
        z = front ? r.z0 + 0.68 : r.z0 + 0.48;
      const p = project(x, front ? 1.64 : 3.49, z);
      const near = used.some((o) => Math.abs(o.x - p.x) < 113 && Math.abs(o.y - p.y) < 37);
      pin.hidden =
        near ||
        hits.some(
          (h) =>
            !staff[h.id].route && Math.abs(h.x - p.x) < 54 && Math.abs(h.y - scale * 0.39 - p.y + 15) < scale * 0.37
        );
      if (!pin.hidden) {
        used.push(p);
        pin.style.transform = 'translate(' + Math.round(p.x) + 'px,' + Math.round(p.y) + 'px)';
      }
    }
    // Only a few exceptional states need badges at room scale.
    let visible = 0;
    for (const b of signals) {
      const a = frame.agents[b.dataset.id];
      const symbol = { 'Awaiting approval': 'clock', Blocked: 'blocked', Completed: 'check' }[a.state];
      b.hidden = true;
      if (!symbol || visible >= 4 || scale < 25) continue;
      const h = hits.find((h) => h.id === a.id);
      const x = h.x + scale * 0.48,
        y = h.y - scale * 0.72;
      if (used.some((p) => Math.abs(p.x - x) < 66 && Math.abs(p.y - y) < 33)) continue;
      if (b.dataset.state !== a.state) {
        b.dataset.state = a.state;
        b.replaceChildren(icon(symbol));
        b.title = a.name + ' · ' + stateName[a.state];
        b.setAttribute('aria-label', b.title);
      }
      b.style.transform = 'translate(' + Math.round(x) + 'px,' + Math.round(y) + 'px)';
      b.hidden = false;
      visible++;
    }
  }
  for (const kind of ['agents', 'pending', 'activity', 'settings'])
    el(kind).onclick = () => show(selected?.kind === kind ? null : { kind });
  el('office').onclick = el('close').onclick = () => show(null);
  el('back').onclick = () => show(prior, true);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!menu.hidden) {
        toggleMenu(false);
        el('floor').focus();
      } else if (selected && !cancel()) show(null);
    }
  });
  return {
    refresh,
    show,
    labels,
    directory,
    get selection() {
      return selected;
    },
  };
}
