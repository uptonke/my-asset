import { projectBrief } from '../assets/hq/macro.mjs';

export function deliverySQL(result, now = Date.now()) {
  const at = Date.parse(result.completed_at);
  const day = ms => new Date(ms + 28800000).toISOString().slice(0, 10);
  if (result.content_truncated !== false || result.is_failure_message !== false ||
      !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/.test(result.completed_at) ||
      !Number.isFinite(at) || at > now || day(at) !== day(now) ||
      typeof result.content_text !== 'string' || result.content_text.length > 100000)
    throw new Error('MORNING_NOT_READY');
  const row = projectBrief(result.content_text, at);
  const literal = text => "convert_from(decode('" + Buffer.from(text).toString('hex') + "','hex'),'UTF8')";
  return `insert into public.aos_morning_brief_v1 as old
    (brief_date, completed_at, item_count, headline, limited, body)
    values ('${row.date}', to_timestamp(${at} / 1000.0), ${row.count},
      ${row.headline ? literal(row.headline) : 'null'}, ${row.limited}, ${literal(result.content_text)})
    on conflict (brief_date) do update set
      (completed_at, item_count, headline, limited, body) =
      (excluded.completed_at, excluded.item_count, excluded.headline, excluded.limited, excluded.body)
    where excluded.completed_at > old.completed_at
    returning brief_date, completed_at, item_count, limited;`;
}
