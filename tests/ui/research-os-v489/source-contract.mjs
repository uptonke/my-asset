// Consolidated design-freeze gate for UI 4.8.9.
// Aggregates every UI 4.8.2–4.8.8 source contract plus F02/F03 a11y checks and freeze marker pins.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {verifyShellSource} from '../research-os-v482/source-contract.mjs';
import {verifyV483Source} from '../research-os-v483/source-contract.mjs';
import {verifyV484Source} from '../research-os-v484/source-contract.mjs';
import {verifyV485Source} from '../research-os-v485/source-contract.mjs';
import {verifyV486Source} from '../research-os-v486/source-contract.mjs';
import {verifyV487Source} from '../research-os-v487/source-contract.mjs';
import {verifyV488Source} from '../research-os-v488/source-contract.mjs';

export function verifyV489Freeze(root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..')) {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');
  const bundle = fs.readFileSync(path.join(root, 'assets/js/app.bundle.js'), 'utf8');

  assert.equal(src, bundle, 'freeze requires byte-identical canonical source and runtime bundle');
  assert.ok(html.includes('assets/css/102-research-os-shell.css?v=ui-v489-r2'), 'freeze stylesheet pin ui-v489-r2 required');
  assert.ok(html.includes("rosIsMigrated ? 'Research OS 4.8.9 候選 · 設計凍結與全路由回歸'"), 'freeze subtitle required');

  // Execute all stacked Research OS contracts (4.8.2–4.8.8).
  verifyShellSource(root);
  const v483 = verifyV483Source(root);
  const v484 = verifyV484Source(root);
  const v485 = verifyV485Source(root);
  const v486 = verifyV486Source(root);
  const v487 = verifyV487Source(root);
  const v488 = verifyV488Source(root);

  // Confirm F02 (10/10 canvases with role="img" + aria-label) and F03 (login bindings & alert).
  const canvases = [...html.matchAll(/<canvas\b[^>]*>/g)].map((m) => m[0]);
  assert.equal(canvases.length, 10, `expected 10 canvases, found ${canvases.length}`);
  for (const tag of canvases) {
    assert.match(tag, /\brole="img"/, `canvas missing role="img": ${tag}`);
    const label = tag.match(/\baria-label="([^"]+)"/)?.[1]?.trim();
    assert.ok(label && label.length > 0, `canvas missing aria-label: ${tag}`);
  }
  assert.match(html, /<label\s+for="login-email"[^>]*>電子郵件<\/label>/);
  assert.match(html, /<label\s+for="login-password"[^>]*>密碼<\/label>/);
  assert.match(html, /id="login-error"\s+role="alert"\s+aria-live="assertive"/);

  // Legacy UI 2.0 RC1 remains default and labeled cleanly.
  assert.ok(html.includes('UI 2.0.0 RC1</span>'), 'legacy UI 2.0.0 RC1 badge must remain unchanged');
  assert.ok(src.includes("const rosMode = ref('legacy');"), 'fresh sessions must default to legacy mode');

  return {
    sheets: 24,
    routes: 14,
    canvases: canvases.length,
    v483: v483.scopedSelectors,
    v484: v484.scopedSelectors,
    v485: v485.scopedSelectors,
    v486: v486.scopedSelectors,
    v487: v487.scopedSelectors,
    v488: v488.scopedSelectors
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  console.log('UI 4.8.9 freeze gate passed:', verifyV489Freeze());
}
