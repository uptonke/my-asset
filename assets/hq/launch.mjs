const uuid4 = '[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}';
const officeMorningRe = new RegExp(`^office-(morning-${uuid4})$`);
const morningRe = new RegExp(`^(morning-${uuid4})$`);
const quantRe = new RegExp(`^(quant-${uuid4})$`);
const cloudTasksRe = new RegExp(`^(cloud-tasks-${uuid4})$`);
const twCloseRe = new RegExp(`^(twclose-${uuid4})$`);
const weeklyRe = new RegExp(`^(weekly-${uuid4})$`);
const engRe = new RegExp(`^(eng-${uuid4})$`);
const compassRe = new RegExp(`^(compass-${uuid4})$`);
const opsRe = new RegExp(`^(ops-${uuid4})$`);
const croRe = new RegExp(`^(cro-${uuid4})$`);
const shadowRe = new RegExp(`^(shadow-${uuid4})$`);

const empty = () => ({ morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null });

export function parseLaunchHash(rawHash = '') {
  if (typeof rawHash !== 'string') return empty();
  const trimmed = rawHash.startsWith('#') ? rawHash.slice(1) : rawHash;
  if (!trimmed) return empty();
  const parts = trimmed.split('&');
  if (parts.length > 10) return empty();
  const result = empty();
  for (let i = 0; i < parts.length; i++) {
    const token = parts[i];
    let match;
    if ((match = officeMorningRe.exec(token))) {
      if (result.morning !== null || i !== 0) return empty();
      result.morning = match[1];
      result.initialView = 'office';
    } else if ((match = morningRe.exec(token))) {
      if (result.morning !== null) return empty();
      result.morning = match[1];
      if (!result.initialView) result.initialView = 'macro';
    } else if ((match = quantRe.exec(token))) {
      if (result.quant !== null) return empty();
      result.quant = match[1];
      if (!result.initialView) result.initialView = 'quant';
    } else if ((match = cloudTasksRe.exec(token))) {
      if (result.cloudTasks !== null) return empty();
      result.cloudTasks = match[1];
      if (!result.initialView) result.initialView = 'tasks';
    } else if ((match = twCloseRe.exec(token))) {
      if (result.twClose !== null) return empty();
      result.twClose = match[1];
      if (!result.initialView) result.initialView = 'monitor';
    } else if ((match = weeklyRe.exec(token))) {
      if (result.weekly !== null) return empty();
      result.weekly = match[1];
      if (!result.initialView) result.initialView = 'quant';
    } else if ((match = engRe.exec(token))) {
      if (result.eng !== null) return empty();
      result.eng = match[1];
      if (!result.initialView) result.initialView = 'eng';
    } else if ((match = compassRe.exec(token))) {
      if (result.compass !== null) return empty();
      result.compass = match[1];
      if (!result.initialView) result.initialView = 'macro';
    } else if ((match = opsRe.exec(token))) {
      if (result.ops !== null) return empty();
      result.ops = match[1];
      if (!result.initialView) result.initialView = 'ops';
    } else if ((match = croRe.exec(token))) {
      if (result.cro !== null) return empty();
      result.cro = match[1];
      if (!result.initialView) result.initialView = 'risk';
    } else if ((match = shadowRe.exec(token))) {
      if (result.shadow !== null) return empty();
      result.shadow = match[1];
      if (!result.initialView) result.initialView = 'audit';
    } else {
      return empty();
    }
  }
  return result;
}
