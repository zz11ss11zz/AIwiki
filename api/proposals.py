"""Trusted local storage of private suggestions about an archived claim."""

import hashlib
import json
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from api.job_migrations import APPLICATION_ID, SCHEMA_VERSION
from api.server import job_transaction, utcnow, validate
from api.worker_evidence import deferred_reflection_text, resolve_worker_claim
from knowledge.preview import identifier
from knowledge.revisions import read_article, read_claim_evidence


_TRACKING_PARAMETERS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id", "gclid", "fbclid",
})


@contextmanager
def _inbox(path, mode):
    uri = f"{Path(path).resolve().as_uri()}?mode={mode}"
    with job_transaction(uri, uri=True) as db:
        if mode == "rw":
            db.execute("BEGIN IMMEDIATE")
        owner = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if (owner, version) != (APPLICATION_ID, SCHEMA_VERSION):
            raise ValueError("Proposals require an initialized private inbox")
        yield db


def save_proposal(inbox, archive, *, proposal_id, job_id, revision_id, claim_id, suggested_change):
    """Save a suggestion and the base claim's evidence, returning the stable ID."""
    identifier(proposal_id, {"proposal"})
    if not isinstance(suggested_change, str) or not suggested_change.strip():
        raise ValueError("A proposal needs a nonempty suggested change")
    trace = read_claim_evidence(archive, revision_id, claim_id)
    with _inbox(inbox, "rw") as db:
        _store(db, proposal_id, job_id, trace, suggested_change)
    return proposal_id


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _store(db, proposal_id, job_id, trace, suggestion, evidence=None):
    values = (job_id, _encode(trace), suggestion, _encode(evidence) if evidence is not None else None)
    existing = db.execute("""SELECT job_id, base_claim, suggested_change, worker_evidence
                             FROM proposals WHERE proposal_id = ?""", (proposal_id,)).fetchone()
    if existing is None:
        db.execute("""INSERT INTO proposals
                      (proposal_id, job_id, base_claim, suggested_change, worker_evidence)
                      VALUES (?, ?, ?, ?, ?)""", (proposal_id, *values))
    elif tuple(existing) != values:
        raise ValueError("This proposal ID already identifies a different suggestion")


def _finished_worker_job(db, job_id, status):
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='job_processing'").fetchone():
        raise ValueError("This inbox has no worker processing records")
    return db.execute("""SELECT j.payload, p.result FROM jobs j
                         JOIN job_processing p USING (job_id)
                         WHERE j.job_id=? AND j.status=? AND j.visibility='private'
                         AND p.lease_token IS NULL AND p.result IS NOT NULL""", (job_id, status)).fetchone()


def _reflection_text(db, job_id):
    row = _finished_worker_job(db, job_id, "deferred")
    if row is None:
        raise ValueError("A deferred private reflection is required")
    return deferred_reflection_text(row["payload"], row["result"])


def read_deferred_reflection(inbox, job_id):
    """Reopen the submitted wording after the offline worker deferred private synthesis."""
    with _inbox(inbox, "ro") as db:
        original = _reflection_text(db, job_id)
    return {"job_id": job_id, "kind": "reflection", "original_text": original,
            "visibility": "private", "status": "deferred"}


def record_reflection_link(inbox, archive, *, job_id, revision_id, concept_id, rationale, evidence_needed):
    """Record a local reviewer's link to a concept in a specific archived draft."""
    identifier(revision_id, {"revision"})
    identifier(concept_id, {"concept"})
    if not all(isinstance(text, str) and text.strip() for text in (rationale, evidence_needed)):
        raise ValueError("A reflection link needs a rationale and a description of missing evidence")
    key = (job_id, revision_id, concept_id)
    with _inbox(inbox, "rw") as db:
        _reflection_text(db, job_id)
        existing = db.execute("""SELECT rationale, evidence_needed FROM reflection_concept_links
                                 WHERE job_id=? AND revision_id=? AND concept_id=?""", key).fetchone()
        if existing is not None:
            if tuple(existing) != (rationale, evidence_needed):
                raise ValueError("This reflection already has a different annotation for that draft concept")
            return
        read_article(archive, revision_id, concept_id)
        db.execute("""INSERT INTO reflection_concept_links
                      (job_id, revision_id, concept_id, rationale, evidence_needed, recorded_at)
                      VALUES (?, ?, ?, ?, ?, ?)""", (*key, rationale, evidence_needed, utcnow()))


