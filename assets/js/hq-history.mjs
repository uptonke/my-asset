import { validatePreview, validateResult } from './hq-debate.mjs?v=0549.22';
import { profiles, levels } from '../hq/panel-depth.mjs?v=5';
import { auditPanel } from '../hq/panel-audit.mjs?v=075';
import {
  classifyAutoDebate,
  debateKindLabel,
  debateSourceLabel,
  formatDebateFailure,
  formatMicros,
  parseEvidenceMeta,
  serverUnreadState,
  validateHistorySummary,
} from '../hq/auto-debate.mjs?v=0549.22';

const time = new Intl.DateTimeFormat('zh-TW', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Taipei' });
const stance = { FOR: '支持', AGAINST: '反對', OPEN: '保留' };
const roles = { CIO: 'CIO 投資長', CRO: 'CRO 風控長', AUDITOR: '研究稽核' };
const regLabels = { SAVED: '已自動登記', NONE: '未提出可量化方向', NO_BASE: '缺基準', CLOSED: '已截止', UNKNOWN: '待核對' };

function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}

function button(text, click, cls) {
  const b = el('button', text, cls);
  b.type = 'button';
  b.onclick = click;
  return b;
}

function buildArchivePayload(run, p, r, turns) {
  const isPanel = p.version === 'AOS_PANEL_V1';
  return {
    archived: true,
    seq: run.seq,
    started: run.started,
    seen_at: run.seen_at ?? null,
    kind: run.kind,
    source: p.source === 'SAMPLE' ? undefined : p.source,
    sourceCode: p.source,
    topic: p.topic,
    market: p.market ?? null,
    registration: r.registration ?? null,
    case_sha256: r.case_sha256,
    turns,
    models: isPanel ? p.steps.slice(0, 3).map((s) => s.model) : null,
    model: p.model ?? null,
    depth: p.depth ?? null,
    cost:
      formatMicros(r.estimated_usd_micros) +
      (r.failed_reserve ? '（另有中斷預留 ' + formatMicros(r.failed_reserve) + '）' : '') +
      ' · 回放不計費',
  };
}

