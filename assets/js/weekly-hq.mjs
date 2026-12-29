import { readWeeklyStatus } from './aos-weekly-status.mjs';

const form = document.querySelector('#access');
const login = document.querySelector('#login');
const logout = document.querySelector('#logout');
const retry = document.querySelector('#retry');
const controls = document.querySelector('#controls');
const notice = document.querySelector('#notice');
const password = document.querySelector('#password');
let owner, channel, expiry, frame;

function clear(message) {
  clearTimeout(expiry);
  channel?.postMessage(null);
  channel?.close();
  channel = null;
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

function connect(client) {
  clear('正在核對週報…');
  retry.hidden = true;
  const key = 'weekly-' + crypto.randomUUID();
  const active = new BroadcastChannel(key);
  channel = active;
  const unavailable = () => clear('目前無法核對週報。可能尚未發布，或登入權限已失效。');
  expiry = setTimeout(unavailable, 15000);
  let pending = false;
  active.onmessage = async ({ data }) => {
    if (active !== channel || pending || data !== 'READ') return;
    pending = true;
    const sent = Date.now();
    const status = await readWeeklyStatus(client);
    if (active !== channel) return;
    pending = false;
    const age = Date.now() - sent;
    if (!status || age < 0 || age >= 15000) return unavailable();
    clearTimeout(expiry);
    expiry = setTimeout(unavailable, 15000 - age);
    active.postMessage({ sent, status });
    notice.textContent = '';
  };
  frame = document.createElement('iframe');
  frame.title = 'AOS 研究總部';
  frame.src = './hq.html#' + key;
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
      endSession('無法連接週報服務，請稍後再試。');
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
      notice.textContent = '已登出週報。';
      login.disabled = false;
    } catch {
      location.reload();
    }
  };
  window.addEventListener('offline', () => {
    if (owner) clear('網路已中斷，週報狀態已清除。');
  });
  window.addEventListener('pagehide', () => endSession(''));
  window.addEventListener('pageshow', event => {
    if (event.persisted) location.reload();
  });
  notice.textContent = '';
  login.disabled = false;
}

window.addEventListener('DOMContentLoaded', start, { once:true });
