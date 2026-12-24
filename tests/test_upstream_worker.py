"""Offline producer/consumer check with the upstream worker in a separate checkout."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from api.proposals import (
    compare_incoming_evidence, compare_incoming_evidence_details, compare_worker_passage, list_experiment_attempts,
    list_prior_source_proposals, list_reflection_actions, list_reflection_links, list_review_queue,
    list_source_claims, list_unfinished_concept_actions, read_deferred_reflection,
    read_proposal, record_experiment_attempt, record_reflection_action_completion, record_reflection_link, save_worker_proposal,
    suggest_reflection_action,
)
from api.server import Handler, init_db, job_transaction, queue_job, validate
from knowledge.revisions import archive_preview, read_article, read_claim_evidence, read_revision


FIXTURE = Path(__file__).resolve().parent / "fixtures" / "worker-attention.json"
UPSTREAM = os.environ.get("ENCY4AI_UPSTREAM_CHECKOUT")


def run_worker(inbox, fixture):
    # Each process imports its own api package. Keep the worker on its fixture defaults.
    env = {"ENCY4AI_DB": str(inbox)}
    if os.name == "nt":
        env["SystemRoot"] = os.environ["SystemRoot"]
    subprocess.run(
        [sys.executable, "-E", "-S", "-B", "-m", "api.worker", "--fixture", str(fixture), "--once"],
        cwd=UPSTREAM, env=env, check=True, timeout=30,
    )


def gateway_request(inbox, path, payload=None):
    """Exercise the v1 request and response handlers using in-memory transport."""
    headers = ["Authorization: Bearer fixture"]
    body = b""
    method = "GET" if payload is None else "POST"
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers.extend(["Content-Type: application/json", f"Content-Length: {len(body)}",
                        "Idempotency-Key: reflection-demo"])
    headers.insert(0, f"{method} {path} HTTP/1.0")
    stream = Mock()
    stream.makefile.return_value = io.BytesIO(("\r\n".join(headers) + "\r\n\r\n").encode() + body)
    response = bytearray()
    stream.sendall.side_effect = response.extend
    Handler(stream, ("127.0.0.1", 0), SimpleNamespace(db_path=inbox, token="fixture"))
    head, data = response.split(b"\r\n\r\n", 1)
    return int(head.split()[1]), json.loads(data)


@unittest.skipUnless(UPSTREAM, "Set ENCY4AI_UPSTREAM_CHECKOUT to the pinned worker checkout")
class UpstreamWorkerTest(unittest.TestCase):
    def test_reopen_deferred_chinese_reflection(self):
        with tempfile.TemporaryDirectory() as work:
            inbox, archive = (Path(work) / name for name in ("inbox.sqlite3", "draft.sqlite3"))
            init_db(inbox)
            revision = archive_preview(archive)
            draft = read_revision(archive, revision)
            # Synthetic question. Whitespace and punctuation belong to the original wording.
            payload = {"text": "  如果两个值相同，改变注意力权重会怎样？\n我想先算一个例子。🧮\n"}
            code, queued = gateway_request(inbox, "/api/v1/inbox", payload)
            self.assertEqual((code, queued["status"], queued["visibility"]), (202, "queued", "private"))
            job_id = queued["job_id"]
            self.assertEqual(set(queued), {"job_id", "status", "visibility", "created_at", "updated_at"})

            # An attempted model call would fail because this fixture has no recorded responses.
            fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
            fixture["responses"] = {}
            fixture_file = Path(work) / "unused-model-responses.json"
            fixture_file.write_text(json.dumps(fixture), encoding="utf-8")
            run_worker(inbox, fixture_file)
            init_db(inbox)
            run_worker(inbox, fixture_file)

            path = "/api/v1/jobs/" + job_id
            code, status = gateway_request(inbox, path)
            self.assertEqual((code, status["job_id"], status["status"], status["visibility"]),
                             (200, job_id, "deferred", "private"))
            self.assertEqual(set(status), set(queued))
            self.assertEqual(gateway_request(inbox, "/api/v1/inbox", payload), (200, status))
            self.assertEqual(gateway_request(inbox, "/api/v1/inbox", {"text": payload["text"].strip()})[0], 409)
            concept = "concept:attention"
            article = read_article(archive, revision, concept)
            self.assertEqual(list_reflection_links(inbox, job_id), [])
            annotation = dict(job_id=job_id, revision_id=revision, concept_id=concept,
                              rationale="问题问的是注意力怎样用权重组合值。",
                              evidence_needed="需要列出两组归一化权重，用同一对相等的值分别计算并比较结果。")
            record_reflection_link(inbox, archive, **annotation)
            init_db(inbox)
            record_reflection_link(inbox, archive, **annotation)
            self.assertEqual(list_reflection_actions(inbox, job_id), [])
            action = dict(job_id=job_id, revision_id=revision, concept_id=concept, action_id="action:equal-values",
                          action_kind="experiment", instruction="取两个值 4 和 4，分别用权重 (0.5, 0.5) 和 (0.2, 0.8) 算加权和。",
                          rationale="两次计算只改变权重，可以用来检查原问题中的猜想。")
            suggest_reflection_action(inbox, **action)
            suggested, = list_reflection_actions(inbox, job_id)
            self.assertIsNone(suggested["completed_at"])
            self.assertEqual(gateway_request(inbox, "/api/v1/inbox", payload), (200, status))
            run_worker(inbox, fixture_file)
            self.assertEqual(list_reflection_actions(inbox, job_id), [suggested])
            action_id = action["action_id"]
            self.assertEqual(list_experiment_attempts(inbox, action_id), [])
            pending, = list_unfinished_concept_actions(inbox, concept)
            self.assertEqual({k: pending[k] for k in action}, action)
            self.assertIsNone(pending["latest_attempt"])

            # Execute the suggested example with synthetic inputs, first omitting one value.
            def weighted_sum(values, tenths):
                return sum(v * w for v, w in zip(values, tenths, strict=True)) / 10

            with self.assertRaises(ValueError):
                weighted_sum([4], [5, 5])
            report = dict(action_id=action_id, attempted_on="2026-12-20", tested_version="worksheet-v1")
            record_experiment_attempt(inbox, **report, attempt_id="attempt:missing-value", outcome="failed",
                                      observations="少填了一个值，无法将每个权重与值配对。")
            retry, = list_unfinished_concept_actions(inbox, concept)
            self.assertEqual(retry["latest_attempt"]["outcome"], "failed")
            sums = [weighted_sum([4, 4], weights) for weights in ([5, 5], [2, 8])]
            self.assertEqual(sums, [4, 4])
            record_experiment_attempt(inbox, **report, attempt_id="attempt:both-values", outcome="succeeded",
                                      observations=f"补齐后，两次加权和分别为 {sums[0]} 和 {sums[1]}。")
            history = list_experiment_attempts(inbox, action_id)
            self.assertEqual([row["outcome"] for row in history], ["failed", "succeeded"])
            self.assertEqual(list_reflection_actions(inbox, job_id), [suggested])
            retried, = list_unfinished_concept_actions(inbox, concept)
            self.assertEqual(retried["latest_attempt"]["observations"], history[1]["observations"])
            # Simulate the reader's explicit report. The worker supplies no experiment result.
            record_reflection_action_completion(inbox, action_id)
            self.assertEqual(read_revision(archive, revision), draft)
            self.assertEqual(read_article(archive, revision, concept), article)
            base = read_claim_evidence(archive, revision, "claim:attention-weighted-values")
            anchor, = base["evidence"]
            self.assertEqual((base["review_status"], anchor["source_id"], anchor["section"], anchor["pdf_page"]),
                             ("needs_review", "source:vaswani-nips-2017", "3.2", 3))
            archive.rename(archive.with_suffix(".offline"))
            init_db(inbox)
            suggest_reflection_action(inbox, **action)
            self.assertEqual(list_experiment_attempts(inbox, action_id), history)
            self.assertEqual(list_unfinished_concept_actions(inbox, concept), [])
            completed, = list_reflection_actions(inbox, job_id)
            self.assertTrue(completed["completed_at"])
            self.assertEqual(completed, suggested | {"completed_at": completed["completed_at"]})
            saved, = list_reflection_links(inbox, job_id)
            self.assertEqual(saved, annotation | {"visibility": "private", "recorded_at": saved["recorded_at"]})
            self.assertEqual(gateway_request(inbox, path), (200, status))
            code, result = gateway_request(inbox, path + "/result")
            self.assertEqual(code, 200)
            self.assertEqual(result["result"]["status"], "deferred_private_input")
            self.assertEqual(set(result), set(status) | {"result"})
            self.assertNotIn(payload["text"], str(result))
            self.assertEqual(read_deferred_reflection(inbox, job_id), {
                "job_id": job_id, "original_text": payload["text"], "kind": "reflection",
                "visibility": "private", "status": "deferred",
            })
            self.assertEqual(list_review_queue(inbox), [])
            with job_transaction(inbox) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT attempts FROM job_processing").fetchone()[0], 1)

    def test_queued_job_to_private_claim_proposal(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        inbox = Path(temp.name) / "inbox.sqlite3"
        archive = Path(temp.name) / "archive.sqlite3"
        revision = archive_preview(archive)
        original = read_revision(archive, revision)
        init_db(inbox)
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        source = fixture["source"]
        note = "Synthetic note for the isolation check."
        payload = validate({"url": source["url"], "note": note})
        code, queued = queue_job(inbox, payload, "worker-integration")
        self.assertEqual((code, queued["status"]), (202, "queued"))

        run_worker(inbox, FIXTURE)
        code, finished = queue_job(inbox, payload, "worker-integration")
        self.assertEqual((code, finished["status"], finished["job_id"]), (200, "proposed", queued["job_id"]))
        self.assertEqual(set(finished), {"job_id", "status", "visibility", "created_at", "updated_at"})

        selection = dict(job_id=finished["job_id"], revision_id=revision, extracted_id="claim-1", snapshot=source)
        with self.assertRaisesRegex(ValueError, "could not be resolved"):
            save_worker_proposal(inbox, archive, claim_id="claim:transformer-encoder-decoder", **selection)
        target = "claim:attention-weighted-values"
        proposal_id = save_worker_proposal(inbox, archive, claim_id=target, **selection)
        self.assertEqual(save_worker_proposal(inbox, archive, claim_id=target, **selection), proposal_id)
        record = read_proposal(inbox, proposal_id)
        self.assertEqual((record["visibility"], record["review_status"]), ("private", "needs_review"))
        self.assertNotIn(note, json.dumps(record))
        extracted = fixture["responses"]["source_extraction"]["claims"][0]
        self.assertEqual(record["suggested_change"], extracted["statement"])
        incoming = record["worker_evidence"]
        self.assertEqual((incoming["source_url"], incoming["paragraph"], incoming["quote"]),
                         (source["url"], 2, extracted["quote"]))
        paragraph = source["paragraphs"][incoming["paragraph"] - 1]
        self.assertEqual(paragraph[incoming["start"]:incoming["end"]], extracted["quote"])
        self.assertEqual(incoming["extraction_model"], {"provider": "fixture", "model": "shared-v1"})
        base = record["base_claim"]
        self.assertEqual((base["revision_id"], base["claim_id"]), (revision, target))
        anchor, = base["evidence"]
        self.assertEqual((anchor["source_id"], anchor["section"], anchor["pdf_page"]),
                         ("source:vaswani-nips-2017", "3.2", 3))
        self.assertEqual(read_revision(archive, revision), original)
        with job_transaction(inbox) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_repeated_and_changed_snapshots_across_jobs(self):
        with tempfile.TemporaryDirectory() as work:
            inbox, archive = (Path(work) / name for name in ("inbox.sqlite3", "draft.sqlite3"))
            init_db(inbox)
            revision = archive_preview(archive)
            original = read_revision(archive, revision)
            target = dict(revision_id=revision, claim_id="claim:attention-weighted-values")
            changed = json.loads(FIXTURE.read_text(encoding="utf-8"))
            changed["source"]["paragraphs"][0] += " Revised worksheet introduction."
            original_url = changed["source"]["url"]
            changed["source"]["url"] = original_url + "?utm_source=worksheet"
            changed_file = Path(work) / "changed.json"
            changed_file.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")

            jobs_by_proposal = {}
            for key, path in (("original", FIXTURE), ("repeat", FIXTURE), ("changed", changed_file)):
                source = json.loads(path.read_text(encoding="utf-8"))["source"]
                prior = list_source_claims(inbox, source["url"])
                self.assertEqual([row["proposal_id"] for row in prior], list(jobs_by_proposal)[:1])
                payload = validate({"url": source["url"]})
                if key == "changed":
                    self.assertEqual(queue_job(inbox, payload, "original")[0], 409)
                code, job = queue_job(inbox, payload, key)
                self.assertEqual(code, 202)
                run_worker(inbox, path)
                code, replay = queue_job(inbox, payload, key)
                self.assertEqual((code, replay["job_id"], replay["status"]), (200, job["job_id"], "proposed"))
                extraction = dict(job_id=job["job_id"], extracted_id="claim-1", snapshot=source)
                if prior:
                    prior_id = prior[0]["proposal_id"]
                    preview = compare_worker_passage(inbox, prior_id, **extraction)
                    expected = {"comparison": "same_passage"} if key == "repeat" else {
                        "comparison": "different_snapshot", "quote_comparison": "same_text_same_locator"
                    }
                    incoming = preview.pop("worker_evidence")
                    self.assertEqual(preview, expected)
                    self.assertEqual(incoming["source_url"], source["url"])
                    self.assertEqual(len(list_review_queue(inbox)), len(jobs_by_proposal))
                    self.assertEqual(queue_job(inbox, payload, key), (200, replay))
                proposal = save_worker_proposal(inbox, archive, **target, **extraction)
                self.assertEqual(save_worker_proposal(inbox, archive, **target, **extraction), proposal)
                if prior:
                    self.assertEqual(compare_incoming_evidence_details(inbox, prior_id, proposal), preview)
                    self.assertEqual(read_proposal(inbox, proposal)["worker_evidence"], incoming)
                jobs_by_proposal[proposal] = job["job_id"]

            self.assertEqual(len(jobs_by_proposal), 3)
            self.assertEqual(len(set(jobs_by_proposal.values())), 3)
            self.assertEqual(read_revision(archive, revision), original)
            archive.rename(archive.with_suffix(".offline"))
            init_db(inbox)
            first, repeat, changed_id = jobs_by_proposal
            cited, = list_source_claims(inbox, changed["source"]["url"])
            self.assertEqual((cited["revision_id"], cited["claim_id"], cited["proposal_id"]),
                             (revision, target["claim_id"], first))
            self.assertEqual(compare_incoming_evidence(inbox, first, repeat), "same_passage")
            self.assertEqual(compare_incoming_evidence(inbox, first, changed_id), "different_snapshot")
            self.assertEqual(compare_incoming_evidence_details(inbox, first, changed_id),
                             {"comparison": "different_snapshot", "quote_comparison": "same_text_same_locator"})
            same, = list_prior_source_proposals(inbox, repeat)
            self.assertEqual((same["proposal_id"], same["comparison"]), (first, "same_passage"))
            self.assertNotIn("quote_comparison", same)
            latest, = list_prior_source_proposals(inbox, changed_id, limit=1)
            older, = list_prior_source_proposals(inbox, changed_id, before_sequence=latest["sequence"])
            self.assertEqual([(row["proposal_id"], row["comparison"]) for row in (latest, older)],
                             [(repeat, "different_snapshot"), (first, "different_snapshot")])
            self.assertEqual([row["quote_comparison"] for row in (latest, older)], ["same_text_same_locator"] * 2)
            self.assertEqual([row["proposal_id"] for row in list_review_queue(inbox, **target)], sorted(jobs_by_proposal))
            for proposal, job_id in jobs_by_proposal.items():
                saved = read_proposal(inbox, proposal)
                self.assertEqual(saved["job_id"], job_id)
                self.assertEqual((saved["visibility"], saved["review_status"]), ("private", "needs_review"))
                anchor, = saved["base_claim"]["evidence"]
                self.assertEqual((anchor["section"], anchor["pdf_page"]), ("3.2", 3))
                incoming = saved["worker_evidence"]
                expected_url = changed["source"]["url"] if proposal == changed_id else original_url
                self.assertEqual(incoming["source_url"], expected_url)
                self.assertEqual((incoming["paragraph"], incoming["start"], incoming["end"]), (2, 19, 65))
                self.assertEqual(incoming["quote"], changed["responses"]["source_extraction"]["claims"][0]["quote"])
            with job_transaction(inbox) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
