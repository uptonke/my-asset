// Presentation only. Task stages never write back to the simulation or log.
const cues = {
  outbound: ['前往工作站', 'walk'],
  inbound: ['返回起點', 'walk'],
  present: ['發言說明', 'talk'],
  listen: ['聆聽發言', 'listen'],
  prepare: ['整理講稿', 'read'],
  research: ['比對資料', 'scan'],
  review: ['逐項核對', 'check'],
  pending: ['等待決定', 'rest'],
  blocked: ['等待補件', 'rest'],
  approved: ['核准結案', 'rest'],
  done: ['本輪結束', 'rest'],
  handoff: ['確認交接', 'check'],
  revise: ['修正內容', 'type'],
  resume: ['核對補件', 'check'],
  begin: ['閱讀任務', 'read'],
  organize: ['整理結果', 'scan'],
  record: ['登記項目', 'type'],
  edit: ['編輯內容', 'type'],
  idle: ['等候指派', 'rest'],
};

export function speaker(frame) {
  const present = frame.agents.filter((a) => a.state === 'Attending meeting');
  if (present.length < 2) return;
  // Give the floor to one active participant at a time, skipping reassignments.
  return present[Math.floor(present[0].progress / 10) % present.length];
}

export function activity(a, lead) {
  if (a.monitor) return a.state === 'Working' ? cues.research : cues.idle;
  const command = a.recent[0].kind;
  switch (a.state) {
    case 'Walking':
      return a.progress < 50 ? cues.outbound : cues.inbound;
    case 'Attending meeting':
      return !lead ? cues.prepare : a === lead ? cues.present : cues.listen;
    case 'Researching':
      return cues.research;
    case 'Reviewing':
      return cues.review;
    case 'Awaiting approval':
      return cues.pending;
    case 'Blocked':
      return cues.blocked;
    case 'Completed':
      return command === 'approve' ? cues.approved : cues.done;
    case 'Working':
      if (a.route && !a.revision) return cues.handoff;
      if (command === 'return') return cues.revise;
      if (command === 'resolve') return cues.resume;
      if (command === 'assign' && a.progress < 20) return cues.begin;
      if (a.progress >= 70) return cues.organize;
      if (a.route || a.routine === 'review') return cues.record;
      return cues.edit;
    default:
      return cues.idle;
  }
}
