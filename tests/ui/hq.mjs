// Standalone Chromium gate. Fulfil an allowlist from disk, deny and report all other requests.
import assert from 'node:assert/strict';
import path from 'node:path';
import os from 'node:os';
import { createInterface } from 'node:readline';
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import { setTimeout as delay } from 'node:timers/promises';
const require = createRequire(path.resolve(process.env.UI_DEPS, 'package.json'));
const { chromium } = require('playwright');
const { PNG } = require('pngjs');
const output = path.resolve(process.env.UI_OUTPUT || 'ui-results/hq');
fs.mkdirSync(output, { recursive: true });
const origin = 'http://localhost:4175',
  url = origin + '/hq.html';
const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
const failures = [];
const desktop = { width: 1440, height: 900 };
function isRendererFile(pathname) {
  const name = path.posix.basename(pathname);
  return name === 'view.mjs' || name.startsWith('three.');
}
async function open(viewport = desktop, config = {}) {
  const page = await browser.newPage({ viewport, serviceWorkers: 'block', ...config });
  page.setDefaultTimeout(45000);
  const files = [];
  page.on('pageerror', (e) => failures.push(String(e)));
  page.on('console', (m) => {
    if (m.type() === 'error') failures.push(m.text().slice(0, 160));
  });
  page.on('websocket', () => failures.push('Unexpected websocket'));
  await page.route('**/*', (route) => {
    const request = route.request(),
      uri = new URL(request.url());
    const name = uri.pathname;
    if (
      uri.origin !== origin ||
      request.method() !== 'GET' ||
      !(name === '/hq.html' || /^\/assets\/hq\/(vendor\/)?[\w.-]+\.(js|mjs|css|woff2|jpg)$/.test(name))
    ) {
      failures.push('Unexpected ' + request.resourceType() + ' request');
      return route.abort();
    }
    files.push(name);
    return route.fulfill({
      path: path.resolve('.' + name),
      ...(/\.m?js$/.test(name) ? { contentType: 'text/javascript' } : {}),
    });
  });
  return { page, files };
}
const screenshot = (page, name) => page.screenshot({ path: path.join(output, name + '.png') });
const count = (page) => page.evaluate(() => +document.querySelector('canvas').dataset.frames);
const rendered = (page, n = 0) =>
  page.waitForFunction((min) => +document.querySelector('canvas').dataset.frames > min, n);
async function stable(page) {
  await delay(400);
  const start = await count(page);
  await delay(700);
  assert.equal(await count(page), start, 'render loop should be suspended');
}
const readStats = (page) =>
  page.evaluate(() =>
    Object.fromEntries(
      [...document.querySelectorAll('#stats dt')].map((dt) => [dt.textContent, dt.nextElementSibling.textContent])
    )
  );
async function benchmark() {
  // Exact buffer is separate from acceptance at the target viewport with header.
  const { page } = await open({ width: 2560, height: 1440 });
  await page.goto(url);
  await rendered(page, 4);
  await page.click('#settings');
  for (const [height, quality] of [
    [1440, 'High'],
    [1520, 'High'],
    [1440, 'Medium'],
    [1440, 'Low'],
    [1440, 'Auto'],
  ]) {
    await page.setViewportSize({ width: 2560, height });
    await page.selectOption('#quality', quality);
    await rendered(page, (await count(page)) + 3);
    if (quality === 'Auto') await delay(13000);
    const result = await page.evaluate(async () => {
      const times = [];
      const step = (now) =>
        new Promise((resolve) =>
          requestAnimationFrame((t) => {
            if (now) times.push(t - now);
            resolve(t);
          })
        );
      let t = await step();
      while (times.length < 24) t = await step(t);
      const mean = times.reduce((s, n) => s + n, 0) / times.length;
      const gl = document.querySelector('canvas').getContext('webgl2');
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      return {
        renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown',
        samples: times.length,
        meanMs: +mean.toFixed(1),
        fps: +(1000 / mean).toFixed(2),
        p95Ms: +times.sort((a, b) => a - b)[22].toFixed(1),
      };
    });
    console.log(JSON.stringify({ height, quality, ...result, stats: await readStats(page) }));
  }
  await page.close();
}
async function checkSignals(page) {
  const { labels, pins } = await page.evaluate(() => ({
    labels: [...document.querySelectorAll('.signal')]
      .filter((node) => !node.hidden && node.offsetParent !== null)
      .map((node) => node.getBoundingClientRect().toJSON()),
    pins: [...document.querySelectorAll('.pin')]
      .filter((node) => !node.hidden && node.offsetParent !== null)
      .map((node) => node.getBoundingClientRect().toJSON()),
  }));
  const disjoint = (a, b) => a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top;
  assert.ok(labels.length <= 4);
  for (const [i, a] of labels.entries()) {
    for (const b of labels.slice(i + 1)) assert.ok(disjoint(a, b), 'visible signals must not overlap');
    for (const p of pins) assert.ok(disjoint(a, p), 'visible signal must not overlap room pin');
  }
  for (const [i, a] of pins.entries())
    for (const b of pins.slice(i + 1)) assert.ok(disjoint(a, b), 'visible room pins must not overlap');
}

async function walkThrough() {
  const { page, files } = await open();
  await page.addInitScript(() => {
    const proto = WebGL2RenderingContext.prototype;
    window.freed = {};
    for (const name of ['deleteBuffer', 'deleteTexture', 'deleteProgram', 'deleteFramebuffer']) {
      const original = proto[name];
      proto[name] = function (...args) {
        window.freed[name] = (window.freed[name] || 0) + 1;
        return original.apply(this, args);
      };
    }
  });
  await page.goto(url);
  await rendered(page, 2);
  const renderer = files.filter(isRendererFile);
  assert(renderer.includes('/assets/hq/view.mjs'));
  assert(renderer.includes('/assets/hq/vendor/three.module.min.js'));
  const canvas = page.locator('#office3d');
  await checkSignals(page);
  const first = await screenshot(page, 'office');
  const png = PNG.sync.read(first);
  // Dark furniture/agents, varied room colours and the centre of the cutaway.
  let dark = 0;
  for (let y = 240; y < 680; y++)
    for (let x = 330; x < 1070; x++) {
      if (png.data[(y * png.width + x) * 4] < 80) dark++;
    }
  assert.ok(dark > 6000, 'office should be visible');
  await page.evaluate(() => {
    window.pinWrites = 0;
    const observer = new MutationObserver((entries) => {
      window.pinWrites += entries.length;
    });
    for (const pin of document.querySelectorAll('.pin')) observer.observe(pin, { attributes: true });
    window.pinObserver = observer;
  });
  const before = await canvas.screenshot({ mask: [page.locator('#clock')] });
  await rendered(page, (await count(page)) + 2);
  assert.ok(!before.equals(await canvas.screenshot({ mask: [page.locator('#clock')] })), 'moving office should change between frames');
  assert.equal(
    await page.evaluate(() => {
      window.pinObserver.disconnect();
      return window.pinWrites;
    }),
    0,
    'still camera never rewrites pins'
  );
  await page.click('#pause');
  await stable(page);
  console.log('Running scene, animation and render-on-demand pause passed');
  assert.equal(await page.locator('#stage.has-city').count(), 1, 'city skyline backdrop should be enabled by default');
  assert(files.includes('/assets/hq/taipei-cbd-bg.jpg'), 'local Taipei skyline photo should load under allowlist');
  assert.equal(await page.innerText('#zoom'), '100%');
  assert.equal(await page.locator('#left').isDisabled(), true, 'rotation stays locked to skyline perspective');
  await page.click('#settings');
  const beforeCityToggle = await count(page);
  await page.uncheck('#showCity');
  await page.click('#close');
  await page.waitForSelector('#stage:not(.has-city)');
  await rendered(page, beforeCityToggle);
  await checkSignals(page);
  assert.equal(await page.innerText('#zoom'), '100%');
  assert.equal(await page.locator('#left').isDisabled(), false, 'rotation unlocks when skyline is disabled');
  console.log('City skyline backdrop default and toggle off passed');
  await page.click('#plus');
  assert.equal(await page.innerText('#zoom'), '120%');
  assert.equal(await page.isVisible('#tips'), false);
  await checkSignals(page);
  assert.match(await page.innerText('#floor'), /1F 研究總部/);
  const beforeReset1 = await count(page);
  await page.click('#reset');
  await rendered(page, beforeReset1);
  await page.waitForSelector('.pin[data-id="chair"]:visible');
  assert.equal(await page.innerText('#zoom'), '100%');
  assert.equal(await page.isVisible('#tips'), true, 'resetting camera restores camera hints');
  assert.equal(await page.locator('.pin[data-id="meeting"]:visible').count(), 1);
  await checkSignals(page);
  // A seated chairman at the default desktop camera, not an HTML hit target.
  await page.mouse.move(420, 250);
  assert.match(await page.innerText('#tooltip'), /Ada Chen/);
  await page.mouse.click(420, 250);
  await page.waitForSelector('#detail progress');
  const profile = await page.innerText('#detail');
  for (const label of ['Ada Chen', '董事長', '季度研究議程', '1F 研究總部', '模擬'])
    assert.ok(profile.includes(label), label);
  assert.equal(await page.locator('#detail .timeline .row').count(), 4);
  const progress = await page.locator('progress').getAttribute('value');
  await page.mouse.move(10, 30);
  const beforeLocate = await count(page);
  await page.click('.locate-person');
  await rendered(page, beforeLocate);
  const area = await canvas.boundingBox();
  const sidebar = await page.locator('#panel').boundingBox();
  await page.mouse.move(sidebar.x / 2, area.y + area.height / 2);
  assert.match(await page.innerText('#tooltip'), /Ada Chen/);
  await page.mouse.move(10, 30);
  await screenshot(page, 'agent');
  await page.click('#speed [value="4"]');
  await page.click('#pause');
  await page.waitForFunction((start) => document.querySelector('progress').getAttribute('value') !== start, progress);
  await page.click('#pause');
  await page.keyboard.press('Escape');
  await page.click('#agents');
  await page.click('#detail [data-id="13"]');
  assert.match(await page.innerText('#floor'), /1F 研究總部/);
  assert.match(await page.innerText('.identity'), /Kai Wong.*1F/s);
  await page.click('#close');
  assert.match(await page.innerText('#day'), /^臺北 \d{2}\/\d{2}$/);
  assert.match(await page.innerText('#time'), /^\d{2}:\d{2}:\d{2}$/);
  await page.click('.pin[data-id="meeting"]');
  assert.equal(await page.innerText('#heading'), '主管會議室');
  assert.match(await page.innerText('.meeting-name'), /^(目前沒有會議|總經晨會|風控檢討)$/);
  assert.ok(await page.isHidden('#foldPanel'));
  assert.match(await page.innerText('.meeting-panel[data-source="sim"]'), /模擬會議.*下場例會 · (明日 )?(09:30 總經晨會|15:00 風控檢討)/s);
  assert.equal(await page.locator('#detail .row').count(), 3);
  await page.click('#close');
  await page.focus('#agents');
  await page.keyboard.press('Enter');
  assert.equal(await page.locator('#detail .row').count(), 16);
  await page.keyboard.press('Tab'); // close
  await page.keyboard.press('Tab'); // search
  assert.equal(await page.locator('input[type=search]:focus').count(), 1);
  await page.fill('.filters input', '1F');
  assert.equal(await page.locator('#detail .row').count(), 16);
  await page.fill('.filters input', 'Kai');
  assert.equal(await page.locator('#detail .row').count(), 1);
  await page.keyboard.press('Tab'); // state filter
  await page.keyboard.press('Tab');
  assert.equal(await page.locator('.member-source:focus').count(), 1);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  assert.equal(await page.innerText('#heading'), '成員資料');
  await page.click('#back');
  assert.equal(await page.innerText('#heading'), '總部成員');
  assert.equal(await page.inputValue('input[type=search]'), 'Kai');
  await page.click('#activity');
  assert.equal(await page.locator('#detail .row').count(), 40);
  await page.click('#close');
  // A stale timeline used to dereference selection.kind after closing and resuming.
  await page.click('#pause');
  await rendered(page, (await count(page)) + 2);
  await page.click('#pause');
  const beforeReset2 = await count(page);
  await page.click('#reset');
  await rendered(page, beforeReset2);
  await page.mouse.click(410, 470);
  assert.equal(await page.innerText('#heading'), '接待與公共區');
  await page.click('#close');
  await page.click('#floor');
  assert.equal(await page.locator('#rooms [data-kind=room]:visible').count(), 10);
  await page.click('#rooms [data-id="ops"]');
  assert.equal(await page.locator('#detail .row').count(), 2);
  await page.click('#close');
  console.log('Agent picking, progress, roster, department shortcuts, timeline and keyboard passed');
  await decisions(page, '3d');
  await page.click('#settings');
  assert.equal((await readStats(page))['畫面更新率'], '已暫停');
  for (const [quality, width] of [
    ['Medium', 1152],
    ['High', 1440],
    ['Low', 864],
  ]) {
    await page.selectOption('#quality', quality);
    await page.waitForFunction((w) => document.querySelector('canvas').width === w, width);
  }
  const budget = await readStats(page);
  assert.ok(
    parseInt(budget['三角形數量'].replaceAll(',', '')) + parseInt(budget['辦公室快取'].replaceAll(',', '')) < 300000
  );
  assert.ok(Number(budget['繪圖呼叫次數']) < 100);
  await page.selectOption('#resolution', '.5');
  await page.waitForFunction(() => document.querySelector('canvas').width === 432);
  await page.check('#reduced');
  await page.uncheck('#showLabels');
  assert.equal(await page.isVisible('#labels'), false);
  await page.click('#close');
  async function cameraPixels() {
    // Match focus and pointer state and mask the live wall clock so the camera and static controls compare identically.
    await page.mouse.move(10, 30);
    await canvas.focus();
    await delay(220);
    return canvas.screenshot({ mask: [page.locator('#clock')] });
  }
  const normal = await cameraPixels();
  await page.focus('canvas');
  await page.keyboard.press('q');
  assert.ok(!normal.equals(await cameraPixels()), 'rotation should change the camera');
  await page.click('#right');
  await page.click('#plus');
  assert.equal(await page.innerText('#zoom'), '120%');
  assert.equal(await page.isVisible('#tips'), false);
  await page.mouse.move(510, 500);
  await page.mouse.wheel(0, 100);
  await page.waitForFunction(() => document.querySelector('#zoom').textContent !== '120%');
  const priorPan = await cameraPixels();
  await page.mouse.move(510, 500);
  await page.mouse.down();
  await page.mouse.move(601, 542, { steps: 4 });
  await page.mouse.up();
  assert.ok(!priorPan.equals(await cameraPixels()), 'drag should change the camera');
  await page.click('#reset');
  assert.equal(await page.innerText('#zoom'), '100%');
  assert.equal(await page.isVisible('#tips'), true);
  const reset = await cameraPixels();
  if (!normal.equals(reset)) {
    fs.writeFileSync(path.join(output, 'normal.png'), normal);
    fs.writeFileSync(path.join(output, 'reset.png'), reset);
  }
  assert.ok(normal.equals(reset), 'reset restores the original camera');
  await page.setViewportSize({ width: 1200, height: 760 });
  await page.waitForFunction(() => document.querySelector('canvas').width === 360);
  console.log('Camera, scale, quality and resize passed');
  await page.click('#pause');
  await rendered(page, (await count(page)) + 1);
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, value: true });
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await delay(200);
  const hiddenClock = await page.innerText('#time');
  const hiddenFrames = await count(page);
  await delay(1150);
  assert.equal(await count(page), hiddenFrames, 'render loop should stay suspended while hidden');
  assert.equal(await page.innerText('#time'), hiddenClock, 'wall clock timer should stay suspended while hidden');
  const current = await count(page);
  await page.evaluate(() => {
    delete document.hidden;
    document.dispatchEvent(new Event('visibilitychange'));
  });
  await rendered(page, current);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.waitForFunction(() => document.querySelector('.badge').textContent === '模擬暫停');
  assert.equal(await page.isChecked('#reduced'), true);
  await stable(page);
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.waitForFunction(() => !document.querySelector('#reduced').checked);
  await page.click('#pause');
  await rendered(page, await count(page));
  await page.evaluate(() => {
    window.lose = document.querySelector('canvas').getContext('webgl2').getExtension('WEBGL_lose_context');
    window.lose.loseContext();
  });
  await page.waitForSelector('#directory');
  assert.match(await page.innerText('#directory'), /WebGL 連線中斷/);
  await page.evaluate(() => window.lose.restoreContext());
  await page.waitForSelector('canvas[data-renderer=webgl]');
  await rendered(page, await count(page));
  const freed = await page.evaluate(() => {
    window.freed = {};
    window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true }));
    return window.freed;
  });
  for (const name of ['deleteBuffer', 'deleteTexture', 'deleteProgram', 'deleteFramebuffer'])
    assert.ok(freed[name] > 0, name);
  await stable(page);
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
  await page.waitForSelector('canvas[data-renderer=webgl]');
  assert.equal(await page.locator('.pin').count(), 10);
  console.log('Injected visibility, WebGL loss/restore and page-cache lifecycle passed', freed);
  await page.close();
}
async function checkFloorAlerts(page) {
  // Compare with the complete 2D roster, independent of the 3D label budget.
  const issues = await page.evaluate(() => {
    const errors = [];
    const active = document.querySelector('#floor');
    for (const [state, cls, total, label] of [
      ['Awaiting approval', 'approval', 'pendingCount', '待核准'],
      ['Blocked', 'blockage', 'blockedCount', '受阻'],
    ]) {
      let sum = 0;
      for (const option of document.querySelectorAll('.floor-options button')) {
        const id = option.dataset.id;
        const n = document.querySelectorAll(`#directory-floor-${id} + .grid [data-state="${state}"]`).length;
        sum += n;
        const buttons = option.getAttribute('aria-pressed') === 'true' ? [option, active] : [option];
        for (const button of buttons) {
          const badge = button.querySelector('.' + cls);
          if (n ? badge?.textContent !== label + ' ' + n : badge) errors.push([id, label, n]);
          if (n && !button.getAttribute('aria-label').includes(id + 'F ' + label + ' ' + n + ' 件'))
            errors.push([id, label, 'aria']);
        }
      }
      if (sum !== Number(document.getElementById(total).textContent)) errors.push([state, sum]);
    }
    return errors;
  });
  assert.deepEqual(issues, []);
}
async function decisions(page, mode) {
  const command = async (name) => {
    await page.locator('[data-command="' + name + '"]').click();
    if (mode !== '3d' && ['commit', 'approve', 'resolve', 'submit'].includes(name)) await checkFloorAlerts(page);
  };
  const agent = (id) => page.locator('#detail [data-id="' + id + '"]').click();
  const status = () => page.innerText('#detail .state');
  const cue = () => page.innerText('#detail .task-action');
  assert.equal(await page.evaluate(() => document.documentElement.lang), 'zh-Hant-TW');
  await page.click('#pending');
  assert.ok((await page.locator('.queue .row').count()) >= 2);
  await agent(13);
  assert.equal(await status(), '待核准');
  assert.match(await page.innerText('#detail'), /軟體工程師/);
  assert.equal(await cue(), '等待決定');
  await page.mouse.move(5, 5);
  if (mode === '3d') await screenshot(page, 'pending');
  if (mode === 'mobile') {
    const bottom = async (selector) => page.locator(selector).evaluate((n) => n.getBoundingClientRect().bottom);
    assert.ok((await bottom('#detail > .link')) <= (await bottom('#panel')));
    for (const width of [320, 375, 390]) {
      await page.setViewportSize({ width, height: 844 });
      const outside = await page.evaluate(() =>
        ['header', 'nav', '.options', '#simulation', '#panel', '.commands'].filter((selector) => {
          const element = document.querySelector(selector);
          const rect = element.getBoundingClientRect();
          return rect.left < 0 || rect.right > innerWidth || element.scrollWidth > element.clientWidth + 1;
        })
      );
      assert.deepEqual(outside, []);
    }
  }
  await command('return');
  await page.keyboard.press('Escape');
  assert.equal(await status(), '待核准');
  assert.ok(await page.locator('[data-command="return"]:focus').count());
  await command('return');
  await page.check('.choices input[value="1"]');
  await command('commit');
  assert.equal(await status(), '執行中');
  assert.match(await page.innerText('.timeline'), /釐清不一致的內容/);
  assert.equal(await cue(), '修正內容');
  await command('submit');
  assert.equal(await cue(), '等待決定');
  assert.equal(await status(), '待核准');
  await command('approve');
  assert.equal(await cue(), '核准結案');
  assert.equal(await status(), '已完成');
  assert.equal(await page.innerText('.percent'), '100%');
  assert.equal(await page.locator('[data-command="approve"]').count(), 0);
  await page.click('#back');
  assert.equal(await page.locator('.queue [data-id="13"]').count(), 0);
  await page.getByRole('button', { name: '審核紀錄', exact: true }).click();
  assert.match(await page.innerText('.reviews'), /Kai Wong · 已核准.*釐清不一致的內容/s);
  await page.getByRole('button', { name: 'AOS 審核', exact: true }).click();
  assert.match(await page.innerText('.reviews'), /審核狀態未知/);
  if (page.viewportSize().width < 500) await screenshot(page, 'inbox-unknown-mobile');
  assert.equal(await page.locator('.reviews button:not(.offline-open)').count(), 0);
  await page.click('.reviews .offline-open');
  assert.equal(await page.getAttribute('.offline-research', 'data-source'), 'sim');
  await page.click('#back');
  await page.click('#agents');
  await agent(11);
  assert.equal(await status(), '受阻');
  assert.match(await page.innerText('.blocker'), /權限/);
  await command('resolve');
  assert.equal(await cue(), '核對補件');
  assert.equal(await status(), '執行中');
  await command('assign');
  await command('cancel');
  assert.match(await page.innerText('.task'), /權限/);
  await command('assign');
  await page.check('.choices input[value="1"]');
  await page.mouse.move(5, 5);
  if (mode === 'mobile') await screenshot(page, 'assign');
  await command('commit');
  assert.match(await page.innerText('.task'), /臨時權限/);
  assert.equal(await cue(), '閱讀任務 · 接到任務');
  assert.equal(await page.innerText('.percent'), '0%');
  assert.equal(
    await page.evaluate(
      () => document.querySelector('#panel').scrollWidth > document.querySelector('#panel').clientWidth
    ),
    false
  );
  await page.click('#activity');
  assert.match(await page.locator('.timeline .row').first().innerText(), /Elle Reed · 已指派/);
  await page.click('#close');
  console.log('Traditional Chinese approval queue, return, approval, blocker, assignment and timeline passed', mode);
}

