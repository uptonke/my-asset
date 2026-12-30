import { cloudTasksSummary } from '../hq/cloud-tasks.mjs';

const plans = new Map([
  ['HOLDINGS', '持倉分析'],
  ['TW_CLOSE', '台股盤後分析'],
  ['DAILY', '個人研究日報'],
]);

export function createDispatch(client, currentOwner, currentFrame) {
  const dialog = document.querySelector('#dispatch');
  const result = document.querySelector('#dispatch-result');
  const send = document.querySelector('#dispatch-send');
  let selected, pending, meeting;
  let initial = location.hash.match(/^#(assign|meeting)-(HOLDINGS|TW_CLOSE|DAILY)$/);
  if (initial) history.replaceState(null, '', location.pathname + location.search);

  function show(text) {
    result.hidden = !text;
    result.textContent = text;
  }

  function open(kind, fromMeeting = false) {
    if (!currentOwner() || !currentFrame() || !plans.has(kind) || document.querySelector('dialog[open]')) return;
    if (pending) {
      show('請先核對原請求 ' + pending.id.slice(0, 8) + '，不會重複送出。');
      return;
    }
    selected = kind;
    meeting = fromMeeting;
    document.querySelector('#dispatch-title').textContent = plans.get(kind);
    dialog.showModal();
  }

  window.addEventListener('message', event => {
    if (event.origin !== location.origin || !currentFrame() || event.source !== currentFrame().contentWindow ||
        typeof event.data !== 'string') return;
    const plan = event.data.match(/^AOS_(MEETING_)?PLAN_(HOLDINGS|TW_CLOSE|DAILY)$/);
    if (plan) open(plan[2], Boolean(plan[1]));
  });
  function follow(job) {
    if (!job?.meeting || !currentFrame()) return;
    currentFrame().contentWindow.postMessage('AOS_FOLLOW_' + job.id, location.origin);
    job.followed = true;
  }
  document.querySelector('#dispatch-cancel').onclick = () => dialog.close();
  send.onclick = async event => {
    const uid = currentOwner();
    if (!event.isTrusted || !dialog.open || !uid || pending || !plans.has(selected)) return;
    dialog.close();
    const kind = selected;
    const id = crypto.randomUUID();
    const ref = plans.get(kind) + ' · ' + id.slice(0, 8);
    const controller = new AbortController();
    pending = { id, kind, controller, meeting };
    show('送出中 · ' + ref);
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      const session = await client.auth.getSession();
      if (pending?.id !== id) return;
      if (controller.signal.aborted || session.error || session.data?.session?.user?.id !== uid || currentOwner() !== uid) {
        pending = null;
        return show('無法核對登入身分，尚未送出。');
      }
      const { data, error } = await client.rpc('aos_task_submit_v1', {
        request_id:id, kind, expires_at:new Date(Date.now() + 45000).toISOString(),
      }).abortSignal(controller.signal);
      if (pending?.id !== id || currentOwner() !== uid) return;
      if (error && ['42501','55006','22023'].includes(error.code)) {
        pending = null;
        return show({ '42501':'此任務尚未取得雲端研究授權。', '55006':'同類任務已排隊或執行中。', '22023':'任務參數或效期無效，未受理。' }[error.code]);
      }
      const sent = Date.now();
      const row = !error && cloudTasksSummary({ version:'AOS_CLOUD_TASKS_V1', sent, tasks:[data] }, sent)?.tasks[0];
      if (row?.request_id !== id || row.kind !== kind || row.status !== 'QUEUED') throw new Error('UNCONFIRMED');
      follow(pending);
      show('已受理 · ' + ref + (pending.meeting ? ' · 主管會議室將跟隨這筆任務。' : ' · 進度請看「任務 → AOS 任務」。'));
    } catch {
      if (currentFrame() && pending?.id === id) show('尚未確認受理 · ' + ref + ' · 將從任務紀錄核對，不會重送。');
    } finally {
      clearTimeout(timeout);
    }
  };

  return {
    ready() {
      if (initial) open(initial[2], initial[1] === 'meeting');
      initial = null;
    },
    sync(tasks) {
      if (!pending || !tasks.some(t => t.request_id === pending.id && t.kind === pending.kind)) return;
      follow(pending);
      show('已核對 · ' + plans.get(pending.kind) + ' · ' + pending.id.slice(0, 8) + (pending.meeting ? ' · 可在主管會議室查看進度。' : ' · 請至「任務 → AOS 任務」查看進度。'));
      pending = null;
    },
    clear(logout) {
      dialog.close();
      selected = null;
      show('');
      if (pending) pending.controller.abort();
      if (logout) pending = null;
    },
  };
}
