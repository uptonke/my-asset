import { profiles, levels, limits } from './panel-depth.mjs';
import { auditPanel } from './panel-audit.mjs?v=075';

const names = { CIO:'CIO 投資長', CRO:'CRO 風控長', AUDITOR:'研究稽核' };
const stances = { FOR:'支持', AGAINST:'反對', OPEN:'保留' };

export function debateController(refresh, reduced) {
  let state = {}, timer;
  function update(next) {
    clearTimeout(timer);
    state = next;
    refresh();
    if (state.playing && !document.hidden) {
      timer = setTimeout(() => {
        const index = state.index + 1;
        update(index < state.turns.length ? { ...state, index } : { ...state, playing:false });
      }, 3800);
    }
  }
  window.addEventListener('message', event => {
    if (event.origin !== location.origin || event.source !== window.parent || event.data?.type !== 'AOS_DEBATE') return;
    const data = event.data;
    if (data.turns) update({ ...data, index:0, playing:!reduced() });
    else update(data);
  });
  document.addEventListener('visibilitychange', () => {
    if (state.playing) update(state);
  });
  return {
    async preview(source,panel,depth) {
      if (state.previewing || state.pending || state.phase || state.turns) return;
      update({ previewing:true });
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        window.parent.postMessage((panel ? 'AOS_PANEL_' : 'AOS_DEBATE_') + (source || 'PREVIEW') + (panel ? '_' + depth : ''), location.origin);
        timer = setTimeout(() => update({ unavailable:true }), 2500);
      } catch {
        update({ unavailable:true });
      }
    },
    get state() { return state; },
    stop() { if (state.playing) update({ ...state, playing:false }); },
    replay() { if (state.turns && !reduced()) update({ ...state, index:0, playing:true }); },
    clear() {
      if (state.models && state.source) window.parent.postMessage('AOS_EVIDENCE_CLEAR',location.origin);
      update({});
    },
  };
}

