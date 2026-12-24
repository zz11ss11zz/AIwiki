import { coordinationRows } from './coordination-patterns.js';
// Pure HTML renderers. Every dataset string goes through esc(); URLs through safeUrl().
import {
  articlesInField, relatedTopics, canonicalArticleId, citationOrder, searchResults, localGraph, PREDICATES,
  CLAIM_KINDS, STATUSES, MAX_QUERY,
} from './data.js';
import { ARTICLE_FIGURES, TOOL_COMPARISON, workbenchFigure } from './article-figures.js';
import { COMPARISON_INTRO, GUIDE_SOURCE_LABELS, TOOL_GUIDES } from './tool-guides.js';
import { BROWSER_MEDIA_GUIDE, BROWSER_MEDIA_GUIDE_ID } from './browser-media-guide.js';

const BROWSER_MEDIA_TERMS = ['tool:google-antigravity', 'tool:google-flow', 'tool:tripo3d', 'concept:batch-generation'];

export const BRAND = 'AIwiki';
export const SUBTITLE = 'The Living Encyclopedia and Practical Guide to Artificial Intelligence';
// Approved tagline, docs/PRODUCT.md. Do not reword.
export const TAGLINE = 'Less Noise. More Understanding. Knowledge That Compounds.';

export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[c]);
}

export function safeUrl(value) {
  try {
    const u = new URL(String(value));
    return u.protocol === 'https:' || u.protocol === 'http:' ? u.href : null;
  } catch {
    return null;
  }
}

const q = (k, v) => `?${k}=${encodeURIComponent(v)}`;
export const articleHref = (id) => q('article', id);
export const fieldHref = (id) => q('field', id);
const anchor = (prefix, id) => `${prefix}-${String(id).replace(/[^A-Za-z0-9_-]/g, '_')}`;
const toolComparisonAnchor = (id) => anchor('compare', id);

const badge = (kind, text) => `<span class="badge badge-${esc(kind)}">${esc(text)}</span>`;
const statusBadge = (s) => (s ? badge(s, STATUSES[s] ?? s) : '');

export function syntheticBanner(ds) {
  if (!ds?.synthetic) return '';
  return `<p class="notice" role="note"><strong>Synthetic fixture data.</strong> ${esc(ds.notice)}</p>`;
}

const TOOL_GROUPS = [
  ['workflow-automation', 'Workflow automation', '工作流自动化', ['autoloop', 'n8n']],
  ['multi-agent-desktop', 'Multi-agent desktop applications', '多智能体桌面应用', ['openmausbot']],
  ['agent-frameworks', 'General-purpose agent development frameworks', '通用智能体开发框架', ['openmanus']],
  ['multi-agent-frameworks', 'Multi-agent development frameworks', '多智能体开发框架', ['metagpt']],
  ['app-building-platforms', 'AI application development platforms', 'AI 应用开发平台', ['atoms']],
  ['agent-collaboration', 'Agent collaboration and orchestration', 'Agent 协作与编排',
    ['aionui', 'antigravity-swarm', 'codeg', 'dsh-superagent', 'multica', 'pigbun-partner']],
  ['development-workspaces', 'Development workspaces and clients', '开发工作台与客户端',
    ['antumi', 'cindy', 'google-antigravity', 'mira-workspace', 'herdr', 'orca', 't3-code']],
  ['agent-skills', 'Agent skills and instructions', 'Agent 技能与工作规范', ['andrej-karpathy-skills']],
  ['skill-monetization', 'Agent skill distribution and monetization', '智能体技能分发与变现',
    ['skillpay', 'youmind-skills', 'alipay-skillpay', 'tencent-skillhub-skillpay',
      'skillhq', 'agensi', 'promptbase', 'mcp-market', 'gumroad']],
  ['model-routing', 'Model gateways and routing', '模型接入与路由', ['magpie']],
  ['media-generation', 'Video and 3D creation', '视频与 3D 创作', ['google-flow', 'tripo3d']],
];

export function toolGroups(articles, locale) {
  const remaining = new Map(articles.map(article => [article.id, article]));
  const groups = [];
  for (const [id, en, zh, slugs] of TOOL_GROUPS) {
    const members = articles.filter(article => slugs.some(slug => article.id === `tool:${slug}`));
    if (!members.length) continue;
    for (const member of members) remaining.delete(member.id);
    groups.push({ id, title: locale === 'zh' ? zh : en, articles: members });
  }
  if (remaining.size) {
    groups.push({ id: 'other-tools', title: locale === 'zh' ? '其他工具' : 'Other tools',
      articles: [...remaining.values()] });
  }
  return groups;
}

export function renderSidebarArticles(articles, fieldId, locale, current, titleHtml) {
  const link = article => {
    const currentPage = current.articleId === article.id && (!article.field_id || article.field_id === fieldId)
      ? ' aria-current="page"' : '';
    return `<li><a href="${esc(articleHref(article.id))}"${currentPage}>${titleHtml(article)}</a></li>`;
  };
  if (!articles.length) return '';
  if (fieldId !== 'field:tools') return `<ul>${articles.map(link).join('')}</ul>`;
  return `<ul class="tool-nav-groups">${toolGroups(articles, locale).map(group => {
    const labelId = `tool-nav-${group.id}`;
    return `<li><span id="${labelId}" class="tool-nav-label">${esc(group.title)}</span>
<ul aria-labelledby="${labelId}">${group.articles.map(link).join('')}</ul></li>`;
  }).join('')}</ul>`;
}

