import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { publicPage } from '../pages/assets/analytics.js';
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
console.log('Verified public routes and analytics exclusions.');