async function delayedNavigation() {
  const { page } = await open({ width: 390, height: 844 }, { reducedMotion: 'reduce' });
  let release;
  const ready = new Promise((resolve) => {
    release = resolve;
  });
  await page.route(requestUrl => requestUrl.pathname === '/assets/hq/main.mjs', async (route) => {
    await ready;
    await route.fallback();
  });
  await page.goto(url, { waitUntil: 'commit' });
  await page.locator('#agents').waitFor({ state: 'visible' });
  const disabled = await page.locator('nav button').evaluateAll((buttons) => buttons.map((b) => b.disabled));
  const firstClick = page.click('#agents');
  await delay(150);
  release();
  await firstClick;
  await page.waitForLoadState('load');
  assert.equal(await page.locator('#detail [data-id="13"]').count(), 1, 'first member click must open the roster');
  assert.deepEqual(disabled, [true, true, true, true, true]);
  assert.equal(await page.locator('nav button:disabled').count(), 0);
  await page.close();
  console.log('Navigation waits for module listeners under delayed loading');
}

async function portraitControls() {
  const { page } = await open({ width: 540, height: 1096 }, { reducedMotion: 'reduce', hasTouch: true });
  await page.goto(url);
  await page.waitForSelector('#directory');
  assert.equal(await page.locator('#directory .room').count(), 10);
  await page.tap('#floor');
  await page.tap('#rooms [data-kind="floor"][data-id="1"]');
  const rooms = await page.locator('#directory-floor-1 + .grid .room').all();
  assert.equal(rooms.length, 10);

  for (const room of rooms.slice(0, 6)) {
    const roomId = await room.getAttribute('data-id');
    const title = await room.evaluate((b) => b.innerText.split('編制')[0].trim());
    const { width, height } = await room.boundingBox();
    assert.ok(width > 450 && height >= 44);
    await room.tap({ position: { x: width - 12, y: height / 2 } });
    assert.equal(await page.innerText('#heading'), title);
    assert.match(
      await page.innerText('.summary'),
      roomId === 'reception' ? /^編制 0 人$/ : /^編制 \d+ 人 · 模擬活動 · 已完成 \d+ · 待核准 \d+ · 受阻 \d+$/
    );
    await page.click('#close');
  }
  assert.ok(
    await page.evaluate(() => {
      const rect = (id) => document.getElementById(id).getBoundingClientRect();
      return (
        rect('directory').top > rect('floor').bottom &&
        rect('directory').bottom < rect('simulation').top
      );
    })
  );
  await page.click('#pending');
  assert.ok(await page.isVisible('#detail [data-id="11"]'));
  assert.match(await page.innerText('.guide'), /核准或退回/);
  await page.click('#agents');
  await page.selectOption('.filters select', 'Blocked');
  assert.ok(await page.isVisible('#detail [data-id="11"]'));
  assert.equal(await page.locator('#detail .state:not([data-state="Blocked"])').count(), 0);
  await page.fill('.filters input', '權限');
  assert.equal(await page.locator('#detail .row').count(), 1);

  await page.click('#activity');
  await page.fill('.filters input', 'Elle Reed');
  await page.selectOption('.filters select', 'Blocked');
  assert.match(await page.innerText('.timeline'), /Elle Reed · 受阻/);
  await page.locator('.timeline [data-id="11"]').first().click();
  assert.match(await page.innerText('#floor'), /1F 研究總部/);
  await page.click('#back');
  await page.fill('.filters input', 'no such member');
  assert.match(await page.innerText('#detail'), /找不到/);
  await page.click('#pending');
  await page.click('#detail [data-id="7"]');
  assert.match(await page.innerText('#floor'), /1F 研究總部/);
  await page.click('#settings');
  assert.ok(await page.isDisabled('#quality'));
  assert.match(await page.innerText('#modeHint'), /切換至 3D/);
  assert.ok((await page.locator('#panel').boundingBox()).height < 650);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.click('#retry');
  await rendered(page);
  await page.mouse.move(2, 2);
  await checkSignals(page);
  await screenshot(page, 'portrait');
  const checkPins = async (expected) => {
    const pins = await page
      .locator('.pin:visible')
      .evaluateAll((nodes) => nodes.map((n) => n.getBoundingClientRect().toJSON()));
    assert.equal(pins.length, expected);
    const { width } = page.viewportSize();
    const bottom = (await page.locator('#camera').boundingBox()).y;
    for (const p of pins) {
      assert.ok(p.left >= 0 && p.right <= width && p.bottom < bottom);
      assert.ok(
        !pins.some((q) => q !== p && q.left < p.right && q.right > p.left && q.top < p.bottom && q.bottom > p.top)
      );
    }
  };
  await checkPins(10);
  await page.tap('.pin[data-id=risk]');
  assert.equal(await page.innerText('#heading'), '風險管理部');
  const clearMobile3d = await page.evaluate(() => {
    const r = (s) => document.querySelector(s).getBoundingClientRect();
    const floor = r('#floor'), panel = r('#panel'), sim = r('#simulation');
    return panel.top >= floor.bottom && panel.bottom <= sim.top;
  });
  assert.equal(clearMobile3d, true, 'expanded mobile 3D panel must clear #floor and #simulation');
  await page.tap('#foldPanel');
  assert.ok(await page.isHidden('#detail'));
  assert.match(await page.innerText('#foldPanel'), /風險管理部.*編制 2 人/s);
  assert.ok((await page.locator('#panel').boundingBox()).height < 90);
  await page.tap('#foldPanel');
  await page.locator('#detail .row').first().tap();
  const member = await page.innerText('.identity b');
  await page.locator('#detail > .link').last().scrollIntoViewIfNeeded();
  const offset = await page.locator('#panel').evaluate(p => p.scrollTop);
  await page.tap('#foldPanel');
  assert.ok((await page.innerText('#foldPanel')).includes(member));
  await screenshot(page, 'member-compact');
  await page.keyboard.press('Escape');
  assert.equal(await page.innerText('.identity b'), member);
  assert.equal(await page.locator('#panel').evaluate(p => p.scrollTop), offset);
  await page.locator('#panel').evaluate(p => { p.scrollTop = 0; });
  await page.tap('.locate-person');
  assert.equal(await page.getAttribute('#foldPanel', 'aria-expanded'), 'false');
  assert.ok((await page.innerText('#foldPanel')).includes(member));
  assert.ok(parseInt(await page.innerText('#zoom')) >= 200);
  await page.click('#close');
  await page.tap('#tasks');
  const fold = page.locator('#foldPanel');
  await page.selectOption('.research-plan select', 'tw-close');
  await fold.tap();
  assert.equal(await fold.getAttribute('aria-expanded'), 'false');
  assert.match(await fold.innerText(), /AOS 任務.*公開監控.*狀態未知/s);
  assert.ok(await page.isHidden('#detail'));
  assert.ok((await page.locator('#panel').boundingBox()).height < 90);
  await screenshot(page, 'tasks-compact-mobile');
  await page.keyboard.press('Escape');
  assert.equal(await page.inputValue('.research-plan select'), 'tw-close');
  await page.getByRole('button', { name: '研究成果', exact: true }).tap();
  await fold.tap();
  assert.match(await fold.innerText(), /研究成果.*審核狀態未知/s);
  await fold.tap();
  await page.getByRole('button', { name: '模擬任務', exact: true }).tap();
  await page.selectOption('.sim-tasks select', 'assigned');
  await fold.tap();
  assert.match(await fold.innerText(), /模擬任務.*我指派的.*無符合任務/s);
  await fold.tap();
  assert.equal(await page.inputValue('.sim-tasks select'), 'assigned');
  await page.click('#close');
  await page.click('#plus');
  await page.keyboard.press('r');
  assert.equal(await page.innerText('#zoom'), '100%');
  await page.click('#agents');
  await page.focus('.filters input');
  await page.keyboard.type('r+e');
  assert.equal(await page.inputValue('.filters input'), 'r+e');
  assert.equal(await page.innerText('#zoom'), '100%');
  await page.click('#close');
  await page.focus('canvas');
  await page.keyboard.press('Space');
  assert.equal(await page.getByLabel('暫停模擬').count(), 1);
  await page.keyboard.press('Space');
  const client = await page.context().newCDPSession(page);
  const touch = (type, xs) =>
    client.send('Input.dispatchTouchEvent', { type, touchPoints: xs.map((x, id) => ({ x, y: 580, id })) });
  await touch('touchStart', [215, 325]);
  await touch('touchMove', [170, 370]);
  await touch('touchEnd', []);
  assert.ok(parseInt(await page.innerText('#zoom')) > 140);
  assert.equal(await page.isVisible('#panel'), false);
  await page.click('#reset');
  await page.click('#speed [value="2"]');
  await page.click('#settings');
  await page.selectOption('#quality', 'Low');
  await page.selectOption('#resolution', '.85');
  await page.uncheck('#showLabels');
  await page.uncheck('#reduced');
  assert.equal(await page.evaluate(() => sessionStorage.getItem('hq.display.v1').includes('r+e')), false);
  await page.reload();
  await rendered(page);
  assert.equal(await page.innerText('#speed [aria-pressed=true]'), '2×');
  assert.equal(await page.inputValue('#quality'), 'Low');
  assert.equal(await page.inputValue('#resolution'), '.85');
  assert.equal(await page.isChecked('#reduced'), false);
  assert.equal(await page.isVisible('#labels'), false);
  await page.click('#tags');
  for (const width of [320, 390, 430]) {
    const current = await count(page);
    await page.setViewportSize({ width, height: width === 320 ? 700 : width === 430 ? 932 : 844 });
    await page.waitForFunction((w) => document.querySelector('canvas').width === Math.floor(w * 0.6 * 0.85), width);
    await rendered(page, current);
    await checkPins(10);
  }
  await page.click('#viewMode');
  await page.waitForSelector('#directory');
  await page.reload();
  await page.waitForSelector('#directory');
  assert.equal(await page.locator('canvas').getAttribute('data-renderer'), 'status');
  for (const width of [320, 375, 390, 421, 540, 1081, 1121, 1152, 1200, 1201, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    assert.ok(
      await page.evaluate(() => {
        const rect = (s) => document.querySelector(s).getBoundingClientRect();
        const brand = rect('.brand'),
          nav = rect('nav'),
          tools = rect('.options');
        return (
          tools.right <= innerWidth &&
          nav.left >= 0 &&
          nav.right <= innerWidth &&
          (brand.bottom <= nav.top || brand.right <= nav.left) &&
          (tools.bottom <= nav.top || tools.left >= nav.right) &&
          brand.right <= tools.left
        );
      }),
      'header controls overlap at ' + width
    );
  }
  await page.evaluate(() => sessionStorage.setItem('hq.display.v1', '{'));
  await page.setViewportSize({ width: 540, height: 1096 });
  await page.reload();
  await page.waitForSelector('#directory');
  assert.equal(await page.innerText('#speed [aria-pressed=true]'), '1×');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => sessionStorage.setItem('hq.display.v1', JSON.stringify({ mode: '3d', reduced: true, labels: true })));
  const quantKey = 'quant-' + crypto.randomUUID();
  await page.addInitScript(id => {
    if (location.hash !== '#' + id) return;
    const channel = window.quantCompactFixture = new BroadcastChannel(id);
    channel.onmessage = event => {
      if (event.data !== 'READ') return;
      const sent = Date.now();
      channel.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 1000,
        gmm: 'OK', alignment: 'OK', factor: 'RESEARCH_ONLY', acf: 'CLEAR', mc: 'RESEARCH_ONLY', mcAt: sent - 1000 });
    };
  }, quantKey);
  await page.goto(url + '?compact#' + quantKey);
  await rendered(page);
  await page.locator('.quant-status[data-source="live"]').waitFor();
  await fold.tap();
  assert.equal(await fold.getAttribute('data-source'), 'live');
  assert.match(await fold.innerText(), /量化研究部.*LIVE · 終端機已連線/s);
  assert.equal(await page.locator('.pin[data-id="quant"].quant-live').count(), 1);
  await delay(5);
  await page.evaluate(() => {
    window.quantCompactFixture.onmessage = null;
    const sent = Date.now();
    window.quantCompactFixture.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 8 * 86400000,
      gmm: 'OK', alignment: 'OK', factor: 'RESEARCH_ONLY', acf: 'CLEAR', mc: 'STALE', mcAt: null });
  });
  await page.locator('#foldPanel[data-source="stale"]').waitFor();
  assert.match(await fold.innerText(), /量化研究部.*資料已過期/s);
  assert.doesNotMatch(await fold.innerText(), /LIVE/);
  assert.equal(await page.locator('.pin[data-id="quant"].quant-live').count(), 0);
  assert.equal(await page.locator('.pin[data-id="quant"][data-source="stale"]').count(), 1);
  await page.evaluate(() => {
    window.quantCompactFixture.postMessage(null);
    window.quantCompactFixture.close();
  });
  await page.locator('#foldPanel[data-source="unknown"]').waitFor();
  assert.match(await fold.innerText(), /量化研究部.*終端機未連線/s);
  assert.equal(await page.locator('.pin[data-id="quant"].quant-live').count(), 0);
  await fold.tap();
  assert.equal(await fold.getAttribute('data-source'), null);
  await page.locator('.quant-status[data-source="unknown"]').waitFor();
  await page.evaluate(() => {
    const portfolio = 'synthetic-mobile-daily';
    const stream = crypto.randomUUID();
    const run_id = crypto.randomUUID();
    const changed_at = Date.now() - 1000;
    let seq = 0;
    window.dailyCompactFixture = {
      day: new Date(Date.now() + 28800000).toISOString().slice(0, 10),
      status: 'DENIED',
    };
    window.riskCompactFixture = { status: 'ALERT' };
    const priorTaskRun = crypto.randomUUID();
    const priorTaskReq = crypto.randomUUID();
    window.tasksCompactFixture = {};
    const snapshot = name => {
      if (name === 'dept.json') return { version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq: ++seq,
        run_id, phase: 'COMPLETE', changed_at, updated_at: Date.now() };
      if (name === 'daily.json') return { version: 'AOS_DAILY_MONITOR_V1', stream,
        day: window.dailyCompactFixture.day, status: window.dailyCompactFixture.status };
      if (name === 'risk.json') {
        const day = window.riskCompactFixture.day ?? new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(Date.now());
        return { version: 'AOS_RISK_STATUS_V1', stream, run_id, changed_at, day,
          status: window.riskCompactFixture.status, ...(window.riskCompactFixture.extra ?? {}) };
      }
      if (name === 'tasks.json') {
        const day = window.tasksCompactFixture.day ?? new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(Date.now());
        return {
          version: 'AOS_TASK_HISTORY_V1', stream, day,
          tasks: [
            { request_id: priorTaskReq, run_id: priorTaskRun, kind: 'HOLDINGS',
              started_at: changed_at - 4, finished_at: changed_at - 2, state: 'COMPLETE' },
            { request_id: null, run_id, kind: 'DAILY',
              started_at: changed_at - 1, finished_at: changed_at, state: 'COMPLETE', ...(window.tasksCompactFixture.extra ?? {}) },
          ],
        };
      }
      return {};
    };
    let reply = { nonce: crypto.randomUUID() };
    window.showDirectoryPicker = async () => ({
      name: 'hq-owner-mob00001',
      getFileHandle: async name => ({
        getFile: async () => new File([JSON.stringify(name === 'owner.json' ?
          { version: 'HQ_OWNER_V1', portfolio } : name === 'reply.json' ? reply : snapshot(name))], name),
        createWritable: async () => ({
          write: async raw => {
            const command = JSON.parse(raw);
            if (command.nonce !== reply.nonce || command.action !== 'list') throw Error();
            reply = { id: command.id, nonce: crypto.randomUUID(), ok: true, grants: [], checked: Date.now(),
              terminal: ['positions', 'transactions'], twClose: true, dailyAvailable: true, autoDaily: true };
          },
          close: async () => {},
        }),
      }),
    });
  });
  await page.click('#settings');
  await page.click('#privateGrants');
  await page.click('.grants > .grant-connect');
  await page.locator('.dept-status[data-live="true"]').waitFor({ timeout: 8000 });
  await page.click('#tasks');
  await page.locator('.team-task .daily-status[data-state="alert"]').waitFor({ timeout: 5000 });
  await fold.tap();
  await page.locator('#foldPanel[data-daily="alert"]').waitFor();
  const compactAlert = await fold.innerText();
  assert.match(compactAlert, /AOS 任務.*本機日報異常 · 已暫停/s);
  assert.doesNotMatch(compactAlert, /最近完成/);
  await screenshot(page, 'tasks-daily-compact-mobile');
  await page.evaluate(() => { window.dailyCompactFixture.status = 'RETRY'; });
  await page.locator('#foldPanel[data-daily="retry"]').waitFor({ timeout: 5000 });
  assert.match(await fold.innerText(), /本機日報等待重試.*18:35 補試/);
  await page.evaluate(() => { window.dailyCompactFixture.day = '2020-01-01'; });
  await page.locator('#foldPanel[data-daily="unverified"]').waitFor({ timeout: 5000 });
  assert.match(await fold.innerText(), /本機日報無法核對/);
  assert.doesNotMatch(await fold.innerText(), /18:35 補試/);
  await fold.tap();
  const mobileTaskHistory = page.locator('.team-task .live-task-history');
  await mobileTaskHistory.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await mobileTaskHistory.locator('summary').innerText(), /本機研究當日歷史（2）/);
  await mobileTaskHistory.locator('summary').click();
  assert.equal(await mobileTaskHistory.locator('.task-history-row').count(), 2);
  assert.match(await mobileTaskHistory.innerText(), /個人研究日報.*自動日報 · 本次.*本機報告完成.*持倉分析.*手動派送 · 歷史/s);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await page.evaluate(() => { window.tasksCompactFixture.extra = { amount: 999 }; });
  await mobileTaskHistory.waitFor({ state: 'hidden', timeout: 5000 });
  const riskLine = page.locator('.team-task .risk-task-line[data-risk="alert"]');
  await riskLine.waitFor({ timeout: 5000 });
  assert.match(await riskLine.innerText(), /本次研究風險提醒 · 有提醒/);
  await riskLine.click();
  assert.equal(await page.innerText('#heading'), '風險管理部');
  await page.locator('.risk-status[data-source="live"][data-risk="alert"]').waitFor();
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, 'risk-alert-mobile');
  await fold.tap();
  await page.locator('#foldPanel[data-risk="alert"]').waitFor();
  assert.match(await fold.innerText(), /風險管理部.*本次研究 · 個人風險提醒：有提醒/s);
  await page.evaluate(() => { window.riskCompactFixture = { status: 'UNVERIFIED' }; });
  await page.locator('#foldPanel[data-risk="unverified"]').waitFor({ timeout: 5000 });
  assert.match(await fold.innerText(), /無法核對/);
  await page.evaluate(() => { window.riskCompactFixture = { status: 'ALERT', extra: { amount: 999 } }; });
  await page.locator('#foldPanel:not([data-risk])').waitFor({ timeout: 5000 });
  assert.match(await fold.innerText(), /風險管理部.*編制 2 人/s);
  await fold.tap();
  const riskCleared = page.locator('.risk-status[data-source="unknown"][data-risk="none"]');
  await riskCleared.waitFor();
  assert.match(await riskCleared.innerText(), /尚無本次研究狀態/);
  assert.doesNotMatch(await riskCleared.innerText(), /999|正常|未啟用/);
  await page.click('#settings');
  await page.click('#privateGrants');
  await page.click('.dept-disconnect');
  await page.click('#tasks');
  await fold.tap();
  assert.equal(await fold.getAttribute('data-daily'), null);
  const compactUnknown = await fold.innerText();
  assert.match(compactUnknown, /狀態未知/);
  assert.doesNotMatch(compactUnknown, /本機日報|無法核對|18:35|已暫停/);
  await page.close();
  console.log('Portrait labels, department targets, search, filters, preferences, shortcuts and pinch passed');
}