const SKILL_COMPARISON_ID = 'compare-skill-marketplaces';
const SKILL_PRODUCTS = [
  ['tool:youmind-skills', 'source:youmind-skills-workflow',
    ['Install a reusable workflow in YouMind. A paid skill is priced in credits at installation.', 'Run the workflow with your own materials, for example to review this week’s draft. Check task usage separately.'],
    ['在 YouMind 里安装可复用的工作流。付费技能在安装时按积分定价。', '用自己的材料运行，比如审阅本周的稿件。任务消耗的积分另看用量。']],
  ['tool:alipay-skillpay', 'source:skillpay-alipay-faq',
    ['Confirm a purchase through Alipay AI Pay. Choose a one-time purchase or access for a fixed period where offered.', 'Receive the skill ZIP or use the skill during the paid term.'],
    ['用支付宝 AI 付确认购买。按商品上架的选项，一次性购买或按周期付费。', '取得技能 ZIP 文件，或在付费周期内使用技能。']],
  ['tool:tencent-skillhub-skillpay', 'source:skillpay-skillhub',
    ['An agent invokes a listed service. Each paid invocation is a billing event.', 'Get the result of that service call, such as a generated video.'],
    ['由智能体调用上架的服务。付费服务按调用次数计费。', '拿到本次服务的结果，例如生成的一段视频。']],
  ['tool:skillhq', 'source:skillhq-sellers',
    ["One-time sale. Seller page lists 80% for Starter and 85% for Pro. Check payment processing separately.","Validated package and CLI installation. Download fingerprints support tracing."],
    ["按商品成交。卖家页列出 Starter 80%、Pro 85%，支付处理费另核对。","经平台检查的技能包，可用命令行安装。下载指纹用于追查副本。"]],
  ['tool:agensi', 'source:agensi-earnings',
    ["One-time or subscription. Creator receives 70% of net sale price excluding VAT. The platform share covers payment processing.","Agent loads the skill through MCP. Paid loads carry a purchase-linked licence notice."],
    ["一次性付费或订阅。创作者拿不含增值税的净售价的 70%，平台分成包含支付处理费。","智能体通过 MCP 加载。付费加载附带关联购买编号的许可声明。"]],
  ['tool:promptbase', 'source:promptbase-fees',
    ["20% platform fee via the marketplace. 0% via the creator’s referral link.","Prompt or a single SKILL.md listing."],
    ["市场成交收 20% 平台费，创作者推荐链接成交收 0%。","提示词，或一个 SKILL.md 技能文件。"]],
  ['tool:mcp-market', 'source:mcp-market-sell',
    ["Seller sets the licence price. The cited public pages do not establish the seller commission.","Direct download or MCP Market Hub plugin sync."],
    ["卖家设定许可价格。所引公开材料未明确卖家抽成。","直接下载，或用 MCP Market Hub 插件同步。"]],
  ['tool:gumroad', 'source:gumroad-fees',
    ["Standard direct fee of 10% + US$0.50, with processing separate. Discover is 30%, including processing.","A digital product download. Gumroad MCP is for running the store."],
    ["标准直销费为 10% 加 0.50 美元，支付处理费另计。Discover 收 30%，含处理费。","数字商品下载。Gumroad MCP 用于管理店铺。"]],
];

function renderSkillComparison(ds, locale, titleHtml) {
  if (!ds || ds.synthetic || !SKILL_PRODUCTS.every(([id]) => ds.articles.has(id))) return '';
  const zh = locale === 'zh';
  const title = zh ? '对比技能市场与付费平台' : 'Compare skill marketplaces and paid platforms';
  const intro = zh
    ? '先看哪一步会收费，再看技能如何交付。同样是一笔钱，买到的可能是文件、平台内使用权，或一次服务的结果。'
    : 'Start with the event that triggers payment, then check how the skill reaches you. You may receive a file, access inside a platform, or the result of a service call.';
  const evidenceNote = zh
    ? '分成比例、平台费和支付处理费各有口径。平台可提供站内搜索、版本同步和侵权处理，创作者也可以通过专属链接触达自己的读者。所引公开资料缺少可横向比较的全平台付费成交和创作者收入数据。单个商品的销量、安装量或营销示例只说明各自的指标。'
    : 'Creator shares, platform fees, and payment processing use different bases. Platform search, version sync, or takedown processes can support distribution and enforcement. Creator referral links reach an audience directly. The cited public sources provide no comparable marketplace-wide figures for paid sales and creator earnings. Listing-level sales, installs, and sales illustrations each measure something different.';
  const labels = zh ? ['工具', '如何计费', '用户获得什么'] : ['Tool', 'When you pay', 'What you receive'];
  const headers = labels.map(label => `<th scope="col">${esc(label)}</th>`).join('');
  const rows = SKILL_PRODUCTS.map(([id, sourceId, en, cn]) => {
    const name = titleHtml(ds.articles.get(id));
    const source = ds.sources.get(sourceId);
    const official = source ? `<br><a class="hint" href="${esc(source)}" rel="noreferrer">${zh ? '官方说明' : 'Official documentation'}</a>` : '';
    const cells = (zh ? cn : en).map(text => `<td>${esc(text)}</td>`).join('');
    return `<tr><th scope="row"><a href="${articleHref(id)}">${name}</a>${official}</th>${cells}</tr>`;
  }).join('');
  return `<h3 id="${SKILL_COMPARISON_ID}">${esc(title)}</h3><p>${esc(intro)}</p>
<div class="tool-comparison-scroll" role="region" aria-labelledby="${SKILL_COMPARISON_ID}" tabindex="0">
<table class="tool-comparison" aria-labelledby="${SKILL_COMPARISON_ID}"><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table>
</div><p>${esc(evidenceNote)}</p>`;
}

function renderCoordinationPatterns(ds, locale, titleHtml) {
  const zh = locale === 'zh';
  const language = zh ? 1 : 0;
  const id = 'coordination-patterns';
  const title = zh ? '六种方案如何协作与编排' : 'How these six systems coordinate work';
  const headers = zh ? ['工具与协作方式', '工作怎样开始', '上下文与消息交给谁', '结果或问题如何交回']
    : ['Tool and pattern', 'How work starts', 'Where context and messages go', 'How results or problems come back'];
  const rows = coordinationRows.filter(row => ds.articles.has(row.id)).map(row => {
    const article = ds.articles.get(row.id);
    const links = row.evidence.map((url, i) => `<a href="${esc(url)}" aria-label="${esc(article.title)} ${zh ? '来源' : 'source'} ${i + 1}">[${i + 1}]</a>`).join(' ');
    const cells = row.cells.map(cell => `<td>${esc(cell[language])}</td>`).join('');
    return `<tr><th scope="row"><a href="${articleHref(row.id)}">${titleHtml(article)}</a><br>${esc(row.pattern[language])}<br>${links}</th>${cells}</tr>`;
  });
  if (!rows.length) return '';
  return `<h3 id="${id}">${title}</h3><div class="tool-comparison-scroll" role="region" aria-labelledby="${id}" tabindex="0">
<table class="tool-comparison" aria-labelledby="${id}"><thead><tr>${headers.map(label => `<th scope="col">${label}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
}

export function renderToolGroups(articles, locale, renderItem, ds, titleHtml = article => esc(article.title)) {
  const overview = ds?.articles.get('concept:agent-collaboration-architectures');
  return toolGroups(articles, locale).map(group => {
    const entries = group.id === 'agent-collaboration' && overview
      ? [overview, ...group.articles]
      : group.articles;
    let comparison = '';
    if (group.id === 'agent-collaboration') comparison = renderCoordinationPatterns(ds, locale, titleHtml);
    if (group.id === 'skill-monetization') comparison = renderSkillComparison(ds, locale, titleHtml);
    return section(group.id, group.title, `${comparison}<ul class="result-list">${entries.map(renderItem).join('')}</ul>`).html;
  }).join('');
}

export function renderSidebar(ds, current = {}) {
  const items = [...ds.fields.values()].map((f) => {
    const list = articlesInField(ds, f.id);
    const isField = current.fieldId === f.id;
    const sub = renderSidebarArticles(list, f.id, 'en', current, a => esc(a.title));
    return `<li><a href="${esc(fieldHref(f.id))}"${isField ? ' aria-current="page"' : ''}>${esc(f.title)}</a>`
      + ` <span class="count">(${list.length})</span>${sub}</li>`;
  }).join('');
  return `<h2 id="toc-heading" class="nav-heading">Browse by field</h2><ul class="tree">${items}<li class="appendix-nav"><a href="references.html">Appendix: Community references</a></li></ul>`;
}

