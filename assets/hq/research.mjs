import { assignTask, readTask, readTaskHistory, requestReview } from './aos-task-contract.mjs';

export const kinds = ['PORTFOLIO_REPORT', 'CONCENTRATION_REVIEW', 'EVIDENCE_REVIEW'];
const titles = {
  PORTFOLIO_REPORT: 'CIO · 投資組合研究報告',
  CONCENTRATION_REVIEW: 'CRO · 集中度風險檢視',
  EVIDENCE_REVIEW: '研究稽核 · 研究證據複核',
};
export const states = {
  ACCEPTED: '已受理', RUNNING: '執行中', AWAITING_REVIEW: '待審閱', APPROVED: '已核准', RETURNED: '已退回',
  FAILED: '失敗 · 處理錯誤', UNAVAILABLE: '來源不可用', PARTIAL: '部分完成 · 涵蓋不足',
  CANCELLED: '已取消', INTERRUPTED: '中斷 · 執行端停止',
};
export const conclusions = {
  HOLDINGS_ONLY: '只涵蓋持倉，未包含現金',
  NO_LIMIT_CONFIGURED: '未設定集中度上限',
  SECOND_SOURCE_MISSING: '缺少第二個獨立來源',
};
const reasons = { CHECK_SOURCE: '核對來源', CHECK_METHOD: '核對方法' };
const events = {
  TASK_ACCEPTED: '受理任務', CHECK_EVIDENCE: '查核證據', REVIEW_FINDINGS: '覆核發現',
  PREPARE_SUMMARY: '整理摘要', RESULT_READY: '成果已查驗', REVIEW_RECORDED: '記錄決定', TASK_STOPPED: '任務停止',
};
const stamp = event => event.occurred_at.replace('T', ' ').replace('Z', ' UTC');

export function taskSession() {
  const drafts = new Map(), reviews = new Map();
  let bundles = new Map(), history = [];
  return {
    drafts, reviews, busy: false, invalid: false,
    invalidate() {
      history = [];
      this.invalid = true;
    },
    get history() { return history; },
    reviewKind(id) { return bundles.get(id)?.assignment.task_kind; },
    assign(kind) {
      if (!drafts.has(kind)) drafts.set(kind, assignTask(kind));
      return drafts.get(kind);
    },
    async review(id, decision, reason) {
      if (!history.some(v => v.run_id === id) || reviews.has(id)) throw new Error('HQ_REVIEW_UNAVAILABLE');
      const command = await requestReview(bundles.get(id), decision, reason);
      reviews.set(id, command);
      return command;
    },
    async load(incoming, expected) {
      history = [];
      if (!incoming.length) throw new Error('HQ_TASK_INVALID');
      if (expected) await readTask(incoming[0], expected);
      const all = [...bundles.values(), ...incoming];
      const views = await readTaskHistory(all);
      const byPin = new Map(all.map(b => [b.pin, b]));
      const next = new Map();
      for (const view of views) {
        const bundle = byPin.get(view.pin);
        for (const draft of drafts.values()) {
          if (draft.request_id === view.assignment.request_id) await readTask(bundle, draft);
        }
        for (const review of reviews.values()) {
          if (review.request_id === view.receipt?.request_id && review.run_id !== view.run_id)
            throw new Error('HQ_REVIEW_MISMATCH');
        }
        if (reviews.has(view.run_id) && view.receipt) await readTask(bundle, reviews.get(view.run_id));
        next.set(view.run_id, bundle);
      }
      for (const view of views) {
        const kind = view.assignment.task_kind;
        if (drafts.get(kind)?.request_id === view.assignment.request_id) drafts.delete(kind);
        if (view.receipt) reviews.delete(view.run_id);
      }
      bundles = next;
      history = views;
      this.invalid = false;
    },
  };
}

export function researchLink(node, open) {
  const button = node('button', 'offline-open', '模擬研究 · 任務歷史與審閱');
  button.onclick = () => open({ kind: 'research' });
  return button;
}

