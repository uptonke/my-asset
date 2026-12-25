import assert from 'node:assert/strict';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { test } from 'node:test';
import { CITY_BG_ASSET, CITY_DEFAULT_FRAMING, createCity } from '../assets/hq/city.mjs';

test('photorealistic Taipei skyline asset is local, bounded and wired in CSS with night preservation', () => {
  const assetUrl = new URL('../' + CITY_BG_ASSET, import.meta.url);
  assert.ok(existsSync(assetUrl), `missing backdrop asset: ${CITY_BG_ASSET}`);
  const bytes = statSync(assetUrl).size;
  assert.ok(bytes > 20_000 && bytes < 500_000, `unexpected backdrop asset size: ${bytes}`);

  const css = readFileSync(new URL('../assets/hq/hq.css', import.meta.url), 'utf8');
  assert.match(css, /#stage\.has-city[\s\S]*url\('\.\/taipei-cbd-bg\.jpg'\)/);
  assert.match(css, /#stage\.has-city\.night/);

  assert.ok(CITY_DEFAULT_FRAMING.zoom >= 0.42 && CITY_DEFAULT_FRAMING.zoom <= 0.7);
  assert.ok(CITY_DEFAULT_FRAMING.offsetY >= 0 && CITY_DEFAULT_FRAMING.offsetY <= 0.25);

  const uiTest = readFileSync(new URL('./ui/hq.mjs', import.meta.url), 'utf8');
  assert.match(uiTest, /woff2\|jpg/);
});

test('createCity builds a lightweight static crown plinth and cleanly disposes resources', async () => {
  const { Scene } = await import('../assets/hq/vendor/three.module.min.js');
  const scene = new Scene();
  const city = createCity(scene);
  const meshes = scene.children.filter((m) => m.isInstancedMesh);
  assert.equal(meshes.length, 1, 'city companion should render only the rooftop plinth mesh');
  assert.equal(meshes[0].layers.mask, 1, 'plinth mesh must sit on static layer 0 for backdrop caching');
  assert.equal(meshes[0].castShadow, false);
  assert.equal(meshes[0].count, 2);

  city.setFloor(2);
  city.setNight(true);
  city.setVisible(false);
  assert.equal(meshes[0].visible, false);
  city.setVisible(true);
  assert.equal(meshes[0].visible, true);
  city.setFloor(1);
  city.setNight(false);
  city.dispose();
  assert.equal(scene.children.filter((m) => m.isInstancedMesh).length, 0);
});
