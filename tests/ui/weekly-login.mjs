import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import path from 'node:path';
import fs from 'node:fs';
const require = createRequire(path.resolve(process.env.UI_DEPS, 'package.json'));
const { chromium } = require('playwright');
const origin = 'http://localhost:4175';
const project = 'https://yrccanqxzrcoknzabifz.supabase.co';
const sdkUrlPath = '/@supabase/supabase-js@2.121.0/dist/umd/supabase.js';
const sdkBody = fs.readFileSync(path.join(process.env.UI_DEPS, 'node_modules', '@supabase/supabase-js/dist/umd/supabase.js'));
const output = process.env.UI_OUTPUT;
fs.mkdirSync(output, { recursive: true });
const browser = await chromium.launch({ args: ['--enable-unsafe-swiftshader'] });
try {
  for (const [label, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    const page = await browser.newPage({ viewport: { width, height }, serviceWorkers: 'block' });
    const denied = [];
    let reads = 0, signedOut = false;
    page.on('pageerror', e => denied.push(e.message));
    await page.route('**/*', async route => {
      const req = route.request();
      const { origin: host, pathname: file } = new URL(req.url());
      if (host === origin && (['/weekly-hq.html','/hq.html'].includes(file) || file.startsWith('/assets/'))) {
        return route.fulfill({ path: path.resolve('.' + file), ...(/\.m?js$/.test(file) ? { contentType:'text/javascript' } : {}) });
      }
      const headers = { 'access-control-allow-origin': origin };
      if (host === 'https://unpkg.com' && file === sdkUrlPath) {
        return route.fulfill({ body: sdkBody, headers, contentType:'text/javascript' });
      }
      if (host === project && req.method() === 'POST') {
        assert.equal(req.frame(), page.mainFrame());
        if (file === '/auth/v1/token') return route.fulfill({ headers, json: {
          access_token: 'synthetic-access', refresh_token: 'synthetic-refresh', expires_in: 3600,
          token_type: 'bearer', user: { id: 'synthetic-owner' },
        } });
        if (file === '/auth/v1/logout') {
          signedOut = true;
          return route.fulfill({ headers, status:204 });
        }
        if (file === '/rest/v1/rpc/aos_weekly_status_v1') {
          assert.equal(req.headers().authorization, 'Bearer synthetic-access');
          reads++;
          return route.fulfill({ headers, json: reads === 1
            ? { version:'AOS_WEEKLY_STATUS_V1', weeklyBrief:'DELIVERED', weeklyAlert:'ALERT' }
            : { version:'AOS_WEEKLY_STATUS_V1', weeklyBrief:'DELIVERED', weeklyAlert:'NORMAL', body:'private' } });
        }
      }
      denied.push(file);
      return route.abort();
    });
    await page.goto(origin + '/hq.html');
    await page.click('#settings');
    await page.getByRole('link', { name:'獨立登入雲端週報' }).click();
    await page.waitForURL(origin + '/weekly-hq.html');
    await page.fill('#email', 'owner@example.invalid');
    await page.fill('#password', 'synthetic-only');
    await page.click('#login');
    const panel = page.frameLocator('iframe').locator('.quant-status');
    await panel.filter({ hasText:'週報提醒 · 有提醒' }).waitFor({ timeout:12000 });
    assert.equal(await page.inputValue('#password'), '');
    assert.equal(await page.evaluate(() => Object.keys(localStorage).some(key => key.includes('auth-token'))), false);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path:path.join(output, label+'-weekly-login.png') });
    if (label === 'desktop') {
      await page.locator('#retry').waitFor({ state:'visible', timeout:14000 });
      assert.equal(await page.locator('iframe').count(), 0);
      assert.doesNotMatch(await page.innerText('body'), /private/);
    }
    await page.click('#logout');
    await page.locator('#login:enabled').waitFor();
    assert.equal(await page.locator('iframe').count(), 0);
    assert.ok(signedOut);
    assert.deepEqual(denied, []);
    await page.close();
  }
} finally {
  await browser.close();
}
