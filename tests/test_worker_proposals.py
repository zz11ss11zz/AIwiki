import copy
import hashlib
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from api.job_migrations import migrate_jobs
from api.proposals import (
    compare_incoming_evidence, compare_incoming_evidence_details, compare_worker_passage,
    list_claim_conflicts, list_experiment_attempts, list_prior_source_proposals, list_reflection_actions, list_reflection_links,
    list_review_queue, list_source_claims, list_unfinished_concept_actions, read_correction_requests, read_deferred_reflection,
    read_evidence_assessments, read_proposal, read_proposal_comparisons, read_proposal_revisions,
    read_revision_decision, record_correction_request,
    record_evidence_assessment, record_experiment_attempt, record_proposal_comparison, record_reflection_action_completion,
    record_reflection_link, record_revision_decision, save_proposal, save_proposal_revision,
    save_worker_proposal, suggest_reflection_action, withdraw_revision_decision,
)
from api.server import Handler, init_db, job_transaction, queue_job, validate
from knowledge.preview import load_preview
from knowledge.revisions import archive_preview, read_revision
from tests.test_job_migrations import BOOTSTRAP, WORKER_PROCESSING, deny_version_write


def restore_v13_tables(db):
    db.execute("DROP TABLE experiment_attempts")
    db.execute("DROP INDEX learning_action_kind")


def restore_v11_tables(db):
    restore_v13_tables(db)
    db.execute("DROP TABLE reflection_learning_actions")
    db.execute("DROP TABLE reflection_concept_links")


def restore_v10_tables(db):
    restore_v11_tables(db)
    db.execute("DROP TRIGGER record_proposal_receipt")
    db.execute("DROP TABLE proposal_receipts")


def remove_decision_schema(db):
    """Restore the v7 layout in a disposable migration fixture."""
    restore_v10_tables(db)
    db.execute("DROP TABLE proposal_comparisons")
    db.execute("DROP TABLE proposal_decision_withdrawals")
    db.execute("DROP TABLE proposal_revision_decisions")
    db.execute("DROP INDEX assessment_for_edit")


class WorkerProposalTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.inbox = Path(temp.name) / "inbox.sqlite3"
        self.archive = Path(temp.name) / "archive.sqlite3"
        self.revision = archive_preview(self.archive)
        self.target = "claim:attention-in-transformer"
        with job_transaction(self.inbox) as db:
            db.execute(BOOTSTRAP)
            db.execute(WORKER_PROCESSING)
        self.snapshot = {"url": "https://example.org/synthetic",
                         "paragraphs": ["Synthetic introduction.", "甲乙🙂引用结束。"]}
        _, self.job = queue_job(self.inbox, validate({"url": self.snapshot["url"], "note": "fixture note"}), None)
        self.candidate = {
            "source_url": self.snapshot["url"], "visibility": "private", "review_status": "needs_review",
            "models": {"source_extraction": {"provider": "fixture", "model": "fixture-v1"},
                       "knowledge_synthesis": {"provider": "fixture", "model": "fixture-v1"}},
            "extraction": {"claims": [{"id": "claim-1", "kind": "author_claim",
                                       "statement": "Synthetic source statement.",
                                       "evidence": {"paragraph": 2, "start": 2, "end": 5, "quote": "🙂引用"}}],
                           "concepts": [], "versions": [], "gaps": []},
            "digest": {"claim_ids": ["claim-1"], "entity_ids": ["concept:attention"], "relations": [],
                       "summary": "Synthetic digest", "significance": "Fixture only",
                       "uncertainties": [], "next_step": None},
            "note_status": "deferred_private_input",
        }
        self.store_result(self.candidate)
        init_db(self.inbox)

    def store_result(self, candidate, *, status="proposed", lease=None, job_id=None):
        if job_id is None:
            job_id = self.job["job_id"]
        raw = json.dumps({"status": "proposed", "proposal": candidate}, ensure_ascii=False)
        with job_transaction(self.inbox) as db:
            db.execute("UPDATE jobs SET status=? WHERE job_id=?", (status, job_id))
            db.execute("INSERT OR REPLACE INTO job_processing VALUES (?,1,?,5,?)", (job_id, lease, raw))

    def save(self, **overrides):
        args = dict(job_id=self.job["job_id"], revision_id=self.revision, claim_id=self.target,
                    extracted_id="claim-1", snapshot=self.snapshot)
        return save_worker_proposal(self.inbox, self.archive, **(args | overrides))

    def save_from_new_job(self, *, url=None):
        url = self.snapshot["url"] if url is None else url
        _, job = queue_job(self.inbox, validate({"url": url}), None)
        self.store_result(self.candidate | {"source_url": url}, job_id=job["job_id"])
        return self.save(job_id=job["job_id"], snapshot=self.snapshot | {"url": url})

    def test_reopen_private_mapping_with_both_citations_and_v1_status(self):
        before = read_revision(self.archive, self.revision)
        earlier = self.save_from_new_job()
        preview = compare_worker_passage(self.inbox, earlier, job_id=self.job["job_id"],
                                         extracted_id="claim-1", snapshot=self.snapshot)
        proposal = self.save()
        cited, = list_source_claims(self.inbox, self.snapshot["url"])
        self.assertEqual(cited["proposal_id"], earlier)
        match, = list_prior_source_proposals(self.inbox, proposal)
        self.assertEqual((match["proposal_id"], match["comparison"]), (earlier, "same_passage"))
        self.assertEqual(read_revision(self.archive, self.revision), before)
        self.archive.rename(self.archive.with_suffix(".offline"))
        record = read_proposal(self.inbox, proposal)
        base = record["base_claim"]
        anchor = base["evidence"][0]
        self.assertEqual((base["claim_id"], base["revision_id"], anchor["section"], anchor["pdf_page"]),
                         (self.target, self.revision, "3.2.3", 5))
        worker = record["worker_evidence"]
        self.assertEqual(preview, {"comparison": "same_passage", "worker_evidence": worker})
        encoded = '["Synthetic introduction.","甲乙🙂引用结束。"]'.encode("utf-8")
        claim = self.candidate["extraction"]["claims"][0]
        self.assertEqual(worker, {**claim["evidence"], "source_url": self.snapshot["url"], "kind": "author_claim",
                                  "extracted_id": "claim-1", "snapshot_sha256": hashlib.sha256(encoded).hexdigest(),
                                  "extraction_model": self.candidate["models"]["source_extraction"]})
        self.assertEqual(record["suggested_change"], claim["statement"])
        self.assertEqual((record["visibility"], record["review_status"]), ("private", "needs_review"))
        self.assertNotIn("fixture note", json.dumps(record))
        handler = object.__new__(Handler)
        handler.path = "/api/v1/jobs/" + self.job["job_id"]
        handler.server = SimpleNamespace(db_path=self.inbox, token="fixture")
        handler.headers = {"Authorization": "Bearer fixture"}
        handler.reply = Mock()
        handler.do_GET()
        handler.reply.assert_called_once_with(200, self.job | {"status": "proposed"})
        handler.path += "/result"
        handler.do_GET()
        self.assertEqual(handler.reply.call_args.args, (200, self.job | {"status": "proposed", "result": {"status": "proposed", "proposal": self.candidate}}))
        handler.headers = {}
        handler.do_GET()
        self.assertEqual(handler.reply.call_args.args[0], 401)

    def test_compare_manual_and_worker_proposals_with_their_pinned_evidence(self):
        target = dict(revision_id=self.revision, claim_id=self.target)
        worker_id = self.save()
        _, manual_job = queue_job(self.inbox, validate({"text": "Synthetic second capture"}), None)
        wording = "Specify the edition of the paper."
        manual_id = save_proposal(self.inbox, self.archive, proposal_id="proposal:manual",
                                  job_id=manual_job["job_id"], suggested_change=wording, **target)
        self.assertEqual(self.save(), worker_id)
        init_db(self.inbox)
        self.archive.rename(self.archive.with_suffix(".offline"))

        queue = list_review_queue(self.inbox, **target)
        self.assertEqual([entry["proposal_id"] for entry in queue], [manual_id, worker_id])
        self.assertEqual(compare_incoming_evidence(self.inbox, manual_id, worker_id), "missing_incoming_evidence")
        self.assertEqual(compare_incoming_evidence_details(self.inbox, manual_id, worker_id),
                         {"comparison": "missing_incoming_evidence"})
        record_proposal_comparison(self.inbox, comparison_id="comparison:scope", first_proposal_id=manual_id,
                                   second_proposal_id=worker_id, finding="conflict",
                                   rationale="Only the first wording identifies the edition as a requirement.")
        init_db(self.inbox)
        review, = list_claim_conflicts(self.inbox, **target)
        pair_history = read_proposal_comparisons(self.inbox, worker_id, manual_id)
        self.assertEqual(review, pair_history[0] | {"sequence": review["sequence"]})
        manual = read_proposal(self.inbox, review["first_proposal_id"])
        worker = read_proposal(self.inbox, review["second_proposal_id"])
        self.assertEqual((manual["suggested_change"], worker["suggested_change"]),
                         (wording, self.candidate["extraction"]["claims"][0]["statement"]))
        self.assertEqual(manual["base_claim"], worker["base_claim"])
        anchor, = manual["base_claim"]["evidence"]
        self.assertEqual((anchor["source_id"], anchor["section"], anchor["pdf_page"]),
                         ("source:vaswani-nips-2017", "3.2.3", 5))
        self.assertNotIn("worker_evidence", manual)
        incoming = worker["worker_evidence"]
        self.assertEqual((incoming["paragraph"], incoming["start"], incoming["end"], incoming["quote"]),
                         (2, 2, 5, "🙂引用"))

    def test_compare_pinned_worker_passages_from_independent_jobs(self):
        # The same quote occurs at the same offsets in two different paragraphs.
        self.snapshot["paragraphs"].append(self.snapshot["paragraphs"][1])
        first = self.save()
        for expected in ("same_passage", "different_passage", "different_snapshot", "different_url"):
            with self.subTest(expected=expected):
                snapshot = copy.deepcopy(self.snapshot)
                candidate = copy.deepcopy(self.candidate)
                claim = candidate["extraction"]["claims"][0]
                claim["statement"] = "A second interpretation of the passage."
                candidate["models"]["source_extraction"]["model"] = "fixture-v2"
                if expected == "different_passage":
                    claim["evidence"]["paragraph"] = 3
                elif expected == "different_snapshot":
                    snapshot["paragraphs"][0] += " A later edition."
                elif expected == "different_url":
                    candidate["source_url"] = snapshot["url"] = "https://example.invalid/other"
                _, job = queue_job(self.inbox, validate({"url": snapshot["url"]}), None)
                self.store_result(candidate, job_id=job["job_id"])
                preview = compare_worker_passage(self.inbox, first, job_id=job["job_id"],
                                                 extracted_id="claim-1", snapshot=snapshot)
                second = self.save(job_id=job["job_id"], snapshot=snapshot)
                self.assertNotEqual(first, second)
                self.assertEqual(compare_incoming_evidence(self.inbox, first, second), expected)
                self.assertEqual(compare_incoming_evidence(self.inbox, second, first), expected)
                details = {"comparison": expected}
                if expected == "different_snapshot":
                    details["quote_comparison"] = "same_text_same_locator"
                saved_evidence = read_proposal(self.inbox, second)["worker_evidence"]
                self.assertEqual(preview, {**details, "worker_evidence": saved_evidence})
                self.assertEqual(compare_incoming_evidence_details(self.inbox, first, second), details)
                self.assertEqual(read_proposal_comparisons(self.inbox, first, second), [])
                rows = list_prior_source_proposals(self.inbox, second)
                matches = {row["proposal_id"]: row["comparison"] for row in rows}
                if expected == "different_url":
                    self.assertEqual(matches, {})
                else:
                    self.assertEqual(matches[first], expected)

    def test_compare_saved_quotes_across_changed_snapshots(self):
        first = self.save()
        original = read_proposal(self.inbox, first)
        paragraph = self.snapshot["paragraphs"][1]
        cases = (
            ("same_text_same_locator", [paragraph], 2, 2, "🙂引用"),
            ("same_text_different_locator", ["新" + paragraph], 2, 3, "🙂引用"),
            ("same_text_different_locator", [paragraph, paragraph], 3, 2, "🙂引用"),
            ("different_text", [paragraph.replace("🙂引用", "🙂引文")], 2, 2, "🙂引文"),
            ("different_text", [paragraph], 2, 5, "结束"),
        )
        proposals = []
        for finding, paragraphs, number, start, quote in cases:
            snapshot = self.snapshot | {"paragraphs": ["Amended introduction.", *paragraphs]}
            candidate = copy.deepcopy(self.candidate)
            candidate["extraction"]["claims"][0]["evidence"] = {
                "paragraph": number, "start": start, "end": start + len(quote), "quote": quote,
            }
            _, job = queue_job(self.inbox, validate({"url": snapshot["url"]}), None)
            self.store_result(candidate, job_id=job["job_id"])
            preview = compare_worker_passage(self.inbox, first, job_id=job["job_id"],
                                             extracted_id="claim-1", snapshot=snapshot)
            self.assertEqual((preview["comparison"], preview["quote_comparison"]), ("different_snapshot", finding))
            proposal = self.save(job_id=job["job_id"], snapshot=snapshot)
            proposals.append((proposal, finding))

        self.archive.rename(self.archive.with_suffix(".offline"))
        for proposal, finding in proposals:
            with self.subTest(proposal=proposal, finding=finding):
                expected = {"comparison": "different_snapshot", "quote_comparison": finding}
                self.assertEqual(compare_incoming_evidence_details(self.inbox, first, proposal), expected)
                self.assertEqual(compare_incoming_evidence_details(self.inbox, proposal, first), expected)
                self.assertEqual(compare_incoming_evidence(self.inbox, first, proposal), "different_snapshot")
                earliest = list_prior_source_proposals(self.inbox, proposal)[-1]
                self.assertEqual(earliest["proposal_id"], first)
                self.assertEqual(earliest["quote_comparison"], finding)
        self.assertEqual(read_proposal(self.inbox, first), original)

    def test_compare_worker_passage_before_save_with_archive_offline(self):
        source_url = self.snapshot["url"]
        first = self.save_from_new_job(url=source_url + "?utm_source=prior")
        edition = self.save_from_new_job(url=source_url + "?edition=2")
        manual = save_proposal(self.inbox, self.archive, proposal_id="proposal:manual", job_id=self.job["job_id"],
                               revision_id=self.revision, claim_id=self.target, suggested_change="Clarify the quote.")
        job_claim = dict(job_id=self.job["job_id"], extracted_id="claim-1", snapshot=self.snapshot)
        before_reader = read_revision(self.archive, self.revision)
        offline = self.archive.rename(self.archive.with_suffix(".offline"))
        with job_transaction(self.inbox) as db:
            before_inbox = list(db.iterdump())
        cases = ((first, "same_passage"), (edition, "different_url"), (manual, "missing_incoming_evidence"))
        for prior, finding in cases:
            with self.subTest(finding=finding):
                preview = compare_worker_passage(self.inbox, prior, **job_claim)
                self.assertEqual(preview["comparison"], finding)
                evidence = preview["worker_evidence"]
                self.assertEqual((evidence["source_url"], evidence["paragraph"], evidence["start"],
                                  evidence["end"], evidence["quote"]), (source_url, 2, 2, 5, "🙂引用"))
                self.assertEqual(compare_worker_passage(self.inbox, prior, **job_claim), preview)
        first_evidence = read_proposal(self.inbox, first)["worker_evidence"]
        self.assertEqual(first_evidence["source_url"], source_url + "?utm_source=prior")
        with job_transaction(self.inbox) as db:
            self.assertEqual(list(db.iterdump()), before_inbox)
        self.assertEqual(read_revision(offline, self.revision), before_reader)

    def test_compare_worker_passage_rejects_unresolved_inputs(self):
        prior = self.save_from_new_job()
        job_claim = dict(job_id=self.job["job_id"], extracted_id="claim-1", snapshot=self.snapshot)
        with self.assertRaisesRegex(ValueError, "Unknown private proposal ID"):
            compare_worker_passage(self.inbox, "proposal:missing", **job_claim)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            compare_worker_passage(self.archive, prior, **job_claim)
        bad_evidence = "^Worker claim or source evidence could not be resolved$"
        for update in ({"extracted_id": "claim-2"}, {"snapshot": self.snapshot | {"paragraphs": ["mismatch"]}},
                       {"snapshot": self.snapshot | {"url": self.snapshot["url"] + "?utm_source=other"}}):
            with self.subTest(fields=list(update)), self.assertRaisesRegex(ValueError, bad_evidence):
                compare_worker_passage(self.inbox, prior, **(job_claim | update))
        self.store_result(self.candidate, lease="active")
        with self.assertRaisesRegex(ValueError, "completed private worker"):
            compare_worker_passage(self.inbox, prior, **job_claim)
        candidate = copy.deepcopy(self.candidate)
        candidate["digest"]["entity_ids"] = ["architecture:transformer"]
        self.store_result(candidate)
        with self.assertRaisesRegex(ValueError, bad_evidence):
            compare_worker_passage(self.inbox, prior, **job_claim)
        self.assertEqual([entry["proposal_id"] for entry in list_review_queue(self.inbox)], [prior])

    def test_prior_source_lookup_scopes_before_paging(self):
        # Queue creation order differs from proposal receipt order.
        first = self.save_from_new_job()
        second = self.save_from_new_job()
        self.save(claim_id="claim:attention-weighted-values")
        edition = load_preview()
        edition["revision_id"] = "revision:other-edition"
        with patch("knowledge.revisions.load_preview", return_value=edition):
            self.save(revision_id=archive_preview(self.archive))
        manual = save_proposal(self.inbox, self.archive, proposal_id="proposal:manual", job_id=self.job["job_id"],
                               revision_id=self.revision, claim_id=self.target, suggested_change="Clarify the edition.")
        current = self.save()
        page = list_prior_source_proposals(self.inbox, current, limit=1)
        latest, = page
        self.assertEqual((latest["proposal_id"], latest["comparison"]), (second, "same_passage"))
        self.save_from_new_job()
        self.assertEqual(self.save(), current)
        init_db(self.inbox)
        self.archive.rename(self.archive.with_suffix(".offline"))
        remaining = list_prior_source_proposals(self.inbox, current, before_sequence=latest["sequence"])
        earlier, = remaining
        self.assertEqual((earlier["proposal_id"], earlier["comparison"]), (first, "same_passage"))
        self.assertEqual(list_prior_source_proposals(self.inbox, current, before_sequence=earlier["sequence"]), [])
        self.assertEqual(list_prior_source_proposals(self.inbox, current, before_sequence=2**63 - 1), page + remaining)
        self.assertEqual(list_prior_source_proposals(self.inbox, first), [])
        self.assertEqual(list_prior_source_proposals(self.inbox, manual), [])

    def test_prior_source_lookup_validates_anchor_and_page(self):
        proposal = self.save()
        for invalid_id in ("proposal:unknown", "claim:wrong", None):
            with self.subTest(invalid_id=invalid_id), self.assertRaises(ValueError):
                list_prior_source_proposals(self.inbox, invalid_id)
        for options in (dict(limit=0), dict(limit=101), dict(limit=True), dict(before_sequence=False),
                        dict(before_sequence=0), dict(before_sequence=2**63), dict(before_sequence="2")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                list_prior_source_proposals(self.inbox, proposal, **options)

    def test_find_distinct_draft_claims_from_an_incoming_url(self):
        url = self.snapshot["url"]
        incoming = url + "?utm_campaign=new"
        self.assertEqual(list_source_claims(self.inbox, incoming), [])
        other_source = self.save_from_new_job(url=url + "?edition=2")
        save_proposal(self.inbox, self.archive, proposal_id="proposal:manual", job_id=self.job["job_id"],
                      revision_id=self.revision, claim_id="claim:transformer-encoder-decoder",
                      suggested_change="Review this draft separately.")
        first = self.save_from_new_job(url=url + "?utm_source=original")
        second_claim = "claim:attention-weighted-values"
        second = self.save(claim_id=second_claim)
        self.assertEqual(self.save(claim_id=second_claim), second)
        self.save_from_new_job(url=url + "?ref=other")

        first_row, = list_source_claims(self.inbox, incoming, limit=1)
        self.save_from_new_job()
        edition = load_preview()
        edition["revision_id"] = "revision:other-edition"
        with patch("knowledge.revisions.load_preview", return_value=edition):
            other_revision = archive_preview(self.archive)
        third = self.save(revision_id=other_revision)
        init_db(self.inbox)
        self.archive.rename(self.archive.with_suffix(".offline"))

        second_row, = list_source_claims(self.inbox, incoming, after_sequence=first_row["sequence"], limit=1)
        third_row, = list_source_claims(self.inbox, incoming, after_sequence=second_row["sequence"])
        rows = [first_row, second_row, third_row]
        self.assertEqual(list_source_claims(self.inbox, url), rows)
        self.assertEqual(list_source_claims(self.inbox, incoming, after_sequence=third_row["sequence"]), [])
        self.assertEqual([(r["revision_id"], r["claim_id"], r["proposal_id"]) for r in rows], [
            (self.revision, self.target, first), (self.revision, second_claim, second),
            (other_revision, self.target, third),
        ])
        edition_row, = list_source_claims(self.inbox, url + "?edition=2")
        self.assertEqual(edition_row["proposal_id"], other_source)
        saved = read_proposal(self.inbox, first_row["proposal_id"])
        self.assertEqual(saved["worker_evidence"]["source_url"], url + "?utm_source=original")
        anchor, = saved["base_claim"]["evidence"]
        self.assertEqual((anchor["section"], anchor["pdf_page"]), ("3.2.3", 5))
        self.assertEqual(list_source_claims(self.inbox, anchor["source"]["url"]), [])

    def test_source_claim_lookup_validates_url_and_page(self):
        for url in (None, "", [], "/relative", "file:///fixture", "https://user@example.invalid/",
                    "https://example.invalid:private/", "https://example.invalid/?utm_source=\ud800"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "^Expected a valid incoming HTTP"):
                list_source_claims(self.inbox, url)
        for options in (dict(limit=0), dict(limit=101), dict(limit=True), dict(after_sequence=False),
                        dict(after_sequence=-1), dict(after_sequence=2**63), dict(after_sequence="2")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                list_source_claims(self.inbox, self.snapshot["url"], **options)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            list_source_claims(self.archive, self.snapshot["url"])

    def test_tracking_variants_match_before_history_paging(self):
        base = self.snapshot["url"]
        urls = [
            base + "?utm_source=list&edition=2#section",
            base + "?edition=2&utm_medium=mail&utm_source=repeat#section",
            base + "?utm_source=list&edition=3#section",
            base + "?edition=2&ref=list#section",
            base + "?edition=2#section",
        ]
        proposals = [self.save_from_new_job(url=url) for url in urls]
        first, repeat, edition, referral, current = proposals
        init_db(self.inbox)
        self.archive.rename(self.archive.with_suffix(".offline"))

        latest, = list_prior_source_proposals(self.inbox, current, limit=1)
        older, = list_prior_source_proposals(self.inbox, current, before_sequence=latest["sequence"])
        self.assertEqual([row["proposal_id"] for row in (latest, older)], [repeat, first])
        self.assertEqual([row["comparison"] for row in (latest, older)], ["same_passage"] * 2)
        self.assertEqual(list_prior_source_proposals(self.inbox, current, before_sequence=older["sequence"]), [])
        for proposal, expected in ((first, "same_passage"), (repeat, "same_passage"),
                                   (edition, "different_url"), (referral, "different_url")):
            self.assertEqual(compare_incoming_evidence(self.inbox, proposal, current), expected)
            self.assertEqual(compare_incoming_evidence(self.inbox, current, proposal), expected)
        saved = [read_proposal(self.inbox, proposal) for proposal in proposals]
        self.assertEqual([record["worker_evidence"]["source_url"] for record in saved], urls)
        self.assertEqual(len({record["job_id"] for record in saved}), len(urls))

    def test_source_matching_preserves_opaque_url_components(self):
        cases = (
            ("", "?utm_id=1&utm_source=a&utm_medium=b&utm_campaign=c&utm_term=d&utm_content=e&gclid=f&fbclid=g", True),
            ("?v=%2B&v=+", "?utm_source=x&v=%2B&fbclid=y&v=+", True),
            ("?q=a;b#", "?q=a;b&utm_term=x#", True),
            ("?v=1&v=2", "?v=2&v=1", False),
            ("?v=%2B", "?v=+", False),
            ("?v", "?v=", False),
            ("", "?", False),
            ("", "?utm_version=2", False),
            ("", "?UTM_SOURCE=x", False),
            ("", "?utm%5Fsource=x", False),
            ("", "?utm_source=x;edition=2", False),
            ("#page=2", "?utm_source=x#page=3", False),
            ("", "#", False),
            ("/utm_source=x", "", False),
        )
        for index, (left, right, matches) in enumerate(cases):
            with self.subTest(left=left, right=right):
                base = f"{self.snapshot['url']}/{index}"
                first = self.save_from_new_job(url=base + left)
                second = self.save_from_new_job(url=base + right)
                self.assertEqual(compare_incoming_evidence(self.inbox, first, second),
                                 "same_passage" if matches else "different_url")
                history = list_prior_source_proposals(self.inbox, second)
                self.assertEqual([row["proposal_id"] for row in history], [first] if matches else [])

    def test_v10_receipts_recover_in_order_after_interrupted_upgrade(self):
        first = self.save()
        manual = save_proposal(self.inbox, self.archive, proposal_id="proposal:a", job_id=self.job["job_id"],
                               revision_id=self.revision, claim_id=self.target, suggested_change="Review the scope.")
        second = self.save_from_new_job()
        original = read_proposal(self.inbox, first)
        with job_transaction(self.inbox) as db:
            restore_v10_tables(db)
            db.execute("PRAGMA user_version = 10")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertEqual(self.save(), first)
        third = self.save_from_new_job()
        init_db(self.inbox)
        with job_transaction(self.inbox) as db:
            ids = db.execute("SELECT proposal_id FROM proposal_receipts ORDER BY sequence")
            self.assertEqual([row[0] for row in ids], [first, manual, second, third])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.archive.rename(self.archive.with_suffix(".offline"))
        matches = list_prior_source_proposals(self.inbox, third)
        self.assertEqual([row["proposal_id"] for row in matches], [second, first])
        self.assertEqual(read_proposal(self.inbox, first), original)

    def test_concurrent_replay_then_changed_evidence(self):
        barrier = Barrier(2)

        def save():
            barrier.wait(timeout=5)
            return self.save()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(save) for _ in range(2)]
            first, second = [future.result() for future in futures]
        self.assertEqual(first, second)
        original = read_proposal(self.inbox, first)
        self.snapshot["paragraphs"][0] += " New edition."
        with self.assertRaisesRegex(ValueError, "different suggestion"):
            self.save()
        self.assertEqual(read_proposal(self.inbox, first), original)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_unresolved_evidence_cannot_create_proposal(self):
        mutations = [
            (("source_url",), "https://example.org/other"),
            (("visibility",), "public"), (("review_status",), "approved"),
            (("digest", "entity_ids"), ["architecture:transformer"]), (("digest", "claim_ids"), "claim-1"),
            (("extraction", "claims", 0, "id"), "claim-2"),
            (("extraction", "claims", 0, "kind"), "hypothesis"),
            (("extraction", "claims", 0, "evidence", "start"), 1),
            (("extraction", "claims", 0, "evidence", "end"), 8),
            (("extraction", "claims", 0, "evidence", "paragraph"), True),
            (("extraction", "claims", 0, "evidence", "quote"), "absent"),
            (("extraction", "claims"), self.candidate["extraction"]["claims"] * 2),
        ]
        for path, value in mutations:
            with self.subTest(path=path):
                candidate = copy.deepcopy(self.candidate)
                field = candidate
                for part in path[:-1]:
                    field = field[part]
                field[path[-1]] = value
                self.store_result(candidate)
                with self.assertRaisesRegex(ValueError, "^Worker claim or source evidence could not be resolved$"):
                    self.save()
        self.store_result(self.candidate)
        for changes in [dict(revision_id="revision:missing"), dict(claim_id="claim:missing"),
                        dict(snapshot=self.snapshot | {"url": "https://example.org/other"}),
                        dict(snapshot=self.snapshot | {"url": self.snapshot["url"] + "?utm_source=other-job"}),
                        dict(snapshot=self.snapshot | {"paragraphs": ["", "甲乙🙂引用🙂引用"]})]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.save(**changes)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 0)

    def test_incomplete_malformed_and_missing_worker_results(self):
        for status, lease in [("queued", None), ("extracting", "fixture"), ("failed", None),
                              ("deferred", None), ("proposed", "fixture")]:
            self.store_result(self.candidate, status=status, lease=lease)
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "completed private worker"):
                self.save()
        self.store_result(self.candidate)
        for payload in ({"text": "fixture thought"}, {"url": "https://example.org/unrelated"}):
            with job_transaction(self.inbox) as db:
                db.execute("UPDATE jobs SET payload=?", (validate(payload),))
            with self.assertRaisesRegex(ValueError, "could not be resolved"):
                self.save()
        with job_transaction(self.inbox) as db:
            db.execute("UPDATE jobs SET payload=?", (validate({"url": self.snapshot["url"]}),))
        for result in [None, '{"private detail"', '{"status":"failed"}', '["private detail"]']:
            with job_transaction(self.inbox) as db:
                db.execute("UPDATE job_processing SET result=?", (result,))
            with self.assertRaises(ValueError) as raised:
                self.save()
            self.assertNotIn("private detail", str(raised.exception))
        with job_transaction(self.inbox) as db:
            db.execute("DROP TABLE job_processing")
        with self.assertRaisesRegex(ValueError, "no worker processing records"):
            self.save()
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 0)

    def deferred_job(self, text, **fields):
        _, job = queue_job(self.inbox, validate({"text": text, **fields}), None)
        job_id = job["job_id"]
        marker = json.dumps({"stage": "knowledge_synthesis", "status": "deferred_private_input"})
        with job_transaction(self.inbox) as db:
            db.execute("UPDATE jobs SET status='deferred' WHERE job_id=?", (job_id,))
            db.execute("INSERT INTO job_processing VALUES (?, 1, NULL, 0, ?)", (job_id, marker))
        return job_id

    def test_deferred_reflection_uses_the_original_text_only(self):
        text = "  合成问题\n" + "甲" * 4001 + "\n"
        job_id = self.deferred_job(text, note="Synthetic separate note")
        with job_transaction(self.inbox) as db:
            before = list(db.iterdump())
        self.assertEqual(read_deferred_reflection(self.inbox, job_id), {
            "job_id": job_id, "kind": "reflection", "original_text": text,
            "visibility": "private", "status": "deferred",
        })
        with job_transaction(self.inbox) as db:
            self.assertEqual(list(db.iterdump()), before)

    def test_reflection_links_scope_by_job_and_revision_and_replay_after_restart(self):
        job_id = self.deferred_job("注意力权重如何影响结果？")
        other_job = self.deferred_job("第二个合成问题")
        link = dict(job_id=job_id, revision_id=self.revision, concept_id="concept:attention",
                    rationale="  问题涉及值的加权和。", evidence_needed="还需要一组权重和计算结果。\n")
        self.assertEqual(list_reflection_links(self.inbox, job_id), [])
        barrier = Barrier(2)

        def record():
            barrier.wait(timeout=5)
            record_reflection_link(self.inbox, self.archive, **link)

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(record) for _ in range(2)]
            for attempt in attempts:
                attempt.result()
        first, = list_reflection_links(self.inbox, job_id)
        self.assertTrue(first["recorded_at"])
        self.assertEqual(first, link | {"visibility": "private", "recorded_at": first["recorded_at"]})
        edition = load_preview() | {"revision_id": "revision:another-edition"}
        with patch("knowledge.revisions.load_preview", return_value=edition):
            second_revision = archive_preview(self.archive)
        second = link | {"revision_id": second_revision, "evidence_needed": "请给出第二版的计算过程。"}
        record_reflection_link(self.inbox, self.archive, **second)
        self.archive.rename(self.archive.with_suffix(".offline"))
        init_db(self.inbox)
        record_reflection_link(self.inbox, self.archive, **link)
        for field in ("rationale", "evidence_needed"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "different annotation"):
                record_reflection_link(self.inbox, self.archive, **(link | {field: "Changed"}))
        other, reopened = list_reflection_links(self.inbox, job_id)
        self.assertEqual(reopened, first)
        self.assertEqual((other["revision_id"], other["evidence_needed"]), (second_revision, second["evidence_needed"]))
        self.assertEqual(list_reflection_links(self.inbox, other_job), [])

    def test_reflection_links_require_a_resolved_concept_and_both_reviewer_fields(self):
        job_id = self.deferred_job("一个合成问题")
        link = dict(job_id=job_id, revision_id=self.revision, concept_id="concept:attention",
                    rationale="Reviewer explanation", evidence_needed="Missing example")
        cases = [{"job_id": "missing"}, {"job_id": self.job["job_id"]}, {"revision_id": "revision:missing"},
                 {"concept_id": "concept:missing"}, {"concept_id": "architecture:transformer"},
                 {"rationale": " \n"}, {"evidence_needed": "　"}, {"evidence_needed": None}]
        for override in cases:
            with self.subTest(override=override), self.assertRaises(ValueError):
                record_reflection_link(self.inbox, self.archive, **(link | override))
        self.assertEqual(list_reflection_links(self.inbox, job_id), [])

    def test_interrupted_v11_reflection_link_upgrade_preserves_worker_and_proposal(self):
        job_id = self.deferred_job("合成的迁移测试")
        capture = read_deferred_reflection(self.inbox, job_id)
        proposal_id = self.save()
        proposal = read_proposal(self.inbox, proposal_id)
        with job_transaction(self.inbox) as db:
            restore_v11_tables(db)
            db.execute("PRAGMA user_version = 11")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 11)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        init_db(self.inbox)
        self.assertEqual(read_deferred_reflection(self.inbox, job_id), capture)
        self.assertEqual(read_proposal(self.inbox, proposal_id), proposal)
        self.assertEqual(list_reflection_links(self.inbox, job_id), [])
        record_reflection_link(self.inbox, self.archive, job_id=job_id, revision_id=self.revision,
                               concept_id="concept:attention", rationale="Synthetic reason", evidence_needed="Example")
        with job_transaction(self.inbox) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE reflection_concept_links SET visibility='public'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE reflection_concept_links SET job_id='missing'")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def linked_reflection(self, text):
        link = dict(job_id=self.deferred_job(text), revision_id=self.revision, concept_id="concept:attention")
        record_reflection_link(self.inbox, self.archive, **link, rationale="合成的关联说明。",
                               evidence_needed="缺少一组具体的计算。")
        return link

    def test_learning_action_replay_preserves_reader_completion_and_job_scope(self):
        link = self.linked_reflection("第一条合成问题")
        other = self.linked_reflection("第二条合成问题")
        action = dict(**link, action_id="action:experiment", action_kind="experiment",
                      instruction="  手算两组权重的结果。\n", rationale="用具体的数值检查猜想。")
        self.archive.rename(self.archive.with_suffix(".offline"))
        barrier = Barrier(2)

        def suggest():
            barrier.wait(timeout=5)
            return suggest_reflection_action(self.inbox, **action)

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(suggest) for _ in range(2)]
            self.assertEqual([attempt.result() for attempt in attempts], [action["action_id"]] * 2)
        first, = list_reflection_actions(self.inbox, link["job_id"])
        self.assertTrue(first["suggested_at"])
        self.assertEqual(first, action | {"suggested_at": first["suggested_at"], "completed_at": None,
                                          "visibility": "private"})
        followup = action | {"action_id": "action:read", "action_kind": "read", "instruction": "阅读草稿引用的段落。"}
        suggest_reflection_action(self.inbox, **followup)
        self.assertEqual(list_reflection_actions(self.inbox, other["job_id"]), [])
        suggest_reflection_action(self.inbox, **(followup | other | {"action_id": "action:other"}))
        for override in (other, {"instruction": "Different wording"}, {"rationale": "Different reason"},
                         {"action_kind": "compare"}):
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, "different suggestion"):
                suggest_reflection_action(self.inbox, **(action | override))
        record_reflection_action_completion(self.inbox, first["action_id"])
        completed, pending = list_reflection_actions(self.inbox, link["job_id"])
        self.assertTrue(completed["completed_at"])
        self.assertEqual(completed, first | {"completed_at": completed["completed_at"]})
        self.assertEqual((pending["action_id"], pending["completed_at"]), ("action:read", None))
        init_db(self.inbox)
        suggest_reflection_action(self.inbox, **action)
        record_reflection_action_completion(self.inbox, first["action_id"])
        self.assertEqual(list_reflection_actions(self.inbox, link["job_id"]), [completed, pending])
        separate, = list_reflection_actions(self.inbox, other["job_id"])
        self.assertEqual((separate["action_id"], separate["completed_at"]), ("action:other", None))

    def test_learning_action_requires_a_saved_link_and_a_specific_suggestion(self):
        link = self.linked_reflection("一个合成的问题")
        unlinked = self.deferred_job("另一个合成的问题")
        action = dict(**link, action_id="action:demo", action_kind="compare", instruction="Compare two examples.",
                      rationale="Check the missing calculation.")
        for override in ({"job_id": unlinked}, {"revision_id": "revision:other"}, {"concept_id": "concept:other"},
                         {"action_id": "claim:demo"}, {"action_kind": "tried"}, {"instruction": "  "},
                         {"rationale": None}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                suggest_reflection_action(self.inbox, **(action | override))
        with self.assertRaisesRegex(ValueError, "Unknown private learning action"):
            record_reflection_action_completion(self.inbox, action["action_id"])
        self.assertEqual(list_reflection_actions(self.inbox, link["job_id"]), [])
        self.assertEqual(list_reflection_actions(self.inbox, unlinked), [])

    def test_interrupted_v12_upgrade_preserves_the_reflection_link(self):
        link = self.linked_reflection("合成迁移问题")
        before = list_reflection_links(self.inbox, link["job_id"])
        with job_transaction(self.inbox) as db:
            restore_v13_tables(db)
            db.execute("DROP TABLE reflection_learning_actions")
            db.execute("PRAGMA user_version = 12")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 12)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        init_db(self.inbox)
        self.assertEqual(list_reflection_links(self.inbox, link["job_id"]), before)
        self.assertEqual(list_reflection_actions(self.inbox, link["job_id"]), [])
        suggest_reflection_action(self.inbox, **link, action_id="action:demo", action_kind="read",
                                  instruction="Read the cited section.", rationale="Locate the definition.")
        with job_transaction(self.inbox) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE reflection_learning_actions SET revision_id='revision:unlinked'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE reflection_learning_actions SET visibility='public'")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def experiment_for(self, text, action_id):
        link = self.linked_reflection(text)
        suggest_reflection_action(self.inbox, **link, action_id=action_id, action_kind="experiment",
                                  instruction="Calculate the weighted sums.", rationale="Compare the two results.")
        return link["job_id"]

    def test_revisit_pages_unfinished_actions_across_reflections_and_draft_revisions(self):
        first = self.linked_reflection("第一条合成问题")
        concept = first["concept_id"]
        other_concept = "concept:weighted-sum"
        edition = load_preview() | {"revision_id": "revision:worksheet-two"}
        claim = "claim:attention-weighted-values"
        edition["articles"][concept]["claim_ids"].remove(claim)
        edition["claims"][claim]["subject_id"] = other_concept
        edition["articles"][other_concept] = {
            "title": "Weighted sum", "claim_ids": [claim], "reading_prompt": "Which values get weights?",
        }
        with patch("knowledge.revisions.load_preview", return_value=edition):
            revision = archive_preview(self.archive)
        second = dict(job_id=self.deferred_job("第二条合成问题"), revision_id=revision, concept_id=concept)
        other = second | {"concept_id": other_concept}
        for link in (second, other):
            record_reflection_link(self.inbox, self.archive, **link, rationale="Compare the weights.",
                                   evidence_needed="Check a worked example.")
        for action_id, link in (("action:other", other), ("action:first", first),
                                ("action:done", first), ("action:second", second)):
            suggest_reflection_action(self.inbox, **link, action_id=action_id, action_kind="read",
                                      instruction="Read the cited passage.", rationale="Check the definition.")
        self.archive.rename(self.archive.with_suffix(".offline"))
        init_db(self.inbox)
        page_one, = list_unfinished_concept_actions(self.inbox, concept, limit=1)
        self.assertEqual((page_one["action_id"], page_one["job_id"], page_one["revision_id"]),
                         ("action:first", first["job_id"], self.revision))
        record_reflection_action_completion(self.inbox, "action:done")
        record_reflection_action_completion(self.inbox, "action:first")
        page_two, = list_unfinished_concept_actions(self.inbox, concept, after_sequence=page_one["sequence"], limit=1)
        self.assertEqual((page_two["action_id"], page_two["job_id"], page_two["revision_id"], page_two["latest_attempt"]),
                         ("action:second", second["job_id"], revision, None))
        self.assertEqual(list_unfinished_concept_actions(self.inbox, concept), [page_two])
        self.assertEqual(list_unfinished_concept_actions(self.inbox, concept, after_sequence=page_two["sequence"]), [])
        other_row, = list_unfinished_concept_actions(self.inbox, other_concept)
        self.assertEqual((other_row["action_id"], other_row["concept_id"]), ("action:other", other_concept))

    def test_revisit_uses_latest_report_receipt_and_preserves_inbox(self):
        concept = "concept:attention"
        action = "action:calculate"
        other = "action:compare-weights"
        job_id = self.experiment_for("合成计算问题", action)
        self.experiment_for("另一个合成问题", other)
        first = dict(action_id=action, attempt_id="attempt:recent-date", attempted_on="2026-12-22",
                     outcome="succeeded", observations="Both sums matched.", tested_version="v2")
        backfill = dict(action_id=action, attempt_id="attempt:earlier-date", attempted_on="2026-12-20",
                        outcome="failed", observations="  缺少一个值。\n🧮", tested_version=None)
        for report in (first, backfill, first, first | {"action_id": other, "attempt_id": "attempt:separate"}):
            record_experiment_attempt(self.inbox, **report)
        init_db(self.inbox)
        with job_transaction(self.inbox) as db:
            before = list(db.iterdump())
        saved, separate = list_unfinished_concept_actions(self.inbox, concept)
        latest = list_experiment_attempts(self.inbox, action)[-1]
        self.assertEqual(saved["latest_attempt"], {k: v for k, v in latest.items() if k not in ("action_id", "visibility")})
        self.assertEqual(saved["latest_attempt"]["attempt_id"], backfill["attempt_id"])
        self.assertEqual(separate["latest_attempt"]["attempt_id"], "attempt:separate")
        self.assertEqual((saved["job_id"], saved["visibility"]), (job_id, "private"))
        self.assertEqual(list_unfinished_concept_actions(self.inbox, concept), [saved, separate])
        with job_transaction(self.inbox) as db:
            self.assertEqual(list(db.iterdump()), before)

    def test_revisit_validates_concept_and_page(self):
        self.assertEqual(list_unfinished_concept_actions(self.inbox, "concept:unknown"), [])
        for concept in ("architecture:transformer", "", None):
            with self.subTest(concept=concept), self.assertRaises(ValueError):
                list_unfinished_concept_actions(self.inbox, concept)
        for page in ({"limit": 0}, {"limit": 101}, {"limit": True}, {"after_sequence": False},
                     {"after_sequence": -1}, {"after_sequence": 2**63}):
            with self.subTest(page=page), self.assertRaises(ValueError):
                list_unfinished_concept_actions(self.inbox, "concept:attention", **page)

    def test_attempt_history_replays_by_id_and_stays_with_its_experiment(self):
        action = "action:weighted-sums"
        other = "action:other-experiment"
        job_id = self.experiment_for("第一条合成问题", action)
        self.experiment_for("第二条合成问题", other)
        self.archive.rename(self.archive.with_suffix(".offline"))
        failed = dict(action_id=action, attempt_id="attempt:first", attempted_on="2026-12-20",
                      outcome="failed", observations="  遗漏了第二个值。\n无法完成计算。🧮\n", tested_version="worksheet 1")
        barrier = Barrier(2)

        def submit():
            barrier.wait(timeout=5)
            return record_experiment_attempt(self.inbox, **failed)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(submit) for _ in range(2)]
            self.assertEqual([f.result() for f in futures], [failed["attempt_id"]] * 2)
        first, = list_experiment_attempts(self.inbox, action)
        self.assertTrue(first["recorded_at"])
        self.assertEqual(first, failed | {"visibility": "private", "recorded_at": first["recorded_at"]})
        succeeded = failed | {"attempt_id": "attempt:second", "outcome": "succeeded",
                              "observations": "补齐第二个值后，两次加权和相等。", "tested_version": None}
        record_experiment_attempt(self.inbox, **succeeded)
        for changed in ({"action_id": other}, {"attempted_on": "2026-12-21"}, {"outcome": "inconclusive"},
                        {"observations": "Different observation."}, {"tested_version": None}):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "different report"):
                record_experiment_attempt(self.inbox, **(failed | changed))
        self.assertEqual(list_experiment_attempts(self.inbox, other), [])
        self.assertIsNone(list_reflection_actions(self.inbox, job_id)[0]["completed_at"])
        record_reflection_action_completion(self.inbox, action)
        history = list_experiment_attempts(self.inbox, action)
        self.assertEqual([row["outcome"] for row in history], ["failed", "succeeded"])
        self.assertEqual(history[0], first)
        self.assertEqual(history[1], succeeded | {"visibility": "private", "recorded_at": history[1]["recorded_at"]})
        init_db(self.inbox)
        for report in (succeeded, failed):
            self.assertEqual(record_experiment_attempt(self.inbox, **report), report["attempt_id"])
        self.assertEqual(list_experiment_attempts(self.inbox, action), history)

    def test_attempt_requires_an_experiment_date_outcome_and_observations(self):
        link = self.linked_reflection("合成问题")
        for kind in ("read", "experiment"):
            suggest_reflection_action(self.inbox, **link, action_id="action:" + kind, action_kind=kind,
                                      instruction="Use the worksheet.", rationale="Check a calculation.")
        report = dict(attempt_id="attempt:one", action_id="action:experiment", attempted_on="2024-02-29",
                      outcome="inconclusive", observations="The comparison needs another example.")
        for override in ({"action_id": "action:missing"}, {"action_id": "action:read"}, {"attempt_id": "action:x"},
                         {"attempted_on": "2025-02-29"}, {"attempted_on": "20240229"}, {"attempted_on": None},
                         {"observations": "  "}, {"observations": None}, {"outcome": "completed"},
                         {"tested_version": "  "}, {"tested_version": 1}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                record_experiment_attempt(self.inbox, **(report | override))
        for action in ("action:read", "action:missing"):
            with self.assertRaisesRegex(ValueError, "experiment action"):
                list_experiment_attempts(self.inbox, action)
        self.assertEqual(list_experiment_attempts(self.inbox, "action:experiment"), [])
        record_experiment_attempt(self.inbox, **report)
        self.assertIsNone(list_experiment_attempts(self.inbox, "action:experiment")[0]["tested_version"])
        with job_transaction(self.inbox) as db:
            for change in ("visibility='public'", "action_id='action:read'", "outcome='verified'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"UPDATE experiment_attempts SET {change}")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE reflection_learning_actions SET action_kind='read' WHERE action_id='action:experiment'")

    def test_interrupted_v13_upgrade_preserves_completed_action_without_inventing_attempts(self):
        action = "action:legacy"
        job_id = self.experiment_for("合成迁移问题", action)
        record_reflection_action_completion(self.inbox, action)
        before = list_reflection_actions(self.inbox, job_id)
        self.assertTrue(before[0]["completed_at"])
        with job_transaction(self.inbox) as db:
            restore_v13_tables(db)
            db.execute("PRAGMA user_version = 13")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 13)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        init_db(self.inbox)
        self.assertEqual(list_reflection_actions(self.inbox, job_id), before)
        self.assertEqual(list_experiment_attempts(self.inbox, action), [])
        record_experiment_attempt(self.inbox, action_id=action, attempt_id="attempt:late", attempted_on="2026-12-20",
                                  outcome="inconclusive", observations="The original notes give only one result.")
        self.assertEqual(list_reflection_actions(self.inbox, job_id), before)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reflection_requires_a_deferred_text_job_and_finished_synthesis_marker(self):
        job_id = self.job["job_id"]
        capture = validate({"text": "合成测试"})
        marker = json.dumps({"status": "deferred_private_input", "stage": "knowledge_synthesis"})
        cases = [
            ("URL with note", validate({"url": self.snapshot["url"], "note": "测试"}), "deferred", None, marker),
            ("missing text", '{"note":"测试"}', "deferred", None, marker),
            ("duplicate text", '{"text":"甲","text":"乙"}', "deferred", None, marker),
            ("still queued", capture, "queued", None, marker),
            ("lease", capture, "deferred", "fixture-lease", marker),
            ("missing result", capture, "deferred", None, None),
            ("wrong stage", capture, "deferred", None, marker.replace("knowledge_synthesis", "source_extraction")),
            ("wrong result", capture, "deferred", None, '{"status":"proposed"}'),
            ("invalid JSON", capture, "deferred", None, "合成测试"),
        ]
        for label, payload, status, lease, result in cases:
            with self.subTest(label=label):
                with job_transaction(self.inbox) as db:
                    db.execute("UPDATE jobs SET payload=?, status=? WHERE job_id=?", (payload, status, job_id))
                    db.execute("UPDATE job_processing SET lease_token=?, result=? WHERE job_id=?",
                               (lease, result, job_id))
                with self.assertRaisesRegex(ValueError, "^A deferred private reflection is required$"):
                    read_deferred_reflection(self.inbox, job_id)
                with self.assertRaisesRegex(ValueError, "^A deferred private reflection is required$"):
                    record_reflection_link(self.inbox, self.archive, job_id=job_id, revision_id=self.revision,
                                           concept_id="concept:attention", rationale="Reason", evidence_needed="Example")

    def test_v2_manual_proposal_survives_failed_upgrade_and_retry(self):
        manual = save_proposal(self.inbox, self.archive, proposal_id="proposal:manual", job_id=self.job["job_id"],
                               revision_id=self.revision, claim_id=self.target, suggested_change="Synthetic edit.")
        before = read_proposal(self.inbox, manual)
        with job_transaction(self.inbox) as db:
            remove_decision_schema(db)
            db.execute("DROP TABLE proposal_evidence_assessments")
            db.execute("DROP TABLE proposal_revisions")
            db.execute("DROP TABLE proposal_correction_requests")
            db.execute("ALTER TABLE proposals DROP COLUMN worker_evidence")
            db.execute("PRAGMA user_version = 2")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertEqual(read_proposal(self.inbox, manual), before)
        self.assertNotEqual(self.save(), manual)

    def test_v3_worker_evidence_survives_interrupted_correction_history_upgrade(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        with job_transaction(self.inbox) as db:
            remove_decision_schema(db)
            db.execute("DROP TABLE proposal_evidence_assessments")
            db.execute("DROP TABLE proposal_revisions")
            db.execute("DROP TABLE proposal_correction_requests")
            db.execute("PRAGMA user_version = 3")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertEqual(read_correction_requests(self.inbox, proposal), [])
        request = dict(proposal_id=proposal, request_id="correction:worker", feedback="Clarify the cited edition.")
        record_correction_request(self.inbox, **request)
        init_db(self.inbox)
        self.assertEqual(self.save(), proposal)
        self.assertEqual(read_proposal(self.inbox, proposal), original)
        entry, = read_correction_requests(self.inbox, proposal)
        self.assertEqual({k: entry[k] for k in request}, request)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v4_upgrade_preserves_request_and_both_evidence_traces(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:scope",
                                            feedback="Qualify the source attribution.")
        history = read_correction_requests(self.inbox, proposal)
        with job_transaction(self.inbox) as db:
            remove_decision_schema(db)
            db.execute("DROP TABLE proposal_evidence_assessments")
            db.execute("ALTER TABLE proposal_correction_requests DROP COLUMN target_revision_id")
            db.execute("DROP TABLE proposal_revisions")
            db.execute("PRAGMA user_version = 4")
            v4 = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 4)
            self.assertEqual(list(db.iterdump()), v4)
        init_db(self.inbox)
        revision = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:attribution",
                                          suggested_change="Attribute the synthetic statement to the worksheet.")
        init_db(self.inbox)
        saved, = read_proposal_revisions(self.inbox, request)
        self.assertEqual(saved["revision_id"], revision)
        self.assertEqual(read_proposal(self.inbox, saved["proposal_id"]), original)
        self.assertEqual(read_correction_requests(self.inbox, proposal), history)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v5_upgrade_and_retry_bind_feedback_to_an_existing_revision(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        root = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:root",
                                         feedback="Check the source.")
        edit = save_proposal_revision(self.inbox, request_id=root, revision_id="edit:existing",
                                      suggested_change="Synthetic replacement.")
        history = read_correction_requests(self.inbox, proposal)
        revisions = read_proposal_revisions(self.inbox, root)
        with job_transaction(self.inbox) as db:
            remove_decision_schema(db)
            db.execute("DROP TABLE proposal_evidence_assessments")
            db.execute("ALTER TABLE proposal_correction_requests DROP COLUMN target_revision_id")
            db.execute("PRAGMA user_version = 5")
            v5 = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
            self.assertEqual(list(db.iterdump()), v5)
        init_db(self.inbox)
        self.assertEqual(read_correction_requests(self.inbox, proposal), history)
        self.assertEqual(read_correction_requests(self.inbox, proposal, target_revision_id=edit), [])
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:followup",
                                            target_revision_id=edit, feedback="Clarify the attribution.")
        init_db(self.inbox)
        entry, = read_correction_requests(self.inbox, proposal, target_revision_id=edit)
        self.assertEqual((entry["request_id"], entry["target_revision_id"]), (request, edit))
        self.assertEqual(read_proposal_revisions(self.inbox, root), revisions)
        self.assertEqual(read_proposal(self.inbox, proposal), original)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v6_upgrade_preserves_review_and_resolves_incoming_citation(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:scope",
                                            feedback="Check scope.")
        edit = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:worksheet",
                                      suggested_change="Attribute the claim to the synthetic worksheet.")
        record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:locator",
                                  target_revision_id=edit, feedback="Check the quoted passage.")
        feedback = read_correction_requests(self.inbox, proposal)
        candidates = read_proposal_revisions(self.inbox, request)
        with job_transaction(self.inbox) as db:
            remove_decision_schema(db)
            db.execute("DROP TABLE proposal_evidence_assessments")
            db.execute("PRAGMA user_version = 6")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertEqual(read_evidence_assessments(self.inbox, edit), [])
        review = dict(assessment_id="assessment:quote", revision_id=edit, citation="incoming",
                      finding="insufficient", rationale="The quoted passage alone does not establish the claim.")
        record_evidence_assessment(self.inbox, **review)
        with self.assertRaisesRegex(ValueError, "already identifies"):
            record_evidence_assessment(self.inbox, **(review | {"citation": "base:1"}))
        init_db(self.inbox)
        record_evidence_assessment(self.inbox, **review)
        result, = read_evidence_assessments(self.inbox, edit)
        self.assertEqual({k: result[k] for k in review}, review)
        self.assertEqual(result["evidence"], original["worker_evidence"])
        self.assertEqual(result["reviewed_wording"], candidates[0]["suggested_change"])
        self.assertEqual(result["proposal_id"], proposal)
        self.assertEqual(read_proposal(self.inbox, proposal), original)
        self.assertEqual(read_proposal_revisions(self.inbox, request), candidates)
        self.assertEqual(read_correction_requests(self.inbox, proposal), feedback)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def assessed_edit(self, proposal, wording):
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:edition",
                                            feedback="Check the worksheet against the original paper.")
        edit = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:worksheet",
                                      suggested_change=wording)
        for citation, finding in (("base:1", "insufficient"), ("incoming", "supports")):
            record_evidence_assessment(self.inbox, revision_id=edit, assessment_id="assessment:" + finding,
                                       citation=citation, finding=finding, rationale="Synthetic finding.")
        return edit

    def test_v7_decision_upgrade_reopens_reviewed_wording_and_both_citations(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        wording = "Attribute the statement to the synthetic worksheet."
        edit = self.assessed_edit(proposal, wording)
        assessments = read_evidence_assessments(self.inbox, edit)
        with job_transaction(self.inbox) as db:
            remove_decision_schema(db)
            db.execute("PRAGMA user_version = 7")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 7)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertIsNone(read_revision_decision(self.inbox, edit))
        self.assertEqual(read_evidence_assessments(self.inbox, edit), assessments)
        self.archive.rename(self.archive.with_suffix(".offline"))
        decision = dict(revision_id=edit, last_assessment_id="assessment:supports", outcome="rejected",
                        rationale="Keep this synthetic observation separate from the historical claim.")
        record_revision_decision(self.inbox, **decision)
        init_db(self.inbox)
        saved = read_revision_decision(self.inbox, edit)
        self.assertEqual({k: saved[k] for k in decision}, decision)
        self.assertEqual(saved["assessments"], assessments)
        base, incoming = saved["assessments"]
        self.assertEqual(base["evidence"], original["base_claim"]["evidence"][0])
        self.assertEqual(incoming["evidence"], original["worker_evidence"])
        self.assertEqual((base["reviewed_wording"], incoming["reviewed_wording"]), (wording, wording))
        self.assertEqual(read_proposal(self.inbox, proposal), original)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v8_upgrade_preserves_decision_and_evidence_across_withdrawal(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        edit = self.assessed_edit(proposal, "Identify the edition used in this synthetic worksheet.")
        record_revision_decision(self.inbox, revision_id=edit, last_assessment_id="assessment:supports",
                                 outcome="rejected", rationale="Check the source edition first.")
        decision = read_revision_decision(self.inbox, edit)
        with job_transaction(self.inbox) as db:
            restore_v10_tables(db)
            db.execute("DROP TABLE proposal_comparisons")
            db.execute("DROP TABLE proposal_decision_withdrawals")
            db.execute("PRAGMA user_version = 8")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertEqual(read_revision_decision(self.inbox, edit), decision)
        self.archive.rename(self.archive.with_suffix(".offline"))
        reason = "Reopen this edition for review."
        withdraw_revision_decision(self.inbox, revision_id=edit, rationale=reason)
        init_db(self.inbox)
        self.assertIsNone(read_revision_decision(self.inbox, edit))
        audit = read_revision_decision(self.inbox, edit, include_withdrawn=True)
        self.assertEqual(audit.pop("withdrawal")["rationale"], reason)
        self.assertEqual(audit, decision)
        base, incoming = audit["assessments"]
        self.assertEqual(base["evidence"], original["base_claim"]["evidence"][0])
        self.assertEqual(incoming["evidence"], original["worker_evidence"])
        self.assertEqual(read_proposal(self.inbox, proposal), original)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_populated_v9_upgrade_retries_with_comparison_evidence_and_review_history(self):
        worker = self.save()
        manual = save_proposal(self.inbox, self.archive, proposal_id="proposal:manual", job_id=self.job["job_id"],
                               revision_id=self.revision, claim_id=self.target, suggested_change="Specify the edition.")
        edit = self.assessed_edit(worker, "Attribute the statement.")
        record_revision_decision(self.inbox, revision_id=edit, last_assessment_id="assessment:supports",
                                 outcome="rejected", rationale="Check the wording.")
        withdraw_revision_decision(self.inbox, revision_id=edit, rationale="Recheck the same source.")
        audit = read_revision_decision(self.inbox, edit, include_withdrawn=True)
        originals = [read_proposal(self.inbox, pid) for pid in (worker, manual)]
        self.archive.rename(self.archive.with_suffix(".offline"))
        with job_transaction(self.inbox) as db:
            restore_v10_tables(db)
            db.execute("DROP TABLE proposal_comparisons")
            db.execute("PRAGMA user_version = 9")
            layout = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.inbox) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 9)
            self.assertEqual(list(db.iterdump()), layout)
        init_db(self.inbox)
        self.assertEqual(read_proposal_comparisons(self.inbox, worker, manual), [])
        record_proposal_comparison(self.inbox, comparison_id="comparison:edition", first_proposal_id=worker,
                                   second_proposal_id=manual, finding="conflict", rationale="Review the scope.")
        init_db(self.inbox)
        entry, = read_proposal_comparisons(self.inbox, manual, worker)
        self.assertEqual([read_proposal(self.inbox, entry[key]) for key in ("first_proposal_id", "second_proposal_id")],
                         originals)
        self.assertEqual(read_revision_decision(self.inbox, edit, include_withdrawn=True), audit)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