export function renderHome(ds) {
  const fields = [...ds.fields.values()].map((f) => {
    const n = articlesInField(ds, f.id).length;
    return `<li><a href="${esc(fieldHref(f.id))}">${esc(f.title)}</a> <span class="count">${n ? `${n} article${n > 1 ? 's' : ''}` : 'No articles yet'}</span></li>`;
  }).join('');
  return {
    title: `${BRAND} — ${SUBTITLE}`,
    html: `<section class="hero" aria-labelledby="home-title">
<h1 id="home-title">${BRAND}</h1>
<p class="subtitle">${esc(SUBTITLE)}</p>
<p class="tagline">${esc(TAGLINE)}</p>
</section>
${syntheticBanner(ds)}
<p class="status-note">Reader preview. Entries marked as candidates await editorial review.</p>
<section aria-labelledby="fields-heading"><h2 id="fields-heading">Entry points</h2><ul class="field-list">${fields}</ul></section>`,
  };
}

export function renderField(ds, fieldId) {
  const f = ds.fields.get(fieldId);
  if (!f) return renderNotFound('field', fieldId);
  const comparison = renderToolDirectory(ds, fieldId);
  const list = articlesInField(ds, fieldId);
  const body = list.length
    ? fieldId === 'field:tools' ? renderToolGroups(list, 'en', resultItem, ds)
      : `<ul class="result-list">${list.map(resultItem).join('')}</ul>`
    : comparison ? '' : '<p class="empty">No published articles in this field yet.</p>';
  return {
    title: `${f.title} — ${BRAND}`,
    html: `${breadcrumb([[f.title]])}${syntheticBanner(ds)}<h1>${esc(f.title)}</h1>${body}${comparison?.html ?? ''}${renderFieldReferences(ds, f)}`,
  };
}

export function renderFieldReferences(ds, field, locale = 'en', titleHtml = article => esc(article.title)) {
  const ids = field.related_article_ids;
  if (!Array.isArray(ids)) return '';
  const links = [...new Set(ids)].map(id => ds.articles.get(id))
    .filter(article => article && article.field_id !== field.id)
    .map(article => `<li><a href="${esc(articleHref(article.id))}">${titleHtml(article)}</a></li>`);
  if (!links.length) return '';
  const heading = locale === 'zh' ? '相关工具与指南' : 'Related tools and guides';
  return section('field-references', heading, `<ul class="related">${links.join('')}</ul>`).html;
}

function resultItem(a) {
  return `<li><a href="${esc(articleHref(a.id))}">${esc(a.title)}</a><p>${esc(a.summary)}</p></li>`;
}

function breadcrumb(trail) {
  const parts = [`<li><a href="./">Home</a></li>`];
  trail.forEach(([text, href], i) => {
    const last = i === trail.length - 1;
    parts.push(last
      ? `<li><span aria-current="page">${esc(text)}</span></li>`
      : `<li><a href="${esc(href)}">${esc(text)}</a></li>`);
  });
  return `<nav class="breadcrumb" aria-label="Breadcrumb"><ol>${parts.join('')}</ol></nav>`;
}

function renderFigureContent(figure, locale) {
  const [, credit, alt, instructions] = figure[locale];
  const zh = locale === 'zh';
  const source = `<a href="${esc(figure.source)}" rel="noreferrer">${esc(credit)}</a>`;
  const image = esc(figure.image);
  const fullSize = zh ? '查看原图' : 'Full-size image';
  const size = figure.size ? ` width="${figure.size[0]}" height="${figure.size[1]}"` : '';
  const visual = image
    ? `<figure class="article-figure${figure.paper ? ' paper-figure' : ''}">
<a href="${image}" rel="noreferrer"><img src="${image}" alt="${esc(alt)}"${size} loading="lazy" decoding="async" referrerpolicy="no-referrer"></a>
<figcaption>${source} · <a href="${image}" rel="noreferrer">${fullSize}</a></figcaption>
</figure>`
    : `<p><a href="${esc(figure.demo)}" rel="noreferrer">${zh ? '打开官方演示动图（约 61 MB）' : 'Open the official animated demo (about 61 MB)'}</a> · ${source}</p>`;
  const steps = instructions.map(([label, instruction]) =>
    `<li><details><summary>${esc(label)}</summary><p>${esc(instruction)}</p></details></li>`
  ).join('');
  const guide = figure.guide ? `<p class="hint"><a href="${esc(figure.guide)}" rel="noreferrer">${zh ? 'T3 Code 官方会话指南' : 'T3 Code thread guide'}</a></p>` : '';
  return `${visual}<ol class="figure-steps">${steps}</ol>${guide}`;
}

function renderFigure(figure, locale) {
  return section(figure.id, figure[locale][0], renderFigureContent(figure, locale));
}

function section(id, title, body) {
  return { id, title, html: `<section aria-labelledby="${id}"><h2 id="${id}">${esc(title)}</h2>${body}</section>` };
}

function availableTools(ds) {
  return ds.synthetic ? [] : TOOL_COMPARISON.filter(([id]) => ds.articles.get(id)?.field_id === 'field:tools');
}

export function renderToolDirectory(ds, fieldId, locale = 'en') {
  if (fieldId !== 'field:tools') return null;
  const tools = availableTools(ds);
  if (tools.length < 2) return null;
  const zh = locale === 'zh';
  const title = zh ? '对比多智能体协作工具' : 'Compare agent collaboration tools';
  const labels = zh ? ['工具', '适用场景', '工作方式', '如何跟进'] : ['Tool', 'When to use it', 'How it works', 'Where to follow progress'];
  const support = zh ? '官方说明' : 'Official documentation';
  const headers = labels.map(label => `<th scope="col">${esc(label)}</th>`).join('');
  const rows = tools.map(([id, source, en, cn]) => {
    const name = esc(ds.articles.get(id).title);
    const practiceLabel = TOOL_GUIDES.get(id)?.example?.[locale]?.comparisonLabel;
    const practiceLink = practiceLabel
      ? `<br><a href="${articleHref(id)}#practice" aria-label="${esc(practiceLabel)} (${name})">${esc(practiceLabel)}</a>`
      : '';
    const cells = (zh ? cn : en).map(text => `<td>${esc(text)}</td>`).join('');
    return `<tr id="${toolComparisonAnchor(id)}"><th scope="row"><a href="${articleHref(id)}">${name}</a><br>
<a class="hint" href="${esc(source)}" rel="noreferrer" aria-label="${support} (${name})">${support}</a>${practiceLink}</th>${cells}</tr>`;
  }).join('');
  const intro = COMPARISON_INTRO[locale].map(text => `<p>${esc(text)}</p>`).join('');
  const page = section('compare-tools', title, `${intro}
<div class="tool-comparison-scroll" role="region" aria-labelledby="compare-tools" tabindex="0">
<table class="tool-comparison" aria-labelledby="compare-tools"><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table>
</div>`);
  return page;
}

