# GitHub Pages deployment

The [AIwiki reader](https://zz11ss11zz.github.io/AIwiki/) is published by the [Deploy AIwiki Pages workflow](../.github/workflows/pages.yml). The workflow packages only `pages/` and deploys from `main`. Keep the GitHub Pages publishing source set to GitHub Actions. Pull requests that change the static tree or workflow validate entry points and data without deploying.

`pages/` contains the deployable public snapshot. Its initial tree is the former `gh-pages` tip at `b9c4d17`, preserved byte for byte with its commit history. Update this directory through a reviewed pull request whenever the public reader changes. Keep private inputs, local preview data and unreviewed content out of the snapshot.

Each article appears in the reader directory under its canonical `field_id`. Use a field's `related_article_ids` to link to articles assigned elsewhere from the field page body. Both locales use the same assignments and references. An article can also list `related_tool_ids` for editorial links to existing tool articles in both languages. The tool pages show reciprocal links from the same list. The Tools directory also links to Agent Collaboration Architectures from the Agent collaboration and orchestration group. The article keeps its canonical Agents and automation location in the sidebar. These links do not create knowledge-graph edges. The architecture article's bilingual comparison table uses the same tool links and claim citation numbering as the article text. Its parallel development diagram shares the same illustrative example and citation in both locales. The diagram caption in each locale provides a shareable link that scrolls to the figure after the article loads.

To verify deployment, check the workflow's deployment job and open the English reader, Chinese reader, community page and discussions page at the existing project URL. Confirm the reader data and the main CSS and JavaScript files load. To redeploy, run **Deploy AIwiki Pages** on `main`. To roll back a future site update, revert its static files through a pull request and let the workflow deploy the resulting snapshot.

## Orchestration handbook

The four-tool comparison uses one stable article ID, `guide:autoloop-orca-n8n`. Its six sections cover the shared example, scenario selection, pending decisions, review, workspaces and practical checks. Earlier two-tool URLs resolve to this article in both locales without adding directory entries. Run `node --experimental-default-type=module scripts/check_orchestration.mjs` with Node 20+ to check routes, citations, figures and translations. Workflow examples are illustrative. They do not establish interoperability.

## Evidence links

Expand **Evidence details** under a reference to get a link scoped to the public article, revision and claim. Each locale resolves the same identifiers against the current public dataset. A revision mismatch shows a warning. An unknown claim is never mapped to another citation. The static site has no access to private submissions, review queues or archived drafts. Run `node scripts/check_evidence.mjs` with Node 24 to check all public citation targets.

## Audience measurement

Public pages offer an optional Google Analytics 4 visit count on the production origin. The reader waits for a choice before loading Google's script. Use the visit statistics control at the bottom to change that choice. The site skips search results, local discussions, unknown articles, previews and browsers with Global Privacy Control or Do Not Track enabled. Only published article or field IDs are retained in the reported URL. Referrers are reduced to their origin. Enhanced measurement is disabled on the web stream. Visitor counts reflect consent and browser blocking.

The Pages workflow regenerates `sitemap.xml` from public routes with `python scripts/pages_sitemap.py`. Run `node scripts/check_analytics.mjs` with Node 24 to check URL filtering and consent. Use only the automatic configuration view. Observe browser collection requests for at least ten seconds per article to detect delayed duplicates ([#44](https://github.com/zz11ss11zz/AIwiki/issues/44)).
