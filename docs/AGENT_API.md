# Agent integration

Development agents operate on GitHub through issues/branches/PRs/tests. Knowledge agents use versioned HTTP and later a thin MCP adapter. Separate credentials and scopes; no shell or repo write access through knowledge API.

Default local port 8787, configurable via ENCY4AI_PORT. Loopback only in bootstrap; no direct public forwarding. Base /api/v1; Authorization: Bearer <token>; JSON; persistent opaque job IDs; optional Idempotency-Key. Same key/payload returns original job, changed payload returns 409. Single trusted operator/token only, not multi-tenant identity. Status never returns private payload.

| Endpoint | State | Purpose |
|---|---|---|
| GET /healthz | implemented | liveness |
| GET /openapi.json | implemented | live contract |
| GET /api/v1/capabilities | implemented | live vs planned capabilities |
| POST /api/v1/inbox | implemented | queue URL or text plus note |
| GET /api/v1/jobs/{job_id} | implemented | state/timestamps |
| GET /api/v1/wiki/{id} | planned | article/revision |
| GET /api/v1/search | planned | text/semantic search |
| GET /api/v1/graph/{id} | planned | bounded graph/evidence |
| GET /api/v1/jobs/{job_id}/result | implemented | authenticated offline worker result or pending status |
| POST /api/v1/proposals | planned | propose revision |
| POST /api/v1/proposals/{id}/review | planned | privileged review |
| MCP adapter | planned | same narrow REST scopes |

Planned scopes: knowledge:read, inbox:submit, inbox:read_own, proposal:write, review:approve, publish:write. Production requires actor IDs, expiry, revocation, rate limits, audit, server-side ownership, TLS and CSRF controls where applicable. No public admin endpoint.

## Offline processing and future learning extensions