export function researchPanel(node, session) {
  const panel = node('section', 'offline-research');
  panel.dataset.source = 'sim';
  const status = node('p', 'guide');
  status.setAttribute('role', 'status');
  const list = node('div', 'research-history');
  const commands = node('div', 'research-commands');
  const filter = node('select');
  filter.setAttribute('aria-label', '模擬研究篩選');
  filter.add(new Option('全部模擬任務', 'all'));
  filter.add(new Option('只看待審閱', 'pending'));
  filter.add(new Option('已有審閱回執', 'receipt'));
  const owner = node('select');
  owner.setAttribute('aria-label', '模擬研究成員');
  owner.add(new Option('全部成員', ''));
  for (const kind of kinds) owner.add(new Option(titles[kind].split(' · ')[0], kind));
  owner.onchange = filter.onchange = render;

  async function perform(work) {
    if (session.busy) return;
    session.busy = true;
    panel.setAttribute('aria-busy', 'true');
    owner.disabled = filter.disabled = true;
    status.textContent = '模擬 · 查驗中';
    list.replaceChildren();
    try {
      await work();
      render();
    } catch {
      session.invalidate();
      filter.hidden = true;
      status.textContent = '模擬 · 資料不可驗證';
      list.replaceChildren();
    } finally {
      session.busy = false;
      owner.disabled = filter.disabled = false;
      panel.removeAttribute('aria-busy');
    }
  }
  function picker(label, expected) {
    const field = node('label', 'file-choice', label);
    const input = node('input');
    input.type = 'file';
    input.accept = '.json';
    input.onchange = () => {
      const file = input.files[0];
      input.value = '';
      if (!file) return;
      perform(async () => {
        const data = JSON.parse(await file.text());
        const entries = expected || Object.hasOwn(data, 'assignment') ? [data] : Object.values(data);
        await session.load(entries, expected);
      });
    };
    field.append(input);
    return field;
  }
  function commandRow(command) {
    const row = node('section', 'command-row');
    const title = command.action === 'ASSIGN' ? titles[command.task_kind] :
      command.decision === 'APPROVE' ? '核准' : '退回 · ' + reasons[command.reason];
    const save = node('a', '', '下載模擬請求');
    save.href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(command));
    save.download = command.request_id + '.json';
    row.append(node('b', '', title + ' · 模擬草稿未送出'), node('code', '', command.request_id));
    if (command.run_id) row.append(node('code', '', '執行 ' + command.run_id));
    row.append(save, picker('核對此請求的回覆', command));
    return row;
  }
  function controls(id) {
    const box = node('div', 'review-request');
    const choice = node('select');
    choice.setAttribute('aria-label', '模擬審閱決定');
    choice.add(new Option('選擇決定', ''));
    choice.add(new Option('核准研究成果', 'APPROVE'));
    for (const [key, label] of Object.entries(reasons)) choice.add(new Option('退回 · ' + label, key));
    const create = node('button', 'primary', '建立模擬審閱草稿');
    create.disabled = true;
    choice.onchange = () => { create.disabled = !choice.value; };
    create.onclick = () => perform(() => choice.value === 'APPROVE' ?
      session.review(id, 'APPROVE', null) : session.review(id, 'RETURN', choice.value));
    box.append(choice, create);
    return box;
  }
  function card(view) {
    const { status, run_id, task_id, timeline, result, evidence, receipt } = view;
    const card = node('details', 'research-card');
    card.dataset.status = status;
    const heading = node('summary', '', titles[view.assignment.task_kind]);
    heading.append(node('small', '', '模擬 · ' + states[status] + ' · ' + view.completed + '/' + view.total + ' 步'),
      node('time', '', stamp(timeline.at(-1))));
    card.append(heading, node('code', '', '任務 ' + task_id), node('code', '', '執行 ' + run_id));
    if (result) {
      const proof = node('details', 'task-proof');
      proof.append(node('summary', '', '檢視證據與摘要'),
        node('p', '', '模擬持倉 · ' + evidence.source_id + ' · ' + evidence.market_date),
        node('p', '', '未包含現金 · 未設定集中度上限 · 獨立來源 ' + evidence.independent_sources + ' 個'),
        node('code', '', '證據 SHA-256 ' + result.evidence_sha256),
        node('code', '', '成果 SHA-256 ' + view.result_sha256));
      card.append(node('h3', '', '研究結論'), node('strong', '', conclusions[result.conclusion]),
        node('p', '', '未查證即時行情。僅供研究，不可交易或寫入帳本。'),
        node('p', '', '本次模擬成本 ' + result.cost_usd_micros + ' 微美元'), proof);
    }
    const log = node('ol');
    for (const e of timeline) log.append(node('li', '', events[e.step ?? e.event_type] + ' · ' + stamp(e)));
    card.append(log);
    if (receipt) card.append(node('strong', '', '歷史回執 · 模擬' + states[status] +
      (receipt.reason ? ' · ' + reasons[receipt.reason] : '')), node('code', '', receipt.request_id));
    if (status === 'AWAITING_REVIEW') {
      if (session.reviews.has(run_id)) card.append(node('p', '', '已建立模擬草稿，尚未收到相符回執。'));
      else card.append(controls(run_id));
    }
    return card;
  }
  function render() {
    const history = session.history.filter(v => !owner.value || v.assignment.task_kind === owner.value);
    const drafts = [...session.drafts.values()].filter(d => !owner.value || d.task_kind === owner.value);
    const reviews = [...session.reviews.values()].filter(r => !owner.value || session.reviewKind(r.run_id) === owner.value);
    commands.replaceChildren(...[...drafts, ...reviews].map(commandRow));
    const pending = history.filter(v => v.status === 'AWAITING_REVIEW');
    status.textContent = session.invalid ? '模擬 · 資料不可驗證' : '模擬 · 任務歷史 ' + history.length + ' 筆 · 待審 ' + pending.length + ' 筆';
    filter.hidden = !history.length;
    const visible = filter.value === 'pending' ? pending :
      filter.value === 'receipt' ? history.filter(v => v.receipt) : history;
    list.replaceChildren(...visible.map(card));
    if (history.length && !visible.length) list.append(node('p', '', '沒有符合條件的模擬任務。'));
  }
  panel.append(status, node('p', '', '離線模擬。選取 AOS 範例或快照，依最後事件排序。草稿只留在本頁，請勿存入私人授權目錄。'),
    picker('載入模擬任務 JSON'), owner, commands, filter, list);
  function show(kind) {
    owner.value = kind ?? '';
    filter.value = 'all';
    if (!session.busy) render();
  }
  return { panel, show };
}
