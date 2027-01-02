import { profiles, levels, limits } from './panel-depth.mjs';
import { auditPanel } from './panel-audit.mjs?v=075';
import {
  classifyAutoDebate,
  debateKindLabel,
  debateSourceLabel,
  formatDebateFailure,
  formatMicros,
  parseEvidenceMeta,
  serverUnreadState,
  speakerPlaybackInfo,
  validateHistorySummary,
} from './auto-debate.mjs?v=0549.22';

const names = { CIO: 'CIO 投資長', CRO: 'CRO 風控長', AUDITOR: '研究稽核' };
const stances = { FOR: '支持', AGAINST: '反對', OPEN: '保留' };
const missingLabels = {
  MUSE_V2: '今日 Muse V2 晨報（1–23 則）',
  US_CLOSE: '最近美股收盤／產業基準／驗證日',
};
const taipeiTime = new Intl.DateTimeFormat('zh-TW', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Taipei' });

export function debateController(refresh, reduced) {
  let state = {};
  let history = null;
  let autoStatus = null;
  let unreadCount = 0;
  let unreadSeq = null;
  let unreadSeqs = [];
  let perf = null;
  let autoDismissed = false;
  let timer;

  function update(next) {
    clearTimeout(timer);
    state = next;
    refresh();
    if (state.playing && !document.hidden) {
      timer = setTimeout(() => {
        const index = state.index + 1;
        update(index < state.turns.length ? { ...state, index } : { ...state, playing: false });
      }, 3800);
    }
  }

  window.addEventListener('message', (event) => {
    if (event.origin !== location.origin || event.source !== window.parent) return;
    const data = event.data;
    if (data?.type === 'AOS_DEBATE') {
      if (data.turns) {
        autoDismissed = false;
        update({ ...data, index: 0, playing: !reduced() });
      } else {
        update(data);
      }
      return;
    }
    if (data?.type === 'AOS_DEBATE_SYNC') {
      if (validateHistorySummary(data.history)) {
        history = data.history;
        autoStatus = classifyAutoDebate(history);
        const u = serverUnreadState(history);
        unreadCount = u.count;
        unreadSeq = u.latestSeq;
        unreadSeqs = [...u.seqs];
        if (state.archived && state.seq) {
          const matched = history.runs.find((r) => r.seq === state.seq);
          if (matched && Object.hasOwn(matched, 'seen_at')) {
            state = { ...state, seen_at: matched.seen_at };
          }
        }
        // ADR 0056: Stop speaking animation immediately on UNCONFIRMED.
        if (autoStatus.status === 'UNCONFIRMED' && state.playing) {
          clearTimeout(timer);
          state = { ...state, playing: false };
        }
      } else {
        history = null;
        autoStatus = null;
        unreadCount = 0;
        unreadSeq = null;
        unreadSeqs = [];
      }
      refresh();
      return;
    }
    if (data?.type === 'AOS_DEBATE_ARCHIVE' && data.payload?.turns) {
      const explicit = Boolean(data.explicit);
      const manualActive = Boolean(!state.archived && (state.previewing || state.pending || state.phase || state.turns));
      if (!explicit && (manualActive || autoDismissed)) return;
      autoDismissed = false;
      update({ ...data.payload, index: 0, playing: explicit ? !reduced() : false });
      return;
    }
    if (data?.type === 'AOS_PERFORMANCE_SYNC') {
      perf = data.summary ?? null;
      refresh();
    }
  });

  document.addEventListener('visibilitychange', () => {
    if (state.playing) update(state);
  });

  return {
    async preview(source, panel, depth) {
      if (state.previewing || state.pending || state.phase || (state.turns && !state.archived)) return;
      update({ previewing: true });
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        window.parent.postMessage((panel ? 'AOS_PANEL_' : 'AOS_DEBATE_') + (source || 'PREVIEW') + (panel ? '_' + depth : ''), location.origin);
        timer = setTimeout(() => update({ unavailable: true }), 2500);
      } catch {
        update({ unavailable: true });
      }
    },
    get state() {
      return state;
    },
    get history() {
      return history;
    },
    get autoStatus() {
      return autoStatus;
    },
    get unreadCount() {
      return unreadCount;
    },
    get unreadSeq() {
      return unreadSeq;
    },
    get unreadSeqs() {
      return unreadSeqs;
    },
    get perf() {
      return perf;
    },
    stop() {
      if (state.playing) update({ ...state, playing: false });
    },
    replay() {
      if (state.turns && !reduced()) update({ ...state, index: 0, playing: true });
    },
    step(delta) {
      if (!state.turns?.length) return;
      const cur = Number.isInteger(state.index) ? state.index : 0;
      const next = Math.max(0, Math.min(state.turns.length - 1, cur + delta));
      update({ ...state, index: next, playing: false });
    },
    loadRun(seq) {
      if (!Number.isSafeInteger(seq) || seq <= 0) return;
      autoDismissed = false;
      window.parent.postMessage('AOS_DEBATE_LOAD:' + seq, location.origin);
    },
    markRead(seq = unreadSeq) {
      if (!Number.isSafeInteger(seq) || seq <= 0) return;
      // ADR 0056: Send explicit acknowledgement and update badges strictly from server response.
      window.parent.postMessage('AOS_DEBATE_MARK_READ:' + seq, location.origin);
    },
    async openHistory() {
      if (document.fullscreenElement) await document.exitFullscreen();
      window.parent.postMessage('AOS_DEBATE_HISTORY_OPEN', location.origin);
    },
    async openPerformance() {
      if (document.fullscreenElement) await document.exitFullscreen();
      window.parent.postMessage('AOS_PERFORMANCE_OPEN', location.origin);
    },
    clear() {
      autoDismissed = true;
      if (!state.archived && state.models && state.source) window.parent.postMessage('AOS_EVIDENCE_CLEAR', location.origin);
      update({});
    },
  };
}

