import { publicSnapshot, researchSnapshot } from './hq-research.mjs';
import { readWeeklyStatus } from './aos-weekly-status.mjs';
import { readEngStatus } from './eng-status.mjs';

const form = document.querySelector('#access');
const login = document.querySelector('#login');
const logout = document.querySelector('#logout');
const retry = document.querySelector('#retry');
const controls = document.querySelector('#controls');
const notice = document.querySelector('#notice');
const password = document.querySelector('#password');
const daily = document.querySelector('#daily');
const channels = new Map();
let owner, frame;

function clear(message) {
  for (const close of [...channels.values()]) close();
  daily.textContent = '';
  frame?.remove();
  frame = null;
  retry.hidden = !owner;
  notice.textContent = message;
}

function endSession(message) {
  owner = null;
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
];

function connect(client) {
  clear('正在核對雲端狀態…');
  retry.hidden = true;
  const missing = [];
  const keys = sources.map(([name, label, rpc]) => {
    const key = name + '-' + crypto.randomUUID();
    const channel = new BroadcastChannel(key);
    const research = name === 'cloud-tasks';
    const eng = name === 'eng';
    const ttl = eng ? 300000 : research || name === 'weekly' ? 15000 : 80000;
    let pending = false, selected = null, snapshot = null, lastMeeting = 0;
    let expiry = setTimeout(fail, eng ? 20000 : 15000);

    function close() {
      clearTimeout(expiry);
      channels.delete(key);
      channel.postMessage(null);
      channel.close();
      snapshot = null;
      if (research) daily.textContent = '';
    }

    function fail() {
      if (!channels.has(key)) return;
      close();
      if (!eng) {
        missing.push(label);
        notice.textContent = missing.join('、') + '未核對';
        retry.hidden = false;
      }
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
      if (pending || data !== 'READ') return;
      pending = true;
      const sent = Date.now();
      const timeout = setTimeout(fail, 15000);
      try {
        const result = eng ? await readEngStatus() : name === 'weekly' ? await readWeeklyStatus(client) : await client.rpc(rpc);
        if (!channels.has(key)) return;
        const age = Date.now() - sent;
        if (age < 0 || age >= 15000 || !result || result.error) return fail();
        if (eng) {
          channel.postMessage(result);
        } else if (name === 'weekly') {
          channel.postMessage({ sent, status:result });
        } else if (research) {
          snapshot = researchSnapshot(result.data, sent);
          if (!snapshot) return fail();
          daily.textContent = '自動日報 · ' + snapshot.daily;
          channel.postMessage(snapshot.tasks);
          channel.postMessage(snapshot.reviews);
          if (selected) sendMeeting();
        } else {
          const message = publicSnapshot(name, result.data, Date.now());
          if (!message) return fail();
          channel.postMessage(message);
        }
        if (!missing.length) notice.textContent = '';
        clearTimeout(expiry);
        expiry = setTimeout(fail, ttl - age);
      } catch {
        fail();
      } finally {
        clearTimeout(timeout);
        pending = false;
      }
    };
    return key;
  });
  frame = document.createElement('iframe');
  frame.title = 'AOS 研究總部';
  frame.src = './hq.html#' + keys.join('&');
  frame.allowFullscreen = true;
  document.querySelector('main').append(frame);
}

function start() {
  if (window !== window.top || !window.supabase || !window.BroadcastChannel || !window.crypto?.randomUUID) {
    notice.textContent = '登入服務無法使用。請使用支援此功能的瀏覽器直接開啟本頁。';
    return;
  }
  const client = window.supabase.createClient('https://yrccanqxzrcoknzabifz.supabase.co',
    'sb_publishable_lDfwRDxgMhzRwVk0-Qu3vg_9HTmTFZy', {
      auth: { storageKey: 'aos-weekly-hq', persistSession: false, detectSessionInUrl: false, autoRefreshToken: true },
    });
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