function guideSources(sources, zh) {
  const links = sources.map(url =>
    `<a href="${esc(url)}" rel="noreferrer">${esc(GUIDE_SOURCE_LABELS.get(url)[zh ? 1 : 0])}</a>`
  ).join(' · ');
  return `<p class="hint">${links}</p>`;
}

function renderBrowserMediaGuide(locale) {
  const zh = locale === 'zh';
  const labels = zh
    ? { agent: '可交给智能体', required: '系统要求人工确认', review: '本指南建议人工复核' }
    : { agent: 'Agent can prepare', required: 'Product requires human confirmation', review: 'Human review recommended' };
  return BROWSER_MEDIA_GUIDE.map(route => {
    const { title, intro, steps, prompt } = route[locale];
    const figure = renderFigureContent(ARTICLE_FIGURES.get(route.figureId), locale);
    const list = steps.map(([mode, label, instruction]) =>
      `<li><strong>${esc(label)}</strong> <span class="badge guide-step-${mode}">${labels[mode]}</span><p>${esc(instruction)}</p></li>`
    ).join('');
    const example = prompt
      ? `<h3>${zh ? '可复制的 Antigravity 指令' : 'Prompt to copy into Antigravity'}</h3><pre class="guide-prompt">${esc(prompt)}</pre>`
      : '';
    const links = route.sources.map(([url, en, cn]) =>
      `<a href="${esc(url)}" rel="noreferrer">${esc(zh ? cn : en)}</a>`
    ).join(' · ');
    const comment = route.id === 'browser-setup'
      ? `<p class="hint"><a href="references.html#reference-browser-batch-media">${zh ? '这篇指南源于一条微信网友评论' : 'Read the community comment that suggested this workflow'}</a></p>`
      : '';
    return section(route.id, title, `<p>${esc(intro)}</p>${comment}${figure}<ol class="guide-steps">${list}</ol>${example}<p class="hint">${links}</p>`);
  });
}

const ARCHITECTURE_COMPARISON = [
  [["antumi"], 'antumi',
    ["Delegate a review from the main conversation.","The reviewer returns findings to that conversation.","The coordinator can review branch changes. Users answer interactive prompts."],
    ["从主会话委派审查任务。","审查意见回到主会话。","协调者可验收分支改动，交互授权由用户确认。"]],
  [["n8n"], "n8n",
    ["Connected nodes define the steps. Under the default v1 execution order, one branch finishes before the next begins.","The parent passes data to a sub-workflow; when it waits for completion, it receives the output of the last node.","Wait can resume on a form submission or webhook. Route the review result to acceptance or revision and set a stopping condition."],
    ["节点连线定义步骤。默认的 v1 执行顺序是走完一条分支，再走下一条。","父流程把数据交给子流程；若选择等待完成，父流程会收到子流程末端节点的输出。","Wait 节点可在收到表单或 Webhook 后恢复。流程作者决定审核通过后如何结束、驳回后退回哪一步，以及何时停止返工。"]],
  [["mira-workspace"], "mira-workspace",
    ["Mira Bot splits a request among assistants. Each runs in its own session; a configured concurrency limit queues excess sessions.","Mentioning a session enables messaging between the two sessions. Each task also has a discussion thread where its results appear.","A reply in the task thread goes to that task’s session. A person can compare two versions and ask the chosen assistant for a revision."],
    ["Mira Bot 把请求拆给不同助手，各自在独立会话中执行。设有并发上限时，多出的会话排队等候。","在指令中点名另一个会话可启用两者之间的消息互通。每项任务也有自己的讨论话题，结果会回到那里。","在任务话题里回复，意见会送回对应会话。用户可以并排比较两版结果，再让选中的助手修改。"]],
  [["dsh-superagent"], "dsh-superagent",
    ["DeepSeek’s prototype opens a ticket for accepted work. Each ticket has an executor session and directory; worker slots limit concurrent launches.","The executor handles follow-ups in the ticket’s own thread. It hands out-of-scope requests back for assessment by the main session.","A ready report with an open PR puts the ticket into review. Retrying a blocked or failed ticket starts a new assignment in the same session, directory and branch, retaining any PR."],
    ["DeepSeek 的公开原型为接下的任务建立工单。每张工单有独立的执行会话和目录，同时能启动多少个执行者受并发名额限制。","工单所属讨论串里的追问先交给执行者。范围内由它处理，超出范围的请求交回主会话评估。","执行者报告就绪且 PR 仍开放时，工单进入待审。对阻塞或失败的工单发起重试，会在原会话、目录和分支中建立新指派，沿用已有 PR。"]],
  [["multica"], "multica-execution",
    ["Issue blockers hold downstream work until the upstream issues finish. Cycles are rejected.","A status handoff passes the issue and instructions to the next handler. The timeline records the handoff.","The reviewer can send a rejected issue to a configured earlier step. The handler updates its status."],
    ["上游工单未完成时，下游等待。系统拒绝循环依赖。","状态交接把工单和说明交给下一位处理者，交接记录可在时间线查看。","审核人可将驳回的工单送回预设步骤，由处理者更新状态。"]],
  [["antigravity-swarm"], "swarm-communication",
    ["The coordinator splits independent work among parallel workers.","Workers coordinate on a shared board. Arrows in the Graph tab count mentions between participants.","A dedicated verifier checks the diff and tests, then directs findings to the responsible worker."],
    ["协调者拆分独立任务，分给多个 Worker 并行执行。","团队通过共享消息板协调。Graph 页的箭头表示谁提及了谁，权重按帖子计数。","专职 Verifier 审查差异、运行测试，把问题交给负责修改的 Worker。"]],
  [["aionui"], "aionui-dependencies",
    ["AionCore checks that the blocker list is empty before notifying and waking an eligible task owner. Completing an upstream task clears its downstream blocker.","The leader delegates through Team MCP. Teammates exchange results through a mailbox and update the shared board.","The leader collects results. The cited wake-up and mailbox paths do not establish a mandatory review-and-retry cycle."],
    ["AionCore 发现任务仍有阻塞项时，不会因此唤醒负责人。上游完成后，系统清除对应阻塞项。","Leader 通过 Team MCP 派活，队员通过异步邮箱交换结果并更新共享看板。","Leader 汇总结果。已查到的唤醒与邮箱代码不足以证明每项任务都须审查、失败后自动重试。"]],
  [["codeg"], "delegation",
    ["The lead can fan out independent tasks or relay one result into the next assignment.","Each worker gets a fresh session and returns one result. The lead carries context between stages.","The lead can request a second-opinion review. A follow-up assignment starts a fresh worker session."],
    ["Lead 可并行派发独立任务，也可把上一阶段结果交给下一位 Worker。","每次委派新建会话、返回一次结果；跨阶段的上下文由 Lead 传递。","Lead 可以另请一个 Agent 复核。需要跟进时再次委派，会开启新会话。"]],
  [["cindy"], "delegation",
    ["The lead assigns parallel or sequential work to persistent worker sessions.","Each worker has its own context and history. The dispatcher delivers or queues inter-agent messages.","The lead accepts and summarizes worker results. The design assigns review responsibility to the lead."],
    ["Lead 把任务串行或并行派给可持续使用的 Worker 会话。","各 Worker 保留独立上下文和历史。调度组件负责投递或排队处理 Agent 间消息。","Lead 负责验收 Worker 的结果并汇总，架构文档明确了这一职责。"]],
  [["t3-code"], "delegation",
    ["Delegated subagents appear under the parent thread.","Follow work in the conversation card or Agents view. For provider-internal read-only subagents, message the parent.","Stopping the parent stops its delegated subagents. The sidebar guide documents lifecycle controls; it gives no automatic rejection rule."],
    ["被委派的子 Agent 关联到父线程。","可从对话卡片或 Agents 视图查看工作。供应商内部启动的只读子 Agent 需通过父线程传话。","停止父线程会停止其委派的子 Agent。侧栏文档说明了生命周期控制，未给出自动驳回规则。"]],
  [["pigbun-partner"], "pigbun-workstreams",
    ["A user goal opens a workstream that continues outside the chat. The internal scheduling algorithm is undisclosed in the public guide.","Context, tools and activity history stay with the workstream. The guide does not identify message routes between internal agents.","The workstream calls the user back for decisions, permission or real-world access."],
    ["用户目标形成工作流，可在聊天之外持续推进。公开指南未披露内部调度算法。","工作流保留上下文、工具与活动历史。公开指南未说明内部 Agent 之间的消息路径。","遇到需要判断、授权或现实访问权限的步骤时，工作流请用户介入。"]],
  [["orca"], "tooling",
    ["Independent attempts run in separate Git worktrees.","A person can attach inline comments to a diff and send them to the chosen agent.","The reviewer compares attempts, picks one and sends back comments for revision."],
    ["多种实现分别在独立 Git 工作树中运行。","审阅者可以在代码差异上写行内批注，再发送给选中的 Agent。","由人比较多个实现，选定一个，把修改意见交回去。"]],
  [["herdr"], "tooling",
    ["Herdr runs and manages terminal sessions and panes.","The agent list shows session status across connected machines.","Users can reattach to a session and resume supported agents. This documents session recovery."],
    ["Herdr 管理终端会话和窗格。","Agent 列表集中显示已连接机器上的会话状态。","用户可重新连接会话并恢复受支持的 Agent。此处记录的是会话恢复。"]],
  [["magpie"], "tooling",
    ["Routing rules select a model or provider for a request.","The Routing tab shows the matching rule and destination for each turn.","Failover can change the provider handling a request. It operates at the model-request level."],
    ["路由规则为请求选择模型或供应商。","Routing 页显示每轮请求命中了哪条规则、发往哪里。","故障转移可改用其他供应商处理请求，作用对象是模型调用。"]],
];

