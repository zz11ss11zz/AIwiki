# Implementation backlog

Status: bootstrap only. Do not mark planned items complete without evidence. See AGENTS.md and AUTOLOOP.md.

## P0 — reproducible foundation
- [ ] Inventory repository, CI and environment; record baseline. Choose maintainable stack (suggest Next.js/React, Python API, PostgreSQL; evaluate before adopting). Docker Compose local development, runtime secrets, documented single startup command.
- [ ] Define migrations for stable entities, claims, edges, sources, revisions, proposals and jobs. Authorization and public/private boundaries. Test graph integrity, citations, version scope and private isolation.
- [ ] Build article/wiki UI, search, navigation, small verified seed set, bounded graph (suggest Cytoscape.js), timeline and revision views. Validate responsive/accessibility. English canonical/default; linked supplementary Chinese pages share IDs and provenance.

## P1 — high-priority ingestion and review
- [ ] Durable job worker with leases/recovery, retries, idempotency, safe URL/text extraction and provenance. Offline fixtures in CI, authorized live source tests separately.
  - The [offline inbox worker](MODEL_PIPELINE.md#run-from-the-inbox) processes queued fixture submissions into stored private results with lease recovery and bounded model retries. Live source retrieval remains open ([issue #7](https://github.com/zz11ss11zz/AIwiki/issues/7)).
- [ ] Provider-neutral LLM interface, structured output validation, prompt-injection containment, cost limits and runtime keys.
  - The [offline pipeline](MODEL_PIPELINE.md) exercises both tasks, independent routing, evidence validation and private-input handling ([issue #5](https://github.com/zz11ss11zz/AIwiki/issues/5)). Live adapters with credential and cost handling and reviewer authorization are pending.
  - [ ] **Source extraction.** From authorized text already fetched by the worker, return structured source claims, key concepts, versions where stated, precise source locators, and extraction gaps. Keep source claims separate from model interpretation. An inaccessible source produces an explicit access state and no extracted claims.
  - [ ] **Knowledge synthesis.** Use validated extraction and relevant existing knowledge to produce a private digest and proposal: why it matters, candidate entity matches and typed relations with rationale and evidence, uncertainties or conflicts, and a practical next step or an explicit no-action result. A standalone thought or question can enter synthesis directly, retaining its original wording and private status.
  - **First release scope.** An operator can set the provider and model independently for each task through server-side configuration. Both can inherit the same default. Use runtime keys and record the actual provider/model in proposal provenance. Limit external model calls to authorized public source material and permitted public knowledge context. Route private notes or standalone thoughts only to a runtime authorized for private inputs, or defer synthesis with an explicit status. Defer end-user API-key settings, automatic model selection, and cross-provider fallback.
  - **Acceptance.** With offline fixtures, the same public URL submission works with one shared default and with distinct task settings. Changing one task's settings leaves the other task's provider/model unchanged. A related-source fixture yields a private proposal with resolvable evidence anchors and an explained candidate relation or conflict. Inaccessible sources and invalid model output are reported without creating unsupported claims or proposals from that output. A private-note fixture confirms private text stays out of external calls and public results. Only an authorized reviewer can approve a proposal for publication.
- [ ] Entity resolution, candidate relations/claims, duplicate/conflict detection, draft diff and review queue. Approve/reject/rollback with audit and privacy tests.
- [ ] Implement read/query/proposal endpoints, OpenAPI, scopes, ownership and rate limits; independent Agent submits and retrieves its proposal. MCP only after REST integration passes.
  - The authenticated job result endpoint supports the current single-operator gateway. Ownership, multi-user access and reviewer endpoints remain open.
- [ ] Implement [learning-first vertical slice](LEARNING.md): URL plus note, standalone thought/question, cross-source explained relations, digest with practical next step or none, private reading/experiment state and minimal topic catch-up. Demonstrate English default and Chinese companion locale; keep original notes private.

## P2 — practical learning and freshness
- [ ] Expand to product seed/guide acceptance criteria; role/goal learning paths, prerequisites, references and actual test status. Deepen catch-up, prioritized reading/experiment queues and personal progress; distinguish suggested, tried and verified actions.
- [ ] Freshness checks, link checks, snapshots, revision diffs, graph quality checks. Automated draft maintenance, not unconditional publication.

## P3 — deploy and maintain
- [ ] Present deployment/network/security/credential/backup/rollback/observability/cost plan for approval. No public bootstrap port. Verify deployment separately.
- [ ] Browser clipper, chat/Agent submission, reading queue, annotations, optional MCP, then multi-user isolation.

## First implementation cycle
Open or reuse tracking issue for P0/P1; record baseline and tests. Prefer a thin vertical slice: canonical article and evidence-backed local graph, real source submission, private evidence-backed proposal, review. Prioritize this over visual feature breadth. Each cycle reports changed files, evidence, blockers and next task. Keep roadmap and handoff in sync.

## Reader progress for issue #1

The local Pages branch includes bounded one-hop graphs and bilingual search. See [reader handoff](AUTOLOOP.md#reader-handoff-for-issue-1). Timeline and revision views remain separate work.

## Core migration notes for issue #1

The integrated [reader fixture](../knowledge/README.md) exercises stable references and edition-specific evidence. Its two articles await editorial review. The 14-test integrated baseline passed on Linux and Windows. [Baseline test evidence](AUTOLOOP.md#core-branch-2026-11-25)

The local P0 migration patch covers private gateway jobs. It upgrades unversioned inboxes, preserves idempotent replay and guards visibility at the database boundary. [Issue #1 migration handoff and tests](AUTOLOOP.md#private-jobs-migration-2026-11-26)

Core can archive a validated reader draft and reopen a specific revision with its original claims, relationship and source locators. The archive is separate from the inbox. [Local demo](../knowledge/README.md#reopen-a-draft-by-revision-id) · [Storage test evidence](AUTOLOOP.md#local-draft-revision-storage-2026-11-27)

The local archive supports lookup by revision and claim ID. It returns the attributed statement and ordered citations and enforces same-revision claim and source references. [Claim lookup demo](../knowledge/README.md#trace-one-claim-in-an-archived-revision) · [Migration and integrity tests](AUTOLOOP.md#revision-scoped-claim-evidence-2026-11-28)

The local article lookup preserves claim order and follows an archived edge from either endpoint to its supporting claim in the same revision. Archive v3 backfills articles and relationships on save. [Article lookup demo](../knowledge/README.md#follow-a-directed-edge-from-either-article) · [Upgrade and integrity tests](AUTOLOOP.md#revision-scoped-articles-and-directed-edges-2026-11-29)

Local inbox v2 stores private suggestions about an archived claim. Each proposal links to a job and preserves the target revision, original statement and citations. [Private proposal demo](AGENT_API.md#private-claim-proposals-in-inbox-schema-v2) · [Storage and isolation tests](AUTOLOOP.md#private-claim-proposals-2026-11-30)

Startup can upgrade the upstream worker's unversioned inbox while preserving its leases, retry schedule and private results. [Migration contract and demo](AGENT_API.md#upgrade-an-unversioned-worker-inbox) · [Compatibility tests](AUTOLOOP.md#upgrading-a-worker-inbox-2026-12-01)

A local operator can map a completed worker extraction to a claim in a named draft revision. The private proposal retains the incoming quote and its location alongside the target's original citations. [Mapping contract and demo](AGENT_API.md#prepare-a-private-suggestion-from-a-worker-claim) · [Storage and isolation tests](AUTOLOOP.md#mapping-a-worker-claim-to-a-draft-2026-12-02)

The upstream offline worker has produced a proposal from a queued Core job using recorded model responses. Mapping the result twice preserved one private suggestion and both citations. [Worker integration demo](AGENT_API.md#run-the-upstream-offline-worker-against-a-core-inbox) · [Test results](AUTOLOOP.md#offline-worker-integration-2026-12-03)

The trusted local operator can record and reopen a private proposal's correction requests in order. Each request preserves the reviewer's wording and can be replayed by ID. [Correction history demo](AGENT_API.md#record-a-private-correction-request) · [Migration and privacy tests](AUTOLOOP.md#private-correction-requests-2026-12-04)

The operator can save revised wording against a correction request and reopen it with a link to the original proposal and evidence. [Revision demo](AGENT_API.md#revise-a-private-suggestion-after-feedback) · [Migration and isolation tests](AUTOLOOP.md#revised-private-suggestions-2026-12-05)

Follow-up feedback identifies the exact private candidate reviewed and can receive a further edit. [Feedback demo](AGENT_API.md#review-a-specific-private-revision) · [Migration and isolation tests](AUTOLOOP.md#feedback-on-a-specific-private-revision-2026-12-06)

A reviewer can record whether a particular citation supports or contradicts a candidate, or provides insufficient evidence, and reopen the rationale with the exact wording and locator. [Assessment demo](AGENT_API.md#assess-one-citation-for-a-private-revision) · [Migration and isolation tests](AUTOLOOP.md#cite-the-evidence-assessed-for-a-private-revision-2026-12-07)

The private inbox records a reviewer's approval or rejection of an assessed edit and reopens the decision with the wording and evidence reviewed at the time. [Decision demo](AGENT_API.md#record-a-private-editorial-decision) · [Migration and isolation tests](AUTOLOOP.md#private-editorial-decision-on-an-assessed-edit-2026-12-08)

The reviewer can withdraw that decision locally. The audit preserves the original outcome, evidence and withdrawal reason, and the current-decision lookup reflects the withdrawal. [Withdrawal demo](AGENT_API.md#withdraw-a-private-editorial-decision) · [Migration and isolation tests](AUTOLOOP.md#withdraw-a-private-editorial-decision-2026-12-09)

The local private review queue lists whole proposals, including those awaiting a first edit. Each candidate shows its current decision state and the IDs needed to reopen its wording and evidence. [Queue demo](AGENT_API.md#list-the-private-review-queue) · [Pagination and isolation tests](AUTOLOOP.md#local-private-review-queue-2026-12-10)

Reviewers can find proposals from different jobs for the same claim in one archived revision and reopen each suggestion's own evidence. [Claim filter demo](AGENT_API.md#find-proposals-for-one-archived-claim) · [Scope and verification](AUTOLOOP.md#find-private-proposals-for-the-same-archived-claim-2026-12-11)

The private inbox now preserves a reviewer's explanation of where two such suggestions agree or conflict, with links to both original wordings and their citations. [Comparison demo](AGENT_API.md#record-a-private-comparison-of-two-suggestions) · [Migration and isolation tests](AUTOLOOP.md#record-agreement-or-conflict-between-private-proposals-2026-12-12)

A local reviewer can page through recorded conflicts for one claim in one archived revision, then reopen either suggestion and its evidence. [Conflict lookup demo](AGENT_API.md#list-recorded-conflicts-for-one-archived-claim) · [Verification](AUTOLOOP.md#find-recorded-conflicts-for-an-archived-claim-2026-12-13)

For two private proposals on that claim, a reviewer can distinguish a repeated passage, a different passage in the same snapshot and a changed snapshot at the same URL. [Comparison and demo](AGENT_API.md#compare-incoming-passages-from-independent-jobs) · [Verification](AUTOLOOP.md#compare-incoming-evidence-across-jobs-2026-12-14)

Starting from one proposal, the local reviewer can page back through earlier suggestions that cite the same incoming URL for the same archived revision and claim. Each result links to its own evidence and identifies how the passages compare. [Lookup and demo](AGENT_API.md#find-earlier-proposals-citing-the-same-source) · [Migration and test results](AUTOLOOP.md#find-earlier-proposals-citing-the-same-source-2026-12-15)

Across two snapshots of the same URL, the private pair and history lookups distinguish identical quotes at the same or different locators from different quoted text. [Comparison and demo](AGENT_API.md#compare-quotes-across-source-snapshots) · [Verification](AUTOLOOP.md#compare-quoted-text-across-source-snapshots-2026-12-16)

The private lookups recognize eight tracking parameters and retain each original URL, edition and citation. [Matching rule and demo](AGENT_API.md#match-tracking-variants-in-private-source-review) · [Verification](AUTOLOOP.md#match-tracking-variants-in-private-source-review-2026-12-17)

Before selecting a proposal target, the local reviewer can find distinct draft claims previously linked to the incoming URL and reopen the first citation for each revision and claim. [Source lookup and demo](AGENT_API.md#find-previously-cited-draft-claims-from-an-incoming-url) · [Verification](AUTOLOOP.md#find-draft-claims-by-incoming-source-url-2026-12-18)

A reviewer can now compare a completed extraction with a prior proposal before saving. The read-only result includes the new citation and distinguishes repeated passages from changed snapshots, including quotes that moved or changed. [Local demo](AGENT_API.md#compare-a-worker-passage-before-saving) · [Verification and next Core step](AUTOLOOP.md#compare-an-extraction-before-saving-a-proposal-2026-12-19)

A local reviewer can reopen a standalone Chinese reflection after the offline worker defers private synthesis. The inbox retains the exact submitted wording across restart and replay. [Local demo](AGENT_API.md#reopen-a-deferred-private-reflection) · [Verification](AUTOLOOP.md#reopen-a-deferred-chinese-reflection-2026-12-20)

For learning scenario 2, a reviewer can now link that reflection to a concept in a specific draft revision, save the rationale and identify the evidence still needed. The link remains private and can be reopened with the archive offline. [Local demo](AGENT_API.md#link-a-private-reflection-to-a-draft-concept) · [Migration and privacy checks](AUTOLOOP.md#link-a-deferred-reflection-to-a-draft-concept-2026-12-21)

A reviewer can suggest a private learning action for that link. Its completion time stays empty until the reader explicitly reports completion. Both the suggestion and the first completion report survive replay. [Local demo](AGENT_API.md#suggest-a-learning-action-for-a-linked-reflection) · [Migration and isolation checks](AUTOLOOP.md#suggest-a-learning-action-for-a-linked-reflection-2026-12-22)

Readers can record multiple attempts at a suggested experiment, including failures, with their own observations, date and tested version when available. The private history survives retries and can be reopened independently of action completion. [Local demo](AGENT_API.md#record-a-readers-experiment-attempt) · [Migration and isolation checks](AUTOLOOP.md#record-a-private-experiment-attempt-2026-12-23)

For learning scenario 4, a reader can reopen one concept's unfinished actions across private reflections and draft revisions. Each experiment shows its most recently received report. Comparing the concept's claims across visits remains open. [Local demo](AGENT_API.md#revisit-unfinished-actions-for-a-concept) · [Verification](AUTOLOOP.md#revisit-unfinished-actions-for-one-concept-2026-12-24)
