import { icon } from './icons.mjs';
import { rooms, staff, clock } from './office.mjs';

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
  const label = node('span', 'state', a.state);
  label.dataset.state = a.state;
  label.dataset.person = a.id;
  return label;
}
function roster(agents) {
  const list = node('div', 'list');
  for (const a of agents) list.append(action('row', 'agent', a.id, avatar(a), info(a.name, a.role), state(a)));
  return list;
}
const activityText = {
  Idle: 'Waiting for the next assignment',
  Working: 'Started a new draft',
  Walking: 'Carrying notes between departments',
  Researching: 'Comparing sample inputs',
  'Attending meeting': 'Joined the team discussion',
  Reviewing: 'Checking the draft against the brief',
  'Awaiting approval': 'Queued a simulated review',
  Completed: 'Finished this round of the exercise',
  Blocked: 'Waiting for a missing sample',
};
function rows(events, personal) {
  const list = node('div', 'list');
  for (const e of events) {
    const a = staff[e.id];
    const stamp = node('time', '', clock(e.at).time);
    const title = personal ? e.state : a.name;
    const sub = personal ? activityText[e.state] : e.state + ' · ' + a.task;
    if (!personal) list.append(action('row', 'agent', a.id, stamp, info(title, sub), icon('next')));
    else {
      const row = node('div', 'row');
      row.append(stamp, info(title, sub));
      list.append(row);
    }
  }
  return list;
}

export function inspector(invalidate, read) {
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
    for (const id of ['office', 'agents', 'activity', 'settings']) {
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
      agents: 'Agents',
      activity: 'Office activity',
      room: room?.name,
      agent: 'Agent profile',
      settings: 'Settings',
    };
    el('heading').textContent = heading[kind];
    if (kind === 'agents') detail.append(roster(frame.agents));
    if (kind === 'room') {
      const agents = frame.agents.filter((a) => a.room === room.id);
      detail.append(
        node('h3', '', agents.length + ' simulated ' + (agents.length === 1 ? 'agent' : 'agents')),
        roster(agents)
      );
    }
    if (kind === 'agent') {
      const a = frame.agents[next.id];
      const home = rooms.find((r) => r.id === a.room);
      const identity = node('div', 'identity'),
        line = node('div', 'line'),
        progress = node('progress');
      progress.max = 100;
      progress.setAttribute('aria-label', 'Simulated task progress');
      identity.append(avatar(a), info(a.name, a.role));
      line.append(state(a), node('b', 'percent'));
      detail.append(
        identity,
        node('p', '', home.name + ' · Floor 01'),
        node('h3', '', 'Simulated assignment'),
        node('div', 'task', a.task),
        line,
        progress,
        node('h3', '', 'Recent simulated activity'),
        node('div', 'timeline'),
        roomButton(home, 'link', 'View department')
      );
    }
    if (kind === 'activity') {
      detail.append(node('h3', '', 'Simulated timeline'), node('div', 'timeline'));
    }
    changeKey = null;
    refresh(frame);
    el('heading').focus({ preventScroll: true });
  }
  function refresh(frame) {
    for (const label of stage.querySelectorAll('[data-person]')) {
      const a = frame.agents[label.dataset.person];
      if (label.dataset.state !== a.state) label.textContent = label.dataset.state = a.state;
    }
    if (!selected) return;
    const t = detail.querySelector('.timeline');
    if (!t) return;
    const a = selected.kind === 'agent' && frame.agents[selected.id];
    if (a) {
      detail.querySelector('progress').value = a.progress;
      detail.querySelector('.percent').textContent = a.progress + '%';
    }
    const events = a ? a.recent : frame.events;
    if (events[0].at !== changeKey && !t.contains(document.activeElement)) {
      changeKey = events[0].at;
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
    el('directory').replaceChildren(node('h2', '', 'Office status'), node('p', '', message), grid);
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
        b.title = a.name + ' · ' + a.state;
      }
      b.style.transform = 'translate(' + Math.round(x) + 'px,' + Math.round(y) + 'px)';
      b.hidden = false;
      visible++;
    }
  }
  for (const kind of ['agents', 'activity', 'settings'])
    el(kind).onclick = () => show(selected?.kind === kind ? null : { kind });
  el('office').onclick = el('close').onclick = () => show(null);
  el('back').onclick = () => show(prior, true);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!menu.hidden) {
        toggleMenu(false);
        el('floor').focus();
      } else if (selected) show(null);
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