def list_reflection_links(inbox, job_id):
    """Reopen a reflection's private reviewer annotations in revision and concept order."""
    with _inbox(inbox, "ro") as db:
        db.execute("BEGIN")
        _reflection_text(db, job_id)
        rows = db.execute("""SELECT job_id, revision_id, concept_id, rationale, evidence_needed,
                                    recorded_at, visibility FROM reflection_concept_links
                             WHERE job_id=? ORDER BY revision_id, concept_id""", (job_id,))
        return [dict(row) for row in rows]


def suggest_reflection_action(inbox, *, action_id, job_id, revision_id, concept_id,
                              action_kind, instruction, rationale):
    """Save a reviewer's suggested next step for an existing private concept link."""
    identifier(action_id, {"action"})
    if action_kind not in ("read", "compare", "experiment", "revisit", "defer"):
        raise ValueError("Unknown learning action kind")
    if not all(isinstance(text, str) and text.strip() for text in (instruction, rationale)):
        raise ValueError("A learning action needs an instruction and a rationale")
    link = (job_id, revision_id, concept_id)
    suggestion = (*link, action_kind, instruction, rationale)
    with _inbox(inbox, "rw") as db:
        existing = db.execute("""SELECT job_id, revision_id, concept_id, action_kind, instruction, rationale
                                 FROM reflection_learning_actions WHERE action_id=?""", (action_id,)).fetchone()
        if existing is not None:
            if tuple(existing) != suggestion:
                raise ValueError("This action ID already identifies a different suggestion")
            return action_id
        if not db.execute("""SELECT 1 FROM reflection_concept_links
                             WHERE job_id=? AND revision_id=? AND concept_id=?""", link).fetchone():
            raise ValueError("A saved reflection concept link is required")
        db.execute("""INSERT INTO reflection_learning_actions
                      (action_id, job_id, revision_id, concept_id, action_kind, instruction, rationale, suggested_at)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (action_id, *suggestion, utcnow()))
    return action_id


def list_reflection_actions(inbox, job_id):
    """Read a private reflection's suggestions in receipt order, including reader-reported completion."""
    with _inbox(inbox, "ro") as db:
        db.execute("BEGIN")
        _reflection_text(db, job_id)
        rows = db.execute("""SELECT action_id, job_id, revision_id, concept_id, action_kind, instruction,
                                    rationale, suggested_at, completed_at, visibility
                             FROM reflection_learning_actions WHERE job_id=? ORDER BY sequence""", (job_id,))
        return [dict(row) for row in rows]


def record_reflection_action_completion(inbox, action_id):
    """Record the reader's explicit completion, preserving the first report on replay."""
    identifier(action_id, {"action"})
    with _inbox(inbox, "rw") as db:
        updated = db.execute("""UPDATE reflection_learning_actions SET completed_at=COALESCE(completed_at, ?)
                                WHERE action_id=?""", (utcnow(), action_id))
        if updated.rowcount == 0:
            raise ValueError("Unknown private learning action ID")


def _require_experiment(db, action_id):
    if not db.execute("""SELECT 1 FROM reflection_learning_actions
                         WHERE action_id=? AND action_kind='experiment'""", (action_id,)).fetchone():
        raise ValueError("A saved private experiment action is required")


def record_experiment_attempt(inbox, *, attempt_id, action_id, attempted_on, outcome, observations, tested_version=None):
    """Save one reader-reported attempt and preserve its first receipt on replay."""
    identifier(attempt_id, {"attempt"})
    identifier(action_id, {"action"})
    try:
        day = date.fromisoformat(attempted_on)
    except (TypeError, ValueError):
        raise ValueError("The attempt date must be a calendar date in YYYY-MM-DD form") from None
    if day.isoformat() != attempted_on:
        raise ValueError("The attempt date must be a calendar date in YYYY-MM-DD form")
    if outcome not in ("succeeded", "failed", "inconclusive"):
        raise ValueError("Unknown experiment outcome")
    if not isinstance(observations, str) or not observations.strip():
        raise ValueError("An experiment attempt needs the reader's observations")
    if tested_version is not None and (not isinstance(tested_version, str) or not tested_version.strip()):
        raise ValueError("Supply a tested version or omit it")

    report = (action_id, attempted_on, outcome, observations, tested_version)
    with _inbox(inbox, "rw") as db:
        _require_experiment(db, action_id)
        existing = db.execute("""SELECT action_id, attempted_on, outcome, observations, tested_version
                                 FROM experiment_attempts WHERE attempt_id=?""", (attempt_id,)).fetchone()
        if existing is None:
            db.execute("""INSERT INTO experiment_attempts
                          (attempt_id, action_id, attempted_on, outcome, observations, tested_version, recorded_at)
                          VALUES (?, ?, ?, ?, ?, ?, ?)""", (attempt_id, *report, utcnow()))
        elif tuple(existing) != report:
            raise ValueError("This attempt ID already identifies a different report")
    return attempt_id


def list_experiment_attempts(inbox, action_id):
    """Read the reader's reports for one private experiment in receipt order."""
    identifier(action_id, {"action"})
    with _inbox(inbox, "ro") as db:
        db.execute("BEGIN")
        _require_experiment(db, action_id)
        rows = db.execute("""SELECT attempt_id, action_id, attempted_on, outcome, observations, tested_version,
                                    recorded_at, visibility FROM experiment_attempts
                             WHERE action_id=? ORDER BY sequence""", (action_id,))
        return [dict(row) for row in rows]


def list_unfinished_concept_actions(inbox, concept_id, *, after_sequence=0, limit=50):
    """Revisit a concept's unfinished suggestions with the latest report received for each."""
    identifier(concept_id, {"concept"})
    _check_page_limit(limit)
    if type(after_sequence) is not int or not 0 <= after_sequence <= 2**63 - 1:
        raise ValueError("Action cursor must be a nonnegative SQLite integer")

    with _inbox(inbox, "ro") as db:
        rows = db.execute("""
            SELECT a.sequence, a.action_id, a.job_id, a.revision_id, a.concept_id, a.action_kind,
                   a.instruction, a.rationale, a.suggested_at, a.visibility,
                   (SELECT json_object('attempt_id', t.attempt_id, 'attempted_on', t.attempted_on,
                                       'outcome', t.outcome, 'observations', t.observations,
                                       'tested_version', t.tested_version, 'recorded_at', t.recorded_at)
                    FROM experiment_attempts AS t WHERE t.action_id = a.action_id
                    ORDER BY t.sequence DESC LIMIT 1) AS latest_attempt
            FROM reflection_learning_actions AS a
            WHERE a.concept_id = ? AND a.completed_at IS NULL AND a.sequence > ?
            ORDER BY a.sequence LIMIT ?
        """, (concept_id, after_sequence, limit))
        actions = []
        for row in rows:
            action = dict(row)
            if action["latest_attempt"] is not None:
                action["latest_attempt"] = json.loads(action["latest_attempt"])
            actions.append(action)
        return actions


def _resolve_job_claim(db, job_id, extracted_id, subject_id, snapshot):
    row = _finished_worker_job(db, job_id, "proposed")
    if row is None:
        raise ValueError("A completed private worker proposal is required")
    return resolve_worker_claim(row["payload"], row["result"], extracted_id, subject_id, snapshot)


def save_worker_proposal(inbox, archive, *, job_id, revision_id, claim_id, extracted_id, snapshot):
    """Map one stored extraction to an operator-selected draft using its source snapshot."""
    trace = read_claim_evidence(archive, revision_id, claim_id)
    with _inbox(inbox, "rw") as db:
        statement, evidence = _resolve_job_claim(db, job_id, extracted_id, trace["subject_id"], snapshot)
        key = _encode([job_id, extracted_id, revision_id, claim_id])
        proposal_id = "proposal:worker-" + hashlib.sha256(key.encode("utf-8")).hexdigest()
        _store(db, proposal_id, job_id, trace, statement, evidence)
    return proposal_id


def read_proposal(inbox, proposal_id):
    """Reopen a private proposal with the claim and ordered citations it targeted."""
    identifier(proposal_id, {"proposal"})
    with _inbox(inbox, "ro") as db:
        row = db.execute("""SELECT proposal_id, job_id, base_claim, suggested_change,
                                   visibility, review_status, worker_evidence FROM proposals
                            WHERE proposal_id = ?""", (proposal_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown private proposal ID")
    proposal = dict(row)
    proposal["base_claim"] = json.loads(proposal["base_claim"])
    evidence = proposal.pop("worker_evidence")
    if evidence is not None:
        proposal["worker_evidence"] = json.loads(evidence)
    return proposal


def _check_page_limit(limit):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Review queue limit must be an integer between 1 and 100")


def list_review_queue(inbox, *, after=None, limit=50, revision_id=None, claim_id=None):
    """Page private proposals, optionally scoped to one claim in one archived revision."""
    if after is not None:
        identifier(after, {"proposal"})
    _check_page_limit(limit)
    target_filter = ""
    if revision_id is not None or claim_id is not None:
        if revision_id is None or claim_id is None:
            raise ValueError("Supply both revision_id and claim_id to filter the review queue")
        identifier(revision_id, {"revision"})
        identifier(claim_id, {"claim"})
        target_filter = """AND json_extract(base_claim, '$.revision_id') = :revision_id
                           AND json_extract(base_claim, '$.claim_id') = :claim_id"""
    with _inbox(inbox, "ro") as db:
        rows = db.execute(f"""
            WITH page AS (
                SELECT proposal_id FROM proposals
                WHERE visibility = 'private' AND proposal_id > :after {target_filter}
                ORDER BY proposal_id LIMIT :limit
            )
            SELECT p.proposal_id, r.request_id, r.revision_id,
                   CASE WHEN w.revision_id IS NOT NULL THEN 'withdrawn'
                        ELSE COALESCE(d.outcome, 'pending') END AS decision_state
            FROM page AS p
            LEFT JOIN proposal_correction_requests AS c ON c.proposal_id = p.proposal_id
            LEFT JOIN proposal_revisions AS r ON r.request_id = c.request_id
            LEFT JOIN proposal_revision_decisions AS d ON d.revision_id = r.revision_id
            LEFT JOIN proposal_decision_withdrawals AS w ON w.revision_id = d.revision_id
            ORDER BY p.proposal_id, r.sequence
        """, {"after": after or "", "limit": limit, "revision_id": revision_id, "claim_id": claim_id})
        proposals = {}
        for row in rows:
            proposal_id = row["proposal_id"]
            if proposal_id not in proposals:
                proposals[proposal_id] = {"proposal_id": proposal_id, "edits": []}
            if row["revision_id"] is not None:
                proposals[proposal_id]["edits"].append({
                    "request_id": row["request_id"], "revision_id": row["revision_id"],
                    "decision_state": row["decision_state"],
                })
        return list(proposals.values())


def _comparable_pair(db, first_proposal_id, second_proposal_id):
    identifier(first_proposal_id, {"proposal"})
    identifier(second_proposal_id, {"proposal"})
    if first_proposal_id == second_proposal_id:
        raise ValueError("A comparison requires two distinct proposals")
    match = db.execute("""
        SELECT a.worker_evidence AS first_evidence, b.worker_evidence AS second_evidence
        FROM proposals AS a JOIN proposals AS b
        ON json_extract(a.base_claim, '$.revision_id') = json_extract(b.base_claim, '$.revision_id')
        AND json_extract(a.base_claim, '$.claim_id') = json_extract(b.base_claim, '$.claim_id')
        WHERE a.proposal_id = ? AND b.proposal_id = ?
    """, (first_proposal_id, second_proposal_id)).fetchone()
    if match is None:
        raise ValueError("Both proposals must exist and target the same archived claim and revision")
    return match


def compare_incoming_evidence(inbox, first_proposal_id, second_proposal_id):
    """Compare the source snapshots and passages pinned to two private proposals."""
    return compare_incoming_evidence_details(inbox, first_proposal_id, second_proposal_id)["comparison"]


def compare_incoming_evidence_details(inbox, first_proposal_id, second_proposal_id):
    """Compare two pinned citations, including the quoted text across snapshots of the same URL."""
    with _inbox(inbox, "ro") as db:
        first, second = _comparable_pair(db, first_proposal_id, second_proposal_id)
    if first is None or second is None:
        return {"comparison": "missing_incoming_evidence"}
    return _compare_passages(json.loads(first), json.loads(second))


def compare_worker_passage(inbox, prior_proposal_id, *, job_id, extracted_id, snapshot):
    """Resolve a worker citation and compare it to a private proposal before saving a mapping."""
    identifier(prior_proposal_id, {"proposal"})
    with _inbox(inbox, "ro") as db:
        db.execute("BEGIN")
        prior = db.execute("""SELECT json_extract(base_claim, '$.subject_id') AS subject_id, worker_evidence
                              FROM proposals WHERE proposal_id = ? AND visibility = 'private'""",
                           (prior_proposal_id,)).fetchone()
        if prior is None:
            raise ValueError("Unknown private proposal ID")
        _, evidence = _resolve_job_claim(db, job_id, extracted_id, prior["subject_id"], snapshot)
    if prior["worker_evidence"] is None:
        return {"comparison": "missing_incoming_evidence", "worker_evidence": evidence}
    return {**_compare_passages(evidence, json.loads(prior["worker_evidence"])), "worker_evidence": evidence}


def _source_url_key(url):
    """Drop known tracking fields and preserve the spelling of the rest of the URL."""
    if url is None:  # Manual proposals have no incoming URL.
        return None
    address, hash_mark, fragment = url.partition("#")
    base, question_mark, query = address.partition("?")
    if not question_mark:
        return url
    # Keep ambiguous fields intact when a legacy semicolon might separate another parameter.
    kept = [field for field in query.split("&")
            if ";" in field or field.partition("=")[0] not in _TRACKING_PARAMETERS]
    return base + ("?" + "&".join(kept) if kept else "") + hash_mark + fragment


def _compare_passages(left, right):
    """Compare two resolved source citations, including their URL and snapshot."""
    if _source_url_key(left["source_url"]) != _source_url_key(right["source_url"]):
        return {"comparison": "different_url"}
    same_text = left["quote"] == right["quote"]
    same_locator = all(left[key] == right[key] for key in ("paragraph", "start", "end"))
    if left["snapshot_sha256"] != right["snapshot_sha256"]:
        if not same_text:
            quote_comparison = "different_text"
        elif same_locator:
            quote_comparison = "same_text_same_locator"
        else:
            quote_comparison = "same_text_different_locator"
        return {"comparison": "different_snapshot", "quote_comparison": quote_comparison}
    return {"comparison": "same_passage" if same_text and same_locator else "different_passage"}


def list_prior_source_proposals(inbox, proposal_id, *, before_sequence=None, limit=50):
    """Find earlier proposals citing the same incoming URL for this archived claim, newest first."""
    identifier(proposal_id, {"proposal"})
    _check_page_limit(limit)
    if before_sequence is not None and (
        type(before_sequence) is not int or not 1 <= before_sequence <= 2**63 - 1
    ):
        raise ValueError("Proposal receipt cursor must be a positive SQLite integer")

    with _inbox(inbox, "ro") as db:
        anchor = db.execute("""
            SELECT r.sequence, json_extract(p.base_claim, '$.revision_id') AS revision_id,
                   json_extract(p.base_claim, '$.claim_id') AS claim_id, p.worker_evidence
            FROM proposals AS p JOIN proposal_receipts AS r USING (proposal_id)
            WHERE p.proposal_id = ?
        """, (proposal_id,)).fetchone()
        if anchor is None:
            raise ValueError("Unknown private proposal ID")
        if anchor["worker_evidence"] is None:
            return []
        evidence = json.loads(anchor["worker_evidence"])
        cutoff = anchor["sequence"]
        if before_sequence is not None:
            cutoff = min(cutoff, before_sequence)
        db.create_function("source_url_key", 1, _source_url_key, deterministic=True)
        rows = db.execute("""
            SELECT r.sequence, r.proposal_id, p.worker_evidence
            FROM proposal_receipts AS r JOIN proposals AS p USING (proposal_id)
            WHERE r.sequence < ? AND json_extract(p.base_claim, '$.revision_id') = ?
              AND json_extract(p.base_claim, '$.claim_id') = ?
              AND source_url_key(json_extract(p.worker_evidence, '$.source_url')) = ?
            ORDER BY r.sequence DESC LIMIT ?
        """, (cutoff, anchor["revision_id"], anchor["claim_id"], _source_url_key(evidence["source_url"]), limit))
        return [
            {"sequence": row["sequence"], "proposal_id": row["proposal_id"],
             **_compare_passages(evidence, json.loads(row["worker_evidence"]))}
            for row in rows
        ]


def list_source_claims(inbox, source_url, *, after_sequence=0, limit=50):
    """Page distinct draft targets in order of their first private citation of this URL."""
    try:
        validate({"url": source_url})
        source_url.encode("utf-8")
    except ValueError:
        raise ValueError("Expected a valid incoming HTTP(S) URL") from None
    _check_page_limit(limit)
    if type(after_sequence) is not int or not 0 <= after_sequence <= 2**63 - 1:
        raise ValueError("Source claim cursor must be a nonnegative SQLite integer")

    with _inbox(inbox, "ro") as db:
        db.create_function("source_url_key", 1, _source_url_key, deterministic=True)
        rows = db.execute("""
            WITH first_citations AS (
                SELECT json_extract(p.base_claim, '$.revision_id') AS revision_id,
                       json_extract(p.base_claim, '$.claim_id') AS claim_id,
                       MIN(r.sequence) AS first_sequence
                FROM proposals AS p JOIN proposal_receipts AS r USING (proposal_id)
                WHERE p.worker_evidence IS NOT NULL AND p.visibility = 'private'
                  AND source_url_key(json_extract(p.worker_evidence, '$.source_url')) = ?
                GROUP BY revision_id, claim_id
                HAVING MIN(r.sequence) > ?
            )
            SELECT c.revision_id, c.claim_id, c.first_sequence AS sequence, r.proposal_id
            FROM first_citations AS c JOIN proposal_receipts AS r ON r.sequence = c.first_sequence
            ORDER BY c.first_sequence LIMIT ?
        """, (_source_url_key(source_url), after_sequence, limit))
        return [dict(row) for row in rows]


def record_proposal_comparison(inbox, *, comparison_id, first_proposal_id, second_proposal_id, finding, rationale):
    """Save a reviewer's explanation about the original wording of two proposals."""
    identifier(comparison_id, {"comparison"})
    if finding not in ("agree", "conflict"):
        raise ValueError("A comparison finding must be agree or conflict")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("A proposal comparison needs a rationale")
    with _inbox(inbox, "rw") as db:
        _comparable_pair(db, first_proposal_id, second_proposal_id)
        existing = db.execute("""SELECT first_proposal_id, second_proposal_id, finding, rationale
                                 FROM proposal_comparisons WHERE comparison_id = ?""", (comparison_id,)).fetchone()
        values = (first_proposal_id, second_proposal_id, finding, rationale)
        if existing is None:
            db.execute("""INSERT INTO proposal_comparisons
                          (comparison_id, first_proposal_id, second_proposal_id, finding, rationale, recorded_at)
                          VALUES (?, ?, ?, ?, ?, ?)""", (comparison_id, *values, utcnow()))
        elif tuple(existing) != values:
            raise ValueError("This comparison ID already identifies a different review")
    return comparison_id


def read_proposal_comparisons(inbox, first_proposal_id, second_proposal_id):
    """Read the pair's judgments in receipt order, retaining the reviewer's ordering of the suggestions."""
    with _inbox(inbox, "ro") as db:
        _comparable_pair(db, first_proposal_id, second_proposal_id)
        rows = db.execute("""SELECT comparison_id, first_proposal_id, second_proposal_id, finding, rationale,
                                    recorded_at FROM proposal_comparisons
                             WHERE (first_proposal_id = :first AND second_proposal_id = :second)
                                OR (first_proposal_id = :second AND second_proposal_id = :first)
                             ORDER BY sequence""", {"first": first_proposal_id, "second": second_proposal_id})
        return [dict(row) for row in rows]


def list_claim_conflicts(inbox, *, revision_id, claim_id, after_sequence=0, limit=50):
    """Page recorded conflict findings for an archived claim in receipt order."""
    identifier(revision_id, {"revision"})
    identifier(claim_id, {"claim"})
    _check_page_limit(limit)
    if type(after_sequence) is not int or not 0 <= after_sequence <= 2**63 - 1:
        raise ValueError("Conflict cursor must be a nonnegative SQLite integer")

    # The comparison writer requires both proposals to have the same immutable target.
    with _inbox(inbox, "ro") as db:
        rows = db.execute("""
            SELECT c.sequence, c.comparison_id, c.first_proposal_id, c.second_proposal_id,
                   c.finding, c.rationale, c.recorded_at
            FROM proposal_comparisons AS c
            JOIN proposals AS p ON p.proposal_id = c.first_proposal_id
            WHERE c.finding = 'conflict' AND c.sequence > ?
              AND json_extract(p.base_claim, '$.revision_id') = ?
              AND json_extract(p.base_claim, '$.claim_id') = ?
            ORDER BY c.sequence LIMIT ?
        """, (after_sequence, revision_id, claim_id, limit))
        return [dict(row) for row in rows]


def _require_correction_target(db, proposal_id, target_revision_id):
    if target_revision_id is None:
        if db.execute("SELECT 1 FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone() is None:
            raise ValueError("Unknown private proposal ID")
        return
    identifier(target_revision_id, {"edit"})
    row = db.execute("""SELECT 1 FROM proposal_revisions AS r
                        JOIN proposal_correction_requests AS c ON c.request_id = r.request_id
                        WHERE r.revision_id = ? AND c.proposal_id = ?""",
                     (target_revision_id, proposal_id)).fetchone()
    if row is None:
        raise ValueError("Unknown private revision for this proposal")


def record_correction_request(inbox, *, proposal_id, request_id, feedback, target_revision_id=None):
    """Record feedback on the original suggestion or a specific edit of that proposal."""
    identifier(proposal_id, {"proposal"})
    identifier(request_id, {"correction"})
    if not isinstance(feedback, str) or not feedback.strip():
        raise ValueError("A correction request needs nonempty feedback")
    with _inbox(inbox, "rw") as db:
        _require_correction_target(db, proposal_id, target_revision_id)
        existing = db.execute("""SELECT proposal_id, feedback, target_revision_id FROM proposal_correction_requests
                                 WHERE request_id = ?""", (request_id,)).fetchone()
        if existing is None:
            db.execute("""INSERT INTO proposal_correction_requests
                          (request_id, proposal_id, feedback, recorded_at, target_revision_id)
                          VALUES (?, ?, ?, ?, ?)""", (request_id, proposal_id, feedback, utcnow(), target_revision_id))
        elif tuple(existing) != (proposal_id, feedback, target_revision_id):
            raise ValueError("This correction request ID already identifies different feedback or a different target")
    return request_id


def read_correction_requests(inbox, proposal_id, *, target_revision_id=None):
    """Read a proposal's feedback in receipt order, optionally for one specific edit."""
    identifier(proposal_id, {"proposal"})
    with _inbox(inbox, "ro") as db:
        _require_correction_target(db, proposal_id, target_revision_id)
        rows = db.execute("""SELECT c.request_id, c.proposal_id, c.feedback, c.recorded_at, c.target_revision_id,
                                    r.suggested_change AS reviewed_wording
                             FROM proposal_correction_requests AS c
                             LEFT JOIN proposal_revisions AS r ON r.revision_id = c.target_revision_id
                             WHERE c.proposal_id = :proposal AND (:target IS NULL OR c.target_revision_id = :target)
                             ORDER BY c.sequence""",
                          {"proposal": proposal_id, "target": target_revision_id})
        history = []
        for row in rows:
            entry = {key: row[key] for key in ("request_id", "proposal_id", "feedback", "recorded_at")}
            if row["target_revision_id"] is not None:
                entry.update(target_revision_id=row["target_revision_id"], reviewed_wording=row["reviewed_wording"])
            history.append(entry)
        return history


def _correction_proposal(db, request_id):
    row = db.execute("SELECT proposal_id FROM proposal_correction_requests WHERE request_id = ?",
                     (request_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown private correction request ID")
    return row["proposal_id"]


def save_proposal_revision(inbox, *, request_id, revision_id, suggested_change):
    """Record candidate wording against the request whose proposal supplies the evidence."""
    identifier(request_id, {"correction"})
    identifier(revision_id, {"edit"})
    if not isinstance(suggested_change, str) or not suggested_change.strip():
        raise ValueError("A revision needs a nonempty suggested change")
    with _inbox(inbox, "rw") as db:
        _correction_proposal(db, request_id)
        existing = db.execute("SELECT request_id, suggested_change FROM proposal_revisions WHERE revision_id = ?",
                              (revision_id,)).fetchone()
        if existing is None:
            db.execute("""INSERT INTO proposal_revisions (revision_id, request_id, suggested_change, recorded_at)
                          VALUES (?, ?, ?, ?)""", (revision_id, request_id, suggested_change, utcnow()))
        elif tuple(existing) != (request_id, suggested_change):
            raise ValueError("This revision ID already identifies different wording or a different request")
    return revision_id


def read_proposal_revisions(inbox, request_id):
    """Return candidates in receipt order with their original proposal's ID."""
    identifier(request_id, {"correction"})
    with _inbox(inbox, "ro") as db:
        proposal_id = _correction_proposal(db, request_id)
        rows = db.execute("""SELECT revision_id, request_id, suggested_change, recorded_at
                             FROM proposal_revisions WHERE request_id = ? ORDER BY sequence""", (request_id,))
        return [dict(row, proposal_id=proposal_id) for row in rows]


def _revision_citations(db, revision_id):
    row = db.execute("""SELECT p.proposal_id, r.suggested_change, p.base_claim, p.worker_evidence
                        FROM proposal_revisions AS r
                        JOIN proposal_correction_requests AS c USING (request_id)
                        JOIN proposals AS p USING (proposal_id)
                        WHERE r.revision_id = ?""", (revision_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown private revision ID")
    anchors = json.loads(row["base_claim"])["evidence"]
    citations = {f"base:{i}": anchor for i, anchor in enumerate(anchors, start=1)}
    if row["worker_evidence"] is not None:
        citations["incoming"] = json.loads(row["worker_evidence"])
    return row["proposal_id"], row["suggested_change"], citations


def record_evidence_assessment(inbox, *, revision_id, assessment_id, citation, finding, rationale):
    """Record how a reviewer judged one saved citation against the candidate wording."""
    identifier(revision_id, {"edit"})
    identifier(assessment_id, {"assessment"})
    if finding not in ("supports", "contradicts", "insufficient"):
        raise ValueError("Unknown evidence finding")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("An evidence assessment needs a rationale")
    with _inbox(inbox, "rw") as db:
        _, _, citations = _revision_citations(db, revision_id)
        if not isinstance(citation, str) or citation not in citations:
            raise ValueError("Unknown citation for this private revision")
        existing = db.execute("""SELECT revision_id, citation, finding, rationale FROM proposal_evidence_assessments
                                 WHERE assessment_id = ?""", (assessment_id,)).fetchone()
        values = (revision_id, citation, finding, rationale)
        if existing is None:
            db.execute("""INSERT INTO proposal_evidence_assessments
                          (assessment_id, revision_id, citation, finding, rationale, recorded_at)
                          VALUES (?, ?, ?, ?, ?, ?)""", (assessment_id, *values, utcnow()))
        elif tuple(existing) != values:
            raise ValueError("This assessment ID already identifies a different review")
    return assessment_id


def read_evidence_assessments(inbox, revision_id):
    """Reopen an edit's assessments in receipt order with their original wording and locators."""
    identifier(revision_id, {"edit"})
    with _inbox(inbox, "ro") as db:
        return _assessment_history(db, revision_id)


def _assessment_history(db, revision_id, through_sequence=None):
    proposal_id, wording, citations = _revision_citations(db, revision_id)
    rows = db.execute("""SELECT assessment_id, revision_id, citation, finding, rationale, recorded_at
                         FROM proposal_evidence_assessments
                         WHERE revision_id = ? AND (? IS NULL OR sequence <= ?) ORDER BY sequence""",
                      (revision_id, through_sequence, through_sequence))
    return [dict(row, proposal_id=proposal_id, reviewed_wording=wording, evidence=citations[row["citation"]])
            for row in rows]


def record_revision_decision(inbox, *, revision_id, last_assessment_id, outcome, rationale):
    """Record the reviewer's private decision on the exact edit and assessment history reviewed."""
    identifier(revision_id, {"edit"})
    identifier(last_assessment_id, {"assessment"})
    if outcome not in ("approved", "rejected"):
        raise ValueError("A revision decision must be approved or rejected")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("A revision decision needs a rationale")
    with _inbox(inbox, "rw") as db:
        existing = db.execute("""SELECT last_assessment_id, outcome, rationale FROM proposal_revision_decisions
                                 WHERE revision_id = ?""", (revision_id,)).fetchone()
        values = (last_assessment_id, outcome, rationale)
        if existing is not None:
            if tuple(existing) != values:
                raise ValueError("This edit already has a different editorial decision")
            return revision_id
        latest = db.execute("""SELECT assessment_id FROM proposal_evidence_assessments
                               WHERE revision_id = ? ORDER BY sequence DESC LIMIT 1""", (revision_id,)).fetchone()
        if latest is None or latest["assessment_id"] != last_assessment_id:
            raise ValueError("The decision requires the latest assessment for this edit")
        db.execute("""INSERT INTO proposal_revision_decisions
                      (revision_id, last_assessment_id, outcome, rationale, recorded_at)
                      VALUES (?, ?, ?, ?, ?)""", (revision_id, *values, utcnow()))
    return revision_id


def withdraw_revision_decision(inbox, *, revision_id, rationale):
    """Record one private withdrawal of this edit's decision and preserve the first receipt time."""
    identifier(revision_id, {"edit"})
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("A decision withdrawal needs a rationale")
    with _inbox(inbox, "rw") as db:
        row = db.execute("""SELECT w.rationale FROM proposal_revision_decisions AS d
                            LEFT JOIN proposal_decision_withdrawals AS w USING (revision_id)
                            WHERE d.revision_id = ?""", (revision_id,)).fetchone()
        if row is None:
            raise ValueError("Withdrawal requires a recorded decision for this edit")
        if row["rationale"] is None:
            db.execute("""INSERT INTO proposal_decision_withdrawals (revision_id, rationale, recorded_at)
                          VALUES (?, ?, ?)""", (revision_id, rationale, utcnow()))
        elif row["rationale"] != rationale:
            raise ValueError("This decision already has a different withdrawal rationale")
    return revision_id


def read_revision_decision(inbox, revision_id, *, include_withdrawn=False):
    """Read the active decision, or include the original decision and withdrawal for an audit."""
    identifier(revision_id, {"edit"})
    with _inbox(inbox, "ro") as db:
        row = db.execute("""SELECT r.revision_id, d.last_assessment_id, d.outcome, d.rationale, d.recorded_at,
                                   a.sequence, w.rationale AS withdrawal_rationale, w.recorded_at AS withdrawn_at
                            FROM proposal_revisions AS r
                            LEFT JOIN proposal_revision_decisions AS d USING (revision_id)
                            LEFT JOIN proposal_evidence_assessments AS a ON a.assessment_id = d.last_assessment_id
                            LEFT JOIN proposal_decision_withdrawals AS w ON w.revision_id = d.revision_id
                            WHERE r.revision_id = ?""", (revision_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown private revision ID")
        if row["last_assessment_id"] is None or (row["withdrawn_at"] is not None and not include_withdrawn):
            return None
        decision = {k: row[k] for k in ("revision_id", "last_assessment_id", "outcome", "rationale", "recorded_at")}
        decision["assessments"] = _assessment_history(db, revision_id, row["sequence"])
        if row["withdrawn_at"] is not None:
            decision["withdrawal"] = {"rationale": row["withdrawal_rationale"], "recorded_at": row["withdrawn_at"]}
        return decision
