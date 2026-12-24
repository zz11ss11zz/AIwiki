import { canonicalArticleId, citationOrder } from './data.js';

// Only resolve claims actually cited by the selected public article.
export function resolveEvidence(ds, params) {
  const article = ds.articles.get(canonicalArticleId(params.get('article')));
  if (!article) return null;
  const order = citationOrder(ds, article);
  const selected = params.get('claim');
  const revision = params.get('revision');
  const stale = selected !== null && revision !== article.revision_id;
  const index = stale || !selected ? -1 : order.indexOf(selected);
  return { article, order, stale, index };
}

export function evidenceLink(article, claim) {
  return '?' + new URLSearchParams({ article: article.id, revision: article.revision_id, claim });
}

export function showEvidence(main, ds, params, languageLink, zh) {
  const result = resolveEvidence(ds, params);
  if (!result) return;
  const { article, order, stale, index } = result;
  const items = main.querySelectorAll('ol.references > li');
  if (items.length !== order.length) return;
  const text = (en, cn) => zh ? cn : en;
  items.forEach((item, i) => {
    const id = order[i];
    const details = document.createElement('details');
    details.className = 'evidence-record';
    const summary = document.createElement('summary');
    summary.textContent = text('Evidence details', '证据详情');
    const refs = ds.claims.get(id).evidence;
    const sources = [...new Set(refs.map(e => e.source_id))];
    const list = document.createElement('dl');
    const fields = [
      [text('Article revision', '条目版本'), article.revision_id],
      [text('Claim ID', '论断编号'), id],
      ...sources.map(source => [text('Source ID', '来源编号'), source]),
    ];
    for (const [name, value] of fields) {
      const term = document.createElement('dt');
      const entry = document.createElement('dd');
      term.textContent = name;
      entry.textContent = value;
      list.append(term, entry);
    }
    const link = document.createElement('a');
    link.href = evidenceLink(article, id);
    link.textContent = text('Link to this claim and revision', '本条论断与版本的链接');
    details.append(summary, list, link);
    item.append(details);
    if (i === index) {
      details.open = true;
      item.classList.add('selected-evidence');
      if (languageLink) {
        const target = new URL(languageLink.href);
        target.search = link.search;
        languageLink.href = target.href;
      }
    }
  });
  if (index >= 0 && !location.hash) items[index].scrollIntoView({ block: 'center' });
  if (params.has('claim') && index < 0) {
    const note = document.createElement('p');
    note.className = 'notice';
    note.setAttribute('role', 'status');
    note.textContent = stale
      ? text('The linked revision does not match the current article. Only the current version is shown.',
        '链接中的版本与当前条目不一致。下方显示的是当前版本。')
      : text('This article does not cite the requested claim.', '当前条目没有引用该论断。');
    main.prepend(note);
  }
}
