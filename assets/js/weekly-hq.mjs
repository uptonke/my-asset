import { createHistory } from './hq-history.mjs?v=0549.20';
import { createPerformance } from './hq-performance.mjs?v=0549.20';
import { createEvidence } from './hq-evidence.mjs?v=0549.20';
import { createDebate } from './hq-debate.mjs?v=0549.20';
import { createReview } from './hq-review.mjs?v=r4';
import { createDispatch } from './hq-dispatch.mjs?v=r5';
import { publicSnapshot, researchSnapshot } from './hq-research.mjs';
import { weeklyStatus } from './aos-weekly-status.mjs';
import { macroStatus } from './aos-macro-status.mjs?v=0544';
import { croResearchStatus } from './aos-cro-research-status.mjs?v=0545';
import { shadowResearchStatus } from './aos-shadow-research-status.mjs?v=0546';
import { readEngStatus } from './eng-status.mjs';
import { readOpsStatus } from './ops-status.mjs?v=0546';

const form = document.querySelector('#access');
const login = document.querySelector('#login');
const logout = document.querySelector('#logout');
const retry = document.querySelector('#retry');
const controls = document.querySelector('#controls');
const notice = document.querySelector('#notice');
const password = document.querySelector('#password');
const daily = document.querySelector('#daily');
const channels = new Map();
let owner, frame, dispatch, review, debate, evidence, scorecard, archive;

function clear(message) {
  archive?.reset();
  scorecard?.reset();
  debate?.clear();
  evidence?.reset();
  dispatch?.clear(!owner);
  review?.clear(!owner);
  for (const close of [...channels.values()]) close();
  daily.textContent = '';
  frame?.remove();
  frame = null;
  retry.hidden = !owner;
  notice.textContent = message;
}

function endSession(message) {
  owner = null;
  document.title = '雲端登入 · AOS 研究總部';
  clear(message);
  form.reset();
  form.hidden = false;
  controls.hidden = true;
}

const sources = [
  ['weekly', '週報', 'aos_weekly_status_v1'],
  ['morning', '晨報', 'morning_status_v1'],
  ['twclose', '盤後', 'aos_tw_close_status_v1'],
  ['cloud-tasks', '日報及研究任務', 'aos_hq_research_v1'],
  ['eng', '工程部', 'github'],
  ['compass', '景氣羅盤', 'aos_macro_status_v1'],
  ['ops', '排程健康', 'github-ops'],
  ['cro', 'CRO 研究', 'aos_cro_research_status_v1'],
  ['shadow', '影子研究', 'aos_shadow_research_status_v1'],
];

function connect(client) {
  document.title = '雲端 HQ · AOS 研究總部';
  clear('正在核對雲端狀態…');
  scorecard.start();
  archive.start();
  retry.hidden = true;
  const missing = new Map();
  function refreshNotice() {
    notice.textContent = [...missing.values()].join('、');
    retry.hidden = !missing.size;
  }
  const keys = sources.map(([name, label, rpc]) => {
    const key = name + '-' + crypto.randomUUID();
    const channel = new BroadcastChannel(key);
    const research = name === 'cloud-tasks';
    const eng = name === 'eng';
    const ops = name === 'ops';
    const compass = name === 'compass';
    const cro = name === 'cro';
    const shadow = name === 'shadow';
    const publicGithub = eng || ops;
    const optionalRpc = compass || cro || shadow;
    const ttl = ops ? 900000 : (eng || optionalRpc) ? 300000 : research || name === 'weekly' ? 15000 : 80000;
    const recover = research || name === 'weekly';
    let nextRead = 0;
    let pending = null, selected = null, snapshot = null, lastMeeting = 0;
    let expiry = setTimeout(fail, publicGithub || optionalRpc ? 20000 : 15000);

    function close() {
      clearTimeout(expiry);
      pending?.abort();
      pending = null;
      channels.delete(key);
      channel.postMessage(null);
      channel.close();
      snapshot = null;
      if (research) { daily.textContent = ''; review.clear(false); }
    }

    function fail(message = label + '未核對', denied = false) {
      if (!channels.has(key)) return;
      clearTimeout(expiry);
      if (recover && !denied) {
        pending?.abort();
        pending = null;
        snapshot = null;
        selected = null;
        if (research) { daily.textContent = ''; review.clear(false); }
        channel.postMessage('UNVERIFIED');
        nextRead = Date.now() + (name === 'weekly' ? 60000 : 0);
        missing.set(name, message + '（將自動重查）');
      } else {
        close();
        if (publicGithub || (optionalRpc && !denied)) return;
        missing.set(name, denied ? label + '授權無法核對' : message);
      }
      refreshNotice();
    }

    function sendMeeting() {
      const sent = Date.now();
      if (!snapshot || sent <= lastMeeting || sent - snapshot.tasks.sent >= ttl) return;
      lastMeeting = sent;
      channel.postMessage({ version:'AOS_CLOUD_MEETINGS_V1', sent, meeting:snapshot.meetings.get(selected) ?? null });
    }

    channels.set(key, close);
    channel.onmessage = async ({ data }) => {
      if (!channels.has(key)) return;
      if (research && data?.version === 'AOS_CLOUD_MEETING_SELECT_V1') {
        selected = typeof data.task_id === 'string' ? data.task_id : null;
        sendMeeting();
        return;
      }
      if (pending || data !== 'READ' || Date.now() < nextRead) return;
      const request = new AbortController();
      pending = request;
      const sent = Date.now();
      const timeout = setTimeout(() => {
        if (pending === request) fail();
      }, 15000);
      try {
        const result = eng
          ? await readEngStatus()
          : ops
            ? await readOpsStatus()
            : await client.rpc(rpc).abortSignal(request.signal);
        if (pending !== request) return;
        if (!publicGithub && (result.status === 401 || result.status === 403)) return fail(undefined, true);
        const age = Date.now() - sent;
        if (age < 0 || age >= 15000 || !result || result.error) return fail();
        if (publicGithub) {
          channel.postMessage(result);
        } else if (compass) {
          if (result.data === null) return fail();
          const status = macroStatus(result);
          if (!status) return fail();
          channel.postMessage({ sent, status });
        } else if (cro) {
          if (result.data === null) return fail();
          const status = croResearchStatus(result);
          if (!status) return fail();
          channel.postMessage({ sent, status });
        } else if (shadow) {
          if (result.data === null) return fail();
          const status = shadowResearchStatus(result);
          if (!status) return fail();
          channel.postMessage({ sent, status });
        } else if (name === 'weekly') {
          if (result.data === null) return fail('目前無可核對週報');
          const status = weeklyStatus(result);
          if (!status) return fail();
          channel.postMessage({ sent, status });
        } else if (research) {
          snapshot = researchSnapshot(result.data, sent);
          if (!snapshot) return fail();
          dispatch.sync(snapshot.tasks.tasks);
          review.sync(snapshot);
          daily.textContent = '自動日報 · ' + snapshot.daily;
          channel.postMessage(snapshot.tasks);
          channel.postMessage(snapshot.reviews);
          if (selected) sendMeeting();
        } else {
          const message = publicSnapshot(name, result.data, Date.now());
          if (!message) return fail();
          if (name==='morning' && scorecard.digest()) message.verification=scorecard.digest();
          channel.postMessage(message);
        }
        missing.delete(name);
        refreshNotice();
        clearTimeout(expiry);
        expiry = setTimeout(fail, ttl - age);
      } catch {
        if (pending === request) fail();
      } finally {
        clearTimeout(timeout);
        if (pending === request) pending = null;
      }
    };
    return key;
  });
  frame = document.createElement('iframe');
  frame.title = 'AOS 研究總部';
  frame.src = './hq.html?v=0549.21#' + keys.join('&');
  frame.allowFullscreen = true;
  frame.addEventListener('load', () => {
    dispatch.ready();
    archive.syncFrame();
    scorecard.syncFrame();
  }, { once:true });
  document.querySelector('main').append(frame);
}