async function storageFallback() {
  const { page } = await open({ width: 375, height: 800 }, { reducedMotion: 'reduce' });
  await page.addInitScript(() => {
    Object.defineProperty(window, 'sessionStorage', {
      get() {
        throw new DOMException('Blocked', 'SecurityError');
      },
    });
  });
  await page.goto(url);
  await page.click('#pending');
  await page.click('#detail [data-id="13"]');
  await page.click('[data-command="approve"]');
  assert.equal(await page.innerText('#detail .state'), '已完成');
  await page.click('[data-command="assign"]');
  await page.click('[data-command="commit"]');
  await page.click('[data-command="submit"]');
  await page.click('#pending');
  const item = page.locator('.review-item').filter({ hasText: 'Kai Wong' });
  await item.locator('summary').click();
  assert.ok(await item.locator('.return').isDisabled());
  await item.locator('select').selectOption('0');
  assert.ok(await item.locator('.confirm').isDisabled());
  await item.locator('.return').click();
  assert.match(await page.innerText('.feedback'), /模擬.*已退回.*補齊缺漏項目/);
  await page.click('#agents');
  await page.click('#detail [data-id="13"]');
  await page.click('[data-command="submit"]');
  await page.click('#pending');
  await item.locator('summary').click();
  await item.locator('.confirm').click();
  assert.match(await page.innerText('.feedback'), /模擬.*已核准/);
  await page.click('#agents');
  await page.click('#detail [data-id="13"]');
  assert.equal(await page.innerText('#detail .state'), '已完成');
  await page.click('#settings');
  assert.match(await page.innerText('#retention'), /停用暫存/);
  await page.click('#diagnostics summary');
  const wasNight = (await page.locator('#stage.night').count()) > 0;
  const beforeDay = await page.innerText('#day');
  assert.match(beforeDay, /^臺北 \d{2}\/\d{2}$/);
  assert.match(await page.innerText('#time'), /^\d{2}:\d{2}:\d{2}$/);
  await page.click('#jumpTime');
  await page.waitForSelector(wasNight ? '#stage:not(.night)' : '#stage.night');
  assert.equal(await page.innerText('#day'), beforeDay);
  assert.match(await page.innerText('#time'), /^\d{2}:\d{2}:\d{2}$/);
  await page.click('#jumpTime');
  await page.waitForSelector(wasNight ? '#stage.night' : '#stage:not(.night)');
  assert.equal(await page.innerText('#day'), beforeDay);
  await page.close();
  console.log('Tab storage denial leaves an operational in-memory office');
}

