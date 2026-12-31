import { canonicalArticleId } from './data.js';

const MEASUREMENT = 'G-KT5KDC9JQ6';
const ROOT = 'https://zz11ss11zz.github.io/AIwiki/';
const KEY = 'aiwiki:analytics-choice:v1';

export function publicPage(input, dataset) {
  const url = new URL(input);
  if (!url.href.startsWith(ROOT)) return null;
  const path = url.pathname.slice('/AIwiki/'.length);
  const params = url.searchParams;
  if (params.has('q')) return null;
  const clean = new URL(url.pathname, ROOT);
  if (['', 'index.html', 'zh/', 'zh/index.html'].includes(path)) {
    clean.pathname = clean.pathname.replace(/index\.html$/, '');
    if (params.has('article')) {
      const id = canonicalArticleId(params.get('article'));
      if (!dataset?.articles.has(id)) return null;
      clean.searchParams.set('article', id);
    } else if (params.has('field')) {
      const id = params.get('field');
      if (!dataset?.fields.has(id)) return null;
      clean.searchParams.set('field', id);
    }
  } else if (!['references.html', 'zh/references.html', 'community-public.html'].includes(path)) {
    return null;
  }
  return clean.href;
}

export function startAnalytics(dataset) {
  const page = publicPage(location.href, dataset);
  if (!page || navigator.globalPrivacyControl || navigator.doNotTrack === '1') return;
  const zh = document.documentElement.lang.startsWith('zh');
  const label = (en, cn) => zh ? cn : en;
  const box = document.createElement('aside');
  box.className = 'analytics-choice';
  box.setAttribute('aria-label', label('Visit statistics', '访问统计'));
  const note = document.createElement('span');
  note.textContent = label('Allow Google Analytics cookies to count visits to public pages? You can change this below.',
    '允许使用 Google Analytics Cookie 统计公开页面的访问量吗？可在页底更改。');
  const yes = document.createElement('button');
  const no = document.createElement('button');
  const change = document.createElement('button');
  yes.textContent = label('Allow', '允许');
  no.textContent = label('Decline', '拒绝');
  change.textContent = label('Visit statistics settings', '访问统计设置');
  document.body.append(box);
  const options = () => box.replaceChildren(note, yes, no);
  change.onclick = options;
  let started = false;
  function choose(allow) {
    box.replaceChildren(change);
    try { localStorage.setItem(KEY, allow ? 'yes' : 'no'); } catch {}
    window['ga-disable-' + MEASUREMENT] = !allow;
    if (!allow) {
      for (const cookie of document.cookie.split(';')) {
        const key = cookie.trim().split('=')[0];
        if (/^aiwiki_ga(?:_[A-Z0-9]+)?$/.test(key)) document.cookie = key + '=; Max-Age=0; Path=/AIwiki/; Secure';
      }
      return;
    }
    if (started) return;
    started = true;
    const queue = window.dataLayer = window.dataLayer || [];
    function gtag() { queue.push(arguments); }
    window.gtag = gtag;
    gtag('consent', 'default', { analytics_storage: 'granted', ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' });
    let origin = '';
    try { origin = new URL(document.referrer).origin; } catch {}
    // Set safe defaults before the tag can read the raw URL or referrer.
    gtag('set', {
      page_location: page, page_title: document.title, page_referrer: origin,
      allow_google_signals: false, allow_ad_personalization_signals: false,
      cookie_domain: 'none', cookie_path: '/AIwiki/', cookie_prefix: 'aiwiki'
    });
    gtag('js', new Date());
    gtag('config', MEASUREMENT, { send_page_view: true });
    const script = document.createElement('script');
    script.async = true;
    script.referrerPolicy = 'no-referrer';
    script.src = 'https://www.googletagmanager.com/gtag/js?id=' + MEASUREMENT;
    document.head.append(script);
  }
  yes.onclick = () => choose(true);
  no.onclick = () => choose(false);
  let choice;
  try { choice = localStorage.getItem(KEY); } catch {}
  if (choice === 'yes' || choice === 'no') choose(choice === 'yes');
  else options();
}