function renderAutoResearchBox(node, container, controller) {
  const auto = controller.autoStatus;
  const hist = controller.history;
  const unreadCount = controller.unreadCount;
  const unreadSeq = controller.unreadSeq;
  const unreadSet = new Set(controller.unreadSeqs ?? []);
  const perf = controller.perf;
  const lp = auto?.liveProgress;
  const key = [
    auto?.status ?? 'none',
    auto?.reason ?? '',
    auto?.cronActive,
    auto?.missingInputs?.join(',') ?? '',
    lp?.step ?? '',
    lp?.role ?? '',
    lp?.updatedAt ?? '',
    auto?.failureDiagnostic ?? '',
    auto?.budget?.used ?? '',
    auto?.budget?.monthUsed ?? '',
    auto?.budget?.minAutoReserve ?? '',
    hist?.runs?.map((r) => r.seq + ':' + r.state + ':' + (r.seen_at ?? '') + ':' + (r.current_step ?? '') + ':' + (r.stage ?? '')).join(',') ?? '',
    unreadCount,
    unreadSeq ?? '',
    perf?.unread ?? '',
    perf?.all?.verified ?? '',
    perf?.all?.hits ?? '',
    controller.state?.seq ?? '',
  ].join('|');
  if (container.dataset.key === key) return;
  container.dataset.key = key;
  container.replaceChildren();

  const head = node('div', 'auto-research-head');
  head.append(node('h4', '', '自動研究 · 每日美股三模型'));
  const pill = node('span', 'auto-pill', auto ? auto.label : '核對排程與預算中…');
  pill.dataset.tone = auto?.tone ?? 'muted';
  head.append(pill);
  if (unreadCount > 0) {
    head.append(node('span', 'auto-unread-badge', '未讀 ' + unreadCount));
  }
  container.append(head);

  const meta = node('dl', 'auto-meta');
  const addMeta = (k, v) => {
    meta.append(node('dt', '', k), node('dd', '', v));
  };
  const cronText = auto?.cronActive === true ? '（已啟用）' : auto?.cronActive === false ? '（已停用）' : '';
  addMeta('自動排程', (auto?.schedule ?? '平日 08:35 臺北（08:35–11:50 每 15 分鐘檢查）') + cronText);
  addMeta('研究模式', auto?.mode ?? '自動三模型 · 兩輪交叉質詢（美股公開證據）');
  addMeta('思考深度', auto?.depth ?? '標準（Gemini 中 ／ GPT 中 ／ Claude 低）');
  if (auto?.missingInputs?.length) {
    addMeta('尚缺輸入', auto.missingInputs.map((c) => missingLabels[c] ?? c).join('、'));
  }
  if (auto?.budget?.minAutoReserve) {
    addMeta('標準預留', formatMicros(auto.budget.minAutoReserve) + '（六次呼叫上限）');
  }
  container.append(meta);

  if (auto?.status === 'RUNNING' && lp) {
    const liveBox = node('div', 'debate-stage');
    liveBox.append(
      node(
        'strong',
        '',
        lp.step && lp.role
          ? '即時進度 · 第 ' + lp.step + '/6 步 · ' + lp.actorName + '（' + lp.memberName + '）'
          : '自動辯論執行中 · 等待伺服器回報第 1 步',
      ),
      node(
        'small',
        '',
        (lp.model ? '模型 ' + lp.model : '尚未指定發言者') +
          (lp.updatedLabel ? ' · 更新 ' + lp.updatedLabel : '') +
          ' · 已開始處理，尚未代表發言完成',
      ),
    );
    container.append(liveBox);
  }

  if (auto?.detail) container.append(node('p', 'auto-detail', auto.detail));

  if (auto?.budget) {
    const b = auto.budget;
    const budgetBox = node('div', 'auto-budget');
    const addBar = (label, used, cap, pct) => {
      const row = node('div', 'budget-row');
      row.append(node('span', '', label), node('strong', '', formatMicros(used) + ' / ' + formatMicros(cap) + '（' + pct + '%）'));
      const bar = node('progress', 'budget-bar');
      bar.max = cap;
      bar.value = Math.min(cap, used);
      bar.setAttribute('aria-label', label);
      budgetBox.append(row, bar);
    };
    addBar('今日預算（' + b.day + '）', b.used, b.daily, b.dailyPct);
    addBar('本月預算', b.monthUsed, b.monthly, b.monthPct);
    container.append(budgetBox);
  }

  const actions = node('div', 'auto-actions');
  if (unreadSeq != null) {
    const readBtn = node('button', 'link', '標記新成果已讀');
    readBtn.type = 'button';
    readBtn.onclick = () => controller.markRead(unreadSeq);
    actions.append(readBtn);
  }
  const histBtn = node('button', 'link', '完整歷史紀錄');
  histBtn.type = 'button';
  histBtn.onclick = () => controller.openHistory();
  actions.append(histBtn);

  const perfBtn = node('button', 'link', perf?.unread ? '研究績效儀表板（' + perf.unread + ' 未讀）' : '研究績效儀表板');
  perfBtn.type = 'button';
  perfBtn.onclick = () => controller.openPerformance();
  actions.append(perfBtn);
  container.append(actions);

  // Compact 1/5/20-day hypothesis verification & performance scorecard summary
  if (perf) {
    const card = node('section', 'debate-scorecard');
    card.append(
      node('strong', '', '第 1、5、20 交易日假說驗證與績效'),
      node('small', '', '昨日美股結算（' + perf.yesterday + '）：' + perf.yesterdaySummary),
    );
    if (perf.all) {
      card.append(
        node(
          'p',
          '',
          '全部命中率 ' +
            perf.all.rate +
            '（' +
            perf.all.cases +
            ' 場 · 已驗證 ' +
            perf.all.verified +
            ' / ' +
            perf.all.total +
            ' 筆 · 平均差 ' +
            (perf.all.mean_pp == null ? '—' : (perf.all.mean_pp > 0 ? '+' : '') + perf.all.mean_pp + ' pp') +
            '）',
        ),
      );
      if (perf.horizons?.length) {
        const grid = node('div', 'horizon-chips');
        for (const h of perf.horizons) {
          grid.append(node('span', 'horizon-chip', '第 ' + h.horizon + ' 日 · ' + h.rate + '（' + h.verified + '/' + h.total + '）'));
        }
        card.append(grid);
      }
    } else {
      card.append(node('p', '', '尚無已登記的美股產業假說。'));
    }
    container.append(card);
  }

  // Recent completed/active debate history quick switcher (uses div, NOT article, so .debate article strictly tracks turns)
  if (hist?.runs?.length) {
    const listWrap = node('details', 'history-switcher');
    listWrap.append(node('summary', '', '近期辯論紀錄 · ' + hist.runs.length + ' 筆'));
    const list = node('div', 'history-list');
    for (const run of hist.runs.slice(0, 6)) {
      const item = node('div', 'history-item');
      if (controller.state?.archived && controller.state.seq === run.seq) item.classList.add('current');
      const info = node('div', 'history-item-meta');
      const isUnread = unreadSet.has(run.seq);
      const tag = debateKindLabel(run.kind) + ' · ' + debateSourceLabel(run.source) + (isUnread ? ' · 未讀' : '');
      const diag = run.state === 'INTERRUPTED' ? formatDebateFailure(run) : '';
      info.append(
        node('b', '', tag),
        node(
          'small',
          '',
          taipeiTime.format(new Date(run.started)) +
            ' 臺北 · ' +
            formatMicros(run.amount) +
            (run.seen_at ? ' · 已讀' : '') +
            (diag ? ' · ' + diag : ''),
        ),
      );
      item.append(info);
      if (run.state === 'DONE') {
        const btn = node('button', 'link', controller.state?.seq === run.seq ? '檢視中' : '載入回放');
        btn.type = 'button';
        btn.disabled = controller.state?.archived && controller.state.seq === run.seq;
        btn.onclick = () => controller.loadRun(run.seq);
        item.append(btn);
        if (isUnread) {
          const ack = node('button', 'link', '標記已讀');
          ack.type = 'button';
          ack.onclick = () => controller.markRead(run.seq);
          item.append(ack);
        }
      } else if (run.current_step && run.current_role) {
        item.append(node('small', 'history-state', '第 ' + run.current_step + '/6 步 · ' + (run.current_model ?? run.current_role)));
      } else {
        const stateText =
          run.state === 'INTERRUPTED'
            ? '中斷'
            : auto?.status === 'UNCONFIRMED' && auto.todayAuto?.seq === run.seq
              ? '未確認'
              : '已預留';
        item.append(node('small', 'history-state', stateText));
      }
      list.append(item);
    }
    listWrap.append(list);
    container.append(listWrap);
  }
}