async function syntheticResearch(page, mobile) {
  const samples = JSON.parse(execFileSync('python3', ['-m', 'aos.hq_task_contract'], { encoding: 'utf8' }));
  await page.click('#tasks');
  await page.click('.task-board .offline-open:visible');
  const panel = page.locator('.offline-research');
  const upload = (selector, data) => panel.locator(selector).setInputFiles({
    name: 'samples.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data)),
  });
  await upload(':scope > .file-choice input', samples);
  const pending = panel.locator('[data-status="AWAITING_REVIEW"]');
  await pending.locator('summary').first().click();
  assert.equal(await panel.locator('.research-card').count(), 10);
  assert.equal(await panel.locator('.review-request').count(), 1);
  await pending.locator('.task-proof summary').click();
  assert.match(await pending.innerText(), /缺少第二個獨立來源.*SYNTHETIC_HOLDINGS/s);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  if (mobile) await screenshot(page, 'synthetic-evidence-mobile');
  await page.click('#tasks');
  await page.getByRole('button', { name: '研究成果', exact: true }).click();
  assert.equal(await page.locator('.research-team button').count(), 3);
  await page.locator('.research-team button').filter({ hasText: 'Ravi Sen' }).click();
  assert.match(await page.innerText('.member-research'), /研究稽核.*缺少第二個獨立來源/s);
  assert.equal(await page.locator('.handoff-peer').count(), 0);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'research-role-mobile' : 'research-role-desktop');
  await page.click('.member-research .private-entry');
  assert.match(await page.innerText('.grant-context'), /研究稽核/);
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  await page.click('#back');
  await page.click('.member-research .offline-open');
  assert.equal(await panel.locator('.research-card').count(), 3);
  assert.doesNotMatch(await panel.innerText(), /CIO ·|CRO ·/);
  await pending.locator('summary').first().click();
  await pending.locator('select').selectOption('CHECK_METHOD');
  await pending.locator('button').click();
  await panel.locator('.command-row').waitFor();
  assert.match(await panel.innerText(), /模擬草稿未送出/);
  assert.equal(await pending.count(), 1);
  if (!mobile) await screenshot(page, 'synthetic-request-desktop');
  await upload('.command-row input', samples.returned);
  await panel.getByText('模擬 · 資料不可驗證').waitFor();
  assert.equal(await panel.locator('.research-card').count(), 0);
  await page.click('#back');
  assert.doesNotMatch(await page.innerText('.member-research'), /缺少第二個獨立來源/);
  await page.click('#agents');
  const query = page.locator('.filters input');
  await query.fill('CIO');
  assert.match(await page.innerText('.members'), /Noah Kim/);
  await query.fill('CRO');
  assert.match(await page.innerText('.members'), /Aria Roy/);
  await page.click('#close');
}

async function taskCenter(page, mobile) {
  await page.click('#tasks');
  assert.equal(await page.innerText('#heading'), '任務中心');
  assert.ok(await page.isHidden('#foldPanel'));
  assert.equal(await page.getAttribute('.public-task', 'data-source'), 'unknown');
  assert.equal(await page.locator('.public-task progress').count(), 0);
  const teamTask = page.locator('.team-task');
  assert.match(await teamTask.innerText(), /尚未連接持有人服務/);
  assert.equal(await teamTask.locator('.phase-history').isVisible(), false);
  assert.equal(await page.locator('.active-research').count(), 0);
  assert.equal(await teamTask.locator('progress, [data-command]').count(), 0);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  if (mobile) await screenshot(page, 'team-task-mobile');
  await teamTask.getByRole('button', { name: '核對私人授權' }).click();
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  await page.click('#back');
  const plan = page.locator('.research-plan');
  const intent = plan.locator('.research-intent');
  await intent.fill('幫我產生今天的日報');
  assert.equal(await plan.locator('select').inputValue(), 'daily');
  assert.match(await plan.locator('.intent-hint').innerText(), /尚未送出/);
  await intent.fill('幫我產生今天的日報並下單');
  assert.equal(await plan.locator('select').inputValue(), '');
  assert.ok(await plan.locator('.primary').isDisabled());
  await intent.fill('請分析我的持倉');
  assert.equal(await plan.locator('select').inputValue(), 'holdings');
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await plan.locator('.primary').click();
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  await page.click('#back');
  await plan.locator('select').selectOption('2');
  await plan.locator('.primary').click();
  assert.match(await plan.innerText(), /CRO 風控長.*範例草稿 · 未送出/s);
  assert.equal(await plan.locator('.primary').isDisabled(), true);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  if (mobile) await screenshot(page, 'tasks-draft-mobile');
  await page.click('.draft-list button');
  assert.equal(await page.locator('.daily-guide').isVisible(), false);
  await plan.locator('select').selectOption('holdings');
  await page.getByRole('button', { name: '研究成果', exact: true }).click();
  const guide = page.locator('.daily-guide');
  await guide.waitFor({ state: 'visible' });
  const guideText = await guide.innerText();
  assert.match(guideText, /不假設已登入.*雲端已啟用.*今日已交付/);
  assert.match(guideText, /--tw-close.*--auto-daily.*私人終端機/);
  assert.match(guideText, /AGENT → 研究工作台 → 查看最新日報/);
  assert.match(guideText, /缺件或失敗.*舊報告/);
  const terminalLink = guide.locator('.daily-terminal');
  assert.equal(await terminalLink.getAttribute('href'), './index.html');
  assert.equal(await terminalLink.getAttribute('target'), '_blank');
  assert.equal(await terminalLink.getAttribute('rel'), 'noopener noreferrer');
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'daily-guide-mobile' : 'daily-guide-desktop');
  await guide.locator('.daily-local').click();
  assert.match(await page.innerText('.grant-context'), /--tw-close.*產生個人研究日報.*不會授權或產生日報/);
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  assert.equal(await page.locator('.grant-daily').count(), 0);
  await page.click('#back');
  assert.equal(await page.getByRole('button', { name: '研究成果', exact: true }).getAttribute('aria-pressed'), 'true');
  assert.equal(await guide.isVisible(), true);
  await page.getByRole('button', { name: 'AOS 任務', exact: true }).click();
  assert.equal(await guide.isVisible(), false);
  assert.equal(await plan.locator('select').inputValue(), 'holdings');
  await plan.locator('select').selectOption('tw-close');
  assert.equal(await plan.locator('.primary').innerText(), '核對盤後分析授權');
  await plan.locator('select').selectOption('daily');
  assert.equal(await plan.locator('.primary').innerText(), '核對日報授權');
  await page.getByRole('button', { name: '模擬任務', exact: true }).click();
  assert.equal(await guide.isVisible(), false);
  assert.equal(await teamTask.isVisible(), false);
  assert.equal(await page.locator('.sim-tasks progress').count(), 15);
  assert.doesNotMatch(await page.innerText('.sim-tasks'), /Sofia Diaz/);
  await page.selectOption('.sim-tasks select', 'assigned');
  assert.match(await page.innerText('.sim-tasks'), /無符合任務/);
  await page.selectOption('.sim-tasks select', 'Awaiting approval');
  await page.click('.sim-tasks [data-id="13"]');
  await page.click('[data-command="assign"]');
  assert.match(await page.innerText('.choices'), /Kai Wong/);
  await page.keyboard.press('Escape');
  await page.click('#back');
  assert.equal(await page.inputValue('.sim-tasks select'), 'Awaiting approval');
  await page.click('#close');
}

async function monitorProjection(page, mobile) {
  const [idle, running, done] = JSON.parse(execFileSync('python3', ['-c',
    "import runpy; runpy.run_path('tests/hq_monitor_cases.py')"], { encoding: 'utf8' }));
  if (!mobile) await page.evaluate(data => {
    window.snapshot = data;
    window.showOpenFilePicker = async () => [{
      getFile: async () => new File([JSON.stringify({ ...window.snapshot, at: Date.now() - 10 })], 'hq.json'),
    }];
  }, idle);
  await page.locator('#directory .row').filter({ hasText: 'Sofia Diaz' }).click();
  const status = page.locator('.monitor-status');
  assert.match(await status.innerText(), /狀態未知/);
  assert.equal(await page.locator('#detail [data-command]').count(), 0);
  if (!mobile) {
    await page.getByText('連接本機監控', { exact: true }).click();
    await status.filter({ hasText: '真實待命' }).waitFor({ timeout: 6000 });
    await page.evaluate(data => { window.snapshot = data; }, running);
    await status.filter({ hasText: '真實執行中' }).waitFor({ timeout: 6000 });
    await screenshot(page, 'monitor-live');
    await page.click('#agents');
    await page.selectOption('.member-source', 'live');
    assert.match(await page.innerText('.members'), /Sofia Diaz/);
    await page.click('#tasks');
    assert.equal(await page.getAttribute('.public-task', 'data-source'), 'live');
    assert.match(await page.innerText('.public-task'), /真實執行中.*開始執行/s);
    await screenshot(page, 'tasks-live-desktop');
    await page.click('.public-task');
    await page.evaluate(data => { window.snapshot = data; }, done);
    await page.getByText('最近執行 · 已發布').waitFor({ timeout: 6000 });
    await page.click('#tasks');
    await page.getByRole('button', { name: '研究成果', exact: true }).click();
    assert.equal(await page.getAttribute('.research-reader', 'data-source'), 'live');
    await screenshot(page, 'report-live-desktop');
    await page.click('.research-reader .link');
  }
  const upload = data => page.locator('.monitor-panel input').setInputFiles({
    name: 'hq.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data)),
  });
  await upload(done);
  await page.locator('.monitor-status', { hasText: '紀錄回放' }).waitFor();
  await page.click('.monitor-result summary');
  assert.match(await page.innerText('.monitor-result pre'), /22,832.06/);
  assert.ok(await page.locator('.monitor-panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  if (mobile) await screenshot(page, 'monitor-replay-mobile');
  await page.click('#agents');
  await page.selectOption('.member-source', 'stale');
  assert.match(await page.innerText('.members'), /Sofia Diaz/);
  await page.locator('.members .row').first().click();
  await page.click('#back');
  assert.equal(await page.inputValue('.member-source'), 'stale');
  await page.click('#tasks');
  assert.equal(await page.getAttribute('.public-task', 'data-source'), 'stale');
  assert.match(await page.innerText('.public-task'), /紀錄回放.*已發布/s);
  const results = page.getByRole('button', { name: '研究成果', exact: true });
  await results.click();
  const reader = page.locator('.research-reader');
  assert.match(await reader.innerText(), /紀錄回放.*2025-01-02.*22,832.06/s);
  assert.equal(await reader.locator('a, [data-command]').count(), 0);
  await reader.locator('.report-evidence summary').click();
  assert.equal(await reader.locator('li').count(), 3);
  assert.ok((await reader.innerText()).includes(done.run.pin));
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  if (mobile) await screenshot(page, 'report-evidence-mobile');
  await reader.locator('.link').click();
  await upload({ ...done, run: { ...done.run, brief: 'YmFk' } });
  await page.locator('.monitor-status', { hasText: '資料不可驗證' }).waitFor();
  assert.equal(await page.locator('.monitor-result pre').count(), 0);
  await page.click('#back');
  assert.match(await reader.innerText(), /資料不可驗證/);
  assert.equal(await reader.locator('.report-body, .report-evidence, pre').count(), 0);
  await page.click('#close');
}

async function closeProjection(page, mobile) {
  await page.evaluate(small => {
    const portfolio = 'synthetic-close';
    const stream = crypto.randomUUID();
    const changed_at = Date.now();
    let seq = 0;
    window.dailyFixture = {
      day: new Date(Date.now() + 28800000).toISOString().slice(0, 10),
      status: small ? 'DENIED' : 'RETRY',
    };
    const snapshot = name => {
      if (name === 'dept.json') return { version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq: ++seq,
        run_id: null, phase: 'STANDBY', changed_at, updated_at: Date.now() };
      if (name === 'daily.json') return { version: 'AOS_DAILY_MONITOR_V1', stream,
        day: window.dailyFixture.day, status: window.dailyFixture.status };
      return {};
    };
    const grants = ['CIO', 'CRO', 'AUDITOR'].flatMap(agent =>
      ['positions', 'transactions'].map(field => ({ agent, field, portfolio, id: crypto.randomUUID(),
        purpose: 'research', status: 'active', granted: Date.now(), revoked: null })));
    if (small) grants.pop();
    let reply = { nonce: crypto.randomUUID() };
    window.showDirectoryPicker = async () => ({
      name: 'hq-owner-sample01',
      getFileHandle: async name => ({
        getFile: async () => new File([JSON.stringify(name === 'owner.json' ?
          { version: 'HQ_OWNER_V1', portfolio } : name === 'reply.json' ? reply : snapshot(name))], name),
        createWritable: async () => ({
          write: async raw => {
            const command = JSON.parse(raw);
            if (command.nonce !== reply.nonce || !['list', 'analyze'].includes(command.action)) throw Error();
            reply = { id: command.id, nonce: crypto.randomUUID(), ok: true, grants, checked: Date.now(),
              terminal: ['positions', 'transactions'], twClose: true, dailyAvailable: true, autoDaily: true };
            if (command.action === 'analyze') {
              reply.analyzed = command.targets;
              if (command.daily === true) reply.daily = true;
              reply.sessions = ['2026-07-09', '2026-07-13'];
            }
          },
          close: async () => {},
        }),
      }),
    });
  }, mobile);
  await page.click('#tasks');
  const plan = page.locator('.research-plan');
  const draftsBefore = await plan.locator('.draft-list').innerText();
  await plan.locator('select').selectOption('daily');
  assert.match(await plan.locator('p').first().innerText(), /六份.*Muse.*私人終端機/);
  assert.equal(await plan.locator('.draft-note').isVisible(), false);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await plan.getByRole('button', { name: '核對日報授權' }).click();
  assert.match(await page.innerText('.grant-context'), /--tw-close.*產生個人研究日報/);
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  assert.equal(await page.locator('.grant-daily').count(), 0);
  await page.click('#back');
  assert.equal(await plan.locator('select').inputValue(), 'daily');
  assert.equal(await plan.locator('.draft-list').innerText(), draftsBefore);
  await plan.locator('select').selectOption('tw-close');
  assert.match(await plan.innerText(), /持倉.*交易紀錄.*六份/);
  assert.equal(await plan.locator('.draft-note').isVisible(), false);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await plan.getByRole('button', { name: '核對盤後分析授權' }).click();
  assert.match(await page.innerText('.grant-context'), /--tw-close/);
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  assert.equal(await page.locator('.close-panel').count(), 0);
  await page.click('.grants > .grant-connect');
  await page.locator('.dept-status').filter({ hasText: mobile ? '定期監控授權' : '18:35 補試' }).waitFor();
  await screenshot(page, mobile ? 'daily-denied-mobile' : 'daily-retry-desktop');
  const panel = page.locator('.close-panel');
  await panel.waitFor();
  assert.equal(await page.locator('.grant-analyze').count(), 0);
  assert.equal(await page.isDisabled('.grant-close'), mobile);
  assert.equal(await page.isDisabled('.grant-daily'), mobile);
  if (mobile) assert.match(await panel.innerText(), /缺交易紀錄/);
  else {
    page.once('dialog', dialog => dialog.accept());
    await page.click('.grant-close');
    await panel.getByText(/2026-07-09 → 2026-07-13/).waitFor();
    assert.equal(await panel.getByText('已完成', { exact: true }).count(), 3);
  }
  await panel.scrollIntoViewIfNeeded();
  assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'close-missing-mobile' : 'close-complete-desktop');
  if (!mobile) {
    page.once('dialog', dialog => dialog.accept());
    await page.click('.grant-daily');
    await page.locator('.grant-status').filter({ hasText: '個人研究日報已產生' }).waitFor();
    await screenshot(page, 'personal-daily-desktop');
  }
  await page.click('#back');
  const teamTask = page.locator('.team-task');
  const splitDept = teamTask.locator('.dept-status');
  const splitDaily = teamTask.locator('.daily-status');
  await splitDaily.waitFor({ state: 'visible' });
  assert.doesNotMatch(await splitDept.innerText(), /自動日報/);
  assert.equal(await splitDaily.getAttribute('data-state'), mobile ? 'alert' : 'retry');
  assert.match(await splitDaily.innerText(), mobile ? /本機自動日報 · 異常 · 已暫停，請核對定期監控授權與登入/ : /本機自動日報 · 等待重試 · 行情缺件或逾時，18:35 補試/);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'tasks-daily-alert-mobile' : 'tasks-daily-retry-desktop');
  await page.evaluate(() => { window.dailyFixture.day = '2020-01-01'; });
  await teamTask.locator('.daily-status[data-state="unverified"]').waitFor({ timeout: 5000 });
  const unverifiedText = await splitDaily.innerText();
  assert.match(unverifiedText, /無法核對.*非雲端回執/);
  assert.doesNotMatch(unverifiedText, /定期監控授權|18:35 補試/);
  await page.evaluate(() => {
    window.dailyFixture.day = new Date(Date.now() + 28800000).toISOString().slice(0, 10);
    window.dailyFixture.status = 'DELIVERED';
  });
  await teamTask.locator('.daily-status[data-state="ok"]').waitFor({ timeout: 5000 });
  assert.match(await splitDaily.innerText(), /已送至私人終端機.*僅本機通知.*非雲端回執/);
  await plan.getByRole('button', { name: '核對盤後分析授權' }).click();
  await page.click('.dept-disconnect');
  await page.click('#back');
  assert.match(await splitDept.innerText(), /狀態未知/);
  assert.equal(await splitDaily.isVisible(), false);
  assert.equal(await splitDaily.textContent(), '');
  assert.equal(await plan.locator('select').inputValue(), 'tw-close');
  assert.equal(await plan.locator('.draft-list').innerText(), draftsBefore);
  await page.click('#close');
}