export function createHistory(client, owner, frame = () => null, evidence = null, performance = null) {
  const dialog = document.querySelector('#debate-history');
  const body = dialog.querySelector('section');
  const openBtn = document.querySelector('#history-open');
  const badge = document.querySelector('#history-badge');
  let pending, timer, pollTimer, fastTimer, bgRequest;
  let latestSummary = null;
  let latestArchive = null;
  let autoLoadedSeq = null;

  function unreadInfo() {
    return serverUnreadState(latestSummary);
  }

  function updateBadge() {
    if (!badge) return;
    const u = unreadInfo();
    badge.hidden = !u.count;
    badge.textContent = u.count ? String(u.count) : '';
  }

  function syncFrame() {
    const target = frame?.()?.contentWindow;
    if (!target) return;
    if (latestSummary) {
      const u = unreadInfo();
      target.postMessage(
        {
          type: 'AOS_DEBATE_SYNC',
          history: latestSummary,
          unreadCount: u.count,
          unreadSeq: u.latestSeq,
          unreadSeqs: [...u.seqs],
        },
        location.origin,
      );
    }
    if (latestArchive) {
      target.postMessage({ type: 'AOS_DEBATE_ARCHIVE', payload: latestArchive, explicit: false }, location.origin);
    }
  }

  function scheduleLivePoll(info) {
    clearTimeout(fastTimer);
    fastTimer = null;
    if (info?.status === 'RUNNING' && owner()) {
      fastTimer = setTimeout(() => {
        if (!document.hidden && owner()) syncSummary(true);
      }, 5000);
    }
  }

  function applySummary(data) {
    latestSummary = data;
    if (latestArchive) {
      const matched = data.runs.find((r) => r.seq === latestArchive.seq);
      if (matched && Object.hasOwn(matched, 'seen_at')) {
        latestArchive = { ...latestArchive, seen_at: matched.seen_at };
      }
    }
    const info = classifyAutoDebate(data);
    updateBadge();
    syncFrame();
    scheduleLivePoll(info);
    return info;
  }

  async function acknowledgeRead(seq, rerenderModal = false) {
    const uid = owner();
    if (!uid || !Number.isSafeInteger(seq) || seq <= 0) return false;
    const req = new AbortController();
    const timeout = setTimeout(() => req.abort(), 15000);
    try {
      const { data, error } = await client
        .rpc('aos_debate_history_v1', { p_before: null, p_id: null, p_seen_id: seq })
        .abortSignal(req.signal);
      if (uid !== owner() || error || req.signal.aborted || !validateHistorySummary(data)) return false;
      applySummary(data);
      if (rerenderModal && dialog.open) load();
      return true;
    } catch {
      return false;
    } finally {
      clearTimeout(timeout);
    }
  }

  async function fetchVerifiedArchive(run, signal) {
    const { data, error } = await client.rpc('aos_debate_history_v1', { p_before: null, p_id: run.seq }).abortSignal(signal);
    if (!data || error || signal.aborted || !data.preview || !data.result) return null;
    const { preview: p, result: r } = data;
    validatePreview(p, p.version === 'AOS_PANEL_V1', Date.parse(run.started));
    const turns = await validateResult(p, r, { failed_reserve: r.failed_reserve ?? 0, failures: r.attempts - p.max_calls });
    return { p, r, turns, payload: buildArchivePayload(run, p, r, turns) };
  }

  async function syncSummary(autoLoad = true) {
    const uid = owner();
    if (!uid || bgRequest) return;
    const req = (bgRequest = new AbortController());
    const timeout = setTimeout(() => req.abort(), 15000);
    try {
      const { data, error } = await client.rpc('aos_debate_history_v1', { p_before: null, p_id: null }).abortSignal(req.signal);
      if (req !== bgRequest || uid !== owner() || error || req.signal.aborted || !validateHistorySummary(data)) return;
      const info = applySummary(data);
      const newestDone = info.latestDone;
      if (autoLoad && newestDone && newestDone.seq !== autoLoadedSeq) {
        const verified = await fetchVerifiedArchive(newestDone, req.signal).catch(() => null);
        if (req !== bgRequest || uid !== owner() || !verified) return;
        autoLoadedSeq = newestDone.seq;
        latestArchive = verified.payload;
        syncFrame();
      }
    } catch {
      // Fail-closed silently in background; modal retains explicit error state.
    } finally {
      clearTimeout(timeout);
      if (req === bgRequest) bgRequest = null;
    }
  }

  async function loadRunIntoFrame(seq) {
    const uid = owner();
    const target = frame?.()?.contentWindow;
    if (!uid || !target) return;
    const run = latestSummary?.runs?.find((r) => r.seq === seq && r.state === 'DONE');
    if (!run) return;
    const req = new AbortController();
    const timeout = setTimeout(() => req.abort(), 15000);
    try {
      const verified = await fetchVerifiedArchive(run, req.signal);
      if (!verified || uid !== owner() || target !== frame?.()?.contentWindow) return;
      latestArchive = verified.payload;
      autoLoadedSeq = run.seq;
      // ADR 0056: Opening an archive NEVER implicitly marks seen_at.
      target.postMessage({ type: 'AOS_DEBATE_ARCHIVE', payload: verified.payload, explicit: true }, location.origin);
    } catch {
      if (uid === owner() && target === frame?.()?.contentWindow) {
        target.postMessage({ type: 'AOS_DEBATE_ARCHIVE_ERROR', seq }, location.origin);
      }
    } finally {
      clearTimeout(timeout);
    }
  }

  function reset() {
    clearInterval(timer);
    clearInterval(pollTimer);
    clearTimeout(fastTimer);
    timer = pollTimer = fastTimer = null;
    pending?.abort();
    pending = null;
    bgRequest?.abort();
    bgRequest = null;
    latestSummary = null;
    latestArchive = null;
    autoLoadedSeq = null;
    updateBadge();
    body.replaceChildren();
    dialog.close();
  }

  function closeModal() {
    clearInterval(timer);
    timer = null;
    pending?.abort();
    pending = null;
    body.replaceChildren();
    dialog.close();
  }

  function replay(run, p, r, turns, back) {
    // ADR 0056: Opening an archive never marks seen_at; user must explicitly acknowledge.
    const isPanel = p.version === 'AOS_PANEL_V1';
    const positions = new Set(turns.slice(-3).map((t) => t.stance));
    const conclusion =
      positions.size === 1 && !positions.has('OPEN')
        ? '一致' + stance[[...positions][0]]
        : positions.has('FOR') && positions.has('AGAINST')
          ? '仍有分歧'
          : '尚無定論';

    const controls = el('div', '', 'history-controls');
    let cur = 0;
    const play = button('逐則播放', () => {
      if (timer) return stop();
      cur = 0;
      play.textContent = '暫停';
      function advance() {
        if (document.hidden || cur === rows.length) return stop();
        rows.forEach((row, j) => row.classList.toggle('speaking', j === cur));
        rows[cur++].scrollIntoView({ block: 'nearest' });
      }
      timer = setInterval(advance, 4500);
      advance();
    });
    function stop() {
      clearInterval(timer);
      timer = null;
      play.textContent = '從頭播放';
    }
    controls.append(button('返回列表', back), play);
    if (Object.hasOwn(run, 'seen_at') && run.seen_at === null) {
      const ackBtn = button('標記已讀', async (e) => {
        if (!e.isTrusted) return;
        ackBtn.disabled = true;
        const ok = await acknowledgeRead(run.seq, false);
        if (ok) {
          ackBtn.textContent = '已標記已讀';
        } else {
          ackBtn.disabled = false;
        }
      });
      controls.append(ackBtn);
    }
    if (r.case_sha256 && p.market && evidence?.openCase) {
      controls.append(
        button('第 1/5/20 日驗證', () => {
          closeModal();
          evidence.openCase(r.case_sha256);
        }),
      );
    }
    if (performance?.open) {
      controls.append(
        button('研究績效', () => {
          closeModal();
          performance.open();
        }),
      );
    }
    body.append(
      controls,
      el(
        'small',
        debateKindLabel(run.kind) +
          ' · ' +
          debateSourceLabel(run.source) +
          ' · ' +
          time.format(new Date(run.started)) +
          ' 臺北' +
          (run.seen_at ? ' · 已讀 ' + time.format(new Date(run.seen_at)) : ''),
      ),
      el('h3', p.topic.question),
      el('p', p.topic.proposition),
      el(
        'small',
        (profiles[p.depth] ?? p.depth ?? p.model) +
          ' · 完成用量估算 ' +
          formatMicros(r.estimated_usd_micros) +
          (r.failed_reserve ? ' · 中斷預留 ' + formatMicros(r.failed_reserve) : '') +
          ' · 回放不計費',
      ),
    );

    if (isPanel && turns.length >= 6) {
      const { votes, agree, differ, gaps } = auditPanel(turns);
      const summary = el('section', '', 'history-summary');
      summary.append(
        el('strong', '研究摘要 · ' + conclusion),
        el('small', '末輪 #4–6 · 支持 ' + votes[0] + ' ／ 反對 ' + votes[1] + ' ／ 保留 ' + votes[2]),
        el('p', '稽核結論 #6 · ' + turns[5].text.split(/｜檢驗：|｜回應#|｜逐則：/)[0]),
      );
      const addList = (title, items, openDefault) => {
        const d = el('details', '');
        d.open = openDefault;
        d.append(el('summary', title + ' · ' + items.length));
        for (const text of items) d.append(el('p', text));
        summary.append(d);
      };
      if (agree.length) addList('共識（末輪一致）', agree, true);
      if (differ.length) addList('分歧（逐則差異）', differ, true);
      if (gaps.length) addList('待補證據', gaps, true);
      else summary.append(el('p', '待補證據 · 未辨識到明確摘錄'));
      body.append(summary);
    }

    if (p.market) {
      const plans = turns[3]?.forecasts ?? [];
      const marketBox = el('section', '', 'history-summary');
      marketBox.append(
        el('strong', '美股歷史截止與第 1、5、20 交易日假說'),
        el('p', '歷史截止 ' + p.market.cutoff + ' · 時間排除 ' + (p.market.late.join('、') || '無')),
        el('p', '登記狀態 · ' + (regLabels[r.registration] ?? '—') + (p.market.horizons?.[1] ? ' · 驗證日 ' + Object.values(p.market.horizons).join(' ／ ') : '')),
      );
      for (const f of plans) marketBox.append(el('p', '#4 · ' + f.news + ' · ' + f.sector + (f.direction === 'UP' ? ' 跑贏' : ' 跑輸') + ' SPX'));
      body.append(marketBox);
    }

    const detail = el('details', '');
    detail.append(el('summary', '查看本場證據（含資料日期與來源） · ' + Object.keys(p.topic.evidence).length));
    for (const [id, value] of Object.entries(p.topic.evidence)) {
      const meta = parseEvidenceMeta(id, value, p.source, p.market?.late ?? []);
      const row = el('div', '', 'evidence-meta-row');
      row.append(
        el('b', meta.id + ' · ' + meta.source + ' · ' + meta.date + (meta.isLate ? '（收盤後排除）' : '')),
        el('p', meta.title + (meta.summary ? ' — ' + meta.summary : '')),
      );
      detail.append(row);
    }
    body.append(detail);

    const rows = turns.map((t, i) => {
      const article = el('article', '');
      const modelName = p.steps?.[i]?.model ?? p.model;
      const effort = p.steps?.[i]?.effort ? ' · 思考 ' + (levels[p.steps[i].effort] ?? p.steps[i].effort) : '';
      article.append(
        el('b', '#' + (i + 1) + ' ' + (roles[t.role] ?? t.role) + ' · ' + stance[t.stance]),
        el('small', '第 ' + (1 + Math.floor(i / 3)) + ' 輪 · ' + modelName + effort),
      );
      for (const text of t.text.split(/｜(?=回應#|檢驗：|逐則：)/u)) article.append(el('p', text));
      if (t.future) article.append(el('p', '未來假說 · ' + t.future));
      for (const f of t.forecasts ?? []) article.append(el('p', f.news + ' · ' + f.sector + (f.direction === 'UP' ? ' 跑贏' : ' 跑輸') + ' SPX'));
      article.append(el('small', (t.reply_to?.length ? '交叉質詢 #' + t.reply_to.join('、#') + ' · ' : '') + '引用 ' + t.refs.join('、')));
      body.append(article);
      return article;
    });
    if (r.registration) body.append(el('p', '登記狀態 · ' + (regLabels[r.registration] ?? r.registration)));
  }

  async function load(before = null, item = null) {
    clearInterval(timer);
    timer = null;
    pending?.abort();
    const req = (pending = new AbortController());
    const uid = owner();
    const active = () => uid && uid === owner() && pending === req && dialog.open;
    if (!active()) return;
    const timeout = setTimeout(() => req.abort(), 15000);
    body.replaceChildren(el('p', '正在核對辯論紀錄…'));
    dialog.scrollTop = 0;
    try {
      if (item) {
        const verified = await fetchVerifiedArchive(item, req.signal);
        if (!active()) return;
        if (!verified) throw Error();
        body.replaceChildren();
        replay(item, verified.p, verified.r, verified.turns, () => load(before));
        return;
      }
      const { data, error } = await client.rpc('aos_debate_history_v1', { p_before: before, p_id: null }).abortSignal(req.signal);
      if (!active()) return;
      if (!data || error || req.signal.aborted || !validateHistorySummary(data)) throw Error();
      const info = !before ? applySummary(data) : classifyAutoDebate(data);
      body.replaceChildren();
      const budgetBox = el('section', '', 'history-summary');
      budgetBox.append(
        el('strong', data.day + ' 臺北 · 自動研究與辯論預算'),
        el(
          'p',
          '自動狀態 · ' +
            info.label +
            (info.cronActive === false ? '（排程停用）' : info.cronActive === true ? '（排程啟用）' : ''),
        ),
        el('p', info.detail),
        el('p', '今日 ' + formatMicros(data.used) + ' / ' + formatMicros(data.daily) + '（' + info.budget.dailyPct + '%）'),
        el('p', '本月 ' + formatMicros(data.month_used) + ' / ' + formatMicros(data.monthly) + '（' + info.budget.monthPct + '%）'),
        ...(info.budget.minAutoReserve
          ? [el('small', '單場自動美股標準預留門檻：' + formatMicros(info.budget.minAutoReserve) + '。含手動與自動辯論估算及未確認預留，實扣以供應商帳單為準。')]
          : [el('small', '含手動與自動辯論的估算及未確認預留。實扣以供應商帳單為準。')]),
      );
      body.append(budgetBox);
      if (before) body.append(button('最新紀錄', () => load()));
      if (!data.runs.length) body.append(el('p', '沒有更多辯論紀錄。'));
      for (const run of data.runs) {
        const row = el('article', '');
        const isUnread = run.state === 'DONE' && Object.hasOwn(run, 'seen_at') && run.seen_at === null;
        row.append(
          el('b', debateKindLabel(run.kind) + ' · ' + debateSourceLabel(run.source) + (isUnread ? ' · 未讀' : '')),
          el(
            'small',
            time.format(new Date(run.started)) +
              ' 臺北 · 本次 ' +
              formatMicros(run.amount) +
              (run.seen_at ? ' · 已讀 ' + time.format(new Date(run.seen_at)) : ''),
          ),
        );
        if (run.state === 'DONE') {
          const actions = el('div', '', 'history-row-actions');
          actions.append(
            button('完整回放', () => load(before, run)),
            button('載入會議室', () => {
              closeModal();
              loadRunIntoFrame(run.seq);
            }),
          );
          if (isUnread) {
            actions.append(
              button('標記已讀', (e) => {
                if (e.isTrusted) acknowledgeRead(run.seq, true);
              }),
            );
          }
          row.append(actions);
        } else if (run.state === 'INTERRUPTED') {
          const diag = formatDebateFailure(run);
          row.append(el('p', diag ? '中斷 · ' + diag : '中斷 · 無完整結果'));
        } else if (run.current_step && run.current_role) {
          row.append(
            el(
              'p',
              '執行中 · 第 ' +
                run.current_step +
                '/6 步 · ' +
                (roles[run.current_role] ?? run.current_role) +
                (run.current_model ? '（' + run.current_model + '）' : ''),
            ),
          );
        } else {
          row.append(
            el(
              'p',
              info.status === 'UNCONFIRMED' && info.todayAuto?.seq === run.seq
                ? '結果未確認 · 預留逾時未收到回執，不自動重送'
                : '已預留 · 結果未確認',
            ),
          );
        }
        body.append(row);
      }
      if (data.runs.length === 20) body.append(button('更早紀錄', () => load(data.runs.at(-1).seq)));
    } catch {
      if (active()) body.replaceChildren(el('p', '紀錄無法核對，未重新呼叫模型。'), button('返回列表', () => load()));
    } finally {
      clearTimeout(timeout);
    }
  }

  function openModal() {
    if (!owner() || document.querySelector('dialog[open]')) return;
    dialog.showModal();
    load();
  }

  openBtn.onclick = openModal;
  dialog.querySelector('button').onclick = closeModal;
  dialog.oncancel = closeModal;
  window.addEventListener('message', (event) => {
    if (event.origin !== location.origin || event.source !== frame?.()?.contentWindow || typeof event.data !== 'string') return;
    if (event.data === 'AOS_DEBATE_HISTORY_OPEN') return openModal();
    const loadMatch = /^AOS_DEBATE_LOAD:(\d+)$/.exec(event.data);
    if (loadMatch) return loadRunIntoFrame(Number(loadMatch[1]));
    const readMatch = /^AOS_DEBATE_MARK_READ:(\d+)$/.exec(event.data);
    if (readMatch) return acknowledgeRead(Number(readMatch[1]), false);
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && owner() && latestSummary && classifyAutoDebate(latestSummary).status === 'RUNNING') {
      syncSummary(true);
    }
  });

  return {
    start() {
      clearInterval(pollTimer);
      clearTimeout(fastTimer);
      pollTimer = setInterval(() => {
        if (!document.hidden && !dialog.open) syncSummary(true);
      }, 300000);
      syncSummary(true);
    },
    refresh: () => syncSummary(false),
    syncFrame,
    reset,
  };
}
