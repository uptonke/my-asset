// Regression contract test for UI a11y findings F02 (canvas role="img") and F03 (login labels & alert).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const html = fs.readFileSync(path.resolve('index.html'), 'utf8');

// F02: Every <canvas> element in index.html must expose role="img" and a non-empty aria-label.
const canvases = [...html.matchAll(/<canvas\b[^>]*>/g)].map((m) => m[0]);
assert.equal(canvases.length, 10, `expected 10 <canvas> elements in index.html, found ${canvases.length}`);
for (const tag of canvases) {
  const id = tag.match(/\bid="([^"]+)"/)?.[1] || '<no-id>';
  assert.match(tag, /\brole="img"/, `canvas #${id} must include role="img" (F02)`);
  const label = tag.match(/\baria-label="([^"]+)"/)?.[1]?.trim();
  assert.ok(label && label.length > 0, `canvas #${id} must include non-empty aria-label (F02)`);
}

// F03: Login form email/password labels must bind via for/id, include autocomplete, and loginError must announce via role="alert".
assert.match(
  html,
  /<label\s+for="login-email"[^>]*>電子郵件<\/label>/,
  'login email label must bind for="login-email" (F03)'
);
assert.match(
  html,
  /<input\s+id="login-email"\s+v-model="loginEmail"\s+type="email"\s+autocomplete="username"\s+required\b/,
  'login email input must declare id="login-email" and autocomplete="username" (F03)'
);
assert.match(
  html,
  /<label\s+for="login-password"[^>]*>密碼<\/label>/,
  'login password label must bind for="login-password" (F03)'
);
assert.match(
  html,
  /<input\s+id="login-password"\s+v-model="loginPassword"\s+type="password"\s+autocomplete="current-password"\s+required\b/,
  'login password input must declare id="login-password" and autocomplete="current-password" (F03)'
);
assert.match(
  html,
  /<div\s+v-if="loginError"\s+id="login-error"\s+role="alert"\s+aria-live="assertive"(?=\s|>)/,
  'loginError banner must declare id="login-error" role="alert" aria-live="assertive" (F03)'
);

// Confirm unique static IDs for newly added login anchors.
for (const id of ['login-email', 'login-password', 'login-error']) {
  assert.equal(html.split(`id="${id}"`).length - 1, 1, `id="${id}" must be unique in index.html`);
}

console.log(`UI a11y F02/F03 contract passed (${canvases.length} canvases + login form bindings & alert)`);
