import { monitorId } from './monitor.mjs';

export const eventLabels = {
  RUN_STARTED: '開始執行',
  SOURCE_CHECKED: '查核來源',
  RUN_COMPLETED: '簡報完成',
  RUN_FAILED: '執行失敗',
};

export function reportView(monitor, task) {
  const { run, pin } = monitor;
  if (run?.status !== 'COMPLETED' || !run.brief || task.runId !== run.runId) return null;
  const replay = !monitor.live && monitor.label === '紀錄回放' && task.source === 'stale';
  if (!(monitor.live && task.source === 'live') && !replay) return null;
  return {
    source: task.source,
    outcome: task.stage,
    runId: run.runId,
    marketDate: run.marketDate,
    brief: run.brief,
    timeline: run.timeline,
    pin,
  };
}

export function reportReader(node, open) {
  const article = node('article', 'research-reader');
  const body = node('div');
  const connect = node('button', 'link', '查看監控與回放');
  connect.onclick = () => open({ kind: 'agent', id: monitorId });
  article.append(body, connect, node('p', 'private-note', '私人持倉研究報告只在執行分析的本機終端機顯示。'));
  let key;
  function update(monitor, task) {
    const report = reportView(monitor, task);
    const next = report ? report.source + report.pin : task.label + task.stage;
    if (key === next) return;
    key = next;
    article.dataset.source = task.source;
    body.replaceChildren();
    if (!report) {
      const message = task.runId ? task.stage + ' · 本次執行尚無已驗證簡報。' :
        '請連接本機監控，或開啟執行端匯出的 hq.json 回放紀錄。';
      body.append(node('strong', '', task.label), node('p', '', message));
      return;
    }
    const tag = report.source === 'live' ? '本機監控 · 最近成果' : '紀錄回放 · 歷史成果';
    body.append(node('strong', 'report-source', tag), node('h3', '', '臺股公開市場監控簡報'),
      node('p', 'report-stamp', '市場日期 ' + report.marketDate + ' · ' + report.outcome));
    const paragraphs = report.brief.trim().split('\n\n');
    const standard = paragraphs.length === 6 && paragraphs[0] === '# 臺股公開市場監控簡報' &&
      paragraphs[1] === '市場日期（Asia/Taipei）：' + report.marketDate &&
      paragraphs[3].startsWith('來源：') && paragraphs[4].startsWith('run_id：') &&
      paragraphs[5].startsWith('response_sha256：');
    const finding = node('p', 'report-body');
    const emphasis = standard && paragraphs[2].match(/^([^*]*)\*\*([^*]+)\*\*([^*]*)$/);
    if (emphasis) finding.append(emphasis[1], node('strong', '', emphasis[2]), emphasis[3]);
    else finding.textContent = standard ? paragraphs[2] : report.brief;
    body.append(finding);
    const evidence = node('details', 'report-evidence');
    const events = node('ol');
    for (const event of report.timeline) {
      const item = node('li');
      item.append(node('b', '', eventLabels[event.type]), node('time', '', event.at.slice(0, 19).replace('T', ' ') + ' UTC'));
      events.append(item);
    }
    evidence.append(node('summary', '', '檢視證據 · ' + report.timeline.length + ' 筆事件'), events,
      node('h3', '', '執行識別碼'), node('code', '', report.runId),
      node('h3', '', '事件紀錄 SHA-256'), node('code', '', report.pin));
    if (standard) evidence.append(node('h3', '', '來源與回應摘要'), node('p', '', paragraphs[3]), node('code', '', paragraphs[5]));
    body.append(evidence);
    if (standard) {
      const original = node('details');
      original.append(node('summary', '', '查看簡報原文'), node('pre', '', report.brief));
      body.append(original);
    }
  }
  function clear() {
    key = undefined;
    body.replaceChildren();
  }
  return { article, update, clear };
}

export function reviewHistory(agents) {
  return agents.flatMap(a => a.monitor ? [] : a.recent.filter(e => e.kind === 'approve' || e.kind === 'return'))
    .sort((a, b) => b.at - a.at || b.serial - a.serial);
}