function researchSummary(node, body, turns, conclusion, source, archived) {
  const { votes, agree, differ, gaps, flags } = auditPanel(turns);
  const summary = node('section', 'panel-research');
  const issues = flags.flatMap((list, i) => list.map((text) => '#' + (i + 1) + ' ' + text));
  summary.append(
    node('strong', '', '研究摘要 · ' + conclusion),
    node('small', '', '末輪 #4–6 · 支持 ' + votes[0] + ' ／ 反對 ' + votes[1] + ' ／ 保留 ' + votes[2]),
    node('p', '', '稽核結論 #6 · ' + turns[5].text.split(/｜檢驗：|｜回應#|｜逐則：/)[0]),
    node('small', '', '模型對命題的意見，因果關係未核實。'),
  );
  function group(label, items, openByDefault = false) {
    const block = node('details');
    block.open = openByDefault;
    block.append(node('summary', '', label + ' · ' + items.length));
    for (const text of items) block.append(node('p', '', text));
    summary.append(block);
  }
  if (agree.length || differ.length) {
    if (agree.length) group('共識（末輪逐則一致）', agree, true);
    if (differ.length) group('分歧（逐則差異）', differ, true);
  }
  if (gaps.length) group('待補證據 · 發言摘錄', gaps, true);
  else summary.append(node('p', '', '待補證據 · 未辨識到明確摘錄'));
  if (source && !archived) {
    const add = node('button', 'link', '轉研究任務');
    add.type = 'button';
    add.onclick = async () => {
      if (document.fullscreenElement) await document.exitFullscreen();
      window.parent.postMessage('AOS_EVIDENCE_OPEN', location.origin);
    };
    summary.append(add);
  }
  if (issues.length) group('稽核待核對', issues, false);
  else summary.append(node('p', '', '稽核 · 未發現明確衝突'));
  summary.append(node('small', '', '依編號、判斷用語與質詢關鍵詞比對，無法涵蓋所有語意。'));
  body.append(summary);
  return flags;
}

export function debatePanel(node, controller) {
  const box = node('section', 'debate');

  // P0 Section A: Automatic research status, schedule, budget, scorecard, history
  const autoBox = node('section', 'auto-research-box');

  // P0 Section C: Manual trigger controls (clearly separated from auto research)
  const manualBox = node('section', 'manual-debate-box');
  const title = node('h3', '', '手動發起 · 三模型辯論');
  const choice = node('select', 'link');
  choice.setAttribute('aria-label', '辯論議題');
  choice.add(new Option('合成範例', ''));
  choice.add(new Option('全則晨報 · 事件影響', 'MORNING'));
  choice.add(new Option('最近收盤 · 法人與匯率', 'CLOSE'));
  choice.add(new Option('台股 · 全天研究 · 晨報與市場對照', 'EVENT'));
  const us = new Option('美股 · 晨報與美國收盤', 'US');
  const cross = new Option('跨市場 · 美國與臺灣', 'CROSS');
  const mode = node('select', 'link');
  mode.setAttribute('aria-label', '辯論模式');
  mode.add(new Option('單模型 · Gemini', 'single'));
  mode.add(new Option('三模型 · 兩輪交叉質詢', 'panel'));
  const depthBox = node('div', 'debate-depth');
  const depth = node('select', 'link');
  depth.setAttribute('aria-label', '思考深度');
  for (const [value, label] of Object.entries(profiles)) depth.add(new Option('思考深度 · ' + label, value));
  depth.add(new Option('思考深度 · 自訂', 'custom'));
  const vendors = ['Gemini', 'GPT', 'Claude'];
  const custom = node('div');
  const selection = vendors.map((name, i) => {
    const select = node('select', 'link');
    select.setAttribute('aria-label', name + ' 思考深度');
    for (const level of Object.keys(limits[i])) select.add(new Option(name + ' · ' + levels[level], level));
    custom.append(select);
    return select;
  });
  const value = () => selection.map((el) => el.value).join('-');
  const hint = node('small');
  depthBox.append(depth, custom, hint);
  depth.onchange = () => {
    custom.hidden = depth.value !== 'custom';
    if (custom.hidden) depth.value.split('-').forEach((v, i) => (selection[i].value = v));
    hint.textContent =
      vendors.map((name, i) => name + ' ' + levels[selection[i].value]).join(' ／ ') +
      '。各 2 次，預覽免費。深度越高，可能耗時更久、費用更高。';
  };
  for (const select of selection) select.onchange = depth.onchange;
  depth.value = 'medium-medium-low';
  depth.onchange();
  mode.onchange = () => {
    const panel = mode.value === 'panel';
    if (panel) {
      choice.add(cross, 0);
      choice.add(us, 0);
      choice.value = 'US';
    } else {
      us.remove();
      cross.remove();
      choice.value = '';
    }
    title.textContent = panel ? '手動發起 · 三模型辯論' : '手動發起 · Gemini 辯論';
    depthBox.hidden = !panel;
  };
  mode.value = 'panel';
  mode.onchange();
  const preview = node('button', 'link', '預覽題目與費用');
  preview.type = 'button';
  preview.onclick = () => controller.preview(choice.value, mode.value === 'panel', value());
  const login = node('a', 'link', '重新登入雲端 HQ');
  login.href = './weekly-hq.html?v=debate-preview';
  login.target = '_top';
  manualBox.append(title, mode, choice, depthBox, preview, login);

  // P1+P2 Result + Playback Stage
  const status = node('div', 'debate-status');
  status.setAttribute('role', 'status');
  const stageBox = node('section', 'debate-stage');
  stageBox.hidden = true;
  const line = node('p', 'debate-line');
  const playbackBar = node('div', 'debate-playback-bar');
  const prevBtn = node('button', 'link', '上一則');
  prevBtn.type = 'button';
  prevBtn.onclick = () => controller.step(-1);
  const play = node('button', 'link');
  play.type = 'button';
  play.onclick = () => (controller.state.playing ? controller.stop() : controller.replay());
  const nextBtn = node('button', 'link', '下一則');
  nextBtn.type = 'button';
  nextBtn.onclick = () => controller.step(1);
  const clear = node('button', 'link', '清除紀錄');
  clear.type = 'button';
  clear.onclick = () => controller.clear();
  playbackBar.append(prevBtn, play, nextBtn, clear);
  const body = node('div');

  box.append(autoBox, status, stageBox, line, playbackBar, body, manualBox);

  let previous, disabled, priorLive, prevAutoKey;
  box.render = (frame) => {
    renderAutoResearchBox(node, autoBox, controller);
    const s = controller.state;
    const busy = Boolean(frame.liveSession || frame.cloudMeeting?.playing || document.getElementById('reduced').checked);
    const autoKey = [
      controller.autoStatus?.status,
      controller.autoStatus?.liveProgress?.step,
      controller.autoStatus?.liveProgress?.role,
      controller.unreadCount,
      controller.unreadSeq,
      controller.perf?.unread,
    ].join('|');
    if (previous === s && disabled === busy && priorLive === Boolean(frame.liveSession) && prevAutoKey === autoKey) return;
    priorLive = Boolean(frame.liveSession);
    previous = s;
    disabled = busy;
    prevAutoKey = autoKey;

    const active = s.pending || s.phase;
    const manualShowing = Boolean(!s.archived && s.turns);
    preview.hidden = Boolean(active || manualShowing);
    preview.disabled = Boolean(frame.liveSession || s.previewing);
    login.hidden = !s.unavailable;
    choice.hidden = preview.hidden;
    choice.disabled = preview.disabled;
    mode.hidden = preview.hidden;
    mode.disabled = preview.disabled;
    for (const select of [depth, ...selection]) select.disabled = preview.disabled;
    depthBox.hidden = mode.hidden || mode.value !== 'panel';
    title.textContent =
      s.panel || s.models || (!s.turns && mode.value === 'panel') ? '手動發起 · 三模型辯論' : '手動發起 · Gemini 辯論';

    playbackBar.hidden = !s.turns;
    play.hidden = !s.turns || busy;
    prevBtn.hidden = !s.turns;
    nextBtn.hidden = !s.turns;
    clear.hidden = !s.turns;
    const curIdx = Number.isInteger(s.index) ? s.index : 0;
    prevBtn.disabled = curIdx <= 0;
    nextBtn.disabled = !s.turns || curIdx >= s.turns.length - 1;
    play.textContent = s.playing ? '停止回放' : '重新播放';

    const speaker = s.turns ? speakerPlaybackInfo(s) : null;
    const turn = s.playing && s.turns?.[s.index];
    line.hidden = !turn;
    line.textContent = turn ? turn.text.split('｜逐則：')[0] : '';

    if (speaker) {
      stageBox.hidden = false;
      stageBox.replaceChildren();
      const tag = node(
        'strong',
        '',
        (s.playing ? '會議室發言中 · ' : '檢視發言 · ') +
          '#' +
          speaker.turnNumber +
          '/' +
          speaker.total +
          '（第 ' +
          speaker.round +
          ' 輪）· ' +
          speaker.actorName +
          '（' +
          speaker.memberName +
          '）',
      );
      const sub = node(
        'small',
        '',
        '模型 ' +
          speaker.model +
          (speaker.effort ? ' · 思考 ' + speaker.effort : '') +
          ' · 立場 ' +
          speaker.stance +
          (speaker.replyTo.length ? ' · 交叉質詢 #' + speaker.replyTo.join('、#') : ' · 首輪開場'),
      );
      stageBox.append(tag, sub);
      if (speaker.challenge) stageBox.append(node('p', 'panel-challenge', speaker.challenge));
    } else {
      stageBox.hidden = true;
      stageBox.replaceChildren();
    }

    const originPrefix = s.archived ? (s.kind === 'AUTO' ? '自動研究成果 · ' : debateKindLabel(s.kind) + '紀錄 · ') : '';
    const liveStepText = frame.generating?.autoRunning
      ? frame.generating.step && frame.generating.phase
        ? '自動研究執行中 · 第 ' +
          frame.generating.step +
          '/6 步 · ' +
          (names[frame.generating.phase] ?? frame.generating.phase) +
          (frame.generating.model ? '（' + frame.generating.model + '）' : '')
        : '自動研究執行中（已預留額度），三位成員已進入主管會議室等待第 1 步回報。'
      : '';
    status.textContent = s.changed
      ? '公開資料或預算已變更或無法核對，請重新預覽。未呼叫模型。'
      : s.budget
        ? s.budget
        : s.failed
          ? '未取得完整結果。' + (s.diagnostic || '') + '可能已計費，未自動重送。'
          : s.pending
            ? '已確認 · 等待模型回應'
            : s.phase
              ? '生成中 · ' + s.seq + '/' + s.total + ' · ' + names[s.phase]
              : turn
                ? '回放 · ' + (s.index + 1) + '/' + s.turns.length + ' · ' + names[turn.role]
                : s.turns
                  ? originPrefix + '已完成 · 估算 ' + s.cost
                  : s.previewing
                    ? '正在開啟免費預覽…'
                    : s.unavailable
                      ? '未能開啟預覽，請重試或重新登入雲端 HQ。尚未送出付費請求。'
                      : s.busy
                        ? '請先完成目前的操作，再預覽辯論。'
                        : liveStepText
                          ? liveStepText
                          : controller.autoStatus?.status === 'UNCONFIRMED'
                            ? '自動研究結果未確認：已停止發言動畫，不會自動重送付費請求。'
                            : frame.liveSession
                              ? '研究執行中，結束後即可預覽。'
                              : '收盤前可用最近行情。預覽列出各資料日期，無即時報價。確認後才呼叫模型，不傳持倉。';

    const renderId = s.turns ? [s.archived ? 'a' : 'm', s.seq ?? '', s.case_sha256 ?? '', s.topic?.question ?? '', s.turns.length].join('|') : '';
    if (body.dataset.ready === renderId && s.turns) {
      for (const [i, row] of body.querySelectorAll('article').entries()) {
        row.classList.toggle('speaking', (s.playing || s.archived) && i === curIdx);
      }
    } else if (s.turns) {
      body.replaceChildren();
      body.dataset.ready = renderId;

      if (s.archived) {
        const banner = node('div', 'archive-origin-banner');
        banner.append(
          node('strong', '', s.kind === 'AUTO' ? '自動研究最新成果（已自動載入）' : debateKindLabel(s.kind) + '歷史成果'),
          node(
            'small',
            '',
            (s.started ? taipeiTime.format(new Date(s.started)) + ' 臺北 · ' : '') +
              (profiles[s.depth] ?? s.depth ?? s.model ?? '') +
              ' · 回放不觸發付費呼叫',
          ),
        );
        body.append(banner);
      }

      const positions = new Set(s.turns.slice(-3).map((t) => t.stance));
      const conclusion =
        positions.size === 1 && !positions.has('OPEN')
          ? '一致' + stances[[...positions][0]]
          : positions.has('FOR') && positions.has('AGAINST')
            ? '仍有分歧'
            : '尚無定論';

      body.append(
        node('p', 'debate-question', s.topic.question),
        node('p', '', (s.models ? '待驗證命題 · ' : '') + s.topic.proposition),
      );

      // P1 Priority 1: Research summary, consensus, divergence, evidence gaps
      const flags = s.models ? researchSummary(node, body, s.turns, conclusion, s.source, Boolean(s.archived)) : [];

      // P1 Priority 2: 1 / 5 / 20 trading-day hypothesis tracking & performance link
      if (s.market) {
        const m = s.market,
          plans = s.turns[3]?.forecasts ?? [];
        const tracking = node('section', 'panel-research');
        const labels = {
          NO_BASE: '缺少產業 ETF 基準，未登記',
          SAVED: '已自動登記 ' + plans.length * 3 + ' 筆',
          NONE: '未提出可量化方向，未登記',
          CLOSED: '登記時窗已關閉或交易日不足，未登記',
          UNKNOWN: '登記未核實，請先查看證據任務，勿重跑辯論',
        };
        tracking.append(
          node('strong', '', '歷史歸因 · 美股收盤 ' + m.day),
          node(
            'small',
            '',
            '截止 ' +
              m.cutoff +
              ' · ' +
              (m.late.length ? m.late.join('、') + ' 依發布時間排除，系統標記為時間不符' : '無收盤後發布的新聞') +
              '。時序相符不足以證明因果。',
          ),
          node('strong', '', '未來假說 · ' + (labels[s.registration] ?? '—')),
        );
        for (const p of plans) tracking.append(node('p', '', '#4 · ' + p.news + ' · ' + p.sector + (p.direction === 'UP' ? ' 跑贏 ' : ' 跑輸 ') + 'SPX'));
        if (plans.length) tracking.append(node('small', '', '第 1、5、20 交易日 · 未還原價格報酬差，持平不支持假說。'));
        if (s.registration === 'SAVED' && m.horizons) tracking.append(node('p', '', Object.values(m.horizons).join(' ／ ')));
        const trackActions = node('div', 'auto-actions');
        const historyBtn = node('button', 'link', '查看本場驗證任務');
        historyBtn.type = 'button';
        historyBtn.onclick = async () => {
          if (document.fullscreenElement) await document.exitFullscreen();
          window.parent.postMessage(
            s.archived && s.case_sha256 ? 'AOS_FORECAST_OPEN:' + s.case_sha256 : 'AOS_FORECAST_OPEN',
            location.origin,
          );
        };
        if (plans.length && s.registration !== 'CLOSED') trackActions.append(historyBtn);
        const scoreBtn = node('button', 'link', '研究績效儀表板');
        scoreBtn.type = 'button';
        scoreBtn.onclick = () => controller.openPerformance();
        trackActions.append(scoreBtn);
        tracking.append(trackActions);
        body.append(tracking);
      }

      // P1 Priority 3: Evidence list with explicit observation date & source
      const evidence = node('details', 'evidence-details');
      const evidenceEntries = Object.entries(s.topic.evidence);
      evidence.append(
        node('summary', '', (s.source || s.sourceCode ? '公開證據（含日期與來源）' : '合成證據') + ' · ' + evidenceEntries.length),
      );
      for (const [id, text] of evidenceEntries) {
        const meta = parseEvidenceMeta(id, text, s.sourceCode ?? s.source ?? '', s.market?.late ?? []);
        const item = node('div', 'evidence-item');
        const metaLine = node(
          'small',
          'evidence-meta',
          meta.id + ' · 來源：' + meta.source + ' · 日期：' + meta.date + (meta.isLate ? '（收盤後排除）' : ''),
        );
        item.append(metaLine, node('p', '', meta.title + (meta.summary ? '｜' + meta.summary : '')));
        evidence.append(item);
      }
      body.append(evidence);

      if (!s.models) {
        body.append(node('strong', '', '末輪立場 · ' + conclusion), node('small', '', '模型意見，未核實因果關係。'));
      }

      // P1+P2 Priority 4: Ordered debate turns with speaker, model, and cross-examination
      for (const [i, t] of s.turns.entries()) {
        const row = node('article', (s.playing || s.archived) && i === curIdx ? 'speaking' : '');
        const [speech, review] = t.text.split('｜逐則：');
        const [first, ...replies] = s.models ? speech.split('｜回應#') : [speech];
        const [bodyText, challenge] = s.models ? first.split('｜檢驗：') : [first];
        row.append(
          node('b', '', '#' + (i + 1) + ' ' + names[t.role] + ' · ' + stances[t.stance]),
          ...(s.models
            ? [node('small', '', '第 ' + (Math.floor(i / 3) + 1) + ' 輪 · ' + s.models[i % 3] + ' · 思考 ' + levels[s.depth.split('-')[i % 3]])]
            : []),
          node('p', '', (t.future ? '歷史觀測與歸因 · ' : '') + bodyText),
          ...(t.future ? [node('p', '', '未來假說 · ' + t.future)] : []),
          ...(challenge ? [node('p', 'panel-challenge', challenge)] : []),
          ...replies.map((v) => node('p', '', '回應 #' + v)),
          node('small', '', (t.reply_to.length ? '回應 ' + t.reply_to.join('、') + ' · ' : '') + '引用 ' + (t.refs.join('、') || '無')),
        );
        for (const issue of flags[i] ?? []) row.append(node('p', 'panel-issue', '待核對 · ' + issue));
        if (review) {
          const list = node('details');
          list.append(node('summary', '', s.market ? '歷史收盤逐則判斷' : '逐則判斷與理由'));
          for (const item of review.split('；')) {
            const [id, reason] = item.split(' ');
            list.append(node('p', '', id + ' · ' + reason + '｜' + s.topic.evidence[id].split('｜')[0]));
          }
          row.append(list);
        }
        body.append(row);
      }
    } else {
      body.replaceChildren();
      delete body.dataset.ready;
    }
  };
  return box;
}