export const ARCHITECTURE_DIAGRAM_ID = 'architecture-diagram';

function renderArchitectureDiagram(articleId, locale, cite) {
  const zh = locale === 'zh';
  const id = ARCHITECTURE_DIAGRAM_ID;
  const title = zh ? '并行开发中的三种关系' : 'Three views of the same parallel development task';
  const label = (x, y, text, classes = 'diagram-label', align = 'middle') =>
    `<text x="${x}" y="${y}" text-anchor="${align}" class="${classes}">${esc(text)}</text>`;
  const node = (x, y, width, height, name, detail) => {
    const center = x + width / 2;
    const nameY = y + (detail ? 20 : height / 2 + 5);
    return `<rect x="${x}" y="${y}" width="${width}" height="${height}" rx="6"/>
${label(center, nameY, name, 'diagram-name')}${detail ? label(center, y + 38, detail) : ''}`;
  };
  const panel = (key, heading, description, draw) => {
    const marker = `${id}-${key}-arrow`;
    const edge = (path, arrow = true, type = '') =>
      `<path class="diagram-edge ${type}" d="${path}"${arrow ? ` marker-end="url(#${marker})"` : ''} />`;
    return `<div class="architecture-diagram-panel"><div><h3>${esc(heading)}</h3><p>${esc(description)}</p></div>
<svg viewBox="0 0 300 188" aria-hidden="true" focusable="false">
<defs><marker id="${marker}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path class="diagram-arrowhead" d="M0 0 L8 4 L0 8 Z"/></marker></defs>
${draw(edge)}</svg></div>`;
  };
  const workerA = 'Worker A';
  const workerB = 'Worker B';
  const date = zh ? '日期校验' : 'Validate dates';
  const amount = zh ? '金额校验' : 'Validate amounts';
  const reviewer = zh ? '审查者' : 'Reviewer';
  const dependency = panel('dependencies', zh ? '任务依赖' : 'Task dependencies',
    zh ? 'A 和 B 并行开发。两项改动都完成后，审查才开始。' : 'A and B work in parallel. Review starts once both changes are ready.',
    edge => [
      edge('M76 60 V82 H150', false), edge('M224 60 V82 H150', false), edge('M150 82 V120'),
      node(12, 12, 128, 48, workerA, date), node(160, 12, 128, 48, workerB, amount),
      node(84, 122, 132, 48, reviewer, zh ? '开始审查' : 'Start review'),
      label(158, 104, zh ? '两项完成' : 'Both ready', 'diagram-label', 'start'),
    ].join(''));
  const messages = panel('messages', zh ? 'Agent 间的消息' : 'Agent messages',
    zh ? 'A 向 B 询问测试样例，B 发回样例。箭头从发送者指向接收者。' : 'A asks B for a test fixture, and B shares it. Each arrow runs from sender to recipient.',
    edge => [
      edge('M76 65 V45 H224 V65', true, 'diagram-message'),
      edge('M224 113 V139 H76 V113', true, 'diagram-message'),
      node(12, 65, 128, 48, workerA, date), node(160, 65, 128, 48, workerB, amount),
      label(150, 34, zh ? '询问测试样例' : 'Ask for test fixture'),
      label(150, 159, zh ? '发回测试样例' : 'Share test fixture'),
    ].join(''));
  const rework = panel('rework', zh ? '审查与返工' : 'Review and rework',
    zh ? '日期测试失败后，审查者把改动退回 A。A 修正并重新提交，复查通过后流程结束。' : 'A failed date test sends the change back to A. A fixes and resubmits it. A passing rerun ends the cycle.',
    edge => [
      edge('M76 65 V45 H224 V65'), edge('M224 113 V137 H76 V113'), edge('M268 113 V153'),
      node(12, 65, 128, 48, workerA, zh ? '修正日期校验' : 'Fix date check'),
      node(160, 65, 128, 48, reviewer, zh ? '运行测试' : 'Run tests'),
      node(230, 155, 60, 29, zh ? '结束' : 'Done'),
      label(150, 34, zh ? '重新提交' : 'Resubmit fix'),
      label(146, 157, zh ? '测试失败，退回修正' : 'Test fails: revise'),
      label(262, 151, zh ? '通过' : 'Pass', 'diagram-label', 'end'),
    ].join(''));
  const caption = zh
    ? '示意案例中，两名 Worker 分别实现日期和金额校验。'
    : 'In this example, two workers implement date and amount validation.';
  return section(id, title, `<figure class="article-figure architecture-diagram">${dependency}${messages}${rework}
<figcaption>${esc(caption)}${cite('claim:collaboration-three-mechanisms')} · <a href="${articleHref(articleId)}#${id}">${zh ? '示意图链接' : 'Link to this diagram'}</a></figcaption></figure>`);
}

