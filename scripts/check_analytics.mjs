import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { publicPage, startAnalytics } from '../pages/assets/analytics.js';
import { loadDataset } from '../pages/assets/data.js';

const root = 'https://zz11ss11zz.github.io/AIwiki/';
const { ds } = loadDataset(JSON.parse(readFileSync(new URL('../pages/data/reader.json', import.meta.url))));
for (const locale of ['', 'zh/']) {
  const base = root + locale;
  for (const id of ds.articles.keys()) {
    const route = base + '?article=' + encodeURIComponent(id);
    assert.equal(publicPage(route + '&claim=secret&revision=old#private', ds), route);
  }
  for (const id of ds.fields.keys()) {
    const route = base + '?field=' + encodeURIComponent(id);
    assert.equal(publicPage(route, ds), route);
  }
  assert.equal(publicPage(base + '?article=guide:orca-n8n', ds), base + '?article=guide%3Aautoloop-orca-n8n');
  assert.equal(publicPage(base + 'references.html?tag=private', ds), base + 'references.html');
}
for (const path of ['discussions.html', '?q=private', '?article=private', '?field=private', '?article=concept:attention&q=private', '../']) {
  assert.equal(publicPage(root + path, ds), null);
}
assert.equal(publicPage('http://localhost:8796/AIwiki/', ds), null);
assert.equal(publicPage(root + 'community-public.html#private', ds), root + 'community-public.html');

// Exercise consent without loading third-party code.
const element = () => ({ setAttribute() {}, replaceChildren(...items) { this.items = items; } });
const body = { append(box) { this.box = box; } };
globalThis.document = { body, head: { append() {} }, createElement: element,
  documentElement: { lang: 'en' }, title: 'AIwiki', referrer: 'https://example.org/private' };
globalThis.location = { href: root + '?article=concept:attention&claim=private#private' };
globalThis.window = {};
globalThis.navigator ??= {};
startAnalytics(ds);
assert.equal(window.dataLayer, undefined);
const allow = body.box.items[1];
allow.onclick();
allow.onclick();
const views = window.dataLayer.filter(([cmd, name, opts]) =>
  (cmd === 'config' && opts.send_page_view !== false) || (cmd === 'event' && name === 'page_view'));
assert.equal(views.length, 1);
assert.equal(views[0][0], 'config');
const defaults = window.dataLayer.findIndex(([cmd]) => cmd === 'set');
assert.ok(defaults >= 0 && defaults < window.dataLayer.findIndex(([cmd]) => cmd === 'js'));
assert.equal(window.dataLayer[defaults][1].page_location, root + '?article=concept%3Aattention');
assert.equal(window.dataLayer[defaults][1].page_referrer, 'https://example.org');
console.log('Verified public routes, consent and one sanitized view.');