function researchSummary(node, body, turns, conclusion, source) {
  const { votes, agree, differ, gaps, flags } = auditPanel(turns);
  const summary = node('section','panel-research');
  const issues = flags.flatMap((list,i)=>list.map(text=>'#' + (i+1) + ' ' + text));
  summary.append(node('strong','','研究摘要 · ' + conclusion),
    node('small','','末輪 #4–6 · 支持 ' + votes[0] + ' ／ 反對 ' + votes[1] + ' ／ 保留 ' + votes[2]),
    node('p','','稽核結論 #6 · ' + turns[5].text.split(/｜檢驗：|｜回應#|｜逐則：/)[0]),
    node('small','','模型對命題的意見，因果關係未核實。'));
  function group(label,items) {
    const block = node('details');
    block.append(node('summary','',label + ' · ' + items.length));
    for (const text of items) block.append(node('p','',text));
    summary.append(block);
  }
  if (agree.length || differ.length) {
    if (agree.length) group('末輪逐則一致',agree);
    if (differ.length) group('逐則分歧',differ);
  }
  if (gaps.length) group('待補證據 · 發言摘錄',gaps);
  else summary.append(node('p','','待補證據 · 未辨識到明確摘錄'));
  if (source) {
    const add = node('button','link','轉研究任務');
    add.onclick = async () => {
      if (document.fullscreenElement) await document.exitFullscreen();
      window.parent.postMessage('AOS_EVIDENCE_OPEN',location.origin);
    };
    summary.append(add);
  }
  if (issues.length) group('稽核待核對',issues);
  else summary.append(node('p','','稽核 · 未發現明確衝突'));
  summary.append(node('small','','依編號、判斷用語與質詢關鍵詞比對，無法涵蓋所有語意。'));
  body.append(summary);
  return flags;
}

export function debatePanel(node, controller) {
  const box = node('section', 'debate');
  const title = node('h3', '', 'Gemini 辯論');
  const status = node('div', 'debate-status');
  status.setAttribute('role', 'status');
  const line = node('p', 'debate-line');
  const preview = node('button', 'link', '預覽題目與費用');
  const choice = node('select', 'link');
  choice.setAttribute('aria-label', '辯論議題');
  choice.add(new Option('合成範例', ''));
  choice.add(new Option('全則晨報 · 事件影響', 'MORNING'));
  choice.add(new Option('最近收盤 · 法人與匯率', 'CLOSE'));
  choice.add(new Option('台股 · 全天研究 · 晨報與市場對照', 'EVENT'));
  const us = new Option('美股 · 晨報與美國收盤','US');
  const cross = new Option('跨市場 · 美國與臺灣','CROSS');
  const mode = node('select','link');
  mode.setAttribute('aria-label','辯論模式');
  mode.add(new Option('單模型 · Gemini','single'));
  mode.add(new Option('三模型 · 兩輪交叉質詢','panel'));
  const depthBox = node('div','debate-depth');
  const depth = node('select','link');
  depth.setAttribute('aria-label','思考深度');
  for (const [value,label] of Object.entries(profiles)) depth.add(new Option('思考深度 · ' + label,value));
  depth.add(new Option('思考深度 · 自訂','custom'));
  const vendors = ['Gemini','GPT','Claude'];
  const custom = node('div');
  const selection = vendors.map((name,i)=>{
    const select = node('select','link');
    select.setAttribute('aria-label',name + ' 思考深度');
    for (const level of Object.keys(limits[i])) select.add(new Option(name + ' · ' + levels[level],level));
    custom.append(select);
    return select;
  });
  const value = () => selection.map(el=>el.value).join('-');
  const hint = node('small');
  depthBox.append(depth,custom,hint);
  depth.onchange = () => {
    custom.hidden = depth.value !== 'custom';
    if (custom.hidden) depth.value.split('-').forEach((v,i)=>selection[i].value = v);
    hint.textContent = vendors.map((name,i)=>name + ' ' + levels[selection[i].value]).join(' ／ ') +
      '。各 2 次，預覽免費。深度越高，可能耗時更久、費用更高。';
  };
  for (const select of selection) select.onchange = depth.onchange;
  depth.value='medium-medium-low';
  depth.onchange();
  mode.onchange = () => {
    const panel = mode.value === 'panel';
    if (panel) {
      choice.add(cross,0);
      choice.add(us,0);
      choice.value = 'US';
    } else {
      us.remove();
      cross.remove();
      choice.value = '';
    }
    title.textContent = panel ? '三模型辯論' : 'Gemini 辯論';
    depthBox.hidden = !panel;
  };
  mode.value = 'panel';
  mode.onchange();
  preview.onclick = () => controller.preview(choice.value,mode.value === 'panel',value());
  const login = node('a', 'link', '重新登入雲端 HQ');
  login.href = './weekly-hq.html?v=debate-preview';
  login.target = '_top';
  const body = node('div');
  const play = node('button', 'link');
  play.onclick = () => controller.state.playing ? controller.stop() : controller.replay();
  const clear = node('button', 'link', '清除紀錄');
  clear.onclick = () => controller.clear();
  box.append(title, mode, choice, depthBox, status, line, preview, login, play, clear, body);
  let previous, disabled, priorLive;
  box.render = frame => {
    const s = controller.state;
    const busy = Boolean(frame.liveSession || frame.cloudMeeting?.playing || document.getElementById('reduced').checked);
    if (previous === s && disabled === busy && priorLive === Boolean(frame.liveSession)) return;
    priorLive = Boolean(frame.liveSession);
    previous = s;
    disabled = busy;
    const active = s.pending || s.phase;
    preview.hidden = Boolean(active || s.turns);
    preview.disabled = Boolean(frame.liveSession || s.previewing);
    login.hidden = !s.unavailable;
    choice.hidden = preview.hidden;
    choice.disabled = preview.disabled;
    mode.hidden = preview.hidden;
    mode.disabled = preview.disabled;
    for (const select of [depth,...selection]) select.disabled = preview.disabled;
    depthBox.hidden = mode.hidden || mode.value !== 'panel';
    title.textContent = s.panel || s.models || (!s.turns && mode.value === 'panel') ? '三模型辯論' : 'Gemini 辯論';
    play.hidden = !s.turns || busy;
    clear.hidden = !s.turns;
    play.textContent = s.playing ? '停止回放' : '重新播放';
    const turn = s.playing && s.turns[s.index];
    line.hidden = !turn;
    line.textContent = turn ? turn.text.split('｜逐則：')[0] : '';
    status.textContent = s.changed ? '公開資料或預算已變更或無法核對，請重新預覽。未呼叫模型。' :
      s.budget ? s.budget :
      s.failed ? '未取得完整結果。' + (s.diagnostic || '') + '可能已計費，未自動重送。' :
      s.pending ? '已確認 · 等待模型回應' :
      s.phase ? '生成中 · ' + s.seq + '/' + s.total + ' · ' + names[s.phase] :
      turn ? '回放 · ' + (s.index+1) + '/' + s.turns.length + ' · ' + names[turn.role] :
      s.turns ? '已完成 · 估算 ' + s.cost :
      s.previewing ? '正在開啟免費預覽…' :
      s.unavailable ? '未能開啟預覽，請重試或重新登入雲端 HQ。尚未送出付費請求。' :
      s.busy ? '請先完成目前的操作，再預覽辯論。' :
      frame.liveSession ? '研究執行中，結束後即可預覽。' :
      '收盤前可用最近行情。預覽列出各資料日期，無即時報價。確認後才呼叫模型，不傳持倉。';
    if (body.dataset.ready === 'yes' && s.turns) {
      for (const [i, row] of body.querySelectorAll('article').entries()) row.classList.toggle('speaking', s.playing && i === s.index);
    } else if (s.turns) {
      body.dataset.ready = 'yes';
      const evidence = node('details');
      evidence.append(node('summary', '', s.source ? '公開證據' : '合成證據'));
      for (const [id, text] of Object.entries(s.topic.evidence)) evidence.append(node('p', '', id + ' · ' + text));
      const positions = new Set(s.turns.slice(-3).map(t => t.stance));
      const conclusion = positions.size === 1 && !positions.has('OPEN') ? '一致' + stances[[...positions][0]] :
        positions.has('FOR') && positions.has('AGAINST') ? '仍有分歧' : '尚無定論';
      body.append(node('p', '', s.topic.question), node('p', '', (s.models ? '待驗證命題 · ' : '') + s.topic.proposition));
      const flags = s.models ? researchSummary(node,body,s.turns,conclusion,s.source) : [];
      if (s.market) {
        const m=s.market, plans=s.turns[3].forecasts;
        const tracking=node('section','panel-research');
        const labels={NO_BASE:'缺少產業 ETF 基準，未登記',SAVED:'已自動登記 '+plans.length*3+' 筆',NONE:'未提出可量化方向，未登記',
          CLOSED:'登記時窗已關閉或交易日不足，未登記',UNKNOWN:'登記未核實，請先查看證據任務，勿重跑辯論'};
        tracking.append(node('strong','','歷史歸因 · 美股收盤 '+m.day),
          node('small','','截止 '+m.cutoff+' · '+(m.late.length?m.late.join('、')+' 依發布時間排除，系統標記為時間不符':'無收盤後發布的新聞')+'。時序相符不足以證明因果。'),
          node('strong','','未來假說 · '+labels[s.registration]));
        for (const p of plans) tracking.append(node('p','','#4 · '+p.news+' · '+p.sector+(p.direction==='UP'?' 跑贏 ':' 跑輸 ')+'SPX'));
        if (plans.length) tracking.append(node('small','','第 1、5、20 交易日 · 未還原價格報酬差，持平不支持假說。'));
        if (s.registration==='SAVED') tracking.append(node('p','',Object.values(m.horizons).join(' ／ ')));
        const history=node('button','link','查看本場驗證任務');
        history.onclick=async ()=>{
          if (document.fullscreenElement) await document.exitFullscreen();
          window.parent.postMessage('AOS_FORECAST_OPEN',location.origin);
        };
        if (plans.length && s.registration!=='CLOSED') tracking.append(history);
        body.append(tracking);
      }
      body.append(evidence);
      if (!s.models) body.append(node('strong', '', '末輪立場 · ' + conclusion),
        node('small', '', '模型意見，未核實因果關係。'));
      for (const [i, t] of s.turns.entries()) {
        const row = node('article', s.playing && i === s.index ? 'speaking' : '');
        const [speech, review] = t.text.split('｜逐則：');
        const [first,...replies] = s.models ? speech.split('｜回應#') : [speech];
        const [bodyText,challenge] = s.models ? first.split('｜檢驗：') : [first];
        row.append(node('b', '', '#' + (i+1) + ' ' + names[t.role] + ' · ' + stances[t.stance]),
          ...(s.models ? [node('small','', '第 ' + (Math.floor(i/3)+1) + ' 輪 · ' + s.models[i%3] + ' · 思考 ' + levels[s.depth.split('-')[i%3]])] : []),
          node('p','',(t.future?'歷史觀測與歸因 · ':'')+bodyText),
          ...(t.future ? [node('p','','未來假說 · '+t.future)] : []),
          ...(challenge ? [node('p','panel-challenge',challenge)] : []),
          ...replies.map(v=>node('p','','回應 #' + v)), node('small', '', (t.reply_to.length ? '回應 ' + t.reply_to.join('、') + ' · ' : '') +
            '引用 ' + (t.refs.join('、') || '無')));
        for (const issue of flags[i] ?? []) row.append(node('p','panel-issue','待核對 · ' + issue));
        if (review) {
          const list = node('details');
          list.append(node('summary', '', s.market?'歷史收盤逐則判斷':'逐則判斷與理由'));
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