function renderArchitectureComparison(ds, article, locale, titleHtml, cite) {
  const zh = locale === 'zh';
  const id = 'architecture-comparison';
  const title = zh ? '工具协作机制对比' : 'Compare tool collaboration mechanisms';
  const headers = (zh ? ['工具', '执行图', '通信图', '反馈循环']
    : ['Tool', 'Execution graph', 'Communication graph', 'Feedback loop'])
    .map(label => `<th scope="col">${esc(label)}</th>`).join('');
  const rows = ARCHITECTURE_COMPARISON.map(([slugs, claim, en, cn]) => {
    const tools = slugs.map(slug => `tool:${slug}`).filter(toolId => article.related_tool_ids.includes(toolId));
    if (!tools.length) return '';
    const names = tools.map(toolId =>
      `<a href="${articleHref(toolId)}">${titleHtml(ds.articles.get(toolId))}</a>`
    ).join('<br>');
    const cells = (zh ? cn : en).map(text => `<td>${esc(text)}</td>`).join('');
    return `<tr><th scope="row">${names}${cite(`claim:collaboration-${claim}`)}</th>${cells}</tr>`;
  }).join('');
  return section(id, title, `<div class="tool-comparison-scroll" role="region" aria-labelledby="${id}" tabindex="0">
<table class="tool-comparison" aria-labelledby="${id}"><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table>
</div>`);
}

export function articleExtras(ds, currentId, locale = 'en', titleHtml = article => esc(article.title), cite = () => '') {
  if (ds.synthetic) return [];
  const extras = [];
  const zh = locale === 'zh';
  if (currentId === BROWSER_MEDIA_GUIDE_ID) return renderBrowserMediaGuide(locale);
  const skillArticles = [...SKILL_PRODUCTS.map(([id]) => id), 'tool:skillpay'];
  if (skillArticles.includes(currentId)) {
    const peers = skillArticles.filter(id => id !== currentId && ds.articles.has(id)).map(id =>
      `<li><a href="${articleHref(id)}">${titleHtml(ds.articles.get(id))}</a></li>`
    ).join('');
    const compare = SKILL_PRODUCTS.every(([id]) => ds.articles.has(id))
      ? `<p><a href="${fieldHref('field:tools')}#${SKILL_COMPARISON_ID}">${zh ? '查看技能市场与付费平台对照' : 'Compare skill marketplaces and paid platforms'}</a></p>`
      : '';
    if (peers) extras.push(section('skill-marketplaces', zh ? '相关技能市场与付费平台' : 'Related skill marketplaces and paid platforms',
      `${compare}<ul class="related">${peers}</ul>`));
  }
  const currentArticle = ds.articles.get(currentId);
  const relatedArticles = (currentArticle?.related_article_ids ?? [])
    .map(id => ds.articles.get(id)).filter(Boolean);
  if (relatedArticles.length) {
    const links = relatedArticles.map(article =>
      `<li><a href="${articleHref(article.id)}">${titleHtml(article)}</a></li>`
    ).join('');
    extras.push(section('related-reading', zh ? '延伸阅读' : 'Related reading', `<ul class="related">${links}</ul>`));
  }
  const relatedTools = currentArticle?.related_tool_ids ?? [];
  if (currentId === 'concept:agent-collaboration-architectures' && relatedTools.length) {
    extras.push(renderArchitectureDiagram(currentId, locale, cite), renderArchitectureComparison(ds, currentArticle, locale, titleHtml, cite));
  }
  if (relatedTools.length) {
    const links = relatedTools.map(id =>
      `<li><a href="${articleHref(id)}">${esc(ds.articles.get(id).title)}</a></li>`
    ).join('');
    extras.push(section('related-tools', zh ? '相关工具条目' : 'Related tool articles', `<ul class="related">${links}</ul>`));
  }
  if (ds.articles.get(currentId)?.field_id === 'field:tools') {
    const relatedArticles = [...ds.articles.values()].filter(article => article.related_tool_ids?.includes(currentId));
    if (relatedArticles.length) {
      const links = relatedArticles.map(article =>
        `<li><a href="${articleHref(article.id)}">${titleHtml(article)}</a></li>`
      ).join('');
      extras.push(section('related-articles', zh ? '相关词条' : 'Related articles', `<ul class="related">${links}</ul>`));
    }
  }
  const guide = TOOL_GUIDES.get(currentId);
  if (guide) {
    for (const [id, title] of [
      ['origin', zh ? '起源与开发者' : 'Origins and developers'],
      ['features', zh ? '功能怎么用' : 'How the features work'],
    ]) {
      const content = guide[id];
      if (!content) continue;
      const paragraphs = content[locale].map(text => `<p>${esc(text)}</p>`).join('');
      extras.push(section(id, title, paragraphs + guideSources(content.sources, zh)));
    }
  }
  const figure = ARTICLE_FIGURES.get(currentId);
  if (figure) extras.push(renderFigure(figure, locale));
  if (guide?.subscriptions) {
    const title = zh ? '使用现有订阅接入 Gemini、GPT 和 Claude' : 'Use existing Gemini, GPT, and Claude subscriptions';
    const paragraphs = guide.subscriptions.map(entry =>
      `<p>${esc(entry[locale])}</p>${guideSources(entry.sources, zh)}`
    ).join('');
    extras.push(section('subscriptions', title, paragraphs));
  }
  if (BROWSER_MEDIA_TERMS.includes(currentId)) {
    const peers = BROWSER_MEDIA_TERMS.filter(id => id !== currentId && ds.articles.has(id)).map(id => {
      const name = zh && id === 'concept:batch-generation' ? '批量生成' : ds.articles.get(id).title;
      return `<a href="${articleHref(id)}">${esc(name)}</a>`;
    }).join(' · ');
    const label = zh ? '查看微信网友原话' : 'Read the community example';
    const description = zh
      ? '这条评论把浏览器代操作与两个生成工具放进同一个工作流。组合流程尚未实测。'
      : 'The comment describes a browser agent operating two generation tools. The combined workflow has not been tested.';
    const practice = ds.articles.has(BROWSER_MEDIA_GUIDE_ID)
      ? `<p><a href="${articleHref(BROWSER_MEDIA_GUIDE_ID)}">${zh ? '阅读批量生成实操指南' : 'Read the batch generation walkthrough'}</a></p>`
      : '';
    extras.push(section('community-use-case', zh ? '网友举例' : 'Community example',
      `<p>${description} <a href="references.html#reference-browser-batch-media">${label}</a></p><p>${peers}</p>${practice}`));
  }
  const tools = availableTools(ds);
  const listedInComparison = tools.length > 1 && tools.some(([id]) => id === currentId);
  if (guide) {
    const { title, setup, steps, comparisonLabel } = guide.example[locale];
    const task = zh ? '这是根据官方文档设计的练习，尚未在应用里实跑。' : 'This practice exercise follows the official documentation and has yet to be run in the app.';
    const stepsHtml = steps.map(text => `<li>${esc(text)}</li>`).join('');
    const backLabel = zh ? '返回工具对照' : 'Back to tool comparison';
    const backLink = comparisonLabel && listedInComparison
      ? `<p><a href="${fieldHref('field:tools')}#${toolComparisonAnchor(currentId)}">${backLabel}</a></p>`
      : '';
    extras.push(section('practice', title, `<p class="hint">${task}</p><p>${esc(setup)}</p><ol class="guide-steps">${stepsHtml}</ol>${guideSources(guide.example.sources, zh)}${backLink}`));
  }
  if (listedInComparison) {
    const peers = tools.filter(([id]) => id !== currentId).map(([id]) =>
      `<li><a href="${articleHref(id)}">${esc(ds.articles.get(id).title)}</a></li>`
    ).join('');
    const parent = `${fieldHref('field:tools')}#compare-tools`;
    const label = zh ? '回到工具目录看横向对比' : 'Compare all tools in the directory';
    extras.push(section('compare-tools', zh ? '同类工具' : 'Related tools', `<p><a href="${parent}">${label}</a></p><ul class="related">${peers}</ul>`));
  }
  return extras;
}

