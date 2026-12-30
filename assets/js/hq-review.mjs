import { prepareReview, reportDigest, reviewProjection } from './aos-cloud-review.mjs';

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
    for (const name of ['body','load','actions','check']) field(name).hidden = true;
    field('status').textContent = message;
  }

  function close() {
    current?.controller?.abort();
    current = null;
    reset('');
    field('title').textContent = '';
    dialog.close();
  }

  function eligible(id) {
    if (!snapshot || Date.now() - snapshot.tasks.sent > 15000 ||
        !snapshot.reviews.reviews.some(r => r.task_id === id && r.state === 'AWAITING_REVIEW')) return null;
    return snapshot.tasks.tasks.find(t => t.request_id === id && ['DELIVERED','PARTIAL'].includes(t.status));
  }

  window.addEventListener('message', event => {
    if (!owner() || !frame() || event.source !== frame().contentWindow || event.origin !== location.origin ||
        typeof event.data !== 'string' || !event.data.startsWith('AOS_REVIEW_') || document.querySelector('dialog[open]')) return;
    const id = event.data.slice('AOS_REVIEW_'.length);
    const task = eligible(id);
    if (!task) return event.ports[0]?.postMessage('UNVERIFIED');
    current = { id, task, uid:owner() };
    const kind = { HOLDINGS:'持倉分析', TW_CLOSE:'台股盤後分析', DAILY:'個人研究日報' }[task.kind];
    field('title').textContent = kind + ' · ' + task.day + '（臺北） · ' + id.slice(0,8) +
      (task.status === 'PARTIAL' ? ' · 部分交付（晨報缺件或過期）' : ' · 已交付');
    reset(pending.has(id) ? '上次決定尚未確認，請先核對回執。' : '報告可能包含私人資產資料，請確認周遭環境。');
    field(pending.has(id) ? 'check' : 'load').hidden = false;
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
      if (error || !valid()) throw new Error('UNVERIFIED');
      return data;
    }
    try {
      const request = decision ? prepareReview(id, body.textContent, view.version,
        action === 'approve' ? 'APPROVE' : 'RETURN', code) : pending.get(id);
      reset(decision ? '送出決定中…' : '核對中…');
      const [args, session] = await Promise.all([request, client.auth.getSession()]);
      if (!valid() || session.error || session.data?.session?.user?.id !== view.uid ||
          (action !== 'check' && !eligible(id))) throw new Error('UNVERIFIED');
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
    } catch {
      if (current !== view) return;
      reset(pending.has(id) ? '尚未確認決定，僅查詢回執，不會重送。' : '無法核對登入或報告版本，請關閉後重試。');
      field('check').hidden = !pending.has(id);
    } finally {
      clearTimeout(timer);
      view.controller = null;
    }
  }

  for (const name of ['load','approve','return','check']) field(name).onclick = event => run(event, name);
  return {
    sync(next) {
      snapshot = next;
      if (!current) return;
      const { id, task } = current;
      const row = next.tasks.tasks.find(t => t.request_id === id);
      if (row?.kind !== task.kind || row.day !== task.day || row.status !== task.status) close();
      else if (!eligible(id) && !pending.has(id) && (!body.hidden || !field('load').hidden)) close();
    },
    clear(logout) {
      close();
      snapshot = null;
      if (logout) pending.clear();
    },
  };
}