async function grantProjection(page, mobile) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'hq-grants-'));
  const args = mobile ? ['-m', 'aos.owner_grants', root, 'demo'] : ['-c', [
    'from aos.terminal_read import TerminalSession, serve, Path, sys',
    'from unittest.mock import patch',
    'with patch("aos.terminal_read.HTTPSConnection", side_effect=TimeoutError):',
    '    serve(TerminalSession(Path(sys.argv[1]), "00000000-0000-4000-8000-000000000001", "sb_publishable_fixture", "a.b.c"))',
  ].join('\n'), root];
  const service = spawn('python3', args, { stdio: ['ignore', 'pipe', 'inherit'] });
  const accept = dialog => dialog.accept();
  page.on('dialog', accept);
  try {
    const lines = createInterface({ input: service.stdout });
    const { value: folder } = await lines[Symbol.asyncIterator]().next();
    assert.equal(path.dirname(folder), root);
    let fixture, fixtureMeta;
    await page.exposeFunction('readGrantFile', name => {
      assert.ok(['owner.json', 'reply.json'].includes(name) || (!mobile && ['dept.json', 'inbox.json', 'risk.json', 'tasks.json'].includes(name)));
      if (fixture && name === 'dept.json') {
        fixture.seq++;
        fixture.updated_at = Date.now();
        return JSON.stringify(fixture);
      }
      if (fixture && name === 'inbox.json') return JSON.stringify({
        version: 'AOS_OWNER_INBOX_V1', stream: fixture.stream, run_id: fixture.run_id,
        changed_at: fixture.changed_at, status: fixture.phase === 'COMPLETE' ? 'AWAITING_REVIEW' : 'EMPTY',
      });
      if (name === 'risk.json') return fixture && fixture.phase === 'COMPLETE' ? JSON.stringify({
        version: 'AOS_RISK_STATUS_V1', stream: fixture.stream, run_id: fixture.run_id,
        changed_at: fixture.changed_at,
        day: new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(Date.now()),
        status: 'ALERT',
      }) : '';
      if (name === 'tasks.json') {
        if (fixture && fixtureMeta) {
          return JSON.stringify({
            version: 'AOS_TASK_HISTORY_V1',
            stream: fixture.stream,
            day: new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(Date.now()),
            tasks: [
              { request_id: null, run_id: fixtureMeta.priorRun, kind: 'DAILY',
                started_at: fixtureMeta.startedAt - 4, finished_at: fixtureMeta.startedAt - 2, state: 'BLOCKED' },
              { request_id: fixtureMeta.requestId, run_id: fixture.run_id, kind: 'HOLDINGS',
                started_at: fixtureMeta.startedAt,
                finished_at: fixture.phase === 'COMPLETE' ? fixture.changed_at : null,
                state: fixture.phase === 'COMPLETE' ? 'COMPLETE' : 'RUNNING' },
            ],
          });
        }
        const taskPath = path.join(folder, name);
        return fs.existsSync(taskPath) ? fs.readFileSync(taskPath, 'utf8') : '';
      }
      return fs.readFileSync(path.join(folder, name), 'utf8');
    });
    await page.exposeFunction('writeGrantFile', text => {
      const temp = path.join(folder, 'request.tmp');
      fs.writeFileSync(temp, text);
      fs.renameSync(temp, path.join(folder, 'request.json'));
    });
    await page.evaluate(name => {
      window.showDirectoryPicker = async () => ({
        name,
        getFileHandle: async key => ({
          getFile: async () => new File([await window.readGrantFile(key)], key),
          createWritable: async () => {
            let text;
            return {
              write: async data => { text = data; },
              close: () => window.writeGrantFile(text),
            };
          },
        }),
      });
    }, path.basename(folder));
    await page.click('#settings');
    await page.click('#privateGrants');
    assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
    await page.click('.grants > .grant-connect');
    const standby = page.locator('.dept-status').filter({ hasText: 'LIVE · 持有人服務待命' });
    if (!mobile) await standby.waitFor({ timeout: 8000 });
    await page.getByText('確認授權範圍', { exact: true }).click();
    const active = page.locator('.grant-item[data-status="active"]');
    await active.waitFor();
    assert.match(await active.innerText(), /持倉 · 個人研究/);
    await active.scrollIntoViewIfNeeded();
    await screenshot(page, mobile ? 'grants-mobile' : 'grants-desktop');
    if (mobile) await page.getByText('全部撤銷', { exact: true }).click();
    else {
      await active.locator('.grant-verify').click();
      await page.getByText(/讀取未通過/).waitFor();
      assert.equal(await page.getByText('本次唯讀驗證通過').count(), 0);
      await page.getByText('重試查詢', { exact: true }).click();
      await active.waitFor();
      assert.ok(await page.isDisabled('.grant-analyze'));
      for (const role of ['CRO', 'AUDITOR']) {
        await page.locator('.grants select').first().selectOption(role);
        await page.getByText('確認授權範圍', { exact: true }).click();
        await page.locator('.grant-analyze').waitFor();
      }
      await page.click('.grant-analyze');
      await page.getByText(/分析未完成/).waitFor();
      await page.locator('.dept-status').filter({ hasText: '本次研究受阻' }).waitFor();
      await page.locator('.pin.attention[data-id="chair"]').waitFor({ state: 'attached' });
      await page.getByText('重試查詢', { exact: true }).click();
      await active.first().locator('.grant-danger').click();
    }
    await page.locator('.grant-item[data-status="revoked"]').waitFor();
    assert.equal(await active.count(), mobile ? 0 : 2);
    if (mobile) assert.equal(await page.isVisible('.dept-disconnect'), false);
    else {
      assert.ok(await page.isDisabled('.grant-analyze'));
      await standby.waitFor({ timeout: 8000 });
      assert.equal(await page.locator('.pin.attention').count(), 0);
      fixture = JSON.parse(fs.readFileSync(path.join(folder, 'dept.json'), 'utf8'));
      fixture.run_id = crypto.randomUUID();
      fixtureMeta = { priorRun: crypto.randomUUID(), requestId: crypto.randomUUID(), startedAt: Date.now() };
      const markers = page.locator('.active-research');
      for (const [phase, text, room] of [['CIO', 'Noah 正在分析', 'cio'], ['CRO', 'Noah → Aria', 'risk']]) {
        fixture.phase = phase;
        fixture.seq++;
        fixture.changed_at = fixture.updated_at = Date.now();
        await page.locator('.dept-status').filter({ hasText: text }).waitFor({ timeout: 8000 });
        assert.equal(await markers.count(), 3);
        for (const parent of ['#labels', '#rooms', '#directory'])
          assert.equal(await page.locator(parent + ' [data-id="' + room + '"] .active-research').count(), 1);
      }
      await page.click('#tasks');
      const teamTask = page.locator('.team-task');
      assert.match(await teamTask.innerText(), /Noah → Aria/);
      assert.equal(await teamTask.locator('.daily-status').getAttribute('data-state'), 'disabled');
      assert.match(await teamTask.locator('.daily-status').innerText(), /本機自動日報 · 未啟用/);
      assert.doesNotMatch(await teamTask.locator('.dept-status').innerText(), /自動日報/);
      const liveTasks = teamTask.locator('.live-task-history');
      await liveTasks.waitFor({ state: 'visible', timeout: 5000 });
      assert.match(await liveTasks.locator('summary').innerText(), /本機研究當日歷史（2）/);
      await liveTasks.locator('summary').click();
      assert.equal(await liveTasks.locator('.task-history-row').count(), 2);
      assert.match(await liveTasks.locator('.task-history-row').nth(0).innerText(), /持倉分析.*手動派送 · 本次.*已受理・執行中 · Aria Roy/s);
      assert.equal(await liveTasks.locator('.task-history-row').nth(0).getAttribute('data-historical'), 'false');
      assert.match(await liveTasks.locator('.task-history-row').nth(1).innerText(), /個人研究日報.*自動日報 · 歷史.*受阻/s);
      assert.equal(await liveTasks.locator('.task-history-row').nth(1).getAttribute('data-historical'), 'true');
      await liveTasks.locator('summary').click();
      await screenshot(page, 'team-task-desktop');
      await teamTask.getByRole('button', { name: '查看負責人 · Aria Roy' }).click();
      assert.match(await page.innerText('.identity'), /Aria Roy/);
      const peer = page.locator('.handoff-peer');
      assert.equal(await peer.innerText(), '查看上一階段 · Noah Kim');
      await peer.click();
      assert.match(await page.innerText('.identity'), /Noah Kim/);
      assert.equal(await peer.innerText(), '查看目前負責人 · Aria Roy');
      await peer.click();
      assert.match(await page.innerText('.identity'), /Aria Roy/);
      await page.click('#back');
      await teamTask.getByRole('button', { name: '查看負責人 · Aria Roy' }).click();
      fixture.phase = 'AUDITOR';
      fixture.seq++;
      fixture.changed_at = fixture.updated_at = Date.now();
      await peer.filter({ hasText: '查看目前負責人 · Ravi Sen' }).waitFor({ timeout: 8000 });
      assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
      assert.equal(await page.locator('#directory [data-id="audit"] .active-research').count(), 1);
      assert.equal(await page.locator('[data-id="risk"] .active-research').count(), 0);
      await screenshot(page, 'handoff-peer-desktop');
      await peer.focus();
      fixture.phase = 'COMPLETE';
      fixture.seq++;
      fixture.changed_at = fixture.updated_at = Date.now();
      await peer.waitFor({ state: 'hidden', timeout: 8000 });
      assert.equal(await peer.textContent(), '');
      assert.equal(await markers.count(), 0);
      assert.equal(await page.locator('#heading:focus').count(), 1);
      await page.click('#back');
      await teamTask.getByRole('button', { name: '查看待閱研究' }).click({ timeout: 8000 });
      assert.equal(await page.getAttribute('.reviews', 'data-source'), 'live');
      await page.click('#back');
      assert.equal(await teamTask.isVisible(), true);
      const riskTaskLine = teamTask.locator('.risk-task-line[data-risk="alert"]');
      await riskTaskLine.waitFor({ state: 'visible', timeout: 5000 });
      assert.match(await riskTaskLine.innerText(), /本次研究風險提醒 · 有提醒/);
      await liveTasks.locator('summary').click();
      assert.match(await liveTasks.innerText(), /最近 20 筆.*不代表風險正常或獲得批准/);
      assert.match(await liveTasks.locator('.task-history-row').nth(0).innerText(), /持倉分析.*已完成（本機報告完成）/s);
      await screenshot(page, 'task-history-desktop');
      await liveTasks.locator('summary').click();
      const history = teamTask.locator('.phase-history');
      await history.locator('summary').click();
      assert.equal(await history.locator('li').count(), 4);
      assert.match(await history.innerText(), /臺北.*Noah.*Aria.*Ravi.*研究完成/s);
      assert.doesNotMatch(await history.innerText(), /準備資料|產出報告/);
      assert.ok(!(await history.innerText()).includes(fixture.run_id));
      await screenshot(page, 'research-history-desktop');
      await page.click('#pending');
      await page.getByRole('button', { name: 'AOS 審核', exact: true }).click();
      await page.locator('.reviews[data-source="live"]').filter({ hasText: '待閱 1 件 · 受阻 0 件' }).waitFor();
      assert.equal(await page.locator('.reviews [data-command]').count(), 0);
      await screenshot(page, 'inbox-desktop');
      await page.click('#tasks');
      await page.getByRole('button', { name: '研究成果', exact: true }).click();
      const riskEntry = page.locator('.risk-entry');
      assert.equal(await riskEntry.getAttribute('data-risk'), 'alert');
      assert.match(await riskEntry.innerText(), /1F 風險管理部 · 個人風險提醒.*本次研究 · 有提醒/s);
      await riskEntry.click();
      assert.equal(await page.innerText('#heading'), '風險管理部');
      const riskCard = page.locator('.risk-status[data-source="live"][data-risk="alert"]');
      await riskCard.waitFor();
      const riskText = await riskCard.innerText();
      assert.match(riskText, /本次研究 · 個人風險提醒：有提醒/);
      assert.match(riskText, /不含現金/);
      const riskTerminal = riskCard.locator('.risk-terminal');
      assert.equal(await riskTerminal.getAttribute('href'), './index.html');
      assert.equal(await riskTerminal.getAttribute('target'), '_blank');
      assert.equal(await riskTerminal.getAttribute('rel'), 'noopener noreferrer');
      assert.equal(await page.locator('#directory .room[data-id="risk"]').getAttribute('data-risk'), 'alert');
      assert.equal(await page.locator('#directory .room[data-id="risk"] .risk-badge').innerText(), '有提醒');
      assert.equal(await page.locator('.pin.risk-alert[data-id="risk"]').count(), 1);
      assert.equal(await page.locator('.pin.attention[data-id="risk"]').count(), 0);
      await screenshot(page, 'risk-alert-desktop');
      await riskCard.locator('.risk-grants').click();
      assert.equal(await page.innerText('#heading'), '私人資產授權');
      await page.click('#back');
      assert.equal(await page.innerText('#heading'), '風險管理部');
      await page.click('#back');
      assert.equal(await page.getByRole('button', { name: '研究成果', exact: true }).getAttribute('aria-pressed'), 'true');
      const inbox = page.locator('.inbox-entry');
      assert.match(await inbox.innerText(), /待閱 1 件 · 受阻 0 件/);
      await inbox.click();
      assert.equal(await page.getAttribute('.reviews', 'data-source'), 'live');
      await page.locator('.reviews .link').filter({ hasText: '核對私人授權' }).click();
      await page.click('.dept-disconnect');
      await page.locator('#directory .row').filter({ hasText: 'Noah Kim' }).getByText(/狀態未知/).waitFor();
      assert.doesNotMatch(await page.innerText('.dept-status'), /→/);
      await page.click('#back');
      await page.click('#back');
      assert.match(await inbox.innerText(), /審核狀態未知/);
      assert.doesNotMatch(await inbox.innerText(), /待閱 1 件/);
      assert.equal(await riskEntry.getAttribute('data-risk'), 'none');
      assert.match(await riskEntry.innerText(), /尚無本次研究狀態/);
      assert.doesNotMatch(await riskEntry.innerText(), /有提醒|無法核對|正常|未啟用/);
      assert.equal(await page.locator('.pin.risk-alert').count(), 0);
      assert.equal(await page.locator('#directory .room[data-id="risk"]').getAttribute('data-risk'), 'none');
      assert.equal(await page.locator('#directory .room[data-id="risk"] .risk-badge').innerText(), '');
      await page.getByRole('button', { name: 'AOS 任務', exact: true }).click();
      assert.match(await teamTask.innerText(), /狀態未知/);
      assert.equal(await teamTask.locator('.risk-task-line').isVisible(), false);
      assert.equal(await teamTask.locator('.risk-task-line').textContent(), '');
      assert.equal(await liveTasks.isVisible(), false);
      assert.equal(await liveTasks.locator('.task-history-row').count(), 0);
      assert.equal(await history.isVisible(), false);
      assert.equal(await history.locator('li').count(), 0);
      assert.doesNotMatch(await teamTask.innerText(), /待閱研究|負責人|→/);
    }
    await page.click('#close');
  } finally {
    page.off('dialog', accept);
    service.kill();
    fs.rmSync(root, { recursive: true, force: true });
  }
}

