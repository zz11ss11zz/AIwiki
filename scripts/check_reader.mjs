import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadDataset, localGraph, searchResults, search } from '../pages/assets/data.js';
import { makeLocalizer, loadTranslations } from '../pages/assets/localizer.js';
import { renderLocalGraph, route } from '../pages/assets/render.js';

const raw = JSON.parse(readFileSync(new URL('../pages/data/reader.json', import.meta.url)));
const { ds, warnings } = loadDataset(raw);
assert.deepEqual(warnings, []);
const L = await loadTranslations();
assert(L.loaded);
const attention = 'concept:attention';
const transformer = 'architecture:transformer';
const render = params => route(ds, new URLSearchParams(params), L).page.html;
assert.equal(search(ds, 'Ｔｒａｎｓｆｏｒｍｅｒ')[0].id, transformer);
assert.equal(searchResults(ds, '注意力', L)[0].article.id, attention);
assert.equal(searchResults(ds, '注意力 Attention', L).filter(h => h.article.id === attention).length, 1);
assert.equal(searchResults(ds, 'attention', L)[0].chineseOnly, false);
assert.match(render({q:'注意力机制'}), /zh\/\?article=concept%3Aattention/);
assert.match(render({q:'attention'}), /href="\?article=concept%3Aattention"/);
assert(!render({q:'<script>'}).includes('<script>'));
const stale = makeLocalizer({articles:{[attention]:{en:'Old',zh:'过期标题'}}});
assert.equal(searchResults(ds, '过期标题', stale).length, 0);
assert.equal(localGraph(ds, attention).neighbours.find(n => n.article.id === transformer).links[0].outgoing, true);
assert.equal(localGraph(ds, transformer).neighbours.find(n => n.article.id === attention).links[0].outgoing, false);
assert.equal(localGraph(ds, 'concept:batch-generation', 1).hidden, 1);
assert.equal(renderLocalGraph(null), '');
for (const article of ds.articles.keys()) {
  const html = render({article});
  const graph = localGraph(ds, article);
  assert.equal(html.includes('class="local-graph"'), graph.neighbours.length > 0);
  if (graph.neighbours.length) {
    assert.match(html, /class="related"/);
    assert.match(html, /tabindex="-1"/);
    assert(!renderLocalGraph(graph, {titleOf: () => '<script>'}).includes('<script>'));
  }
}
for (const field of ds.fields.keys()) assert(render({field}).includes('<h1'));
console.log('Checked search, graph,', ds.articles.size, 'articles and', ds.fields.size, 'fields.');
const partial = makeLocalizer({prose:[[ds.articles.get(attention).summary, '仅有摘要译文']]});
assert(searchResults(ds, '仅有摘要译文', partial).some(hit => hit.article.id === attention));