export function renderArticle(ds, articleId) {
  const a = ds.articles.get(articleId);
  if (!a) return renderNotFound('article', articleId);
  const field = a.field_id ? ds.fields.get(a.field_id) : null;
  const order = citationOrder(ds, a);
  const num = new Map(order.map((cid, i) => [cid, i + 1]));
  const backrefs = new Map();
  let refSeq = 0;
  const cite = (cid) => {
    const n = num.get(cid);
    const refId = `cite-ref-${n}-${++refSeq}`;
    if (!backrefs.has(n)) backrefs.set(n, []);
    backrefs.get(n).push(refId);
    return `<sup class="cite"><a id="${refId}" href="#cite-${n}" aria-label="Citation ${n}">[${n}]</a></sup>`;
  };

  const sections = a.sections.map(s => {
    const paras = s.paragraphs.map((p) => `<p>${esc(p.text)}${p.claim_ids.map(cite).join('')}</p>`
      + (ds.synthetic ? '' : workbenchFigure(p.claim_ids[0], 'en', cite))).join('');
    return `<section aria-labelledby="${anchor('sec', s.id)}"><h2 id="${anchor('sec', s.id)}">${esc(s.heading)}</h2>${paras}</section>`;
  });
  const extras = articleExtras(ds, a.id, 'en', undefined, cid => num.has(cid) ? cite(cid) : '');
  const extraIndex = a.id === 'guide:autoloop-orca-n8n' ? sections.length : 1;
  if (sections.length) sections.splice(extraIndex, 0, ...extras.map(extra => extra.html));

  const related = relatedTopics(ds, a.id);
  const relatedHtml = related.length
    ? `<section aria-labelledby="related-heading"><h2 id="related-heading">Related topics</h2>
<p class="hint">Only relationships recorded in the knowledge graph are listed; each label states how the topic relates to <em>${esc(a.title)}</em>.</p>
${renderLocalGraph(localGraph(ds, a.id))}
<ul class="related">${related.map((r) => `<li><span class="rel-label">${esc(r.label)}</span> <a href="${esc(articleHref(r.other.id))}">${esc(r.other.title)}</a> ${statusBadge(r.edge.status)}${r.edge.claim_id ? cite(r.edge.claim_id) : ''}${r.edge.rationale ? `<p>${esc(r.edge.rationale)}</p>` : ''}${r.edge.claim_id ? '' : '<p class="hint">No supporting citation recorded for this relationship.</p>'}</li>`).join('')}</ul></section>`
    : '';

  const refs = order.length
    ? `<ol class="references">${order.map((cid, i) => refItem(ds, ds.claims.get(cid), i + 1, backrefs.get(i + 1) ?? [])).join('')}</ol>`
    : '<p class="empty">This article has no citations yet. Its text is unverified.</p>';

  const tocItems = a.sections.map((s) => `<li><a href="#${anchor('sec', s.id)}">${esc(s.heading)}</a></li>`);
  tocItems.splice(extraIndex, 0, ...extras.map(({ id, title }) => `<li><a href="#${id}">${esc(title)}</a></li>`));
  if (related.length) tocItems.push('<li><a href="#related-heading">Related topics</a></li>');
  tocItems.push('<li><a href="#references-heading">References</a></li>');

  const trail = field ? [[field.title, fieldHref(field.id)], [a.title]] : [[a.title]];
  return {
    title: `${a.title} — ${BRAND}`,
    html: `${breadcrumb(trail)}${syntheticBanner(ds)}
<article lang="${esc(a.locale || 'en')}" aria-labelledby="article-title">
<header class="article-head">
<h1 id="article-title">${esc(a.title)}</h1>
${a.aliases.length ? `<p class="aliases">Also known as: ${a.aliases.map(esc).join(', ')}</p>` : ''}
<p class="meta">${statusBadge(a.status)} <span>ID <code>${esc(a.id)}</code></span> <span>Revision <code>${esc(a.revision_id)}</code></span>${a.updated_at ? ` <span>Updated <time datetime="${esc(a.updated_at)}">${esc(a.updated_at)}</time></span>` : ''}</p>
<p class="summary">${esc(a.summary)}</p>
</header>
<nav class="toc" aria-label="On this page"><h2 class="nav-heading">Contents</h2><ol>${tocItems.join('')}</ol></nav>
${sections.join('')}
${relatedHtml}
<section aria-labelledby="references-heading"><h2 id="references-heading">References</h2>${refs}</section>
</article>`,
  };
}

function refItem(ds, claim, n, backrefIds) {
  const back = backrefIds.map((id, i) => `<a href="#${id}" aria-label="Back to citation ${n}${backrefIds.length > 1 ? `, use ${i + 1}` : ''}">↩</a>`).join(' ');
  const evidence = claim.evidence.length
    ? `<ul class="evidence">${claim.evidence.map((ev) => {
      const src = ds.sources.get(ev.source_id);
      const url = safeUrl(ev.url) ?? safeUrl(src.url);
      const title = url ? `<a href="${esc(url)}" rel="noopener noreferrer">${esc(src.title)}</a>` : esc(src.title);
      return `<li>${title}${src.publisher ? `, ${esc(src.publisher)}` : ''}${ev.locator ? ` — ${esc(ev.locator)}` : ''}${src.retrieved_at ? ` (retrieved ${esc(src.retrieved_at)})` : ''}</li>`;
    }).join('')}</ul>`
    : '<p class="hint">No source evidence recorded for this claim.</p>';
  return `<li id="cite-${n}"><span class="backrefs">${back}</span> ${esc(claim.statement)} ${badge(claim.kind, CLAIM_KINDS[claim.kind] ?? 'Unclassified claim')} ${statusBadge(claim.status)}${claim.as_of ? ` <span class="hint">as of ${esc(claim.as_of)}</span>` : ''}${evidence}</li>`;
}

