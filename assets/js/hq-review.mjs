import { prepareReview, reportDigest, reviewProjection } from './aos-cloud-review.mjs';

const statuses = new Map([
  ['QUEUED','已排隊'], ['RUNNING','執行中'], ['DELIVERED','已交付'], ['PARTIAL','部分交付'],
  ['BLOCKED','受阻'], ['UNAVAILABLE','資料未到位'], ['INTERRUPTED','執行中斷'],
]);
const uuid = value => typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value);

function followupLabel(row, view, sending) {
  if (row?.parent_id !== view.id || row.kind !== view.task.kind || row.state !== view.state ||
      Object.keys(row).sort().join() !== 'child_day,child_id,child_status,decision_id,kind,parent_id,state' ||
      !uuid(row.decision_id) || row.decision_id === view.id ||
      (view.decisionId && view.decisionId !== row.decision_id)) throw new Error('UNVERIFIED');
  const label = view.state === 'APPROVED' ? '已核准' : '已退回';
  if (row.child_id === null && !sending && row.child_day === null && row.child_status === null)
    return label + ' · 尚無後續任務。確認後依目前資料重做同類研究，原決議保留。';
  if (!uuid(row.child_id) || row.child_id === view.id || !statuses.has(row.child_status) ||
      typeof row.child_day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.child_day) ||
      new Date(row.child_day).toISOString().slice(0,10) !== row.child_day) throw new Error('UNVERIFIED');
  return label + ' · 後續任務 ' + row.child_id.slice(0,8) + ' · ' + row.child_day + '（臺北） · ' + statuses.get(row.child_status);
}

