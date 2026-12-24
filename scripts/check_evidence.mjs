import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadDataset, citationOrder } from '../pages/assets/data.js';
import { evidenceLink, resolveEvidence } from '../pages/assets/evidence.js';

const { ds } = loadDataset(JSON.parse(readFileSync(new URL('../pages/data/reader.json', import.meta.url))));
let checked = 0;
for (const article of ds.articles.values()) {
  const order = citationOrder(ds, article);
  for (const [index, claim] of order.entries()) {
    const params = new URLSearchParams(evidenceLink(article, claim));
    const resolved = resolveEvidence(ds, params);
    assert.equal(resolved.index, index);
    assert.equal(resolved.article.id, article.id);
    assert.equal(resolved.order[index], claim);
    params.set('claim', 'claim:missing');
    assert.equal(resolveEvidence(ds, params).index, -1);
    params.set('claim', claim);
    params.set('revision', 'revision:obsolete');
    assert.equal(resolveEvidence(ds, params).stale, true);
    assert.equal(resolveEvidence(ds, params).index, -1);
    checked++;
  }
}
assert(checked > 0);
console.log('Checked', checked, 'article and claim links with revision guards.');
