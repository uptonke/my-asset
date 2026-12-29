import { cloudTasksSummary, cloudReviewsSummary, cloudMeetingSummary } from '../hq/cloud-tasks.mjs';
import { cloudState } from '../hq/macro.mjs';
import { cloudMonitorState } from '../hq/monitor.mjs';

const dailyLabels = new Map([
  ['DELIVERED', '已交付'], ['PARTIAL', '部分交付'], ['RUNNING', '執行中'],
  ['RETRY', '等待補試'], ['UNAVAILABLE', '未交付'], ['BLOCKED', '受阻'], ['INTERRUPTED', '執行中斷'],
]);
const taipei = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });

function dailyLabel(row, now) {
  if (row === null) return '無可核對紀錄';
  if (!row || Object.keys(row).sort().join() !== 'day,status' || !dailyLabels.has(row.status) ||
      typeof row.day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.day)) return null;
  const today = taipei.format(now);
  const stamp = Date.parse(row.day + 'T00:00:00+08:00');
  if (!Number.isFinite(stamp) || taipei.format(stamp) !== row.day || row.day > today) return null;
  return (row.day === today ? '今日' : row.day + '（非今日）') + ' · ' + dailyLabels.get(row.status);
}

export function researchSnapshot(row, sent) {
  if (row?.version !== 'AOS_HQ_RESEARCH_V1' || Object.keys(row).sort().join() !== 'daily,meetings,reviews,tasks,version' ||
      !Array.isArray(row.meetings) || row.meetings.length > 20) return null;
  const daily = dailyLabel(row.daily, sent);
  const tasks = { version:'AOS_CLOUD_TASKS_V1', sent, tasks:row.tasks };
  const reviews = { version:'AOS_CLOUD_REVIEWS_V1', sent, reviews:row.reviews };
  const parsed = cloudTasksSummary(tasks, sent);
  if (!daily || !parsed || parsed.tasks.some(t => typeof t.request_id !== 'string') ||
      !cloudReviewsSummary(reviews, parsed, sent)) return null;
  const meetings = new Map();
  for (const meeting of row.meetings) {
    if (!meeting || meetings.has(meeting.task_id) ||
        !cloudMeetingSummary({ version:'AOS_CLOUD_MEETINGS_V1', sent, meeting }, parsed, sent)) return null;
    meetings.set(meeting.task_id, meeting);
  }
  return { tasks, reviews, meetings, daily };
}

export function publicSnapshot(name, row, now) {
  const valid = name === 'morning' ? cloudState(row, now) : name === 'twclose' && cloudMonitorState(row, now);
  return valid ? { row } : null;
}