export function createReview(client, owner, frame) {
  const dialog = document.querySelector('#review');
  const field = name => dialog.querySelector('#review-' + name);
  const body = field('body');
  const reason = field('reason');
  const pending = new Map();
  let snapshot, current;

  function reset(message) {
    body.textContent = '';
    reason.value = '';
    field('return').disabled = true;
    for (const name of ['body','load','actions','check','track','follow']) field(name).hidden = true;
    field('status').textContent = message;
  }

  function close() {
    current?.controller?.abort();
    current = null;
    reset('');
    field('title').textContent = '';
    dialog.close();
  }

  function eligible(id, state = 'AWAITING_REVIEW') {
    if (!snapshot || Date.now() - snapshot.tasks.sent > 15000 ||
        !snapshot.reviews.reviews.some(r => r.task_id === id && r.state === state)) return null;
    return snapshot.tasks.tasks.find(t => t.request_id === id && ['DELIVERED','PARTIAL'].includes(t.status));
  }

  window.addEventListener('message', event => {
    if (!owner() || !frame() || event.source !== frame().contentWindow || event.origin !== location.origin ||
        typeof event.data !== 'string' || !event.data.startsWith('AOS_REVIEW_') || document.querySelector('dialog[open]')) return;
    const id = event.data.slice('AOS_REVIEW_'.length);
    const state = snapshot?.reviews.reviews.find(r => r.task_id === id)?.state;
    const task = eligible(id, state);
    if (!task) return event.ports[0]?.postMessage('UNVERIFIED');
    current = { id, task, state, uid:owner() };
    const kind = { HOLDINGS:'持倉分析', TW_CLOSE:'台股盤後分析', DAILY:'個人研究日報' }[task.kind];
    field('title').textContent = kind + ' · ' + task.day + '（臺北） · ' + id.slice(0,8) +
      (task.status === 'PARTIAL' ? ' · 部分交付（晨報缺件或過期）' : ' · 已交付');
    reset(pending.has(id) ? '上次決定尚未確認，請先核對回執。' : '報告可能包含私人資產資料，請確認周遭環境。');
    if (state !== 'AWAITING_REVIEW' && !pending.has(id)) {
      reset((state === 'APPROVED' ? '已核准' : '已退回') + ' · 每筆決議可另行派送一次同類研究。');
      field('track').hidden = false;
    } else field(pending.has(id) ? 'check' : 'load').hidden = false;
    dialog.showModal();
    event.ports[0]?.postMessage('OPEN');
  });
  field('close').onclick = close;
  dialog.oncancel = close;
  reason.onchange = () => { field('return').disabled = !reason.value; };

  async function run(event, action) {
    const view = current;
    if (!event.isTrusted || !dialog.open || !view || view.controller) return;
    const { id, task } = view;
    const tracking = action === 'track' || action === 'follow';
    const sending = action === 'follow';
    if (tracking && (field(action).hidden || !['APPROVED','RETURNED'].includes(view.state))) return;
    if (sending && (!view.decisionId || !window.confirm(field('title').textContent +
        '\n確認以目前資料派送一次同類研究？不會變更原決議或下單。'))) return;
    const decision = action === 'approve' || action === 'return';
    const code = action === 'return' ? reason.value : null;
    if (decision) {
      if (field('actions').hidden || !view.version || !eligible(id)) return;
      const label = action === 'approve' ? '核准研究' : '退回研究 · ' + reason.selectedOptions[0].text;
      if (!window.confirm(field('title').textContent + '\n確認「' + label + '」？只記錄此版本的研究決定。')) return;
    }
    const controller = new AbortController();
    view.controller = controller;
    const timer = setTimeout(() => controller.abort(), 15000);
    const valid = () => current === view && owner() === view.uid && !controller.signal.aborted;
    async function rpc(name, args) {
      const { data, error } = await client.rpc(name, args).abortSignal(controller.signal);
      if (!valid()) throw new Error('UNVERIFIED');
      if (error) throw new Error(error.code);
      return data;
    }
    try {
      const request = decision ? prepareReview(id, body.textContent, view.version,
        action === 'approve' ? 'APPROVE' : 'RETURN', code) : pending.get(id);
      reset(sending ? '派送中…' : decision ? '送出決定中…' : '核對中…');
      const [args, session] = await Promise.all([request, client.auth.getSession()]);
      if (!valid() || session.error || session.data?.session?.user?.id !== view.uid ||
          (action !== 'check' && !eligible(id, view.state))) throw new Error('UNVERIFIED');
      if (tracking) {
        const params = { parent_id:id };
        if (sending) {
          params.decision_id = view.decisionId;
          params.valid_until = new Date(Date.now() + 45000).toISOString();
        }
        const row = await rpc('aos_task_followup_v1', params);
        reset(followupLabel(row, view, sending));
        view.decisionId = row.decision_id;
        field(row.child_id ? 'track' : 'follow').hidden = false;
        return;
      }
      if (action === 'load') {
        const [row, version] = await Promise.all([
          rpc('aos_task_read_v1', { request_id:id }),
          rpc('aos_task_review_v1', { task_id:id }),
        ]);
        if (row?.request_id !== id || row.kind !== task.kind || row.day !== task.day || row.status !== task.status ||
            typeof row.report !== 'string' || !row.report.trim() || new TextEncoder().encode(row.report).length > 262144 ||
            reviewProjection(id, version)?.state !== 'AWAITING_REVIEW' ||
            await reportDigest(row.report) !== version.report_sha256 || !valid() || !eligible(id)) throw new Error('UNVERIFIED');
        view.version = version;
        body.textContent = row.report;
        body.hidden = field('actions').hidden = false;
        field('status').textContent = '已核對報告版本，請閱讀後再決定。';
        return;
      }
      if (!args) throw new Error('UNVERIFIED');
      pending.set(id, args);
      const receipt = await rpc('aos_task_review_v1', decision ? args : { task_id:id });
      const match = reviewProjection(id, receipt, args);
      if (match) {
        pending.delete(id);
        reset(match.state === 'APPROVED' ? '已核准研究。' : '已退回研究。');
      } else if (receipt?.task_id === id && (['CONFLICT','EXPIRED','STALE','UNAVAILABLE'].includes(receipt.state) ||
          (reviewProjection(id, receipt) && (receipt.state !== 'AWAITING_REVIEW' || Date.now() >= Date.parse(args.expires_at))))) {
        pending.delete(id);
        reset('決定過期或狀態已變更，請關閉後重新核對。');
      } else throw new Error('UNVERIFIED');
    } catch (error) {
      if (current !== view) return;
      if (tracking) {
        const messages = new Map([
          ['PGRST202','後續研究服務尚未開通。'],
          ['42501','原決議或研究授權已失效。'],
          ['55006','同類研究排隊或執行中，請待完成後再查詢。'],
          ['22023','確認已逾時或決議不符，請關閉後重新核對。'],
        ]);
        reset(messages.get(error?.message) ??
          (sending ? '未確認派送結果，請先查詢後續任務。' : '無法核對後續任務，請確認服務與授權。'));
        field('track').hidden = false;
        return;
      }
      reset(pending.has(id) ? '尚未確認決定，僅查詢回執，不會重送。' : '無法核對登入或報告版本，請關閉後重試。');
      field('check').hidden = !pending.has(id);
    } finally {
      clearTimeout(timer);
      view.controller = null;
    }
  }

  for (const name of ['load','approve','return','check','track','follow']) field(name).onclick = event => run(event, name);
  return {
    sync(next) {
      snapshot = next;
      if (!current) return;
      const { id, task } = current;
      const row = next.tasks.tasks.find(t => t.request_id === id);
      if (row?.kind !== task.kind || row.day !== task.day || row.status !== task.status) close();
      else if (current.state !== 'AWAITING_REVIEW' && !eligible(id, current.state)) close();
      else if (!eligible(id) && !pending.has(id) && (!body.hidden || !field('load').hidden)) close();
    },
    clear(logout) {
      close();
      snapshot = null;
      if (logout) pending.clear();
    },
  };
}
