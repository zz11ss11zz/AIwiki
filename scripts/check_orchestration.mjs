import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadDataset, search } from '../pages/assets/data.js';
import { route } from '../pages/assets/render.js';
import { ZH_CONTENT } from '../pages/assets/zh-content.js';
import { workbenchFigure } from '../pages/assets/article-figures.js';

const raw = JSON.parse(readFileSync(new URL('../pages/data/reader.json', import.meta.url)));
const { ds, warnings } = loadDataset(structuredClone(raw));
assert.deepEqual(warnings, []);
const id = 'guide:autoloop-orca-n8n';
const guide = ds.articles.get(id);
const zh = new Map(ZH_CONTENT.prose);
const headings = new Map(ZH_CONTENT.headings);
const render = article => route(ds, new URLSearchParams({article})).page.html;
const html = render(id);
assert.deepEqual(guide.related_tool_ids, ['tool:autoloop', 'tool:orca', 'tool:n8n', 'tool:antumi']);
for (const old of ['guide:autoloop-n8n','guide:orca-n8n','guide:antumi-orca']) {
  assert(!ds.articles.has(old));
  assert.equal(render(old), html);
}
for (const a of raw.articles) {
  assert(!a.sections.some(s => s.id === 'reading-prompt'));
  const page = render(a.id);
  assert(!page.includes('cite-undefined'));
  for (const [, ref] of page.matchAll(/href="#(cite-[^"]+)"/g)) assert(page.includes('id="' + ref + '"'), ref);
}
for (const tool of guide.related_tool_ids) {
  assert(render(tool).includes('?article=' + encodeURIComponent(id)));
  assert.equal(search(ds, ds.articles.get(tool).title)[0].id, tool);
}
assert.equal(guide.sections.find(s => s.id === 'checks').paragraphs.length, 7);
assert.equal(guide.sections.find(s => s.id === 'scenarios').paragraphs.length, 4);
for (const s of guide.sections) {
  assert(headings.has(s.heading), s.heading);
  for (const p of s.paragraphs) {
    assert(zh.has(p.text), p.text);
    assert(p.claim_ids.length);
    for (const cid of p.claim_ids) assert(ds.claims.get(cid).evidence.length);
  }
}
for (const lang of ['en','zh']) {
  const figures = guide.sections.flatMap(s => s.paragraphs).map(p =>
    workbenchFigure(p.claim_ids[0], lang, () => '')).join('');
  assert.equal((figures.match(/<svg /g) ?? []).length, 9);
}
console.log('Checked guide, legacy routes, bilingual figures and article citations.');