async function quantProjection(page, mobile) {
  const key = 'quant-' + crypto.randomUUID();
  await page.addInitScript(id => {
    if (location.hash !== '#' + id) return;
    const channel = window.quantFixture = new BroadcastChannel(id);
    channel.onmessage = event => {
      if (event.data !== 'READ') return;
      const sent = Date.now();
      channel.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 1000,
        gmm: 'OK', alignment: 'CHECK', factor: 'RESEARCH_ONLY', acf: 'FLAG', mc: 'BLOCKED', mcAt: sent });
    };
  }, key);
  await page.goto(url + '#' + key);
  await page.locator('.quant-status[data-source="live"] .quant-head[data-live="true"]').waitFor();
  assert.equal(page.url(), url);
  const liveText = await page.innerText('.quant-status');
  assert.match(liveText, /ACF.*待查.*Monte Carlo.*受阻/s);
  assert.match(liveText, /自動載入/);
  assert.doesNotMatch(liveText, /展開|停止分享/);
  assert.match(await page.innerText('#detail .summary'), /真實優先模式/);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  if (!mobile) await screenshot(page, 'quant-desktop');
  const directory = page.locator('#directory .room[data-id="quant"]');
  const menu = page.locator('#rooms [data-id="quant"]');
  assert.equal(await directory.getAttribute('data-source'), 'live');
  assert.equal(await menu.getAttribute('data-source'), 'live');
  assert.match(await directory.innerText(), /LIVE/);
  assert.match(await menu.textContent(), /LIVE/);
  await page.click('#agents');
  await page.selectOption('.member-source', 'live');
  assert.equal(await page.locator('.members .row').count(), 0);
  assert.match(await page.innerText('#detail .summary'), /目前沒有成員即時訊號/);
  await page.selectOption('.member-source', 'unknown');
  assert.match(await page.innerText('.members'), /Sofia Diaz/);
  await page.selectOption('.member-source', 'sim');
  assert.equal(await page.locator('.members .row').count(), 15);
  await page.fill('.filters input', 'Kai');
  assert.equal(await page.locator('.members .row').count(), 1);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'member-source-mobile' : 'member-source-desktop');
  await page.click('#tasks');
  await page.getByRole('button', { name: '研究成果', exact: true }).click();
  const entry = page.locator('.quant-entry');
  if (mobile) {
    assert.match(await page.innerText('.inbox-entry'), /審核狀態未知/);
    assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
    await page.click('.macro-entry');
    assert.equal(await page.innerText('#heading'), '總體經濟研究部');
    await page.click('#back');
    assert.equal(await page.getByRole('button', { name: '研究成果', exact: true }).getAttribute('aria-pressed'), 'true');
  }
  assert.equal(await entry.getAttribute('data-source'), 'live');
  assert.equal(await entry.locator('small').getAttribute('data-source'), 'live');
  assert.match(await entry.innerText(), /LIVE.*終端機已連線/);
  await entry.click();
  assert.equal(await page.innerText('#heading'), '量化研究部');
  assert.match(await page.innerText('.quant-status'), /Monte Carlo.*受阻/);
  if (mobile) await screenshot(page, 'quant-mobile');
  await delay(5);
  await page.evaluate(() => {
    window.quantFixture.onmessage = null;
    const sent = Date.now();
    window.quantFixture.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 1000,
      gmm: 'FAILED', alignment: 'UNKNOWN', factor: 'FAILED', acf: 'FAILED', mc: 'NOT_RUN', mcAt: null,
      weeklyBrief: 'PARTIAL', weeklyAlert: 'ALERT_UNVERIFIED' });
  });
  await page.locator('.quant-status[data-source="live"]').filter({ hasText: '明細載入失敗' }).waitFor();
  assert.match(await page.innerText('.quant-status'), /停止分享後重新開啟.*Monte Carlo.*尚未計算/s);
  assert.match(await page.innerText('.quant-status'), /研究週報 · 部分交付.*週報提醒 · 有提醒，部分未核對/s);
  assert.equal(await page.locator('.quant-status a').getAttribute('href'), './index.html#aos-weekly-brief');
  assert.equal(await page.locator('#directory .room[data-id="risk"] .risk-badge').innerText(), '有提醒');
  await page.click('#office');
  await page.click('#directory .room[data-id="risk"]');
  const weeklyAlertBox = page.locator('.weekly-alert-status[data-source="live"][data-alert="ALERT_UNVERIFIED"]');
  await weeklyAlertBox.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await weeklyAlertBox.innerText(), /每週異常提醒：有提醒，部分未核對/);
  assert.equal(await weeklyAlertBox.locator('.weekly-alert-brief').getAttribute('href'), './index.html#aos-weekly-brief');
  await page.click('#office');
  await page.locator('#directory [data-kind="agent"]', { hasText: 'Noah Kim' }).click();
  const memberWeekly = page.locator('.member-cloud-research[data-source="live"]');
  await memberWeekly.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await memberWeekly.innerText(), /每週研究週報 · 部分交付（缺件待核對）/);
  assert.equal(await memberWeekly.locator('.member-weekly-brief').getAttribute('href'), './index.html#aos-weekly-brief');
  await page.click('#tasks');
  await page.getByRole('button', { name: '研究成果', exact: true }).click();
  await entry.click();
  await delay(5);
  await page.evaluate(() => {
    const sent = Date.now();
    window.quantFixture.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 8 * 86400000,
      gmm: 'OK', alignment: 'OK', factor: 'RESEARCH_ONLY', acf: 'CLEAR',
      mc: 'BLOCKED', mcAt: sent - 1000, mcLastSuccess: sent - 7 * 86400000 });
  });
  await page.locator('.quant-status[data-source="live"]').filter({ hasText: 'ECON · 基礎報告已過期' }).waitFor();
  const partialText = await page.innerText('.quant-status');
  assert.match(partialText, /Monte Carlo.*受阻.*上次成功/);
  assert.doesNotMatch(partialText, /明細載入失敗|停止分享/);
  await delay(5);
  await page.evaluate(() => {
    const sent = Date.now();
    window.quantFixture.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 8 * 86400000,
      gmm: 'OK', alignment: 'OK', factor: 'RESEARCH_ONLY', acf: 'FLAG', mc: 'STALE', mcAt: null });
  });
  await page.locator('.quant-status[data-source="stale"] .quant-head[data-live="false"][data-source="stale"]')
    .filter({ hasText: '資料已過期' }).waitFor();
  const staleText = await page.innerText('.quant-status');
  assert.match(staleText, /7 日.*停止分享.*重新開啟/);
  assert.doesNotMatch(staleText, /LIVE|已有研究結果|ACF|展開/);
  assert.equal(await directory.getAttribute('data-source'), 'stale');
  assert.equal(await menu.getAttribute('data-source'), 'stale');
  assert.match(await directory.innerText(), /已過期/);
  assert.doesNotMatch(await directory.innerText(), /LIVE/);
  assert.doesNotMatch(await menu.textContent(), /LIVE/);
  assert.equal(await page.locator('.pin.quant-live').count(), 0);
  await screenshot(page, mobile ? 'quant-stale-mobile' : 'quant-stale-desktop');
  await page.click('#back');
  await entry.waitFor();
  assert.equal(await entry.getAttribute('data-source'), 'stale');
  assert.equal(await entry.locator('small').getAttribute('data-live'), 'false');
  assert.equal(await entry.locator('small').getAttribute('data-source'), 'stale');
  assert.match(await entry.innerText(), /資料已過期/);
  await entry.click();
  await delay(5);
  await page.evaluate(() => {
    const sent = Date.now();
    window.quantFixture.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent, econ: sent - 1000,
      gmm: 'OK', alignment: 'OK', factor: 'RESEARCH_ONLY', acf: 'CLEAR', mc: 'RESEARCH_ONLY', mcAt: sent - 1000 });
  });
  await page.locator('.quant-status[data-source="live"] .quant-head[data-live="true"]').waitFor();
  const reconnectedText = await page.innerText('.quant-status');
  assert.match(reconnectedText, /已有定價檢定結果.*Monte Carlo.*已有研究結果/s);
  assert.doesNotMatch(reconnectedText, /資料已過期|7 日|明細載入失敗|停止分享/);
  assert.equal(await directory.getAttribute('data-source'), 'live');
  assert.equal(await page.locator('.quant-badge.stale').count(), 0);
  await page.click('#back');
  await entry.waitFor();
  await page.evaluate(() => {
    window.quantFixture.postMessage(null);
    window.quantFixture.close();
  });
  await entry.filter({ hasText: '終端機未連線' }).waitFor();
  assert.equal(await entry.getAttribute('data-source'), 'unknown');
  assert.equal(await entry.locator('small').getAttribute('data-source'), 'unknown');
  assert.equal(await directory.getAttribute('data-source'), 'unknown');
  assert.equal(await menu.getAttribute('data-source'), 'unknown');
  assert.doesNotMatch(await directory.innerText(), /LIVE|已過期/);
  assert.doesNotMatch(await menu.textContent(), /LIVE|已過期/);
  await entry.click();
  await page.locator('.quant-status[data-source="unknown"] .quant-head[data-live="false"][data-source="unknown"]').waitFor();
  const offlineText = await page.innerText('.quant-status');
  assert.match(offlineText, /開啟 HQ 量化研究部.*自動載入/);
  assert.doesNotMatch(offlineText, /ACF|Monte Carlo|LIVE|已過期|停止分享/);
  if (mobile) await screenshot(page, 'quant-disconnected-mobile');
  await page.click('#close');
}

async function weeklyStatusProjection(page) {
  const key = 'weekly-' + crypto.randomUUID();
  await page.addInitScript(id => {
    if (location.hash !== '#' + id) return;
    const channel = window.weeklyFixture = new BroadcastChannel(id);
    channel.onmessage = event => {
      if (event.data !== 'READ') return;
      channel.postMessage({
        sent: Date.now(),
        status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT' },
      });
    };
  }, key);
  await page.goto(url + '?weekly#' + key);
  await page.locator('.quant-status[data-source="live"] .quant-head[data-live="true"]').waitFor();
  assert.equal(page.url(), url + '?weekly');
  const text = await page.innerText('.quant-status');
  assert.match(text, /LIVE · 雲端週報狀態/);
  assert.match(text, /研究週報 · 已交付.*週報提醒 · 有提醒/s);
  assert.equal(await page.locator('.quant-status a').getAttribute('href'), './index.html#aos-weekly-brief');
  await page.click('#office');
  await page.click('#directory .room[data-id="risk"]');
  const weeklyAlertBox = page.locator('.weekly-alert-status[data-source="live"][data-alert="ALERT"]');
  await weeklyAlertBox.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await weeklyAlertBox.innerText(), /每週異常提醒：有提醒/);
  assert.equal(await weeklyAlertBox.locator('.weekly-alert-brief').getAttribute('href'), './index.html#aos-weekly-brief');
  // Must NOT infer individual Agent completion on CIO card
  await page.click('#office');
  await page.locator('#directory [data-kind="agent"]', { hasText: 'Noah Kim' }).click();
  assert.equal(await page.locator('.member-cloud-research[data-source="live"]').count(), 0);
  // Disconnect / null immediately clears Risk Dept and Quant Dept
  await page.evaluate(() => {
    window.weeklyFixture.onmessage = null;
    window.weeklyFixture.postMessage(null);
    window.weeklyFixture.close();
  });
  await page.click('#office');
  await page.click('#directory .room[data-id="risk"]');
  await page.locator('.weekly-alert-status[data-source="unknown"]').waitFor({ state: 'visible', timeout: 5000 });
  await page.click('#close');
}