The [offline worker](MODEL_PIPELINE.md#run-from-the-inbox) claims jobs from the gateway's SQLite queue when an operator starts it. Job status is one of `queued`, `extracting`, `proposed`, `deferred`, or `failed`. The result endpoint returns HTTP 202 with status while work is pending, and HTTP 200 with the job metadata and a structured terminal `result` (proposal, deferral, or failure). It returns 401 without the operator token and 404 for unknown jobs. The job status endpoint still omits input and result bodies. Both use `Cache-Control: no-store` and the same bootstrap operator token.

Preserve the existing submission contract; text can represent a standalone question, idea or reflection, and note can accompany a URL or text. Future backwards-compatible schema/endpoint changes should carry capture kind, original language, owner and explicit private visibility. Authorized result retrieval should expose source-grounded digest, evidence anchors, explained candidate relations to existing entities/discoveries, uncertainty, prerequisites and practical next steps or no action. Keep personal notes/learning progress/experiment outcomes private. Add typed learning and catch-up queries only after ownership and review controls are in place. English is canonical for API documentation; original submitted text must not be overwritten by translations. Update OpenAPI and compatibility tests when implementation changes.

## Submission contract
POST inbox accepts exactly one nonempty url or text, optional note. Body max 128 KiB. The offline worker matches an exact fixture URL and reads its local snapshot. Adding live retrieval requires screening resolved IPs and redirects, blocking private addresses, enforcing allowed types and bounded downloads, and checking source access rights. Prompt injection containment is mandatory. Uploads and webhooks need separate authenticated implementation.

202 = queued, not analyzed; 200 = idempotent repeat. Poll job with same credential; bounded retries/backoff. No deletion/export or multi-user support yet; use non-sensitive test data. Planned MCP tools: search_knowledge, get_article, get_neighbors, submit_source, get_job, get_result, propose_revision. No bypass of permissions via MCP.

Remote access after owner approval: authenticated HTTPS reverse proxy or private network with per-agent scoped credentials. A port is not authentication. Do not bind this bootstrap publicly, register a domain or provision infrastructure without explicit approval.

## Core migration notes for issue #1

## Local inbox schema v1

The v1 migration introduced the ENCY application ID and private visibility guards for the bootstrap jobs table. On an unversioned inbox, startup checks the existing layout and private visibility before installing the guards. Concurrent starts serialize. A failed upgrade rolls back before the gateway opens its listener. A visibility conflict requires a local review of the affected inbox. The error message omits job contents.

Existing jobs retain their IDs, timestamps, payloads, fingerprints and idempotency keys. The reader continues to load its draft fixture separately. The wire contract is still [REST v1](../api/openapi.json). The database guards enforce private visibility for ordinary writes. Access to the database file itself still requires a trusted operator.

Before upgrading, back up the private inbox with SQLite backup tools. For rollback, restore the matching backup and application together in isolation. Preserve later jobs for reconciliation. Verify using temporary synthetic inboxes with `python -m unittest -v tests.test_job_migrations`.

## Private claim proposals in inbox schema v2

Gateway startup adds a proposals table to a v1 inbox. Fresh and supported unversioned inboxes receive both migrations in one transaction. A proposal belongs to an existing job and has a caller-assigned stable ID. The local writer resolves the specified revision and claim in a separate indexed draft archive. It saves the revision ID, claim ID, original attributed statement and ordered source locators together in `base_claim`. The private suggestion occupies a separate field. The citations describe the original statement. A reviewer still needs to assess the suggestion.

Use these Python functions from a trusted local process with access to the two files. The writer takes a read-only snapshot of the claim trace. Replaying the same job, ID, suggestion and trace returns the same ID. Conflicting reuse raises an error and preserves the first proposal. Reading the proposal requires only the inbox. The database constrains visibility to `private` and status to `needs_review`. REST v1 continues to expose the existing job status fields. The reader loads the same separate draft fixture. [Wire contract](../api/openapi.json)

From the repository root, this offline demo uses a synthetic job and the checked-in draft. It prints only the citation section, page and proposal status.

```bash
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from api.proposals import read_proposal, save_proposal
from api.server import init_db, queue_job, validate
from knowledge.revisions import archive_preview

with TemporaryDirectory() as work:
    inbox = Path(work) / "inbox.sqlite3"
    archive = Path(work) / "draft.sqlite3"
    init_db(inbox)
    _, job = queue_job(inbox, validate({"text": "Synthetic demo capture"}), None)
    revision = archive_preview(archive)
    proposal = save_proposal(
        inbox, archive, proposal_id="proposal:demo", job_id=job["job_id"],
        revision_id=revision, claim_id="claim:attention-in-transformer",
        suggested_change="Clarify the scope of this statement.")
    result = read_proposal(inbox, proposal)
    anchor = result["base_claim"]["evidence"][0]
    print(anchor["section"], anchor["pdf_page"], result["review_status"])
PY
```

Expected output is `3.2.3 5 needs_review`. For application rollback to a v1-only gateway, use a consistent pre-upgrade SQLite backup on a separate path. Keep the v2 inbox to retain proposals and jobs written since the backup. The v1 migrator rejects the higher version. Multi-user access and review decisions require further work.

## Upgrade an unversioned worker inbox

Gateway startup also accepts a private inbox created by the upstream worker gateway. Alongside the eight-column `jobs` table, this layout has a `job_processing` table keyed by job ID. Startup checks the processing columns, primary key, declared reference to `jobs.job_id`, and the parent job of every processing row. It installs the v2 proposal table and privacy guards in one transaction. It preserves the queue index, job states, retry counts, lease tokens, eligibility times and stored results in place. An incompatible layout or unattached result stops the upgrade with a diagnostic that omits row contents. Use a consistent pre-upgrade backup on a separate path for storage rollback, and retain the upgraded file for later writes. [Upstream table definitions](https://github.com/zz11ss11zz/AIwiki/blob/3a31d21d888ff7e9c697c30c01554e90cb9eaf76/api/server.py#L31-L41)

New submissions start as `queued`. Status reads and idempotent replays of existing jobs can also return the worker states `extracting`, `proposed`, `deferred` and `failed`. Clients that previously assumed every job was queued should handle all five states. The local v1 response contains the job ID, status, visibility and two timestamps. Authenticated operators can read a completed worker result through GET /api/v1/jobs/{id}/result. Pending jobs return HTTP 202. Review notes and proposal history remain private. [REST job schema](../api/openapi.json)

From the repository root, run `python -m unittest -v tests.test_job_migrations`. Its worker fixtures exercise repeated startup with six synthetic jobs, status lookup and replay, rejection of malformed layouts and orphan results, and finishing an existing lease after an interrupted upgrade and retry.

## Prepare a private suggestion from a worker claim

Run `api.server.init_db(inbox)` on a supported local inbox before using the proposal functions. Schema v3 adds a nullable `worker_evidence` column in the startup transaction. Existing manual proposals retain their prior readback fields. For rollback, open a consistent pre-upgrade backup with the v2 gateway and retain the v3 file for subsequent jobs and suggestions.

The local operator selects a completed URL job, one extracted claim, and a claim in a particular draft revision. Supply the same authorized normalized source used by the worker. For example, with the upstream fixture already loaded into memory, the call is:

```python
from api.proposals import save_worker_proposal, read_proposal

proposal_id = save_worker_proposal(
    inbox, archive, job_id=job_id, extracted_id="claim-1",
    revision_id=revision_id, claim_id=target_claim_id, snapshot=fixture["source"])
proposal = read_proposal(inbox, proposal_id)
```

The mapper requires the snapshot URL to match both the submission and the stored result. It checks that the private pending digest references the extracted claim and the target article, then resolves the quote exactly once in the indicated paragraph at the recorded offsets. The target claim selection is an operator judgment. A reviewer assesses whether the cited passage supports the proposed wording. [Worker extraction and synthesis format](https://github.com/zz11ss11zz/AIwiki/blob/3a31d21d888ff7e9c697c30c01554e90cb9eaf76/api/model_pipeline.py)

The proposal keeps the extracted statement in `suggested_change`. Its `worker_evidence` includes the incoming URL, extraction ID, model attribution, exact quote, one-based paragraph number, and zero-based half-open Unicode character offsets. Its SHA-256 identifies the operator-supplied paragraph array encoded as compact UTF-8 JSON. The upstream result contains no snapshot hash, so initial resolution depends on the operator supplying the correct edition. The target revision, original statement and edition-specific citations remain in `base_claim`. The private inbox is the only write destination.

Concurrent or repeated mappings of the same job, extraction and target reuse one ID. Conflicting evidence for that ID aborts the write. To reproduce a mapping with two independent citations and the REST v1 status check on disposable data, run:

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_reopen_private_mapping_with_both_citations_and_v1_status
```

### Run the upstream offline worker against a Core inbox

This integration test queues a URL with a synthetic note, runs the upstream worker once in its own Python process, and maps its stored extraction to the archived Attention claim. The fixture supplies the source paragraphs and recorded responses for both model stages. Its URL uses the reserved `.invalid` domain. The test creates the inbox and archive in a temporary directory and removes them on exit. [Upstream worker](https://github.com/zz11ss11zz/AIwiki/blob/3a31d21d888ff7e9c697c30c01554e90cb9eaf76/api/worker.py) · [Matching test fixture](../tests/fixtures/worker-attention.json)

From the Core repository root, set `upstream_repo` to a local AIwiki Git repository containing the tested commit. Export the worker modules from that commit to a temporary directory. This command can run offline.

```bash
upstream_repo=/path/to/AIwiki
worker_dir=$(mktemp -d)
git -C "$upstream_repo" archive 3a31d21d888ff7e9c697c30c01554e90cb9eaf76 \
  api/__init__.py api/server.py api/model_pipeline.py api/worker.py | tar -x -C "$worker_dir"
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker
```

The test expects one private `needs_review` proposal after two mappings. The incoming quote occupies characters [19, 65) in paragraph 2, and the base claim cites §3.2 on PDF page 3 of the archived 2017 proceedings paper. The worker digest names only Attention. Trying to map it to the encoder–decoder architecture claim is rejected. Ordinary discovery skips this integration test when `ENCY4AI_UPSTREAM_CHECKOUT` is unset.

## Record a private correction request

Inbox schema v4 adds a correction history for the trusted local reviewer. Each entry references an existing private proposal and stores the reviewer's original wording and the UTC time it was first recorded. The proposal ID identifies the exact saved suggestion, target revision and original citations. Recording feedback leaves the proposal pending editorial review. The reader and REST v1 job interface do not expose this history.

For an offline demo, append the following lines **inside** the temporary-directory block in the [private claim proposal example](#private-claim-proposals-in-inbox-schema-v2), after its final print. The proposal and its feedback can both be reopened using the inbox alone.

```python
    from api.proposals import read_correction_requests, record_correction_request

    request = dict(proposal_id=proposal, request_id="correction:demo",
                   feedback="请明确所指的论文版本。")
    record_correction_request(inbox, **request)
    record_correction_request(inbox, **request)
    init_db(inbox)
    history = read_correction_requests(inbox, proposal)
    saved = read_proposal(inbox, proposal)
    anchor = saved["base_claim"]["evidence"][0]
    assert history[0]["feedback"] == request["feedback"]
    print(len(history), saved["review_status"], anchor["section"], anchor["pdf_page"])
```

The added line of output is `1 needs_review 3.2.3 5`. Reuse the same `correction:…` ID when retrying delivery. Changing its text or target raises `ValueError`. Give each distinct review request its own ID. Readback returns records in insertion order, including when two timestamps coincide. An existing proposal starts with an empty history. An unknown proposal ID raises `ValueError`.

Startup creates the history table and index in the same transaction as the inbox version update. Take a consistent SQLite backup before upgrading a persistent inbox. For rollback, point the v3 gateway at that backup on a separate path and retain the v4 file with subsequent jobs and review requests. Run `python -m unittest -v tests.test_proposals tests.test_worker_proposals` to exercise feedback, privacy and migration recovery on disposable inboxes.

## Revise a private suggestion after feedback

In inbox schema v5 a trusted local operator can save one or more candidate wordings for a correction request. Give each candidate a stable `edit:…` ID and reuse it on retry. Reusing the ID with different wording or another request raises `ValueError`. The history preserves the exact submitted text and first receipt time in insertion order.

Use the request ID returned by `record_correction_request`. Each revision points back through that request to the original proposal. Read the proposal to see the base claim's citations and any incoming worker quote. The reviewer still needs to assess whether those sources support the new wording. Saving a revision leaves the proposal private and pending review. Access uses the local inbox file.

Run this offline example from the repository root with Python 3.11 or later.

```bash
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from api.proposals import (read_proposal, read_proposal_revisions, record_correction_request,
                           save_proposal, save_proposal_revision)
from api.server import init_db, queue_job, validate
from knowledge.revisions import archive_preview

with TemporaryDirectory() as work:
    inbox, archive = (Path(work) / name for name in ("inbox.sqlite3", "draft.sqlite3"))
    init_db(inbox)
    _, job = queue_job(inbox, validate({"text": "Synthetic example"}), None)
    proposal = save_proposal(inbox, archive, proposal_id="proposal:example", job_id=job["job_id"],
                             revision_id=archive_preview(archive), claim_id="claim:attention-in-transformer",
                             suggested_change="Describe attention in this architecture.")
    request = record_correction_request(inbox, proposal_id=proposal, request_id="correction:edition",
                                        feedback="Specify which architecture the paper describes.")
    candidate = dict(request_id=request, revision_id="edit:edition",
                     suggested_change="Describe the use of attention in the original 2017 Transformer.")
    save_proposal_revision(inbox, **candidate)
    save_proposal_revision(inbox, **candidate)
    init_db(inbox)
    revision, = read_proposal_revisions(inbox, request)
    original = read_proposal(inbox, revision["proposal_id"])
    assert revision["suggested_change"] == candidate["suggested_change"]
    assert original["suggested_change"] == "Describe attention in this architecture."
    locator = original["base_claim"]["evidence"][0]
    print(revision["revision_id"], original["visibility"], original["review_status"],
          locator["section"], locator["pdf_page"])
PY
```

Expected output is `edit:edition private needs_review 3.2.3 5`. Startup adds the revision table and index in the same transaction as the v5 version update. For rollback, run the v4 gateway against a separate consistent pre-upgrade backup. Retain the v5 inbox to preserve later jobs, feedback and revisions.

## Review a specific private revision

Pass the reviewed candidate's `edit:…` ID as `target_revision_id` when recording a follow-up. This keeps the review attached to that wording even if a newer edit exists. Use the returned correction request ID for the next call to `save_proposal_revision`. A retry needs the same request ID, proposal, edit and exact feedback. An unknown edit, an edit on another proposal or a conflicting retry raises `ValueError`.

For a disposable demo, add these lines inside the temporary-directory block in the preceding example.

```python
    from api.proposals import read_correction_requests

    newer = save_proposal_revision(inbox, request_id=request, revision_id="edit:later",
                                   suggested_change="Another candidate for the same request.")
    reviewed = revision["revision_id"]
    followup = dict(proposal_id=proposal, request_id="correction:locator", target_revision_id=reviewed,
                    feedback="Keep the section reference in this wording.")
    record_correction_request(inbox, **followup)
    record_correction_request(inbox, **followup)
    init_db(inbox)
    entry, = read_correction_requests(inbox, proposal, target_revision_id=reviewed)
    assert entry["feedback"] == followup["feedback"]
    assert entry["reviewed_wording"] == candidate["suggested_change"]
    assert read_correction_requests(inbox, proposal, target_revision_id=newer) == []
    print(entry["request_id"], entry["target_revision_id"])
```

The added output is `correction:locator edit:edition`. With no filter, `read_correction_requests` returns the full proposal history in receipt order. Follow-ups also return the candidate ID in `target_revision_id` and its exact saved text in `reviewed_wording`. Review history is available only through the private local inbox. Recording feedback leaves editorial review pending.

Inbox schema v6 adds a nullable foreign key to the reviewed edit. Existing requests still refer to the original suggestion. For storage rollback, open a separate, consistent pre-upgrade backup with the v5 gateway and retain the v6 inbox for jobs and reviews received since that backup. Run `python -m unittest -v tests.test_proposals tests.test_worker_proposals` for the review and migration checks.

## Assess one citation for a private revision

A trusted local operator can record a reviewer's finding about a specific edit. Use `base:1` for the first entry in the proposal's saved `base_claim.evidence` list, `base:2` for the second, and so on. Use `incoming` for the worker quote when the proposal has `worker_evidence`. A base citation resolves to its original source edition, section and PDF page. An incoming citation resolves to its saved URL, paragraph, character offsets, quote and snapshot fingerprint.

Choose `supports`, `contradicts` or `insufficient` and supply the reviewer's rationale. Give each independent judgment an `assessment:…` ID. Identical retries return that ID. Changing the edit, citation, finding or rationale on retry raises `ValueError`. Readback returns every judgment for the edit in receipt order, including disagreements. Each record includes the assessed wording, resolved evidence, exact rationale and first receipt time. The proposal stays private and pending editorial review.

For a disposable demo, append these lines inside the temporary-directory block in [Revise a private suggestion after feedback](#revise-a-private-suggestion-after-feedback). The finding and rationale are synthetic.

```python
    from api.proposals import read_evidence_assessments, record_evidence_assessment

    edit = revision["revision_id"]
    review = dict(revision_id=edit, assessment_id="assessment:scope", citation="base:1",
                  finding="insufficient", rationale="Check the scope against the cited section.")
    record_evidence_assessment(inbox, **review)
    record_evidence_assessment(inbox, **review)
    init_db(inbox)
    saved, = read_evidence_assessments(inbox, edit)
    assert saved["reviewed_wording"] == candidate["suggested_change"]
    assert saved["evidence"] == locator
    assert read_proposal(inbox, proposal)["review_status"] == "needs_review"
    print(saved["revision_id"], saved["finding"], saved["evidence"]["section"], saved["evidence"]["pdf_page"])
```

The added output is `edit:edition insufficient 3.2.3 5`. Inbox v7 creates the assessment history and index during the startup transaction. Older edits start with an empty assessment history. The [REST v1 contract](../api/openapi.json) continues to expose job status. Review history requires local access to the private inbox. For storage rollback, use a separate consistent pre-upgrade backup with the v6 gateway and retain the v7 file for subsequent jobs and reviews.

## Record a private editorial decision

In inbox v8 the trusted local operator can record a human decision on one assessed candidate. Read the edit's citation assessments in order and pass the final assessment ID the reviewer saw, their explicit `approved` or `rejected` outcome, and their exact reason. If new evidence assessments arrived before the first save, reopen the list for the reviewer. Evidence findings alone leave the edit pending.

For a disposable demo, append this block inside the temporary directory example for revised wording, after the [citation assessment example](#assess-one-citation-for-a-private-revision). The example records a synthetic rejection.

```python
    from api.proposals import read_revision_decision, record_revision_decision

    assessments = read_evidence_assessments(inbox, edit)
    decision = dict(revision_id=edit, last_assessment_id=assessments[-1]["assessment_id"],
                    outcome="rejected", rationale="Narrow the candidate to the scope of this section.")
    record_revision_decision(inbox, **decision)
    record_revision_decision(inbox, **decision)
    init_db(inbox)
    saved = read_revision_decision(inbox, edit)
    assert saved["assessments"] == assessments
    assert saved["assessments"][0]["reviewed_wording"] == candidate["suggested_change"]
    anchor = saved["assessments"][0]["evidence"]
    print(saved["outcome"], len(saved["assessments"]), anchor["section"], anchor["pdf_page"])
```

The added output is `rejected 1 3.2.3 5`. The edit ID identifies one decision. Replaying the original inputs returns that ID and preserves the first timestamp, including after later assessments arrive. Conflicting reuse raises `ValueError`. Decision readback includes only the assessments available when the reviewer decided. The full assessment history remains available separately. A known undecided edit returns `None`. An unknown edit raises `ValueError`.

Both outcomes are private to this single-operator inbox. The original proposal and archived article retain their draft status. REST v1 exposes its existing job fields. To reproduce the v7 upgrade, simulated interruption, retry and readback of both the archived and incoming citation, run:

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_v7_decision_upgrade_reopens_reviewed_wording_and_both_citations
```

Take a consistent SQLite backup before upgrading a persistent inbox. For storage rollback, open that backup on a separate path with the v7 gateway. Keep the v8 file for decisions and jobs received since the backup.

## Withdraw a private editorial decision

In inbox v9 the trusted local operator can withdraw an approval or rejection for one edit. Pass the edit ID and the reviewer's exact reason. The default decision lookup returns `None` after withdrawal. For an audit, pass `include_withdrawn=True` to reopen the original decision with its assessment history and the withdrawal's rationale and first receipt time. An edit that has never had a decision returns `None` in both modes.

Run this example inside the disposable [private decision demo](#record-a-private-editorial-decision) after saving the synthetic rejection.

```python
    from api.proposals import withdraw_revision_decision

    reason = "Reopen the review to check the edition."
    withdraw_revision_decision(inbox, revision_id=edit, rationale=reason)
    withdraw_revision_decision(inbox, revision_id=edit, rationale=reason)
    init_db(inbox)
    assert read_revision_decision(inbox, edit) is None
    audit = read_revision_decision(inbox, edit, include_withdrawn=True)
    withdrawal = audit.pop("withdrawal")
    assert withdrawal["rationale"] == reason and withdrawal["recorded_at"]
    assert audit == saved
    anchor = audit["assessments"][0]["evidence"]
    print("withdrawn", audit["outcome"], anchor["section"], anchor["pdf_page"])
```

The added output is `withdrawn rejected 3.2.3 5`. Identical retries preserve the withdrawal time. A different reason or an edit without a decision raises `ValueError`. The edit retains one historical decision. Replaying that decision after withdrawal leaves it inactive. A subsequent decision requires a separate assessed edit.

Gateway startup adds the withdrawal table to the private inbox in one transaction. Withdrawal history is accessible through the local inbox functions. To check migration interruption and recovery with both a paper citation and an incoming quote, run the following from the repository root.

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_v8_upgrade_preserves_decision_and_evidence_across_withdrawal
```

For storage rollback, retain the v9 file and use a consistent pre-upgrade backup on a separate path with the v8 gateway. That backup reflects decisions as of the backup time. Consult the v9 audit for subsequent withdrawals.

## List the private review queue

A trusted local operator can call `list_review_queue(inbox)` on an initialized v9 inbox. Each entry has a `proposal_id` and an `edits` list in receipt order. A suggestion awaiting its first edit has an empty list. Each edit has its `request_id`, `revision_id` and `decision_state`. Use the request ID with `read_proposal_revisions` to reopen the candidate wording for the listed revision.

| Edit state | Meaning |
| --- | --- |
| `pending` | The reviewer has yet to record a decision on this wording. |
| `approved` or `rejected` | The reviewer's decision on this wording is current. |
| `withdrawn` | The reviewer withdrew the decision. Its outcome and citations are available through `read_revision_decision(inbox, revision_id, include_withdrawn=True)`. |

Pages use ascending proposal ID order. The default page contains up to 50 whole proposals. Set `limit` from 1 to 100 and pass the last returned proposal ID as `after` to continue. An empty page ends the scan. Each call reads one SQLite snapshot. Restart the scan from the beginning to include proposals added before a previously used cursor.

For a disposable demo, append these lines inside the temporary directory in [Revise a private suggestion after feedback](#revise-a-private-suggestion-after-feedback).

```python
    from api.proposals import list_review_queue

    entry, = list_review_queue(inbox, limit=1)
    edit, = entry["edits"]
    wording, = read_proposal_revisions(inbox, edit["request_id"])
    assert wording["revision_id"] == edit["revision_id"] and wording["suggested_change"] == candidate["suggested_change"]
    anchor = read_proposal(inbox, entry["proposal_id"])["base_claim"]["evidence"][0]
    print(entry["proposal_id"], edit["revision_id"], edit["decision_state"], anchor["section"], anchor["pdf_page"])
    assert list_review_queue(inbox, after=entry["proposal_id"]) == []
```

The additional line is `proposal:example edit:edition pending 3.2.3 5`. The local query opens the inbox read-only. The proposal and decision detail functions resolve wording, reviewer rationale and pinned evidence on demand. The queue was introduced on inbox v9 with the existing REST v1 contract. For a database upgraded to v10, follow the [storage rollback instructions](#record-a-private-comparison-of-two-suggestions).

### Find proposals for one archived claim

Pass both `revision_id` and `claim_id` to `list_review_queue` to find private suggestions that target that exact pair. Use the same pair when advancing the `after` cursor. Each page contains up to `limit` matching proposals with all their edits. A target with no suggestions returns `[]`. Supplying just one ID raises `ValueError`.

For a disposable demo, append these lines inside the temporary-directory block in [Private claim proposals](#private-claim-proposals-in-inbox-schema-v2).

```python
    from api.proposals import list_review_queue

    target = dict(revision_id=revision, claim_id="claim:attention-in-transformer")
    _, second_job = queue_job(inbox, validate({"text": "Synthetic second capture"}), None)
    save_proposal(inbox, archive, proposal_id="proposal:edition", job_id=second_job["job_id"],
                  suggested_change="Name the conference edition.", **target)
    matches = list_review_queue(inbox, **target)
    assert [item["proposal_id"] for item in matches] == [proposal, "proposal:edition"]
    for item in matches:
        saved = read_proposal(inbox, item["proposal_id"])
        anchor = saved["base_claim"]["evidence"][0]
        print(saved["suggested_change"], anchor["section"], anchor["pdf_page"])
```

The demo returns two suggestions, each with section `3.2.3` and PDF page `5`. Reviewers can compare the saved wording, base citations and any incoming worker quote even when the archive is offline. A shared target identifies candidates for comparison. A reviewer judges whether they agree or conflict.

This filter uses SQLite's `json_extract` on the saved traces. Finding sparse matches can require scanning many proposals.

### Record a private comparison of two suggestions

A trusted local operator can record where two original suggestions agree or conflict. Select two proposal IDs from the queue for the same archived revision and claim. Save the reviewer's finding (`agree` or `conflict`) and exact rationale under a new `comparison:…` ID. Replay with the same ordered IDs, finding and rationale returns the same comparison ID and preserves the first receipt time. Reusing the ID for a changed judgment raises `ValueError`. Use a fresh ID for an independent or later judgment.

Read the pair's history in either order. Each result keeps its own `first_proposal_id` and `second_proposal_id` so references to “the first suggestion” keep their meaning. Use those IDs with `read_proposal` to reopen the reviewed wording, the archived citations and any incoming worker evidence. The private finding applies to the two original suggestions. Later candidate edits have their own evidence assessments and editorial decisions.

Run this disposable example from the repository root with the managed Python interpreter.

```bash
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from api.proposals import read_proposal, read_proposal_comparisons, record_proposal_comparison, save_proposal
from api.server import init_db, queue_job, validate
from knowledge.revisions import archive_preview

with TemporaryDirectory() as work:
    inbox, archive = (Path(work) / name for name in ("inbox.sqlite3", "draft.sqlite3"))
    init_db(inbox)
    target = dict(revision_id=archive_preview(archive), claim_id="claim:attention-in-transformer")
    for label, wording in (("edition", "Limit the statement to the 2017 architecture."),
                           ("general", "Apply the statement to all editions.")):
        _, job = queue_job(inbox, validate({"text": "Synthetic capture " + label}), None)
        save_proposal(inbox, archive, proposal_id="proposal:" + label, job_id=job["job_id"],
                      suggested_change=wording, **target)

    first, second = "proposal:edition", "proposal:general"
    review = dict(comparison_id="comparison:scope", first_proposal_id=first, second_proposal_id=second,
                  finding="conflict", rationale="The first suggestion limits the edition. The second generalizes it.")
    record_proposal_comparison(inbox, **review)
    archive.rename(archive.with_suffix(".offline"))
    init_db(inbox)
    record_proposal_comparison(inbox, **review)
    entry, = read_proposal_comparisons(inbox, second, first)
    for key in ("first_proposal_id", "second_proposal_id"):
        saved = read_proposal(inbox, entry[key])
        anchor, = saved["base_claim"]["evidence"]
        print(saved["proposal_id"], entry["finding"], anchor["section"], anchor["pdf_page"], saved["review_status"])
PY
```

The example prints two lines, one for each suggestion, with `conflict 3.2.3 5 needs_review` on both. Inbox schema v10 adds a private comparison table and pair index in the startup transaction. Existing proposals start with empty comparison histories. For storage rollback, use the v9 gateway with a separate, consistent pre-upgrade backup and retain the v10 file for work received since that backup. The REST v1 job endpoint exposes only job status fields. [Wire contract](../api/openapi.json)

### List recorded conflicts for one archived claim

Call `list_claim_conflicts(inbox, revision_id=..., claim_id=...)` from the trusted local review process. Each row contains the reviewer's exact rationale, receipt time and ordered proposal IDs. Open either ID with `read_proposal` to recover the wording and citations they compared. A later agreement can coexist with an earlier conflict. Use `read_proposal_comparisons` for the full history of that pair.

The default page holds 50 conflict findings in receipt order. Choose a `limit` from 1 to 100. To continue, pass the last row's `sequence` as `after_sequence` with the same inbox, revision and claim. An empty page means the scan has reached the end for now. Subsequent calls can see new findings. Sparse matches may require scanning many comparison records.

Append these lines inside the temporary-directory block of the [comparison demo](#record-a-private-comparison-of-two-suggestions). Its draft archive is already offline.

```python
    from api.proposals import list_claim_conflicts

    conflict, = list_claim_conflicts(inbox, **target, limit=1)
    assert conflict["rationale"] == review["rationale"]
    for side in ("first_proposal_id", "second_proposal_id"):
        saved = read_proposal(inbox, conflict[side])
        anchor, = saved["base_claim"]["evidence"]
        print(conflict["comparison_id"], saved["proposal_id"], anchor["section"], anchor["pdf_page"])
    assert list_claim_conflicts(inbox, **target, after_sequence=conflict["sequence"]) == []
```

Both lines show `comparison:scope` and the archived locator `3.2.3 5`. This local read uses inbox v10. Reverting the query requires only a code rollback. REST v1 continues to serve the existing job status contract. [OpenAPI](../api/openapi.json)

### Compare incoming passages from independent jobs

Select two distinct proposal IDs from the review queue for one revision and claim. In a trusted local process, call `compare_incoming_evidence(inbox, first_proposal_id, second_proposal_id)` from `api.proposals`. It reads the citations saved in the private inbox and works with the draft archive offline. Either order gives the same result.

| Result | Meaning |
| --- | --- |
| `missing_incoming_evidence` | One or both suggestions have only the archived claim's citations. |
| `different_url` | The incoming URLs differ after applying the tracking-parameter rule below. |
| `different_snapshot` | The URL matches and the normalized paragraph fingerprints differ. The quoted passage may still be identical. |
| `same_passage` | URL, fingerprint, paragraph, Unicode character offsets and quote all match. The jobs may propose different wording. |
| `different_passage` | The URL and snapshot match and the citations select different passages. |

Use `read_proposal` with either ID to reopen its wording and both the incoming and archived evidence where available. Snapshot identity refers to the paragraphs supplied at mapping time. A reviewer can record a judgment about the wording separately with `record_proposal_comparison`. The comparison runs against the private inbox. [Source URL matching](#match-tracking-variants-in-private-source-review) · [REST v1 job response](../api/openapi.json)

For a disposable demonstration, prepare `worker_dir` with the [worker setup](#run-the-upstream-offline-worker-against-a-core-inbox) and run the following from the repository root.

```bash
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_repeated_and_changed_snapshots_across_jobs
```

The example runs three queued jobs against the synthetic Attention worksheet. Two use the identical fixture. The third revises the introduction and adds a tracking parameter to the URL. The results are `same_passage` and `different_snapshot`, respectively. Each proposal reopens with its original URL and the worksheet citation at paragraph 2, characters [19, 65), alongside the 2017 proceedings citation at §3.2, PDF page 3. [Worksheet](../tests/fixtures/worker-attention.json) · [Archived citation](../knowledge/fixtures/reader-preview.v1.json)

### Find earlier proposals citing the same source

Given one proposal ID, a trusted local reviewer can look up earlier proposals for the same incoming source, archived revision and claim. Run `init_db(inbox)` to upgrade the private inbox before using the current proposal functions. Each match contains a proposal ID, its receipt sequence and a passage comparison. Use the ID to reopen the suggestion, its job ID and both saved citations.

```python
from api.proposals import list_prior_source_proposals, read_proposal

page = list_prior_source_proposals(inbox, proposal_id, limit=10)
for match in page:
    earlier = read_proposal(inbox, match["proposal_id"])
    incoming = earlier["worker_evidence"]
    print(match["comparison"], incoming["paragraph"], incoming["start"], incoming["end"])
if page:
    next_page = list_prior_source_proposals(inbox, proposal_id, limit=10, before_sequence=page[-1]["sequence"])
```

Results run from newest to oldest by first save in this inbox. Replaying a proposal retains its position. Use the same starting proposal for all pages. The page limit defaults to 50 and accepts 1–100. A proposal without incoming evidence or earlier matches returns an empty list. An unknown proposal ID raises `ValueError`. The history filters by source before filling each page and compares each returned passage with the starting proposal. Sparse matches can require scanning many older receipts. [Passage comparison](#compare-incoming-passages-from-independent-jobs)

Inbox v11 adds one receipt per proposal. The upgrade copies the existing SQLite row order, the only order available in v10, and subsequent inserts save their receipt in the same transaction. A previously rebuilt v10 database can only supply the order present at upgrade. Use a consistent pre-upgrade backup on a separate path for rollback to v10 and retain the v11 inbox for later writes. This local lookup needs only the private inbox. The REST v1 job response is documented in [OpenAPI](../api/openapi.json).

To reproduce with three independent jobs, set `worker_dir` using the [offline worker setup](#run-the-upstream-offline-worker-against-a-core-inbox) and run from the repository root.

```bash
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_repeated_and_changed_snapshots_across_jobs
```

Starting at the repeated worksheet finds one `same_passage`. Starting at the amended worksheet finds two `different_snapshot` results across two pages. The test reopens each proposal's pinned citations with the archive offline. [Fixture-based demo](../tests/test_upstream_worker.py)

### Compare quotes across source snapshots

For two private proposals targeting the same archived revision and claim, call `compare_incoming_evidence_details(inbox, first_id, second_id)` from `api.proposals`. Its `comparison` field has the same value as `compare_incoming_evidence`. When the source URLs match under the tracking-parameter rule and the paragraph fingerprints differ, both the detailed pair lookup and each corresponding row from `list_prior_source_proposals` include `quote_comparison`.

| `quote_comparison` | What the two saved citations show |
| --- | --- |
| `same_text_same_locator` | Both cite identical text at the same paragraph and character span. Another part of the snapshot changed. |
| `same_text_different_locator` | Both cite identical text at different paragraph numbers or character offsets. Separate occurrences of the same quotation can produce this result. |
| `different_text` | The quotations differ, whether or not their locations match. The two jobs may have selected different passages. |

Comparison uses the saved Unicode text exactly. The locator comprises a one-based paragraph and a zero-based, half-open character span. Use `read_proposal` on each ID to inspect both original citations. The comparison works offline from the private v11 inbox. Reverting the code is sufficient for rollback. The job status fields remain as documented in [OpenAPI](../api/openapi.json).

Run this offline demo from the repository root. It maps independent synthetic proposals, takes the draft archive offline, and checks all three outcomes through both lookups.

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_compare_saved_quotes_across_changed_snapshots
```

### Match tracking variants in private source review

The pair comparison and earlier-proposal history ignore the literal query parameter names `utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `utm_content`, `utm_id`, `gclid` and `fbclid`. For example, `/paper?utm_source=mail&edition=2#p3` matches `/paper?edition=2#p3`. Changing the edition to `3` or the fragment to `#p4` gives `different_url`.

Both lookups use the saved URL and split query fields at literal ampersands. Other names, values, repeated fields, order, case, escaping and the entire fragment retain their original spelling. Fields containing a literal semicolon may carry an additional parameter and are kept intact. Redirects and publisher aliases need separate evidence.

Each job keeps its submitted URL and each proposal keeps its cited URL. The worker still requires an exact match between the job, extraction and supplied snapshot. Existing v11 proposals participate immediately. Reverting the comparison code restores verbatim matching without a data migration. This demo exercises the pair lookup, pagination and original citation readback in a disposable inbox.

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_tracking_variants_match_before_history_paging
```

### Find previously cited draft claims from an incoming URL

A trusted local reviewer can call `list_source_claims(inbox, source_url)` before selecting a target for a new submission. It returns one row for each archived `(revision_id, claim_id)` pair previously linked to that incoming URL by a private worker proposal. The URL may include a new tracking value. An edition parameter or a fragment remains part of its identity. A queued URL, a manual suggestion or a URL appearing only in the draft bibliography supplies no incoming citation. An unfamiliar source returns an empty list. [URL matching rule](#match-tracking-variants-in-private-source-review)

```python
from api.proposals import list_source_claims, read_proposal

page = list_source_claims(inbox, source_url, limit=10)
for row in page:
    proposal = read_proposal(inbox, row["proposal_id"])
    incoming = proposal["worker_evidence"]  # Original URL, quote, paragraph and character offsets
    draft = proposal["base_claim"]         # Attributed wording, archived revision and citations
if page:
    next_page = list_source_claims(inbox, source_url, after_sequence=page[-1]["sequence"], limit=10)
```

Each row links to the first matching proposal for that target. Its receipt sequence sets the page order. A later citation of the same target keeps its place, and a newly cited target can appear on a subsequent page. Use the same source for each page. The default limit is 50, with a range of 1–100. A match records a past reviewer selection. The reviewer assesses the new passage before mapping it.

The lookup opens the private v11 inbox read-only and can scan all saved proposals. It works with the draft archive offline. Reverting the query code is sufficient for rollback. The reader and REST v1 continue to use their existing interfaces. [OpenAPI](../api/openapi.json)

Run the following from the repository root to exercise three distinct draft targets, repeated submissions, tracking variants, edition parameters, paging and citation readback on a disposable inbox.

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_find_distinct_draft_claims_from_an_incoming_url
```

### Compare a worker passage before saving

After a private URL job finishes, choose a prior proposal from `list_source_claims`. Supply the new job ID, extracted claim ID and the normalized source snapshot used by that job. This trusted local call reads only the v11 inbox and works with the draft archive offline.

```python
from api.proposals import compare_worker_passage, read_proposal

preview = compare_worker_passage(
    inbox, prior_proposal_id, job_id=job_id, extracted_id="claim-1", snapshot=source
)
incoming = preview["worker_evidence"]
prior = read_proposal(inbox, prior_proposal_id)
```

`incoming` contains the original URL, paragraph, Unicode character span, quote, snapshot fingerprint and extraction provenance. Compare it with the prior proposal's `worker_evidence`. The `comparison` and optional `quote_comparison` fields use the same values as the saved-pair lookup. A manual proposal yields `missing_incoming_evidence` after the new citation is validated. [Passage findings](#compare-incoming-passages-from-independent-jobs) · [Quote findings](#compare-quotes-across-source-snapshots)

The job, stored extraction and supplied snapshot must agree on the exact submitted URL. The worker digest must name the selected extraction and the prior draft claim's subject. The quote must resolve at its stated locator. Only the comparison *between* citations ignores the recognized tracking fields. The fingerprint describes the paragraphs supplied by the operator. A matching passage still requires editorial judgment about the proposed wording.

The lookup creates no receipt or proposal. Saving a mapping remains an explicit local action. Code rollback is sufficient for this read-only addition to the private workflow. The REST v1 contract is documented in [OpenAPI](../api/openapi.json).

This disposable demo covers replay and comparison with the archive offline. The three-job worker demo also checks that the finding and citation agree with a subsequent save. [Worker setup](#run-the-upstream-offline-worker-against-a-core-inbox)

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_compare_worker_passage_before_save_with_archive_offline
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_repeated_and_changed_snapshots_across_jobs
```

### Reopen a deferred private reflection

Submit standalone text to `POST /api/v1/inbox` and retain its job ID. The pinned offline worker treats text submissions as reflections. Its default fixture adapter defers private input before invoking a model. Once the authenticated job status is `deferred`, a trusted operator with local access to the inbox can recover the original wording.

```python
from api.proposals import read_deferred_reflection

capture = read_deferred_reflection(inbox, job_id)
original = capture["original_text"]
```

The local read returns `job_id`, `kind` (`reflection`), `visibility` (`private`), `status` (`deferred`) and the exact submitted `text` as `original_text`. An optional `note` stays separate in the inbox. The lookup requires a finished worker record with its private-synthesis deferral marker. A URL job, an active lease or a missing marker raises `ValueError`. The v1 status response contains only job metadata. This lookup was introduced in inbox v11. [REST v1 contract](../api/openapi.json)

Prepare `worker_dir` using the [offline worker setup](#run-the-upstream-offline-worker-against-a-core-inbox). The demo submits a synthetic Chinese question, restarts the worker and checks the original wording, idempotent replay, private visibility and draft isolation in disposable databases.

```bash
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_reopen_deferred_chinese_reflection
```

### Link a private reflection to a draft concept

After reopening a deferred reflection, a trusted local reviewer can record why it relates to a concept in a particular archived revision and what evidence would help answer it. For the synthetic question about changing attention weights when both values are equal, the reviewer might write the following annotation.

```python
from api.proposals import list_reflection_links, record_reflection_link

record_reflection_link(
    inbox, archive, job_id=job_id, revision_id=revision_id, concept_id="concept:attention",
    rationale="问题问的是注意力怎样用权重组合值。",
    evidence_needed="需要列出两组归一化权重，用同一对相等的值分别计算并比较结果。",
)
links = list_reflection_links(inbox, job_id)
```

The first save verifies the worker's private deferral and resolves the concept in the specified draft revision. Together, the job, draft revision and concept identify one annotation. An exact retry preserves both fields and the original receipt time. A retry with changed wording raises `ValueError`. The list returns that job's annotations in revision and concept ID order. Readback and exact retry work with the archive offline. The original capture remains available through `read_deferred_reflection`.

The annotation records reviewer judgment. The target's citations describe the archived concept. The worker demo checks the Attention draft's citation to Vaswani et al. (2017), §3.2, PDF page 3. The question, rationale and open evidence gap stay in the private inbox. The reader graph comes from the draft archive and the REST v1 status handler exposes only job metadata. [Draft fixture](../knowledge/fixtures/reader-preview.v1.json) · [REST v1 contract](../api/openapi.json)

Gateway startup adds the empty private link table in the inbox v12 migration. Take a consistent SQLite backup before upgrading a persistent inbox. To roll back, open that backup on a separate path with the v11 gateway and retain the v12 file with later jobs and annotations.

Run the disposable demo and upgrade recovery test from the repository root with the [offline worker setup](#run-the-upstream-offline-worker-against-a-core-inbox).

```bash
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_reopen_deferred_chinese_reflection
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_interrupted_v11_reflection_link_upgrade_preserves_worker_and_proposal
```

### Suggest a learning action for a linked reflection

After saving a reflection's concept link, the local reviewer can suggest a reading, comparison, experiment, revisit or deferral. Supply the job, draft revision and concept from that link. The following example uses the preceding synthetic reflection about attention weights.

```python
from api.proposals import list_reflection_actions, suggest_reflection_action

action_id = suggest_reflection_action(
    inbox, job_id=job_id, revision_id=revision_id, concept_id="concept:attention",
    action_id="action:equal-values", action_kind="experiment",
    instruction="取两个值 4 和 4，分别用权重 (0.5, 0.5) 和 (0.2, 0.8) 算加权和。",
    rationale="两次计算只改变权重，可以用来检查原问题中的猜想。",
)
actions = list_reflection_actions(inbox, job_id)
```

Each suggestion has a stable `action:…` ID. Retry with the original target, instruction, rationale and kind (`read`, `compare`, `experiment`, `revisit` or `defer`). A conflicting ID raises `ValueError`. Listing returns the job's suggestions in receipt order, including their exact wording and draft references. Saving and reopening suggestions require only the private inbox.

The initial `completed_at` is null. When the reader explicitly reports completion, the trusted local caller invokes `api.proposals.record_reflection_action_completion(inbox, action_id)`. Replaying either call preserves the first reported completion time. This records a self-report. The experiment's observations and verification would require separate evidence. These operations use the existing single-operator file access boundary. REST v1 continues to expose five job status fields. [Wire contract](../api/openapi.json)

The v13 migration creates an empty actions table. Its composite foreign key identifies the existing reflection, concept and draft revision. For rollback, open a consistent pre-upgrade backup on a separate path with the v12 gateway and retain the v13 inbox for later writes.

Run the worker demo with the [offline worker setup](#run-the-upstream-offline-worker-against-a-core-inbox). It simulates a reader report using a disposable inbox. The migration test also runs independently of the worker.

```bash
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_reopen_deferred_chinese_reflection
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_interrupted_v12_upgrade_preserves_the_reflection_link
```

### Record a reader's experiment attempt

A reader can keep multiple reports for a saved `experiment` action in the private inbox. The following example records the missing input in the synthetic Attention exercise above. A later attempt gets a new `attempt:…` ID so both observations can be revisited.

```python
from api.proposals import list_experiment_attempts, record_experiment_attempt

record_experiment_attempt(
    inbox, action_id=action_id, attempt_id="attempt:missing-value", attempted_on="2026-12-20",
    tested_version="worksheet-v1", outcome="failed", observations="少填了一个值，无法将每个权重与值配对。",
)
history = list_experiment_attempts(inbox, action_id)
```

Supply the calendar date tried (`YYYY-MM-DD`), an outcome of `succeeded`, `failed` or `inconclusive`, and the reader's observations in their own words. Omit `tested_version` for an unversioned exercise. Each report carries a separate UTC receipt time. The list returns only the selected experiment's reports in receipt order. Exact retries preserve the original receipt. A reused attempt ID with different fields raises `ValueError`.

Recording an attempt and marking the action complete are independent reader decisions. Reports are self-reported practice history. The archive supplies the source citation for the draft concept. Only the trusted local caller can use the file functions. The REST job handler continues to serve the five status fields. [REST v1 contract](../api/openapi.json)

Startup migrates v13 inboxes to v14 by creating an empty history and its indexes. Existing suggestions keep their original completion times. Before upgrading a persistent inbox, take a consistent SQLite backup. For rollback, open the backup on a separate path with the v13 gateway and retain the v14 inbox for its later reports and jobs.

The disposable worker demo runs the weighted sums with incomplete and then complete inputs. It checks both reports after restart, the draft citation and the v1 status response. Set up the pinned worker first. [Offline worker setup](#run-the-upstream-offline-worker-against-a-core-inbox)

```bash
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_reopen_deferred_chinese_reflection
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_interrupted_v13_upgrade_preserves_completed_action_without_inventing_attempts
```

### Revisit unfinished actions for a concept

From the trusted local process, pass the stable concept ID to `list_unfinished_concept_actions`. A reader can start with a topic even if they have forgotten which reflection or draft revision led to the suggestion.

```python
from api.proposals import list_unfinished_concept_actions

page = list_unfinished_concept_actions(inbox, "concept:attention", limit=10)
if page:
    next_page = list_unfinished_concept_actions(
        inbox, "concept:attention", after_sequence=page[-1]["sequence"], limit=10,
    )
```

Results follow the order in which suggestions were saved. Each row carries the action ID, instruction, rationale, kind, suggestion time, private visibility and original job, concept and draft revision IDs. An experiment's `latest_attempt` contains the most recently received report with its ID, attempt date, outcome, observations, optional tested version and receipt time. A backfilled report retains the reader's original attempt date. Actions without a report return `latest_attempt=None`.

Each page reads the current unfinished actions for that concept. An explicit completion removes the action from subsequent reads. A successful attempt alone keeps it on the list. An unknown valid concept or an exhausted page returns an empty list. The default page size is 50, with a maximum of 100. Pass the last suggestion's sequence to continue, even if the reader completes it between pages.

The query opens the v14 private inbox read-only and works with the draft archive offline. The REST v1 status fields and the reader draft retain their existing contracts. To roll back, revert the local query and its callers. The existing inbox can be reopened directly by the previous v14 implementation. [REST v1 contract](../api/openapi.json)

Run these demos on disposable data. The first uses two archived draft revisions. The second follows the synthetic Chinese reflection through the pinned offline worker. [Worker setup](#run-the-upstream-offline-worker-against-a-core-inbox)

```bash
python -m unittest -v tests.test_worker_proposals.WorkerProposalTest.test_revisit_pages_unfinished_actions_across_reflections_and_draft_revisions
ENCY4AI_UPSTREAM_CHECKOUT="$worker_dir" python -m unittest -v tests.test_upstream_worker.UpstreamWorkerTest.test_reopen_deferred_chinese_reflection
```