function start() {
  if (window !== window.top || !window.supabase || !window.BroadcastChannel || !window.crypto?.randomUUID) {
    notice.textContent = '登入服務無法使用。請使用支援此功能的瀏覽器直接開啟本頁。';
    return;
  }
  const apiKey = 'sb_publishable_lDfwRDxgMhzRwVk0-Qu3vg_9HTmTFZy';
  const client = window.supabase.createClient('https://yrccanqxzrcoknzabifz.supabase.co', apiKey, {
      auth: { storageKey: 'aos-weekly-hq', persistSession: false, detectSessionInUrl: false, autoRefreshToken: true },
    });
  scorecard = createPerformance(client, () => owner, () => frame);
  evidence = createEvidence(client, () => owner, () => frame);
  archive = createHistory(client, () => owner, () => frame, evidence, scorecard);
  debate = createDebate(client, () => owner, () => frame, apiKey, evidence, () => archive.refresh());
  dispatch = createDispatch(client, () => owner, () => frame);
  review = createReview(client, () => owner, () => frame);
  client.auth.onAuthStateChange((event, session) => {
    if (owner && (event === 'SIGNED_OUT' || session?.user?.id !== owner)) endSession('登入已變更，請重新登入。');
  });
  form.onsubmit = async event => {
    event.preventDefault();
    if (login.disabled || owner) return;
    login.disabled = true;
    notice.textContent = '正在登入…';
    try {
      const { data, error } = await client.auth.signInWithPassword({
        email: document.querySelector('#email').value.trim(), password: password.value,
      });
      if (error || !data.session?.user?.id) {
        notice.textContent = '登入失敗，請核對帳號與密碼。';
        return;
      }
      owner = data.session.user.id;
      form.reset();
      form.hidden = true;
      controls.hidden = false;
      connect(client);
    } catch {
      endSession('無法連接雲端服務，請稍後再試。');
    } finally {
      password.value = '';
      login.disabled = false;
    }
  };
  retry.onclick = () => {
    if (owner) connect(client);
  };
  logout.onclick = async () => {
    login.disabled = true;
    endSession('正在登出…');
    try {
      const { error } = await client.auth.signOut({ scope: 'local' });
      if (error) throw error;
      notice.textContent = '已登出雲端 HQ。';
      login.disabled = false;
    } catch {
      location.reload();
    }
  };
  window.addEventListener('online', () => {
    if (owner && !frame) connect(client);
  });
  window.addEventListener('offline', () => {
    if (owner) clear('網路已中斷，雲端狀態已清除。');
  });
  window.addEventListener('pagehide', () => endSession(''));
  window.addEventListener('pageshow', event => {
    if (event.persisted) location.reload();
  });
  notice.textContent = '';
  login.disabled = false;
}

window.addEventListener('DOMContentLoaded', start, { once:true });
