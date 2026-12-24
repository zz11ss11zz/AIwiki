export function makeLocalizer(content) {
  const c = content && typeof content === 'object' ? content : {};
  const pairs = (list) => new Map((Array.isArray(list) ? list : [])
    .filter((p) => Array.isArray(p) && typeof p[0] === 'string' && typeof p[1] === 'string' && p[1]));
  const byId = (obj) => {
    const m = new Map();
    if (obj && typeof obj === 'object') {
      for (const [id, v] of Object.entries(obj)) {
        if (v && typeof v.en === 'string' && typeof v.zh === 'string' && v.zh) m.set(id, v);
      }
    }
    return m;
  };
  const prose = pairs(c.prose);
  const headings = pairs(c.headings);
  const fields = byId(c.fields);
  const articles = byId(c.articles);
  const pinned = (map, item) => {
    const e = item ? map.get(item.id) : null;
    return e && e.en === item.title ? e : null;
  };
  return {
    loaded: Boolean(content),
    prose: (en) => (typeof en === 'string' && prose.has(en) ? prose.get(en) : null),
    heading: (en) => (typeof en === 'string' && headings.has(en) ? headings.get(en) : null),
    field: (f) => pinned(fields, f)?.zh ?? null,
    article: (a) => pinned(articles, a)?.zh ?? null,
    aliases: (a) => {
      const e = pinned(articles, a);
      return e && Array.isArray(e.aliases) ? e.aliases.filter((s) => typeof s === 'string' && s) : [];
    },
  };
}

export async function loadTranslations() {
  try {
    const mod = await import('./zh-content.js');
    return makeLocalizer(mod.ZH_CONTENT);
  } catch {
    return makeLocalizer(null);
  }
}
