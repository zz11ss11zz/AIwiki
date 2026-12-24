import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock, patch

from api.proposals import (
    compare_incoming_evidence, compare_incoming_evidence_details, list_claim_conflicts, list_prior_source_proposals,
    list_review_queue, read_correction_requests, read_evidence_assessments, read_proposal, read_proposal_comparisons,
    read_proposal_revisions, read_revision_decision, record_correction_request, record_evidence_assessment,
    record_proposal_comparison, record_revision_decision,
    save_proposal, save_proposal_revision, withdraw_revision_decision,
)
from api.server import Handler, init_db, job_transaction, queue_job, validate
from knowledge.preview import load_preview
from knowledge.revisions import archive_preview, read_article, read_claim_evidence, read_revision


class PrivateProposalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.inbox = Path(tmp.name) / "inbox.sqlite3"
        self.archive = Path(tmp.name) / "archive.sqlite3"
        init_db(self.inbox)
        self.revision = archive_preview(self.archive)
        _, self.job = queue_job(self.inbox, validate({"text": "synthetic capture"}), None)
        self.claim = "claim:attention-in-transformer"
        self.proposal = "proposal:synthetic-edit"
        self.change = "合成建议：请注明这是原论文的描述。"

    def save(self, **overrides):
        args = dict(proposal_id=self.proposal, job_id=self.job["job_id"], claim_id=self.claim,
                    revision_id=self.revision, suggested_change=self.change)
        return save_proposal(self.inbox, self.archive, **(args | overrides))

    def test_reopen_with_pinned_evidence_and_distinct_suggestion(self):
        trace = read_claim_evidence(self.archive, self.revision, self.claim)
        self.assertEqual(self.save(), self.proposal)
        self.archive.rename(self.archive.with_suffix(".offline"))
        record = read_proposal(self.inbox, self.proposal)
        self.assertEqual(record, dict(proposal_id=self.proposal, job_id=self.job["job_id"],
                                      base_claim=trace, suggested_change=self.change,
                                      review_status="needs_review", visibility="private"))
        anchor = record["base_claim"]["evidence"][0]
        self.assertEqual((anchor["source_id"], anchor["section"], anchor["pdf_page"]),
                         ("source:vaswani-nips-2017", "3.2.3", 5))

    def test_concurrent_retries_and_conflicting_ids(self):
        barrier = Barrier(2)

        def save():
            barrier.wait(timeout=5)
            return self.save()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(save) for _ in range(2)]
            self.assertEqual([task.result() for task in tasks], [self.proposal] * 2)
        original = read_proposal(self.inbox, self.proposal)
        for change in (dict(suggested_change="different"), dict(claim_id="claim:attention-weighted-values"),
                       dict(job_id="another-job")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "different suggestion"):
                self.save(**change)
        self.assertEqual(read_proposal(self.inbox, self.proposal), original)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 1)

    def test_same_claim_id_can_target_distinct_archived_editions(self):
        self.save()
        edition = load_preview()
        edition["revision_id"] = "revision:synthetic-later"
        edition["claims"][self.claim]["evidence"][0]["pdf_page"] = 9
        with patch("knowledge.revisions.load_preview", return_value=edition):
            later = archive_preview(self.archive)
        with self.assertRaisesRegex(ValueError, "different suggestion"):
            self.save(revision_id=later)
        second = self.save(proposal_id="proposal:later", revision_id=later)
        for proposal, revision, page in ((self.proposal, self.revision, 5), (second, later, 9)):
            trace = read_proposal(self.inbox, proposal)["base_claim"]
            self.assertEqual((trace["revision_id"], trace["evidence"][0]["pdf_page"]), (revision, page))

    def test_invalid_targets_do_not_create_proposals(self):
        for change in (dict(revision_id="revision:absent"), dict(claim_id="claim:absent"),
                       dict(suggested_change=" "), dict(proposal_id="claim:wrong")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.save(**change)
        with self.assertRaises(sqlite3.IntegrityError):
            self.save(job_id="absent")
        with self.assertRaisesRegex(ValueError, "Unknown private proposal"):
            read_proposal(self.inbox, self.proposal)
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 0)

    def test_review_queue_pages_whole_proposals_in_id_order(self):
        self.assertEqual(list_review_queue(self.inbox), [])
        last = self.save(proposal_id="proposal:z")
        first = self.save(proposal_id="proposal:a")
        middle = self.save(proposal_id="proposal:m")
        request = record_correction_request(self.inbox, proposal_id=first, request_id="correction:first",
                                            feedback="Clarify the edition.")
        for edit in ("edit:z", "edit:a"):
            save_proposal_revision(self.inbox, request_id=request, revision_id=edit, suggested_change="Candidate.")
        record_correction_request(self.inbox, proposal_id=middle, request_id="correction:open", feedback="Check scope.")
        page = list_review_queue(self.inbox, limit=1)
        self.assertEqual(page, [{"proposal_id": first, "edits": [
            {"request_id": request, "revision_id": "edit:z", "decision_state": "pending"},
            {"request_id": request, "revision_id": "edit:a", "decision_state": "pending"},
        ]}])
        rest = list_review_queue(self.inbox, after=page[-1]["proposal_id"], limit=2)
        self.assertEqual(rest, [{"proposal_id": middle, "edits": []}, {"proposal_id": last, "edits": []}])
        self.assertEqual(list_review_queue(self.inbox), page + rest)
        self.assertEqual(list_review_queue(self.inbox, after=last), [])
        for options in (dict(limit=0), dict(limit=101), dict(limit=True), dict(limit=1.5), dict(after="edit:z")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                list_review_queue(self.inbox, **options)

    def test_review_queue_filters_the_archived_target_before_paging(self):
        target = dict(revision_id=self.revision, claim_id=self.claim)
        other_edition = load_preview()
        other_edition["revision_id"] = "revision:other-edition"
        with patch("knowledge.revisions.load_preview", return_value=other_edition):
            other_revision = archive_preview(self.archive)
        self.save(proposal_id="proposal:a", revision_id=other_revision)
        first = self.save(proposal_id="proposal:b")
        self.save(proposal_id="proposal:c", claim_id="claim:attention-weighted-values")
        last = self.save(proposal_id="proposal:d")
        self.archive.rename(self.archive.with_suffix(".offline"))

        expected = [{"proposal_id": first, "edits": []}, {"proposal_id": last, "edits": []}]
        self.assertEqual(list_review_queue(self.inbox, **target), expected)
        self.assertEqual(list_review_queue(self.inbox, **target, limit=1), expected[:1])
        self.assertEqual(list_review_queue(self.inbox, **target, limit=1, after=first), expected[1:])
        self.assertEqual(list_review_queue(self.inbox, **target, after=last), [])
        self.assertEqual(list_review_queue(self.inbox, revision_id=other_revision,
                                           claim_id="claim:attention-weighted-values"), [])

    def test_review_queue_rejects_incomplete_or_mistyped_targets(self):
        self.save()
        for options in (dict(revision_id=self.revision), dict(claim_id=self.claim),
                        dict(revision_id="edit:other", claim_id=self.claim),
                        dict(revision_id=self.revision, claim_id="concept:attention")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                list_review_queue(self.inbox, **options)

    def test_comparison_requires_distinct_proposals_for_one_archived_target(self):
        first = self.save()
        second = self.save(proposal_id="proposal:second")
        other_claim = self.save(proposal_id="proposal:other-claim", claim_id="claim:attention-weighted-values")
        edition = load_preview()
        edition["revision_id"] = "revision:later"
        with patch("knowledge.revisions.load_preview", return_value=edition):
            later = archive_preview(self.archive)
        other_edition = self.save(proposal_id="proposal:other-edition", revision_id=later)
        review = dict(comparison_id="comparison:scope", first_proposal_id=first, second_proposal_id=second,
                      finding="conflict", rationale="The suggestions give different scopes.")
        for target in (first, "proposal:missing", other_claim, other_edition, "edit:candidate"):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    record_proposal_comparison(self.inbox, **(review | {"second_proposal_id": target}))
                with self.assertRaises(ValueError):
                    read_proposal_comparisons(self.inbox, first, target)
                with self.assertRaises(ValueError):
                    compare_incoming_evidence(self.inbox, first, target)
                with self.assertRaises(ValueError):
                    compare_incoming_evidence_details(self.inbox, first, target)
        for change in (dict(finding="approved"), dict(rationale="  "), dict(comparison_id="assessment:wrong")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                record_proposal_comparison(self.inbox, **(review | change))
        with job_transaction(self.inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposal_comparisons").fetchone()[0], 0)

    def test_comparison_replay_and_history_preserve_the_reviewers_order(self):
        first = self.save()
        second = self.save(proposal_id="proposal:second")
        third = self.save(proposal_id="proposal:third")
        review = dict(comparison_id="comparison:z", first_proposal_id=first, second_proposal_id=second,
                      finding="conflict", rationale="  第一个建议限定了版本。\n第二个没有。  ")
        barrier = Barrier(2)

        def record():
            barrier.wait(timeout=5)
            return record_proposal_comparison(self.inbox, **review)

        with ThreadPoolExecutor(max_workers=2) as pool:
            retries = [pool.submit(record) for _ in range(2)]
            self.assertEqual([f.result() for f in retries], [review["comparison_id"]] * 2)
        original, = read_proposal_comparisons(self.inbox, second, first)
        self.assertTrue(original["recorded_at"])
        self.assertEqual(original, review | {"recorded_at": original["recorded_at"]})
        reversed_pair = dict(first_proposal_id=second, second_proposal_id=first)
        for change in (reversed_pair, dict(second_proposal_id=third), dict(finding="agree"),
                       dict(rationale=review["rationale"].strip())):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "different review"):
                record_proposal_comparison(self.inbox, **(review | change))
        record_proposal_comparison(self.inbox, **(review | dict(comparison_id="comparison:other",
                                                                second_proposal_id=third)))
        later = review | reversed_pair | dict(comparison_id="comparison:a", finding="agree",
                                              rationale="Both suggestions identify the same source.")
        record_proposal_comparison(self.inbox, **later)
        init_db(self.inbox)
        record_proposal_comparison(self.inbox, **review)
        history = read_proposal_comparisons(self.inbox, first, second)
        self.assertEqual(history, read_proposal_comparisons(self.inbox, second, first))
        earlier, newer = history
        self.assertEqual(earlier, original)
        self.assertEqual(newer, later | {"recorded_at": newer["recorded_at"]})
        self.assertEqual(read_proposal_comparisons(self.inbox, second, third), [])

    def test_claim_conflicts_page_recorded_findings_across_pairs(self):
        target = dict(revision_id=self.revision, claim_id=self.claim)
        edition = load_preview()
        edition["revision_id"] = "revision:later"
        with patch("knowledge.revisions.load_preview", return_value=edition):
            later = archive_preview(self.archive)

        def compare(label, first, second, finding="conflict"):
            return record_proposal_comparison(
                self.inbox, comparison_id="comparison:" + label, first_proposal_id=first,
                second_proposal_id=second, finding=finding, rationale="Synthetic review " + label)

        for label, different_target in (("edition", dict(revision_id=later)),
                                        ("claim", dict(claim_id="claim:attention-weighted-values"))):
            first = self.save(proposal_id=f"proposal:{label}-one", **different_target)
            second = self.save(proposal_id=f"proposal:{label}-two", **different_target)
            compare(label, first, second)
        self.assertEqual(list_claim_conflicts(self.inbox, **target), [])

        one, two, three = (self.save(proposal_id="proposal:" + label) for label in ("one", "two", "three"))
        first_id = compare("z", two, one)
        compare("agreement", one, two, finding="agree")
        second_id = compare("b", three, two)
        init_db(self.inbox)
        first_page = list_claim_conflicts(self.inbox, **target, limit=1)
        first, = first_page
        self.assertEqual((first["comparison_id"], first["first_proposal_id"], first["second_proposal_id"]),
                         (first_id, two, one))
        expected = read_proposal_comparisons(self.inbox, one, two)[0]
        self.assertEqual(first, expected | {"sequence": first["sequence"]})

        third_id = compare("a", one, two)
        rest = list_claim_conflicts(self.inbox, **target, after_sequence=first["sequence"], limit=2)
        self.assertEqual([row["comparison_id"] for row in rest], [second_id, third_id])
        self.assertEqual(list_claim_conflicts(self.inbox, **target), first_page + rest)
        self.assertEqual(list_claim_conflicts(self.inbox, **target, after_sequence=rest[-1]["sequence"]), [])

    def test_claim_conflicts_validates_target_and_page(self):
        target = dict(revision_id=self.revision, claim_id=self.claim)
        for change in (dict(revision_id="edit:wrong"), dict(claim_id="concept:wrong"),
                       dict(after_sequence=-1), dict(after_sequence=True), dict(after_sequence=2**63),
                       dict(after_sequence="comparison:first"), dict(limit=0), dict(limit=101), dict(limit=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                list_claim_conflicts(self.inbox, **(target | change))
        self.assertEqual(list_claim_conflicts(self.inbox, revision_id="revision:absent", claim_id=self.claim), [])

    def test_review_queue_resolves_decisions_across_requests_after_restart(self):
        proposal = self.save()
        first = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:first",
                                          feedback="Check the edition.")
        save_proposal_revision(self.inbox, request_id=first, revision_id="edit:z", suggested_change="First candidate.")
        followup = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:next",
                                             target_revision_id="edit:z", feedback="Check the scope.")
        for request, edit in ((followup, "edit:b"), (first, "edit:a"), (first, "edit:c")):
            save_proposal_revision(self.inbox, request_id=request, revision_id=edit, suggested_change="Candidate.")
        for edit, outcome in (("edit:z", "rejected"), ("edit:b", "approved"), ("edit:a", "approved")):
            assessment = record_evidence_assessment(
                self.inbox, revision_id=edit, assessment_id=edit.replace("edit:", "assessment:"), citation="base:1",
                finding="insufficient", rationale="Synthetic assessment.")
            record_revision_decision(self.inbox, revision_id=edit, last_assessment_id=assessment, outcome=outcome,
                                     rationale="Synthetic editorial decision.")
        withdraw_revision_decision(self.inbox, revision_id="edit:a", rationale="Reopen the evidence.")
        record_evidence_assessment(self.inbox, revision_id="edit:c", assessment_id="assessment:c", citation="base:1",
                                   finding="supports", rationale="Synthetic assessment without a decision.")
        init_db(self.inbox)
        self.archive.rename(self.archive.with_suffix(".offline"))
        entry, = list_review_queue(self.inbox)
        self.assertEqual(entry, {"proposal_id": proposal, "edits": [
            {"request_id": first, "revision_id": "edit:z", "decision_state": "rejected"},
            {"request_id": followup, "revision_id": "edit:b", "decision_state": "approved"},
            {"request_id": first, "revision_id": "edit:a", "decision_state": "withdrawn"},
            {"request_id": first, "revision_id": "edit:c", "decision_state": "pending"},
        ]})
        original = read_proposal(self.inbox, entry["proposal_id"])
        audit = read_revision_decision(self.inbox, entry["edits"][2]["revision_id"], include_withdrawn=True)
        self.assertEqual(audit["assessments"][0]["evidence"], original["base_claim"]["evidence"][0])
        self.assertEqual((original["visibility"], original["review_status"]), ("private", "needs_review"))

    def test_reopen_ordered_feedback_with_original_proposal(self):
        first = self.save()
        other = self.save(proposal_id="proposal:other")
        original = read_proposal(self.inbox, first)
        self.archive.rename(self.archive.with_suffix(".offline"))
        self.assertEqual(read_correction_requests(self.inbox, first), [])
        wording = "  请明确是 2017 年的论文。\n保留原引文。  "
        recorded_at = "2026-12-04T09:00:00+00:00"
        with patch("api.proposals.utcnow", return_value=recorded_at):
            record_correction_request(self.inbox, proposal_id=first, request_id="correction:z", feedback=wording)
            record_correction_request(self.inbox, proposal_id=other, request_id="correction:m", feedback=wording)
            record_correction_request(self.inbox, proposal_id=first, request_id="correction:a", feedback="Check scope.")
        init_db(self.inbox)
        self.assertEqual(record_correction_request(self.inbox, proposal_id=first, request_id="correction:z",
                                                   feedback=wording), "correction:z")
        self.assertEqual(read_correction_requests(self.inbox, first), [
            dict(request_id="correction:z", proposal_id=first, feedback=wording, recorded_at=recorded_at),
            dict(request_id="correction:a", proposal_id=first, feedback="Check scope.", recorded_at=recorded_at),
        ])
        self.assertEqual([r["request_id"] for r in read_correction_requests(self.inbox, other)], ["correction:m"])
        self.assertEqual(read_proposal(self.inbox, first), original)

    def test_concurrent_correction_replay_and_conflicts(self):
        proposal = self.save()
        other = self.save(proposal_id="proposal:other")
        request = dict(proposal_id=proposal, request_id="correction:replay", feedback="Synthetic feedback.")
        barrier = Barrier(2)

        def record():
            barrier.wait(timeout=5)
            return record_correction_request(self.inbox, **request)

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(record) for _ in range(2)]
            self.assertEqual([task.result() for task in tasks], [request["request_id"]] * 2)
        history = read_correction_requests(self.inbox, proposal)
        self.assertEqual(len(history), 1)
        for change in (dict(feedback="A different request."), dict(proposal_id=other)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "already identifies"):
                record_correction_request(self.inbox, **(request | change))
        self.assertEqual(read_correction_requests(self.inbox, proposal), history)
        self.assertEqual(read_correction_requests(self.inbox, other), [])

    def test_invalid_correction_cannot_add_history(self):
        proposal = self.save()
        request = dict(proposal_id=proposal, request_id="correction:example", feedback="Synthetic feedback.")
        for change in (dict(request_id="proposal:wrong"), dict(feedback=" \t"), dict(feedback=None),
                       dict(proposal_id="proposal:absent")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                record_correction_request(self.inbox, **(request | change))
        with self.assertRaisesRegex(ValueError, "Unknown private proposal"):
            read_correction_requests(self.inbox, "proposal:absent")
        self.assertEqual(read_correction_requests(self.inbox, proposal), [])

    def test_reopen_ordered_revisions_for_one_request(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        first, other = "correction:first", "correction:other"
        for request_id in (first, other):
            record_correction_request(self.inbox, proposal_id=proposal, request_id=request_id, feedback="Check scope.")
        feedback = read_correction_requests(self.inbox, proposal)
        timestamp = "2026-12-05T09:00:00+00:00"
        self.archive.rename(self.archive.with_suffix(".offline"))
        changes = [("edit:z", "  仅指原论文。\n保留限定语。  "), ("edit:a", "Mention the proceedings edition.")]
        with patch("api.proposals.utcnow", return_value=timestamp):
            for revision_id, wording in changes:
                save_proposal_revision(self.inbox, request_id=first, revision_id=revision_id, suggested_change=wording)
        init_db(self.inbox)
        self.assertEqual(read_proposal_revisions(self.inbox, first), [
            dict(proposal_id=proposal, request_id=first, revision_id=id_, suggested_change=wording,
                 recorded_at=timestamp) for id_, wording in changes])
        self.assertEqual(read_proposal_revisions(self.inbox, other), [])
        self.assertEqual(read_correction_requests(self.inbox, proposal), feedback)
        self.assertEqual(read_proposal(self.inbox, proposal), original)

    def test_revision_retries_and_invalid_targets(self):
        proposal = self.save()
        for request_id in ("correction:first", "correction:other"):
            record_correction_request(self.inbox, proposal_id=proposal, request_id=request_id, feedback="Check scope.")
        revision = dict(revision_id="edit:one", request_id="correction:first", suggested_change="Synthetic wording.")
        barrier = Barrier(2)

        def save():
            barrier.wait(timeout=5)
            return save_proposal_revision(self.inbox, **revision)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(save) for _ in range(2)]
            self.assertEqual([f.result() for f in futures], ["edit:one"] * 2)
        history = read_proposal_revisions(self.inbox, "correction:first")
        self.assertEqual(len(history), 1)
        for change in (dict(request_id="correction:other"), dict(suggested_change="Different.")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "already identifies"):
                save_proposal_revision(self.inbox, **(revision | change))
        for change in (dict(revision_id="proposal:wrong"), dict(suggested_change="  "), dict(suggested_change=None),
                       dict(request_id="correction:missing", revision_id="edit:unused")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                save_proposal_revision(self.inbox, **(revision | change))
        with self.assertRaisesRegex(ValueError, "Unknown private correction"):
            read_proposal_revisions(self.inbox, "correction:missing")
        self.assertEqual(read_proposal_revisions(self.inbox, "correction:first"), history)
        self.assertEqual(read_proposal_revisions(self.inbox, "correction:other"), [])

    def test_followup_reopens_on_reviewed_wording_and_can_receive_a_revision(self):
        proposal = self.save()
        original = read_proposal(self.inbox, proposal)
        first = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:first",
                                          feedback="Clarify the source.")
        wordings = {"edit:first": "Candidate one.", "edit:second": "Candidate two."}
        for revision, wording in wordings.items():
            save_proposal_revision(self.inbox, request_id=first, revision_id=revision, suggested_change=wording)
        self.archive.rename(self.archive.with_suffix(".offline"))
        feedback = "  请核对第一稿的限定语。\n保留原引文。  "
        targets = [("correction:z", "edit:first"), ("correction:m", "edit:second"), ("correction:a", "edit:first")]
        timestamp = "2026-12-06T09:00:00+00:00"
        with patch("api.proposals.utcnow", return_value=timestamp):
            for request_id, target in targets:
                record_correction_request(self.inbox, proposal_id=proposal, request_id=request_id,
                                          target_revision_id=target, feedback=feedback)
        save_proposal_revision(self.inbox, request_id="correction:z", revision_id="edit:third",
                               suggested_change="Revision of candidate one.")
        init_db(self.inbox)
        expected = [dict(proposal_id=proposal, request_id=request_id, target_revision_id=target, reviewed_wording=wordings[target],
                         feedback=feedback, recorded_at=timestamp) for request_id, target in targets]
        root, *followups = read_correction_requests(self.inbox, proposal)
        self.assertEqual(root["request_id"], first)
        self.assertNotIn("target_revision_id", root)
        self.assertEqual(followups, expected)
        self.assertEqual(read_correction_requests(self.inbox, proposal, target_revision_id="edit:first"),
                         [expected[0], expected[2]])
        self.assertEqual(read_correction_requests(self.inbox, proposal, target_revision_id="edit:second"), [expected[1]])
        self.assertEqual(read_correction_requests(self.inbox, proposal, target_revision_id="edit:third"), [])
        next_edit, = read_proposal_revisions(self.inbox, "correction:z")
        self.assertEqual((next_edit["revision_id"], next_edit["proposal_id"]), ("edit:third", proposal))
        self.assertEqual(read_proposal(self.inbox, proposal), original)

    def test_revision_target_is_part_of_request_identity_on_retries(self):
        proposal = self.save()
        other = self.save(proposal_id="proposal:other")
        for parent, request, edit in ((proposal, "correction:root", "edit:one"),
                                      (other, "correction:elsewhere", "edit:other")):
            record_correction_request(self.inbox, proposal_id=parent, request_id=request, feedback="Check scope.")
            save_proposal_revision(self.inbox, request_id=request, revision_id=edit, suggested_change="Same wording.")
        save_proposal_revision(self.inbox, request_id="correction:root", revision_id="edit:two",
                               suggested_change="Same wording.")
        followup = dict(proposal_id=proposal, request_id="correction:followup", target_revision_id="edit:one",
                        feedback="Check scope.")
        barrier = Barrier(2)

        def record():
            barrier.wait(timeout=5)
            return record_correction_request(self.inbox, **followup)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(record) for _ in range(2)]
            self.assertEqual([f.result() for f in futures], ["correction:followup"] * 2)
        history = read_correction_requests(self.inbox, proposal)
        self.assertEqual(len(history), 2)
        for change in (dict(target_revision_id="edit:two"), dict(target_revision_id=None), dict(feedback="New note."),
                       dict(request_id="correction:root"), dict(proposal_id=other, target_revision_id="edit:other")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "already identifies"):
                record_correction_request(self.inbox, **(followup | change))
        for target in ("edit:other", "edit:absent", "revision:archive"):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:new",
                                              target_revision_id=target, feedback="Check scope.")
                with self.assertRaises(ValueError):
                    read_correction_requests(self.inbox, proposal, target_revision_id=target)
        self.assertEqual(read_correction_requests(self.inbox, proposal), history)
        self.assertEqual(read_correction_requests(self.inbox, other, target_revision_id="edit:other"), [])

    def test_assessment_reopens_the_selected_base_locator_and_wording(self):
        edition = load_preview()
        edition["revision_id"] = "revision:two-locators"
        anchors = edition["claims"][self.claim]["evidence"]
        anchors.append({**anchors[0], "section": "3.2", "pdf_page": 3})
        with patch("knowledge.revisions.load_preview", return_value=edition):
            base_revision = archive_preview(self.archive)
        proposal = self.save(revision_id=base_revision)
        original = read_proposal(self.inbox, proposal)
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:scope",
                                            feedback="Check the scope of the evidence.")
        wording = "Synthetic wording for the first candidate."
        edit = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:first",
                                      suggested_change=wording)
        other = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:second",
                                       suggested_change="A different candidate.")
        self.archive.rename(self.archive.with_suffix(".offline"))
        rationale = "  请保留原论文的范围。\n不能据此推广。  "
        timestamp = "2026-12-07T09:00:00+00:00"
        reviews = [("assessment:z", "base:2", "insufficient"), ("assessment:a", "base:1", "supports"),
                   ("assessment:m", "base:2", "contradicts")]
        with patch("api.proposals.utcnow", return_value=timestamp):
            for assessment, citation, finding in reviews:
                record_evidence_assessment(self.inbox, revision_id=edit, assessment_id=assessment,
                                           citation=citation, finding=finding, rationale=rationale)
        init_db(self.inbox)
        evidence = original["base_claim"]["evidence"]
        expected = [
            dict(assessment_id=assessment, revision_id=edit, proposal_id=proposal, reviewed_wording=wording,
                 citation=citation, evidence=anchor, finding=finding, rationale=rationale, recorded_at=timestamp)
            for (assessment, citation, finding), anchor in zip(reviews, (evidence[1], evidence[0], evidence[1]))
        ]
        self.assertEqual(read_evidence_assessments(self.inbox, edit), expected)
        self.assertEqual(read_evidence_assessments(self.inbox, other), [])
        self.assertEqual(read_proposal(self.inbox, proposal), original)

    def test_assessment_replay_conflicts_and_missing_citations(self):
        proposal = self.save()
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:scope",
                                            feedback="Check scope.")
        for edit in ("edit:first", "edit:other"):
            save_proposal_revision(self.inbox, request_id=request, revision_id=edit, suggested_change="Same text.")
        review = dict(assessment_id="assessment:one", revision_id="edit:first", citation="base:1",
                      finding="insufficient", rationale="The paragraph describes a narrower scope.")
        barrier = Barrier(2)

        def record():
            barrier.wait(timeout=5)
            return record_evidence_assessment(self.inbox, **review)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(record) for _ in range(2)]
            self.assertEqual([future.result() for future in futures], [review["assessment_id"]] * 2)
        history = read_evidence_assessments(self.inbox, "edit:first")
        self.assertEqual(len(history), 1)
        for change in (dict(finding="supports"), dict(rationale="Other reason."), dict(revision_id="edit:other")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "already identifies"):
                record_evidence_assessment(self.inbox, **(review | change))
        new = review | {"assessment_id": "assessment:new"}
        for change in (dict(citation="incoming"), dict(citation="base:0"), dict(citation="base:2"),
                       dict(citation=[]), dict(revision_id="edit:absent"), dict(assessment_id="edit:wrong"),
                       dict(finding="approved"), dict(rationale=" \n")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                record_evidence_assessment(self.inbox, **(new | change))
        with self.assertRaisesRegex(ValueError, "Unknown private revision"):
            read_evidence_assessments(self.inbox, "edit:absent")
        self.assertEqual(read_evidence_assessments(self.inbox, "edit:first"), history)
        self.assertEqual(read_evidence_assessments(self.inbox, "edit:other"), [])

    def test_decision_requires_current_assessments_for_the_exact_edit(self):
        proposal = self.save()
        request = record_correction_request(self.inbox, proposal_id=proposal, request_id="correction:scope",
                                            feedback="Check the edition.")
        for edit in ("edit:first", "edit:second"):
            save_proposal_revision(self.inbox, request_id=request, revision_id=edit, suggested_change="Same wording.")
        review = dict(revision_id="edit:first", citation="base:1", finding="supports", rationale="Edition matches.")
        first = record_evidence_assessment(self.inbox, assessment_id="assessment:first", **review)
        latest = record_evidence_assessment(self.inbox, assessment_id="assessment:later", **review)
        decision = dict(revision_id="edit:first", last_assessment_id=latest, outcome="approved",
                        rationale="Accept this wording for private review.")
        for change in (dict(last_assessment_id=first), dict(last_assessment_id="assessment:missing"),
                       dict(revision_id="edit:second"), dict(revision_id="edit:absent"), dict(outcome="published"),
                       dict(rationale=" \n"), dict(last_assessment_id="edit:wrong")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                record_revision_decision(self.inbox, **(decision | change))
        with self.assertRaisesRegex(ValueError, "Unknown private revision"):
            read_revision_decision(self.inbox, "edit:absent")
        self.assertIsNone(read_revision_decision(self.inbox, "edit:first"))
        self.assertIsNone(read_revision_decision(self.inbox, "edit:second"))
        # Even an ordinary SQL write cannot attach another edit's assessment.
        with self.assertRaises(sqlite3.IntegrityError), job_transaction(self.inbox) as db:
            db.execute("""INSERT INTO proposal_revision_decisions VALUES
                          ('edit:second', ?, 'approved', 'Fixture.', 'now')""", (latest,))
        record_revision_decision(self.inbox, **decision)
        self.assertIsNone(read_revision_decision(self.inbox, "edit:second"))

    def test_concurrent_decision_replay_and_conflicting_outcomes(self):
        request = record_correction_request(self.inbox, proposal_id=self.save(), request_id="correction:scope",
                                            feedback="Check the edition.")
        edit = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:reviewed",
                                      suggested_change="Qualify the edition.")
        assessment = record_evidence_assessment(self.inbox, revision_id=edit, assessment_id="assessment:scope",
                                                citation="base:1", finding="insufficient", rationale="Scope unclear.")
        decision = dict(revision_id=edit, last_assessment_id=assessment, outcome="rejected",
                        rationale="  需要核对版本。\n请保留限定语。  ")
        barrier = Barrier(2)

        def record():
            barrier.wait(timeout=5)
            return record_revision_decision(self.inbox, **decision)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(record) for _ in range(2)]
            self.assertEqual([f.result() for f in futures], [edit, edit])
        saved = read_revision_decision(self.inbox, edit)
        self.assertEqual({key: saved[key] for key in decision}, decision)
        later = record_evidence_assessment(self.inbox, revision_id=edit, assessment_id="assessment:extra",
                                           citation="base:1", finding="supports", rationale="Another view.")
        for change in (dict(outcome="approved"), dict(rationale="Different reason."), dict(last_assessment_id=later)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "different editorial decision"):
                record_revision_decision(self.inbox, **(decision | change))
        init_db(self.inbox)
        self.assertEqual(record_revision_decision(self.inbox, **decision), edit)
        self.assertEqual(read_revision_decision(self.inbox, edit), saved)
        self.assertEqual([r["assessment_id"] for r in saved["assessments"]], [assessment])
        self.assertEqual(len(read_evidence_assessments(self.inbox, edit)), 2)

    def test_withdrawal_requires_an_existing_decision(self):
        request = record_correction_request(self.inbox, proposal_id=self.save(), request_id="correction:scope",
                                            feedback="Check the edition.")
        edit = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:draft",
                                      suggested_change="Qualify the edition.")
        for target in (edit, "edit:missing", self.proposal):
            with self.subTest(target=target), self.assertRaises(ValueError):
                withdraw_revision_decision(self.inbox, revision_id=target, rationale="Check the citation.")
        self.assertIsNone(read_revision_decision(self.inbox, edit, include_withdrawn=True))
        with self.assertRaises(sqlite3.IntegrityError), job_transaction(self.inbox) as db:
            db.execute("INSERT INTO proposal_decision_withdrawals VALUES (?, 'Fixture.', 'now')", (edit,))

    def test_concurrent_withdrawal_keeps_original_decision_and_cannot_reactivate_it(self):
        request = record_correction_request(self.inbox, proposal_id=self.save(), request_id="correction:scope",
                                            feedback="Check the edition.")
        edit = save_proposal_revision(self.inbox, request_id=request, revision_id="edit:edition",
                                      suggested_change="Qualify the edition.")
        assessment = record_evidence_assessment(self.inbox, revision_id=edit, assessment_id="assessment:scope",
                                                citation="base:1", finding="supports", rationale="Edition matches.")
        decision = dict(revision_id=edit, last_assessment_id=assessment, outcome="approved", rationale="Accept.")
        record_revision_decision(self.inbox, **decision)
        original = read_revision_decision(self.inbox, edit)
        for invalid in (None, "  \n"):
            with self.subTest(rationale=invalid), self.assertRaises(ValueError):
                withdraw_revision_decision(self.inbox, revision_id=edit, rationale=invalid)
        self.assertEqual(read_revision_decision(self.inbox, edit, include_withdrawn=True), original)

        reason = "  请重新核对引用。\n保留原决定。  "
        barrier = Barrier(2)

        def withdraw():
            barrier.wait(timeout=5)
            return withdraw_revision_decision(self.inbox, revision_id=edit, rationale=reason)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(withdraw) for _ in range(2)]
            self.assertEqual([f.result() for f in futures], [edit, edit])
        audit = read_revision_decision(self.inbox, edit, include_withdrawn=True)
        self.assertEqual(audit, original | {"withdrawal": audit["withdrawal"]})
        self.assertEqual(audit["withdrawal"]["rationale"], reason)
        self.assertTrue(audit["withdrawal"]["recorded_at"])
        with self.assertRaisesRegex(ValueError, "different withdrawal"):
            withdraw_revision_decision(self.inbox, revision_id=edit, rationale=reason.strip())
        record_evidence_assessment(self.inbox, revision_id=edit, assessment_id="assessment:later",
                                   citation="base:1", finding="insufficient", rationale="Scope needs review.")
        init_db(self.inbox)
        self.assertEqual(record_revision_decision(self.inbox, **decision), edit)
        self.assertEqual(withdraw_revision_decision(self.inbox, revision_id=edit, rationale=reason), edit)
        self.assertIsNone(read_revision_decision(self.inbox, edit))
        self.assertEqual(read_revision_decision(self.inbox, edit, include_withdrawn=True), audit)

    def test_reader_and_gateway_isolation(self):
        def reader(path):
            return (read_revision(path, self.revision),
                    read_article(path, self.revision, "concept:attention"),
                    read_claim_evidence(path, self.revision, self.claim))

        def get(path):
            handler = object.__new__(Handler)
            handler.path = path
            handler.server = SimpleNamespace(db_path=self.inbox, token="fixture")
            handler.headers = {"Authorization": "Bearer fixture"}
            handler.reply = Mock()
            handler.do_GET()
            handler.reply.assert_called_once()
            return handler.reply.call_args.args

        before = reader(self.archive)
        job_path = "/api/v1/jobs/" + self.job["job_id"]
        self.assertEqual(get(job_path), (200, self.job))
        self.save()
        record_correction_request(self.inbox, proposal_id=self.proposal, request_id="correction:private",
                                  feedback="Synthetic private feedback.")
        revision = dict(request_id="correction:private", revision_id="edit:private", suggested_change="Private edit.")
        save_proposal_revision(self.inbox, **revision)
        followup = dict(proposal_id=self.proposal, request_id="correction:followup",
                        target_revision_id="edit:private", feedback="Synthetic second review.")
        record_correction_request(self.inbox, **followup)
        assessment = dict(assessment_id="assessment:private", revision_id="edit:private", citation="base:1",
                          finding="supports", rationale="Synthetic private reviewer rationale.")
        record_evidence_assessment(self.inbox, **assessment)
        decision = dict(revision_id="edit:private", last_assessment_id="assessment:private",
                        outcome="approved", rationale="Synthetic private approval.")
        record_revision_decision(self.inbox, **decision)
        self.assertEqual(reader(self.archive), before)
        self.assertEqual(get(job_path), (200, self.job))
        withdrawal = dict(revision_id="edit:private", rationale="Synthetic private withdrawal.")
        withdraw_revision_decision(self.inbox, **withdrawal)
        self.assertIsNone(read_revision_decision(self.inbox, "edit:private"))
        self.assertEqual(list_review_queue(self.inbox), [{"proposal_id": self.proposal, "edits": [
            {"request_id": "correction:private", "revision_id": "edit:private", "decision_state": "withdrawn"},
        ]}])
        target = dict(revision_id=self.revision, claim_id=self.claim)
        self.assertEqual(list_review_queue(self.inbox, **target), list_review_queue(self.inbox))
        other = self.save(proposal_id="proposal:alternative", suggested_change="Synthetic alternative wording.")
        queue_before = list_review_queue(self.inbox, **target)
        comparison = dict(comparison_id="comparison:private", first_proposal_id=self.proposal,
                          second_proposal_id=other, finding="conflict", rationale="Synthetic private comparison.")
        record_proposal_comparison(self.inbox, **comparison)
        entry, = list_claim_conflicts(self.inbox, **target)
        self.assertEqual(entry["rationale"], comparison["rationale"])
        self.assertEqual(compare_incoming_evidence(self.inbox, self.proposal, other), "missing_incoming_evidence")
        self.assertEqual(compare_incoming_evidence_details(self.inbox, self.proposal, other),
                         {"comparison": "missing_incoming_evidence"})
        self.assertEqual(list_prior_source_proposals(self.inbox, self.proposal), [])
        self.assertEqual(list_review_queue(self.inbox, **target), queue_before)
        self.assertEqual(reader(self.archive), before)
        self.assertEqual(get(job_path), (200, self.job))
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/comparisons")[0], 404)
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/prior-sources")[0], 404)
        self.assertEqual(get("/api/v1/claims/" + self.claim + "/conflicts")[0], 404)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            list_claim_conflicts(self.archive, **target)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            record_proposal_comparison(self.archive, **comparison)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_proposal_comparisons(self.archive, self.proposal, other)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            compare_incoming_evidence(self.archive, self.proposal, other)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            compare_incoming_evidence_details(self.archive, self.proposal, other)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            list_prior_source_proposals(self.archive, self.proposal)
        self.assertEqual(get("/api/v1/proposals")[0], 404)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            list_review_queue(self.archive, **target)
        self.assertEqual(get(job_path + "/result"), (202, self.job))
        self.assertEqual(get("/api/v1/proposals/" + self.proposal)[0], 404)
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/corrections")[0], 404)
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/revisions")[0], 404)
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/assessments")[0], 404)
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/decisions")[0], 404)
        self.assertEqual(get("/api/v1/proposals/" + self.proposal + "/withdrawals")[0], 404)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            withdraw_revision_decision(self.archive, **withdrawal)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            record_revision_decision(self.archive, **decision)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_revision_decision(self.archive, "edit:private")
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_evidence_assessments(self.archive, "edit:private")
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            record_evidence_assessment(self.archive, **assessment)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            save_proposal_revision(self.archive, **revision)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_proposal_revisions(self.archive, revision["request_id"])
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            record_correction_request(self.archive, **followup)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_correction_requests(self.archive, self.proposal, target_revision_id="edit:private")
        with self.assertRaisesRegex(ValueError, "Unrecognized draft archive"):
            reader(self.inbox)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_proposal(self.archive, self.proposal)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            read_correction_requests(self.archive, self.proposal)
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            record_correction_request(self.archive, proposal_id=self.proposal, request_id="correction:private",
                                      feedback="Synthetic private feedback.")
        with self.assertRaisesRegex(ValueError, "initialized private inbox"):
            save_proposal(self.archive, self.archive, proposal_id=self.proposal, job_id=self.job["job_id"],
                          revision_id=self.revision, claim_id=self.claim, suggested_change=self.change)
        with job_transaction(self.inbox) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE proposals SET visibility='public'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE proposals SET review_status='approved'")
