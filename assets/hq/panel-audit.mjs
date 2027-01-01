const terms = ['資金輪動','盤中','時序','新聞發布','外資期貨','匯率','共同因素','替代解釋','成交量','利率','流動性'];
const evidenceId = /(?<![A-Za-z0-9_])(?:N\d+|TWSE|TPEX|USA|[ABC])(?![A-Za-z0-9_])/g;

function inspect(turn) {
  const [speech, review] = turn.text.split('｜逐則：');
  const [body,...answers] = speech.split('｜回應#');
  const parts = [body,...answers.map(v=>v.slice(2))];
  const decisions = new Map(review?.split('；').map(v=>v.split(' ')));
  const flags = new Set();
  const mentioned = new Set((speech.match(evidenceId) ?? []).filter(id=>!review || !/^[ABC]$/.test(id)));
  for (const [id,decision] of decisions) {
    if (decision.startsWith('採用') && !mentioned.has(id) && !turn.refs.includes(id)) flags.add(id + ' 逐則採用，未引用。');
  }
  for (const id of mentioned) {
    if (!turn.refs.includes(id)) flags.add(id + ' 在發言中提及，未引用。');
  }
  const gaps = [];
  for (const part of parts) {
    for (const sentence of part.match(/[^。！？!?；]+[。！？!?；]?/g) ?? []) {
      if (/[？?]$/.test(sentence) && !/需哪些|尚缺|還缺/.test(sentence)) continue;
      if (/(?:還缺|需哪些|缺產業|需產業|待驗證|曝險未知|需補|須補|尚缺|仍缺|缺乏|待補|需取得|缺少|仍需|需要|需外資|亦缺|有待核對)/.test(sentence) &&
          !/(?:無需|不需|不再|未必需|並不缺)/.test(sentence)) gaps.push(sentence.trim());
      for (const [,group,claim] of sentence.matchAll(/(N\d+(?:\s*[、與及和]\s*N\d+)*)\s*(?:仍|均|皆|僅|維持|為|屬|採用|，)*\s*(間接傳導|直接影響|排除|保留)/g)) {
        for (const id of group.match(/N\d+/g)) {
          const decision = decisions.get(id);
          if (decision && !decision.includes(claim)) flags.add(id + ' 發言提到「' + claim + '」，逐則標為「' + decision + '」，請核對。');
        }
      }
    }
  }
  return { decisions, flags:[...flags], gaps, question:answers[0]?.slice(2) };
}

export function auditPanel(turns) {
  const rows = turns.map(inspect);
  const last = rows.slice(-3);
  const votes = ['FOR','AGAINST','OPEN'].map(v=>turns.slice(-3).filter(t=>t.stance===v).length);
  const agree = [], differ = [];
  for (const id of last[0].decisions.keys()) {
    const values = last.map(r=>r.decisions.get(id));
    if (new Set(values).size === 1) agree.push(id + ' · ' + values[0]);
    else differ.push(id + ' · ' + values.map((v,i)=>'#' + (i+4) + ' ' + v).join(' ／ '));
  }
  const first = rows[1].question, second = rows[4].question;
  if (first && second) {
    const shared = terms.filter(t=>first.includes(t) && second.includes(t));
    if (first === second) rows[4].flags.push('質詢與 #2 完全相同。');
    else if (shared.length >= 2) rows[4].flags.push('與 #2 重提「' + shared.join('、') + '」，請核對有無新證據。');
  }
  const gaps = new Map();
  rows.forEach((row,i)=>{
    for (const gap of row.gaps) {
      if (!gaps.has(gap)) gaps.set(gap,new Set());
      gaps.get(gap).add('#' + (i+1));
    }
  });
  return { votes, agree, differ, flags:rows.map(r=>r.flags),
    gaps:[...gaps].map(([gap,ids])=>[...ids].join('、') + ' ' + gap) };
}
