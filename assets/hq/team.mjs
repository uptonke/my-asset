import { staff } from './office.mjs';
import { conclusions, states } from './research.mjs';

const roles = [
  {
    role: '投資長', actor: 'CIO', label: 'CIO 投資長', kind: 'PORTFOLIO_REPORT',
    focus: '持倉配置與幣別曝險',
    report: '核對估值日與行情截止日，整理最大持倉及各幣別市值占比。配置分母為持倉市值，不含現金。',
  },
  {
    role: '風險長', actor: 'CRO', label: 'CRO 風控長', kind: 'CONCENTRATION_REVIEW',
    focus: '集中度與單一持倉敏感度',
    report: '檢視前三大持倉及等權持倉檔數，試算單一標的下跌 1% 的市值影響。情境試算不代表發生機率。',
  },
  {
    role: '統計稽核員', actor: 'AUDITOR', label: '研究稽核', kind: 'EVIDENCE_REVIEW',
    focus: '獨立重算與證據複核',
    report: '逐檔重算持倉市值、幣別合計、集中度與單一標的敏感度。重算不一致時，執行端停止輸出報告。',
  },
];

export const team = roles.map(role => ({ ...role, member: staff.find(a => a.role === role.role) }));

export function researchHistory(previous, next) {
  if (!next.run_id) return [];
  const sameRun = previous?.stream === next.stream && previous.run_id === next.run_id;
  const history = sameRun ? previous.history : [];
  if (history.at(-1)?.phase === next.phase) return history;
  return [...history, { phase: next.phase, at: next.changed_at }];
}

export function teamLinks(node, open) {
  const group = node('section', 'research-team');
  group.append(node('h3', '', '私人研究團隊'), node('p', 'dept-status'));
  for (const { member, label, focus, actor } of team) {
    const button = node('button', 'row');
    const text = node('span', 'row-info');
    text.append(node('b', '', label + ' · ' + member.name), node('small', '', focus));
    const status = node('small', 'dept-member');
    status.dataset.member = member.id;
    status.dataset.actor = actor;
    text.append(status);
    button.append(text, '›');
    button.onclick = () => open({ kind: 'agent', id: member.id });
    group.append(button);
  }
  return group;
}

export function memberResearch(node, role, session, open, connected = false) {
  const section = node('section', 'member-research');
  section.dataset.actor = role.actor;
  const cloudBox = node('div', 'member-cloud-research');
  cloudBox.hidden = true;
  const grants = node('button', 'private-entry', '核對私人授權與分析持倉');
  grants.onclick = () => open({ kind: 'grants', role });
  const localBody = node('div', 'member-local-body');
  localBody.append(node('p', 'dept-status'), node('p', '', '需三位成員的「持倉 · 個人研究」授權。私人報告只顯示於本機終端機。'), grants);
  const localDetails = node('details', 'local-fallback member-local-details');
  localDetails.append(node('summary', '', '本機持有人服務（選用）'));
  localDetails.hidden = true;
  section.append(
    node('h3', '', '私人研究 · ' + role.label),
    cloudBox,
    node('strong', '', role.focus),
    node('p', '', role.report),
    localBody,
    localDetails,
  );
  const sim = node('div');
  sim.dataset.source = 'sim';
  const history = session.busy ? [] : session.history.filter(v => v.assignment.task_kind === role.kind);
  const latest = history.find(v => v.result);
  const pending = history.filter(v => v.status === 'AWAITING_REVIEW').length;
  const link = node('button', 'offline-open', '查看此成員的模擬研究');
  link.onclick = () => open({ kind: 'research', role });
  if (connected) {
    section.append(link);
    return section;
  }
  sim.append(node('h3', '', '離線模擬 · ' + history.length + ' 筆 · 待審 ' + pending + ' 筆'));
  if (latest) {
    sim.append(node('strong', '', conclusions[latest.result.conclusion]),
      node('small', '', '最近模擬成果 · ' + states[latest.status] + ' · 資料日 ' + latest.evidence.market_date));
  } else {
    sim.append(node('p', '', session.busy ? '資料查驗中，請稍後開啟模擬研究。' : session.invalid ? '資料不可驗證' : '目前沒有已查驗的模擬成果。'));
  }
  sim.append(link);
  section.append(sim);
  return section;
}