async function macroProjection(page, mobile) {
  const at = Date.now();
  const row = { version: 'AOS_MACRO_BRIEF_V1', at, date: new Date(at + 28800000).toISOString().slice(0, 10),
    count: 2, headline: '合成國際事件', limited: true };
  await page.click('#directory .room[data-id="macro"]');
  const card = page.locator('.macro-panel');
  const pair = card.getByRole('button', { name: '連接雲端晨報' });
  await pair.waitFor();
  if (mobile) await screenshot(page, 'morning-connect-mobile');
  else {
    const terminalURL = origin + '/index.html';
    const serve = route => route.fulfill({ contentType: 'text/html', body: '<title>Terminal fixture</title>' });
    await page.context().route(terminalURL, serve);
    const opened = page.waitForEvent('popup');
    await pair.click();
    const terminal = await opened;
    try {
      await terminal.waitForLoadState();
      assert.equal(terminal.url(), terminalURL + '#hq-morning');
      await terminal.evaluate(data => {
        const key = 'morning-' + crypto.randomUUID();
        const channel = window.morningFixture = new BroadcastChannel(key);
        channel.onmessage = event => {
          if (event.data === 'READ') channel.postMessage({ row: data });
        };
        const hq = window.opener;
        window.opener = null;
        hq.postMessage(key, location.origin);
      }, row);
      await card.getByText('已交付 · 今日晨報 2 則').waitFor();
      assert.doesNotMatch(await card.innerText(), /合成國際事件/);
      await screenshot(page, 'morning-connected-desktop');
      await terminal.evaluate(() => window.morningFixture.postMessage(null));
      await card.getByText('晨報連線已中斷').waitFor();
      await pair.waitFor();
    } finally {
      await terminal.close();
      await page.context().unroute(terminalURL, serve);
    }
  }
  const upload = data => card.locator('input').setInputFiles({
    name: 'macro.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data)),
  });
  if (mobile) await upload(row);
  else {
    await page.evaluate(data => {
      window.showOpenFilePicker = async () => [{ getFile: async () => new File([JSON.stringify(data)], 'macro.json') }];
    }, row);
    await card.getByText('連接 macro.json').click();
  }
  await card.getByText((mobile ? '回放' : 'LIVE') + ' · 今日晨報 2 則').waitFor();
  assert.match(await card.innerText(), mobile ? /重新選檔/ : /每 30 秒/);
  assert.equal(await card.locator('.cloud-guide').isVisible(), false);
  const reveal = card.getByRole('button', { name: '查看晨報摘要' });
  await reveal.waitFor();
  assert.doesNotMatch(await card.innerText(), /合成國際事件/);
  await reveal.click();
  assert.match(await card.innerText(), /合成國際事件.*來源查核受限/);
  assert.equal(await page.locator('.pin.macro-live').count(), mobile ? 0 : 1);
  assert.ok(await card.evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'macro-mobile' : 'macro-desktop');
  const mode = mobile ? '回放' : 'LIVE';
  const badges = page.locator('#directory .macro-badge, #rooms .macro-badge');
  assert.deepEqual(await badges.allTextContents(), [mode, mode]);
  await page.click('#tasks');
  await page.getByRole('button', { name: '研究成果', exact: true }).click();
  const entry = page.locator('.macro-entry');
  assert.ok((await entry.innerText()).includes(mode + ' · 今日晨報 2 則'));
  assert.doesNotMatch(await entry.innerText(), /合成國際事件/);
  await entry.click();
  assert.doesNotMatch(await card.innerText(), /合成國際事件/);
  await reveal.click();
  await upload({ ...row, count: 0, headline: null });
  await card.getByText('回放 · 今日晨報 0 則').waitFor();
  assert.equal(await reveal.getAttribute('aria-expanded'), 'false');
  assert.doesNotMatch(await card.textContent(), /合成國際事件/);
  await page.click('#back');
  assert.match(await entry.innerText(), /回放 · 今日晨報 0 則/);
  await entry.click();
  await upload({ ...row, at: at - 86400000, date: new Date(at - 57600000).toISOString().slice(0, 10) });
  await card.getByText(/今日晨報未交付.*過期/).waitFor();
  assert.doesNotMatch(await card.innerText(), /合成國際事件/);
  assert.equal(await page.locator('.pin.macro-live').count(), 0);
  assert.deepEqual(await badges.allTextContents(), ['', '']);
  await page.click('#back');
  assert.match(await entry.innerText(), /今日晨報未交付.*過期/);
  await entry.click();
  await card.getByText('中斷晨報連線').click();
  await page.click('#back');
  assert.match(await entry.innerText(), /未連接晨報/);
  await page.click('#close');
}

async function cloudBrief(page, mobile) {
  const key = 'morning-' + crypto.randomUUID();
  await page.addInitScript(id => {
    if (location.hash !== '#' + id) return;
    const channel = window.morningFixture = new BroadcastChannel(id);
    channel.onmessage = () => {
      const at = Date.now();
      channel.postMessage({ row: { version: 'AOS_MACRO_BRIEF_V1', date: new Date(at + 28800000).toISOString().slice(0, 10),
        at, count: 1, headline: '雲端合成晨報', limited: true } });
    };
  }, key);
  await page.goto(url + '?cloud#' + key);
  const card = page.locator('.macro-panel');
  await card.getByText('已交付 · 今日晨報 1 則').waitFor();
  assert.match(await card.innerText(), /Muse.*每分鐘.*保留終端機分頁/);
  assert.equal(await page.locator('.pin.delivered').count(), 1);
  assert.equal(await page.locator('.pin.macro-live').count(), 0);
  assert.ok(await card.evaluate(el => el.scrollWidth <= el.clientWidth));
  assert.doesNotMatch(await card.innerText(), /雲端合成晨報/);
  await card.getByRole('button', { name: '查看晨報摘要' }).click();
  await card.getByText(/雲端合成晨報/).waitFor();
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { configurable: true, value: true });
    document.dispatchEvent(new Event('visibilitychange'));
    delete document.hidden;
    document.dispatchEvent(new Event('visibilitychange'));
  });
  assert.doesNotMatch(await card.innerText(), /雲端合成晨報/);
  await card.getByRole('button', { name: '查看晨報摘要' }).click();
  await card.getByRole('button', { name: '收起晨報摘要' }).click();
  assert.doesNotMatch(await card.innerText(), /雲端合成晨報/);
  await card.getByRole('button', { name: '查看晨報摘要' }).click();
  assert.equal(new URL(page.url()).hash, '');
  assert.equal(await card.getAttribute('data-live'), 'false');
  assert.match(await card.innerText(), /已交付/);
  if (!mobile) await screenshot(page, 'muse-delivered');
  await page.evaluate(() => {
    const at = Date.now();
    window.morningFixture.postMessage({ row: { version: 'AOS_MACRO_BRIEF_V1', date: new Date(at + 28800000).toISOString().slice(0, 10),
      at, count: 2, headline: '更新後的合成標題', limited: false } });
  });
  await card.getByText('已交付 · 今日晨報 2 則').waitFor();
  assert.doesNotMatch(await card.innerText(), /更新後的合成標題/);
  await card.getByRole('button', { name: '查看晨報摘要' }).click();
  await card.getByText(/更新後的合成標題/).waitFor();
  assert.doesNotMatch(await card.innerText(), /雲端合成晨報|來源查核受限/);
  if (!mobile) await screenshot(page, 'muse-updated');
  await page.click('#tasks');
  await page.getByRole('button', { name: '研究成果', exact: true }).click();
  const entry = page.locator('.macro-entry');
  assert.match(await entry.innerText(), /已交付 · 今日晨報 2 則/);
  assert.equal(await entry.locator('small.delivered').getAttribute('data-live'), 'false');
  assert.doesNotMatch(await entry.innerText(), /更新後的合成標題/);
  await entry.click();
  await page.evaluate(() => window.morningFixture.postMessage({ row: null }));
  await card.getByText('今日晨報未交付', { exact: true }).waitFor();
  assert.equal(await page.locator('.delivered').count(), 0);
  assert.equal(await card.locator('.cloud-guide').isVisible(), true);
  assert.doesNotMatch(await card.innerText(), /雲端合成晨報|LIVE/);
  if (mobile) await screenshot(page, 'muse-missing');
  await page.evaluate(() => window.morningFixture.postMessage({ row: { expired: '2025-01-02' } }));
  await card.getByText(/已過期 2025-01-02/).waitFor();
  assert.doesNotMatch(await card.innerText(), /雲端合成晨報|LIVE/);
  if (mobile) await screenshot(page, 'muse-expired');
  await card.getByText('中斷晨報連線').click();
  assert.doesNotMatch(await card.textContent(), /雲端合成晨報/);
  assert.equal(await card.locator('.brief-toggle').isVisible(), false);
  assert.equal(await card.locator('.cloud-guide').isVisible(), false);
}

async function cloudTasksProjection(page, mobile) {
  const key = 'cloud-tasks-' + crypto.randomUUID();
  await page.addInitScript(id => {
    if (location.hash !== '#' + id) return;
    const channel = window.cloudTasksFixture = new BroadcastChannel(id);
    channel.onmessage = event => {
      if (event.data && event.data.version === 'AOS_CLOUD_MEETING_SELECT_V1' &&
          event.data.task_id === '11111111-1111-4111-8111-111111111111') {
        channel.postMessage({
          version: 'AOS_CLOUD_MEETINGS_V1',
          sent: Date.now(),
          meeting: {
            schema_version: 'AOS_MEETING_V1',
            task_id: '11111111-1111-4111-8111-111111111111',
            kind: 'HOLDINGS',
            day: '2025-01-02',
            offsets_us: [0, 3, 3, 9],
          },
        });
        return;
      }
      if (event.data !== 'READ') return;
      const now = Date.now();
      channel.postMessage({
        version: 'AOS_CLOUD_TASKS_V1',
        sent: now,
        tasks: [
          { request_id: '11111111-1111-4111-8111-111111111111', kind: 'HOLDINGS', day: '2025-01-02',
            queued_at: '2025-01-02T01:00:00Z', started_at: '2025-01-02T01:00:10Z', finished_at: '2025-01-02T01:01:00Z',
            status: 'DELIVERED', risk_status: 'ALERT' },
          { request_id: '22222222-2222-4222-8222-222222222222', kind: 'DAILY', day: '2025-01-02',
            queued_at: '2025-01-02T02:00:00Z', started_at: null, finished_at: null,
            status: 'QUEUED', risk_status: null },
        ],
      });
      channel.postMessage({
        version: 'AOS_CLOUD_REVIEWS_V1',
        sent: now,
        reviews: [
          { task_id: '11111111-1111-4111-8111-111111111111', state: 'AWAITING_REVIEW' },
        ],
      });
    };
  }, key);
  await page.goto(url + '#' + key);
  const box = page.locator('.cloud-task-box[data-source="live"]');
  await box.waitFor({ timeout: 8000 });
  assert.equal(page.url(), url);
  assert.match(await box.innerText(), /LIVE · 雲端手動研究（最近 2 筆）/);
  assert.match(await box.innerText(), /持倉分析.*已交付（正文見終端機）.*風險提醒 · 有提醒.*審閱 · 待審閱.*個人研究日報.*已受理排隊/s);
  assert.equal(await box.locator('.cloud-task-risk[data-risk="alert"]').count(), 1);
  assert.equal(await box.locator('.cloud-task-review[data-review="awaiting"]').count(), 1);
  assert.equal(await box.locator('.cloud-jump-link').count(), 1);
  assert.equal(await box.locator('.cloud-jump-link').getAttribute('href'), './index.html#cloud-task-11111111-1111-4111-8111-111111111111');
  assert.equal(await box.locator('.cloud-replay-btn').count(), 1);
  const link = box.locator('.cloud-task-terminal');
  assert.equal(await link.getAttribute('href'), './index.html');
  assert.equal(await link.getAttribute('target'), '_blank');
  assert.equal(await link.getAttribute('rel'), 'noopener noreferrer');
  const riskLine = page.locator('.team-task .risk-task-line[data-risk="alert"]');
  await riskLine.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await riskLine.innerText(), /雲端手動研究風險提醒 · 有提醒.*持倉分析/);
  assert.equal(await page.locator('.team-local-details').evaluate(el => !el.hidden && !el.open), true);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'cloud-tasks-hq-mobile' : 'cloud-tasks-hq-desktop');
  await box.locator('.cloud-replay-btn').click();
  assert.equal(await page.innerText('#heading'), '主管會議室');
  const replayBox = page.locator('.meeting-replay[data-source="live"]');
  await replayBox.waitFor({ state: 'visible', timeout: 5000 });
  const replayText = await replayBox.innerText();
  assert.match(replayText, /研究協作回放 · 持倉分析 · 臺北 2025-01-02 · 請求 11111111/);
  assert.match(replayText, /\+9 µs.*無法推算絕對會議時刻.*與實際耗時分開.*非即時會議/s);
  assert.equal(await replayBox.locator('.replay-event').count(), 10);
  assert.match(replayText, /CIO 提交結果.*CRO 提交結果.*CIO 交給 AUDITOR.*CRO 交給 AUDITOR.*稽核提交重現結果/s);
  assert.equal(await page.locator('.meeting-panel[data-source="sim"]').count(), 1);
  assert.equal(await page.locator('#directory .room[data-id="meeting"] .replay-badge').innerText(), '回放');
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await replayBox.locator('.replay-actor', { hasText: 'Noah Kim' }).first().click();
  const memberCloud = page.locator('.member-cloud-research[data-source="live"]');
  await memberCloud.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await memberCloud.innerText(), /LIVE · 雲端手動研究進行中（個人研究日報 · 已受理排隊）.*持倉配置與幣別曝險/s);
  assert.equal(await memberCloud.locator('.member-cloud-report').getAttribute('href'), './index.html#cloud-task-11111111-1111-4111-8111-111111111111');
  assert.equal(await memberCloud.locator('.member-cloud-replay').count(), 1);
  assert.equal(await page.locator('.member-local-details').evaluate(el => !el.hidden && !el.open), true);
  assert.equal(await page.locator('.member-research .private-entry').isVisible(), false);
  await page.click('#back');
  await replayBox.waitFor({ state: 'visible' });
  await page.click('#back');
  await box.waitFor({ state: 'visible' });
  await page.click('#pending');
  await page.getByRole('button', { name: 'AOS 審核', exact: true }).click();
  const reviewBox = page.locator('.cloud-review-box[data-source="live"]');
  await reviewBox.waitFor({ state: 'visible', timeout: 5000 });
  assert.match(await reviewBox.innerText(), /LIVE · 雲端手動研究審閱（待審閱 1 · 已核准 0 · 已退回 0）/);
  assert.match(await reviewBox.innerText(), /持倉分析.*2025-01-02（臺北）.*待審閱（請至終端機確認）.*請求 11111111/s);
  assert.equal(await reviewBox.locator('.cloud-jump-link').getAttribute('href'), './index.html#cloud-task-11111111-1111-4111-8111-111111111111');
  assert.equal(await reviewBox.locator('.cloud-review-terminal').getAttribute('href'), './index.html');
  assert.equal(await page.locator('.reviews button:not(.offline-open)').count(), 0);
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await page.click('#tasks');
  await riskLine.click();
  assert.equal(await page.innerText('#heading'), '風險管理部');
  const riskCard = page.locator('.risk-status[data-source="live"][data-risk="alert"]');
  await riskCard.waitFor();
  const riskText = await riskCard.innerText();
  assert.match(riskText, /雲端手動研究 · 個人風險提醒：有提醒/);
  assert.match(riskText, /持倉分析 · 臺北 2025-01-02 · 請求 11111111/);
  assert.match(riskText, /非即時持倉或目前授權狀態/);
  assert.equal(await riskCard.locator('.risk-jump-report').getAttribute('href'), './index.html#cloud-task-11111111-1111-4111-8111-111111111111');
  assert.equal(await riskCard.locator('.risk-jump-alerts').getAttribute('href'), './index.html#cloud-alerts-HOLDINGS');
  assert.equal(await riskCard.locator('.risk-terminal').getAttribute('href'), './index.html');
  assert.equal(await page.locator('#directory .room[data-id="risk"]').getAttribute('data-risk'), 'alert');
  assert.equal(await page.locator('#directory .room[data-id="risk"] .risk-badge').innerText(), '有提醒');
  assert.ok(await page.locator('#panel').evaluate(el => el.scrollWidth <= el.clientWidth));
  await screenshot(page, mobile ? 'cloud-risk-hq-mobile' : 'cloud-risk-hq-desktop');
  await page.click('#back');
  await box.waitFor({ state: 'visible' });
  await page.evaluate(() => {
    window.cloudTasksFixture.onmessage = null;
    window.cloudTasksFixture.postMessage({
      version: 'AOS_CLOUD_REVIEWS_V1',
      sent: Date.now() + 5,
      reviews: [{ task_id: '11111111-1111-4111-8111-111111111111', state: 'RETURNED', reason: 'CHECK_SOURCE' }],
    });
    window.cloudTasksFixture.close();
  });
  await page.locator('.cloud-task-box[data-source="unknown"]').waitFor({ timeout: 5000 });
  assert.equal(await page.locator('.cloud-task-box .task-history-row').count(), 0);
  assert.doesNotMatch(await page.locator('.cloud-task-box').innerText(), /CHECK_SOURCE|PRIVATE_LEAK|已交付/);
  assert.equal(await page.locator('.team-task .risk-task-line').isVisible(), false);
  assert.equal(await page.locator('#directory .room[data-id="risk"]').getAttribute('data-risk'), 'none');
  assert.equal(await page.locator('#directory .room[data-id="risk"] .risk-badge').innerText(), '');
  assert.equal(await page.locator('#directory .room[data-id="meeting"] .replay-badge').innerText(), '');
}

