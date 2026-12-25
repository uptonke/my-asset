// Source-level contract checks for UI 4.8.3 (PORT / HOLD / MON / LEDG opt-in scope).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

export function verifyV483Source(root) {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');
  const bundle = fs.readFileSync(path.join(root, 'assets/js/app.bundle.js'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'assets/css/102-research-os-shell.css'), 'utf8');

  assert.equal(src, bundle, 'runtime bundle must match canonical source');

  // Keep stylesheet layer count unchanged (F04): 100/101/102 remain the exact tail.
  const sheets = [...html.matchAll(/<link[^>]*rel=["']stylesheet["'][^>]*href=["']([^"']+)["']/g)].map((m) => m[1]);
  assert.equal(sheets.length, 24, 'UI 4.8.3 must not add extra stylesheet layers');
  assert.ok(sheets.at(-3).includes('100-ui-visual-system.css'));
  assert.ok(sheets.at(-2).includes('101-ui-workspace-refinement.css'));
  assert.ok(sheets.at(-1).includes('102-research-os-shell.css?v=ui-v489-r2'));

  // Opt-in state and read-only inspector projection.
  assert.ok(src.includes("const rosMigratedRoutes = Object.freeze(['summary','holdings','monitor','ledger','performance','decision-attribution','allocation-policy','risk-attribution','analytics:risk','advanced','econometrics','analytics:optimizer','agent','governance']);"));
  assert.ok(src.includes('const rosIsMigrated = computed('));
  assert.ok(src.includes('const rosInspectorSummary = computed('));
  assert.ok(/rosIsMigrated,\s*rosInspectorSummary/.test(src), 'rosIsMigrated and rosInspectorSummary must be exported');

  // Workbar mixed-mode disclosure and inspector binding.
  assert.ok(html.includes("rosIsMigrated ? 'Research OS 4.8.9 候選"));
  assert.ok(html.includes('v-if="rosInspectorSummary"'));
  assert.ok(html.includes('v-if="rosActive" class="ros-cf-legend"'));

  // Every CSS selector added in UI 4.8.3 section must be scoped to .ros-active.
  const marker = '/* === UI 4.8.3:';
  const idx = css.indexOf(marker);
  assert.ok(idx >= 0, '102-research-os-shell.css must include scoped UI 4.8.3 block');
  const nextMarker = css.indexOf('/* === UI 4.8.4:', idx + marker.length);
  const section = nextMarker >= 0 ? css.slice(idx, nextMarker) : css.slice(idx);
  const stripped = section.replace(/\/\*[\s\S]*?\*\//g, '').replace(/@media[^{]*\{/g, '');
  const selectors = [...stripped.matchAll(/([^{}]+)\{/g)].map((m) => m[1].trim()).filter(Boolean);
  assert.ok(selectors.length >= 10, 'expected scoped UI 4.8.3 CSS rules');
  for (const group of selectors) {
    for (const sel of group.split(',').map((s) => s.trim()).filter(Boolean)) {
      assert.ok(sel.includes('.ros-active'), `UI 4.8.3 selector must be scoped to .ros-active: ${sel}`);
    }
  }
  // Ensure LEDG cash-flow semantic separation tokens exist inside the scoped block.
  assert.ok(section.includes('#7dd3fc') && section.includes('#e2b678'), 'LEDG cash-flow colors must use teal-blue and amber');
  return { sheets: sheets.length, scopedSelectors: selectors.length };
}
