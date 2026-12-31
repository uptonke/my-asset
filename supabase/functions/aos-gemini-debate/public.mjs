import { boundedText, strictJSON } from '../aos-gemini-planner-v110b/planner.mjs';

export const taipeiDay = ms => new Date(ms + 28800000).toISOString().slice(0,10);

export async function publicTopic(source, env, req, fetcher) {
  const day = taipeiDay(Date.now());
  async function read(name) {
    const response = await fetcher(env('SUPABASE_URL') + '/rest/v1/rpc/' + name, {
      method:'POST', redirect:'error', signal:AbortSignal.timeout(5000), body:'{}',
      headers:{ apikey:env('SUPABASE_ANON_KEY'), Authorization:req.headers.get('authorization'), 'Content-Type':'application/json' },
    });
    if (!response.ok) throw Error('SOURCE');
    return strictJSON(await boundedText(response, 4096, 5000), 4096);
  }
  const [m, c] = await Promise.all([
    source === 'CLOSE' ? null : read('morning_status_v1'),
    source === 'MORNING' ? null : read('aos_debate_close_v1'),
  ]);
  if (source !== 'CLOSE' && (m?.version !== 'AOS_MACRO_BRIEF_V1' || m.date !== day ||
      !Number.isSafeInteger(m.at) || m.at > Date.now() || taipeiDay(m.at) !== day ||
      !Number.isSafeInteger(m.count) || m.count < 1 || typeof m.limited !== 'boolean' ||
      typeof m.headline !== 'string' || !m.headline.trim() || [...m.headline].length > 180 ||
      /[<>\p{C}\p{Zl}\p{Zp}]/u.test(m.headline))) throw Error('MORNING');
  if (source !== 'MORNING' && (c?.day !== day || typeof c.twse !== 'string' || typeof c.tpex !== 'string' ||
      !/^加權指數收盤 [0-9]{1,9}(?:[.][0-9]{1,6})? 點$/.test(c.twse) ||
      !/^上櫃三大法人買賣超 [+-][0-9]{1,3}(?:,[0-9]{3}){0,5} 元$/.test(c.tpex))) throw Error('CLOSE');
  const morning = m && day + ' Muse 晨報首則「' + m.headline + '」' + (m.limited ? '（來源受限）' : '');
  const index = c && day + ' TWSE · ' + c.twse;
  const flow = c && day + ' TPEx · ' + c.tpex + '（新臺幣）';
  if (source === 'MORNING') return {
    question:'今日晨報首則可能透過哪些途徑影響台股？還缺哪些證據？',
    proposition:'現有證據足以判斷該事件對台股的影響方向。',
    evidence:{ A:morning, B:'本期共 ' + m.count + ' 則，僅提供首則標題。', C:'未提供新聞全文、首次公開時間及市場反應。' },
  };
  if (source === 'CLOSE') return {
    question:'今日上市指數與上櫃法人動向能否代表整體市場？',
    proposition:'兩項盤後資料足以判定台股整體風險偏好變化。',
    evidence:{ A:index, B:flow, C:'兩者市場範圍不同，未提供前日指數或漲跌家數。' },
  };
  return {
    question:'晨報首則事件和今日台股盤後數據有何關聯？有哪些替代解釋？',
    proposition:'現有證據足以將今日盤後表現歸因於晨報首則事件。',
    evidence:{ A:morning, B:index, C:flow },
  };
}