async function unifiedLaunchProjection(page) {
  const mKey = 'morning-' + crypto.randomUUID();
  const qKey = 'quant-' + crypto.randomUUID();
  const cKey = 'cloud-tasks-' + crypto.randomUUID();
  const tKey = 'twclose-' + crypto.randomUUID();
  const hash = `office-${mKey}&${qKey}&${cKey}&${tKey}`;
  await page.addInitScript(({ h, mk, qk, ck, tk }) => {
    if (location.hash !== '#' + h) return;
    const mCh = window.__uMorning = new BroadcastChannel(mk);
    mCh.onmessage = () => {
      const at = Date.now();
      mCh.postMessage({ row: { version: 'AOS_MACRO_BRIEF_V1', date: new Date(at + 28800000).toISOString().slice(0, 10),
        at, count: 1, headline: '一鍵同步晨報', limited: false } });
    };
    const qCh = window.__uQuant = new BroadcastChannel(qk);
    qCh.onmessage = e => {
      if (e.data !== 'READ') return;
      const now = Date.now();
      qCh.postMessage({ version: 'AOS_QUANT_STATUS_V1', sent: now, econ: now - 1000, gmm: 'OK',
        factor: 'RESEARCH_ONLY', acf: 'CLEAR', alignment: 'OK', mc: 'RESEARCH_ONLY', mcAt: now - 1000 });
    };
    const cCh = window.__uTasks = new BroadcastChannel(ck);
    cCh.onmessage = e => {
      if (e.data !== 'READ') return;
      const now = Date.now();
      cCh.postMessage({
        version: 'AOS_CLOUD_TASKS_V1',
        sent: now,
        tasks: [
          { request_id: '11111111-1111-4111-8111-111111111111', kind: 'HOLDINGS', day: '2025-01-02',
            queued_at: '2025-01-02T01:00:00Z', started_at: '2025-01-02T01:00:10Z', finished_at: '2025-01-02T01:01:00Z',
            status: 'DELIVERED', risk_status: 'NORMAL' },
        ],
      });
      cCh.postMessage({
        version: 'AOS_CLOUD_REVIEWS_V1',
        sent: now,
        reviews: [{ task_id: '11111111-1111-4111-8111-111111111111', state: 'AWAITING_REVIEW' }],
      });
    };
    const tCh = window.__uTwClose = new BroadcastChannel(tk);
    tCh.onmessage = e => {
      if (e.data !== 'READ') return;
      const at = Date.now() - 1000;
      const day = new Date(at + 28800000).toISOString().slice(0, 10);
      tCh.postMessage({
        row: { version: 'AOS_TW_CLOSE_STATUS_V1', day, status: 'PUBLISHED', at, pin: 'a'.repeat(64) },
      });
    };
  }, { h: hash, mk: mKey, qk: qKey, ck: cKey, tk: tKey });
  await page.goto(url + '?unified#' + hash);
  await page.waitForSelector('#directory');
  assert.equal(new URL(page.url()).hash, '');
  await page.click('#tasks');
  const box = page.locator('.cloud-task-box[data-source="live"]');
  await box.waitFor({ timeout: 8000 });
  assert.equal(await box.locator('.cloud-task-review[data-review="awaiting"]').count(), 1);
  const pubCard = page.locator('.public-task[data-source="live"]');
  await pubCard.waitFor({ timeout: 5000 });
  assert.match(await pubCard.innerText(), /LIVE · 雲端已發布.*Sofia Diaz/s);
  await pubCard.click();
  const monPanel = page.locator('.monitor-panel[data-live="true"]');
  await monPanel.waitFor({ timeout: 5000 });
  assert.match(await monPanel.innerText(), /雲端公開盤後監控 · 已發布.*manifest aaaaaaaaaaaa/s);
  await page.click('#close');
  await page.click('#directory .room[data-id="quant"]');
  await page.locator('.quant-status[data-source="live"]').waitFor({ timeout: 5000 });
  await page.click('#close');
  await page.click('#directory .room[data-id="macro"]');
  await page.locator('.macro-panel').getByText('已交付 · 今日晨報 1 則').waitFor({ timeout: 5000 });
  await page.evaluate(() => {
    for (const ch of [window.__uMorning, window.__uQuant, window.__uTasks, window.__uTwClose]) {
      ch.postMessage(null);
      ch.close();
    }
  });
}

async function status() {
  for (const mobile of [false, true]) {
    const { page, files } = await open(mobile ? { width: 390, height: 844 } : desktop, { reducedMotion: 'reduce' });
    if (!mobile)
      await page.addInitScript(() => {
        HTMLCanvasElement.prototype.getContext = () => null;
      });
    await cloudTasksProjection(page, mobile);
    await unifiedLaunchProjection(page);
    await cloudBrief(page, mobile);
    await weeklyStatusProjection(page);
    await quantProjection(page, mobile);
    await page.waitForSelector('#directory');
    assert.equal(await page.locator('#directory .row').count(), 16);
    assert.equal(await page.locator('#directory section').count(), 10);
    assert.deepEqual(await page.locator('#directory h2').allTextContents(), ['1F 研究總部']);
    await checkFloorAlerts(page);
    assert.ok(!(await page.innerText('#directory')).includes('Liv Smith'));
    assert.equal(await page.getByLabel('繼續模擬').count(), 1);
    assert(files.includes('/assets/hq/review.mjs'));
    assert.deepEqual(files.filter(isRendererFile), []);
    assert.equal(await page.evaluate(() => document.body.scrollWidth > innerWidth), false);
    if (mobile) await screenshot(page, 'compact');
    await macroProjection(page, mobile);
    await taskCenter(page, mobile);
    await syntheticResearch(page, mobile);
    await monitorProjection(page, mobile);
    await page.locator('#directory .row').first().click();
    assert.equal(await page.innerText('#heading'), '成員資料');
    await page.click('#close');
    await page.click('#activity');
    await page.click('#close');
    await decisions(page, mobile ? 'mobile' : 'fallback');
    await closeProjection(page, mobile);
    await grantProjection(page, mobile);
    await page.click('#pause');
    await page.click('#speed [value="4"]');
    const startTime = await page.innerText('#time');
    assert.match(startTime, /^\d{2}:\d{2}:\d{2}$/);
    await page.waitForFunction((prev) => document.querySelector('#time').textContent !== prev, startTime, { timeout: 5000 });
    if (mobile) {
      await page.click('#agents');
      await page.click('#detail [data-id="11"]');
      await page.waitForFunction(() => document.querySelector('#detail .state').textContent === '待核准');
      assert.match(await page.innerText('.task'), /臨時權限/);
      await page.reload();
      await page.click('#pending');
      await page.click('#detail [data-id="11"]');
      assert.match(await page.innerText('.task'), /臨時權限/);
      await page.addInitScript(() => {
        const originalNow = Date.now.bind(Date);
        const base = Number(sessionStorage.getItem('hq.test.wallMs'));
        if (base) {
          const start = originalNow();
          Date.now = () => base + (originalNow() - start);
        }
        sessionStorage.setItem('hq.simulation.v0.2.4', JSON.stringify({ seconds: 90, records: [], roster: 2 }));
      });
      await page.evaluate(() => sessionStorage.setItem('hq.test.wallMs', String(Date.parse('2026-12-29T06:35:00Z'))));
      await page.reload();
      assert.equal(await page.innerText('#day'), '臺北 12/29');
      assert.match(await page.innerText('#time'), /^14:35:/);
      assert.equal(await page.locator('#stage.night').count(), 0);
      await page.click('#directory .room[data-id="meeting"]');
      assert.match(await page.innerText('.meeting-panel'), /目前沒有會議.*下場例會 · 15:00 風控檢討/s);
      assert.doesNotMatch(await page.innerText('.meeting-panel'), /總經晨會/);
      await page.click('#close');
      await page.evaluate(() => sessionStorage.setItem('hq.test.wallMs', String(Date.parse('2026-12-29T12:15:00Z'))));
      await page.reload();
      await page.waitForSelector('#stage.night');
      assert.match(await page.innerText('#time'), /^20:15:/);
      await page.click('#directory .room[data-id="meeting"]');
      assert.match(await page.innerText('.meeting-panel'), /目前沒有會議.*下場例會 · 明日 09:30 總經晨會/s);
      await page.click('#close');
      await page.evaluate(() => sessionStorage.setItem('hq.test.wallMs', String(Date.parse('2026-12-29T01:31:00Z'))));
      await page.reload();
      await page.waitForSelector('#stage:not(.night)');
      await page.click('#directory .room[data-id="meeting"]');
      assert.match(await page.innerText('.meeting-panel'), /模擬會議.*總經晨會.*前往中/s);
      await page.click('#close');
      await page.click('#speed [value="4"]');
      await page.click('#pause');
      await page.click('#directory .room[data-id="meeting"]');
      await page.locator('.meeting-panel').filter({ hasText: '已入座 3 / 3 人' }).waitFor();
      assert.equal(await page.locator('.meeting-person.speaking').count(), 1);
      await screenshot(page, 'meeting-mobile');
      await page.locator('.meeting-person').first().click();
      assert.match(await page.innerText('.task-action'), /模擬會議/);
    }
    await page.close();
  }
  console.log('Reduced motion, WebGL unavailable and mobile directory passed');
}
async function unsupportedPickerMobile() {
  const { page, files } = await open({ width: 390, height: 844 }, { hasTouch: true });
  await page.addInitScript(() => {
    window.showDirectoryPicker = undefined;
    window.showOpenFilePicker = undefined;
  });
  await page.goto(url);
  await page.waitForSelector('#directory');
  assert.equal(await page.locator('canvas').getAttribute('data-renderer'), 'status');
  assert.deepEqual(files.filter(isRendererFile), []);
  assert.equal(await page.evaluate(() => document.body.scrollWidth > innerWidth), false);
  await page.click('#settings');
  await page.click('#privateGrants');
  assert.equal(await page.innerText('.grant-status'), '授權狀態未知');
  assert.equal(await page.isDisabled('.grant-connect'), true);
  assert.match(await page.innerText('.grants'), /此瀏覽器不支援本機授權目錄。請改用支援目錄選取的桌面瀏覽器。/);
  assert.equal(await page.evaluate(() => document.querySelector('#panel').scrollWidth > document.querySelector('#panel').clientWidth), false);
  await screenshot(page, 'mobile-unsupported-picker');
  await page.click('#agents');
  await page.fill('.filters input', 'Sofia');
  await page.click('.members .row');
  assert.equal(await page.locator('.monitor-panel button', { hasText: '連接本機監控' }).isHidden(), true);
  assert.equal(await page.locator('.monitor-panel input[type=file]').count(), 1);
  assert.equal(await page.evaluate(() => document.querySelector('#panel').scrollWidth > document.querySelector('#panel').clientWidth), false);
  await page.click('#close');
  await page.click('#directory .room[data-id="macro"]');
  assert.equal(await page.locator('.macro-panel button', { hasText: '連接 macro.json' }).count(), 0);
  assert.equal(await page.locator('.macro-panel button', { hasText: '連接雲端晨報' }).count(), 1);
  assert.equal(await page.locator('.macro-panel input[type=file]').count(), 1);
  assert.equal(await page.evaluate(() => document.querySelector('#panel').scrollWidth > document.querySelector('#panel').clientWidth), false);
  await page.close();
  console.log('Mobile unsupported directory/file picker fallback prompts passed');
}
try {
  console.log('Chromium', browser.version());
  if (process.argv.includes('--benchmark')) await benchmark();
  else {
    await delayedNavigation();
    await portraitControls();
    await unsupportedPickerMobile();
    await storageFallback();
    await status();
    await walkThrough();
  }
  assert.deepEqual(failures, []);
  console.log('No unexpected requests, sockets, page errors or console errors');
} finally {
  await browser.close();
}