export function renderSearch(ds, query, translations) {
  const text = String(query ?? '').slice(0, MAX_QUERY);
  const hits = searchResults(ds, text, translations);
  let body;
  if (!text.trim()) body = '<p class="empty">Search titles, aliases and summaries in English or Simplified Chinese.</p>';
  else if (!hits.length) body = `<p class="empty" role="status">No results for “${esc(text)}” in the loaded dataset.</p>`;
  else body = `<p role="status">${hits.length} result${hits.length > 1 ? 's' : ''} for “${esc(text)}”.</p><ul class="result-list">${hits.map(({article, chineseOnly}) => chineseOnly
    ? `<li><a href="zh/${esc(articleHref(article.id))}" hreflang="zh-Hans"><span lang="zh-Hans">${esc(translations.article(article) || '简体中文')}</span> · ${esc(article.title)}</a><p>${esc(article.summary)}</p></li>`
    : resultItem(article)).join('')}</ul>`;
  return {
    title: `Search${text ? `: ${text}` : ''} — ${BRAND}`,
    html: `${breadcrumb([['Search']])}${syntheticBanner(ds)}<h1>Search</h1>${body}`,
  };
}

export function renderNotFound(kind, id) {
  return {
    title: `Not found — ${BRAND}`,
    html: `<h1>Not found</h1><p class="empty">No ${esc(kind)} with ID <code>${esc(id)}</code> exists in the loaded dataset.</p><p><a href="./">Return to the home page</a></p>`,
  };
}

export function renderUnavailable(reason) {
  return {
    title: `Data unavailable — ${BRAND}`,
    html: `<section class="hero"><h1>${BRAND}</h1><p class="tagline">${esc(TAGLINE)}</p></section>
<div class="notice notice-error" role="alert"><h2>Encyclopedia data unavailable</h2><p>${esc(reason)}</p><p>No content is shown rather than guessed. See web/README.md for how to load data.</p></div>`,
  };
}

// Route from URLSearchParams to a page renderer.
export function route(ds, params, translations) {
  if (params.has('article')) {
    const articleId = canonicalArticleId(params.get('article'));
    return { page: renderArticle(ds, articleId), current: { articleId } };
  }
  if (params.has('field')) return { page: renderField(ds, params.get('field')), current: { fieldId: params.get('field') } };
  if (params.has('q')) return { page: renderSearch(ds, params.get('q'), translations), current: {} };
  return { page: renderHome(ds), current: {} };
}

function graphCaption(zh, unverified, hidden) {
  const direction = zh ? '箭头从关系主体指向客体。' : 'Arrows point from subject to object. ';
  const status = unverified ? (zh ? '虚线表示尚未核实的关系。' : 'Dashed lines mark unverified relationships. ') : '';
  const more = hidden ? (zh ? '其余相邻主题见下方列表。' : 'See the list below for the remaining topics.') : '';
  return direction + status + more;
}

// CJK glyphs are about twice as wide as Latin ones, so labels containing them get half the length.
const clip = (t, n = 24) => {
  const s = String(t ?? '');
  const max = /[\u3000-\u9fff\uff00-\uffef]/.test(s) ? Math.ceil(n / 2) : n;
  return s.length > max ? `${s.slice(0, max - 1)}…` : s;
};
const fx = (v) => v.toFixed(1);

// Bounded one-hop graph drawn as static inline SVG (no library; CSP-safe: no inline
// styles or scripts). The SVG is a visual aid only: it is aria-hidden and its links
// are out of the tab order. The "Related topics" list that follows is the
// accessible, keyboard-reachable version of the same edges, with citations.
export function renderLocalGraph(graph, { predicates = PREDICATES, titleOf = (a) => a.title, zh = false } = {}) {
  if (!graph || !graph.neighbours.length) return '';
  const W = 480; const H = 320; const cx = W / 2; const cy = H / 2 - 10; const R = 115;
  const rc = 10; const rn = 7;
  const n = graph.neighbours.length;
  const showEdgeLabels = n <= 6;
  const unverified = graph.neighbours.some((nb) => nb.links.some((l) => l.status !== 'verified'));
  const labelOf = (l) => predicates[l.predicate][l.outgoing ? 0 : 1];
  const edges = []; const nodes = [];
  graph.neighbours.forEach((nb, i) => {
    const title = titleOf(nb.article);
    const ang = -Math.PI / 2 + (2 * Math.PI * i) / n;
    const x = cx + R * Math.cos(ang); const y = cy + R * Math.sin(ang);
    const dx = x - cx; const dy = y - cy; const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len; const uy = dy / len;
    const labels = nb.links.map(labelOf).join('; ');
    nb.links.forEach((l, k) => {
      // Arrow points from subject to object; offset parallel edges so both stay visible.
      const off = (k - (nb.links.length - 1) / 2) * 6;
      const ox = -uy * off; const oy = ux * off;
      const [x1, y1, x2, y2] = l.outgoing
        ? [cx + ux * rc, cy + uy * rc, x - ux * (rn + 3), y - uy * (rn + 3)]
        : [x - ux * rn, y - uy * rn, cx + ux * (rc + 3), cy + uy * (rc + 3)];
      edges.push(`<line class="edge${l.status === 'verified' ? '' : ' edge-unverified'}" x1="${fx(x1 + ox)}" y1="${fx(y1 + oy)}" x2="${fx(x2 + ox)}" y2="${fx(y2 + oy)}" marker-end="url(#graph-arrow)"><title>${esc(labelOf(l))}: ${esc(title)}</title></line>`);
    });
    if (showEdgeLabels) {
      edges.push(`<text class="edge-label" x="${fx((cx + x) / 2)}" y="${fx((cy + y) / 2 - 4)}" text-anchor="middle">${esc(clip(labels, 22))}</text>`);
    }
    const below = y >= cy - 1;
    nodes.push(`<a href="${esc(articleHref(nb.article.id))}" tabindex="-1"><title>${esc(labels)}: ${esc(title)}</title><circle class="node" cx="${fx(x)}" cy="${fx(y)}" r="${rn}"/><text class="node-label" x="${fx(x)}" y="${fx(below ? y + rn + 14 : y - rn - 6)}" text-anchor="middle">${esc(clip(title))}</text></a>`);
  });
  const centre = `<circle class="node node-center" cx="${fx(cx)}" cy="${fx(cy)}" r="${rc}"/><text class="node-label node-center-label" x="${fx(cx)}" y="${fx(cy + rc + 16)}" text-anchor="middle">${esc(clip(titleOf(graph.center)))}</text>`;
  return `<figure class="local-graph">
<svg viewBox="0 0 ${W} ${H}" aria-hidden="true" focusable="false"><defs><marker id="graph-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="arrow"/></marker></defs>${edges.join('')}${centre}${nodes.join('')}</svg>
<figcaption class="hint">${graphCaption(zh, unverified, graph.hidden)}</figcaption>
</figure>`;
}
