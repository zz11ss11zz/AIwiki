import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from api.server import init_db, queue_job, validate as validate_job
from knowledge.claim_index import create_index, index_bundle
from knowledge.preview import load_preview
from knowledge.revisions import (
    APPLICATION_ID, SCHEMA_VERSION, archive_preview, read_article, read_claim_evidence, read_revision,
)


class DraftRevisionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.archive = self.directory / "drafts.sqlite3"

    def save_fixture(self, bundle):
        fixture = self.directory / "fixture.json"
        fixture.write_text(json.dumps(bundle), encoding="utf-8")
        with patch("knowledge.preview.PREVIEW", fixture):
            return archive_preview(self.archive)

    def make_v1_archive(self, *bundles):
        # Same layout and encoding as the original snapshot-only writer.
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute("""CREATE TABLE draft_revisions (
                revision_id TEXT PRIMARY KEY NOT NULL, snapshot TEXT NOT NULL)""")
            db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            db.execute("PRAGMA user_version = 1")
            for bundle in bundles:
                snapshot = json.dumps(bundle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                db.execute("INSERT INTO draft_revisions VALUES (?, ?)", (bundle["revision_id"], snapshot))

    def make_v2_archive(self, *bundles):
        self.make_v1_archive(*bundles)
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            create_index(db)
            for bundle in bundles:
                index_bundle(db, bundle)
            db.execute("PRAGMA user_version = 2")

    def historical_graph_fixture(self):
        older = load_preview()
        older["revision_id"] = "revision:test-graph"
        target = older["articles"].pop("architecture:transformer")
        older["articles"]["architecture:test-model"] = target
        older["claims"][target["claim_ids"][0]]["subject_id"] = "architecture:test-model"
        claim = older["claims"].pop("claim:attention-in-transformer")
        older["claims"]["claim:test-relation"] = claim
        claim["relation"]["object_id"] = "architecture:test-model"
        claim["statement"] = "Synthetic historical relation."
        claim["evidence"][0].update(section="9", pdf_page=19)
        older["sources"] = {"source:test-graph": {
            "title": "Test graph", "attribution": "Test fixture", "edition": "Synthetic historical edition",
            "url": "https://example.invalid/graph.pdf",
        }}
        for historical_claim in older["claims"].values():
            for anchor in historical_claim["evidence"]:
                anchor["source_id"] = "source:test-graph"
        older["articles"]["concept:attention"].update(
            title="Historical test title", reading_prompt="Historical test prompt",
            claim_ids=["claim:test-relation", "claim:attention-weighted-values"])
        return older

    def test_reopen_two_revisions_with_their_own_evidence(self):
        first = load_preview()
        first_id = archive_preview(self.archive)
        second = load_preview()
        second["revision_id"] = "revision:synthetic-second"
        claim = second["claims"]["claim:attention-in-transformer"]
        claim["statement"] = "Synthetic relation statement for the archive test."
        second["sources"]["source:test-edition"] = {
            "title": "Synthetic test document", "edition": "Test edition",
            "attribution": "Test fixture", "url": "https://example.invalid/fixture.pdf",
        }
        claim["evidence"] = [{"source_id": "source:test-edition", "section": "1", "pdf_page": 1}]
        second_id = self.save_fixture(second)

        with patch("knowledge.preview.PREVIEW", self.directory / "absent.json"):
            self.assertEqual(read_revision(self.archive, first_id), first)
            self.assertEqual(read_revision(self.archive, second_id), second)
            with self.assertRaisesRegex(ValueError, "Unknown draft revision ID"):
                read_revision(self.archive, "revision:missing")

    def test_replay_ignores_object_key_order_and_refuses_changed_content(self):
        original = load_preview()
        revision_id = archive_preview(self.archive)
        self.assertEqual(self.save_fixture(dict(reversed(original.items()))), revision_id)
        changed = load_preview()
        changed["articles"]["concept:attention"]["claim_ids"].reverse()
        with self.assertRaisesRegex(ValueError, "already identifies a different draft"):
            self.save_fixture(changed)
        self.assertEqual(read_revision(self.archive, revision_id), original)

    def test_validation_on_import_and_read(self):
        invalid = load_preview()
        invalid["review_status"] = "published"
        with self.assertRaisesRegex(ValueError, "needs_review"):
            self.save_fixture(invalid)
        self.assertFalse(self.archive.exists())
        revision_id = archive_preview(self.archive)
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute("UPDATE draft_revisions SET snapshot = ?", (json.dumps(invalid),))
        with self.assertRaisesRegex(ValueError, "needs_review"):
            read_revision(self.archive, revision_id)

    def test_archive_and_inbox_reject_each_others_files(self):
        inbox = self.directory / "inbox.sqlite3"
        init_db(inbox)
        payload = validate_job({"text": "synthetic private job"})
        _, job = queue_job(inbox, payload, "test-job")
        revision_id = archive_preview(self.archive)
        for path, operation in [(inbox, lambda: archive_preview(inbox)),
                                (inbox, lambda: read_revision(inbox, revision_id)),
                                (inbox, lambda: read_claim_evidence(inbox, revision_id, "claim:missing")),
                                (inbox, lambda: read_article(inbox, revision_id, "concept:attention")),
                                (self.archive, lambda: init_db(self.archive))]:
            with self.subTest(path=path.name):
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    operation()
                self.assertEqual(before, path.read_bytes())
        self.assertEqual(queue_job(inbox, payload, "test-job"), (200, job))
        with patch.dict(os.environ, ENCY4AI_DB=str(inbox)):
            self.assertEqual(read_revision(self.archive, revision_id), load_preview())

    def test_missing_inbox_path_legacy_file_and_future_version(self):
        with patch.dict(os.environ, ENCY4AI_DB=str(self.archive)):
            with self.assertRaisesRegex(ValueError, "separate file"):
                archive_preview(self.archive)
            with self.assertRaisesRegex(ValueError, "separate file"):
                read_claim_evidence(self.archive, "revision:missing", "claim:missing")
            with self.assertRaisesRegex(ValueError, "separate file"):
                read_article(self.archive, "revision:missing", "concept:attention")
        with self.assertRaises(sqlite3.OperationalError):
            read_article(self.archive, "revision:missing", "concept:attention")
        with self.assertRaises(sqlite3.OperationalError):
            read_revision(self.archive, "revision:missing")
        self.assertFalse(self.archive.exists())

        legacy = self.directory / "legacy.sqlite3"
        with closing(sqlite3.connect(legacy)) as db, db:
            db.execute("CREATE TABLE jobs (payload TEXT)")
        archive_preview(self.archive)
        with closing(sqlite3.connect(self.archive)) as db, db:
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        for path in (legacy, self.archive):
            with self.subTest(path=path.name):
                before = path.read_bytes()
                with self.assertRaisesRegex(ValueError, "unsupported schema"):
                    archive_preview(path)
                self.assertEqual(before, path.read_bytes())

    def test_concurrent_first_imports_store_one_revision(self):
        barrier = Barrier(2)

        def save():
            barrier.wait(timeout=5)
            return archive_preview(self.archive)

        with ThreadPoolExecutor(max_workers=2) as pool:
            writers = [pool.submit(save) for _ in range(2)]
            ids = [writer.result() for writer in writers]
        self.assertEqual(ids[0], ids[1])
        with closing(sqlite3.connect(self.archive)) as db:
            self.assertEqual(db.execute("SELECT revision_id FROM draft_revisions").fetchall(),
                             [(ids[0],)])
            self.assertEqual(db.execute("SELECT count(*) FROM draft_evidence").fetchone()[0], 3)

    def test_v1_backfill_keeps_each_claims_statement_editions_and_anchor_order(self):
        current = load_preview()
        older = load_preview()
        older["revision_id"] = "revision:test-older"
        attention = "claim:attention-in-transformer"
        source_id = "source:vaswani-nips-2017"
        older_claim = older["claims"][attention]
        older_claim["statement"] = "Synthetic archived claim."
        older["sources"][source_id]["attribution"] = "Synthetic historical attribution"
        older["sources"]["source:test"] = {
            "title": "Fixture source", "edition": "Fixture edition",
            "url": "https://example.invalid/test.pdf", "attribution": "Fixture author",
        }
        older_claim["evidence"] = [
            {"source_id": "source:test", "section": "7.1", "pdf_page": 2**63},
            {"source_id": source_id, "section": "2", "pdf_page": 3},
            {"source_id": "source:test", "section": "3", "pdf_page": 4},
        ]
        self.make_v1_archive(older, current)
        before = self.archive.read_bytes()
        self.assertEqual(read_revision(self.archive, older["revision_id"]), older)
        with self.assertRaisesRegex(ValueError, "Run save"):
            read_claim_evidence(self.archive, older["revision_id"], attention)
        with self.assertRaisesRegex(ValueError, "Run save"):
            read_article(self.archive, older["revision_id"], "concept:attention")
        self.assertEqual(self.archive.read_bytes(), before)

        revision_id = archive_preview(self.archive)
        self.assertEqual(archive_preview(self.archive), revision_id)
        indexed = self.archive.read_bytes()
        with patch("knowledge.preview.PREVIEW", self.directory / "absent.json"):
            for bundle in (current, older):
                revision = bundle["revision_id"]
                self.assertEqual(read_revision(self.archive, revision), bundle)
                self.assertEqual(read_article(self.archive, revision, "concept:attention")["edges"][0]["claim_id"],
                                 attention)
                for claim_id, claim in bundle["claims"].items():
                    trace = read_claim_evidence(self.archive, revision, claim_id)
                    self.assertEqual(trace, {
                        "revision_id": revision, "claim_id": claim_id, "review_status": "needs_review",
                        "kind": claim["kind"], "subject_id": claim["subject_id"], "statement": claim["statement"],
                        "evidence": [dict(anchor, source=bundle["sources"][anchor["source_id"]])
                                     for anchor in claim["evidence"]],
                    })
        for revision, claim in ((revision_id, "claim:missing"), ("revision:missing", attention)):
            with self.assertRaisesRegex(ValueError, "Unknown claim"):
                read_claim_evidence(self.archive, revision, claim)
        self.assertEqual(self.archive.read_bytes(), indexed)

    def test_reject_cross_revision_claim_and_source_references(self):
        revision = archive_preview(self.archive)
        other = load_preview()
        other["revision_id"] = "revision:synthetic"
        other["sources"]["source:other"] = other["sources"].pop("source:vaswani-nips-2017")
        for claim in other["claims"].values():
            claim["evidence"][0]["source_id"] = "source:other"
        other["claims"]["claim:other"] = other["claims"].pop("claim:transformer-encoder-decoder")
        other["articles"]["architecture:transformer"]["claim_ids"] = ["claim:other"]
        self.save_fixture(other)
        with self.assertRaisesRegex(ValueError, "Unknown claim"):
            read_claim_evidence(self.archive, revision, "claim:other")
        with closing(sqlite3.connect(self.archive)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            for claim_id, source_id in (("claim:other", "source:vaswani-nips-2017"),
                                        ("claim:attention-in-transformer", "source:other")):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                    db.execute("""INSERT INTO draft_evidence VALUES (?, ?, 1, ?, '1', '1')""",
                               (revision, claim_id, source_id))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v2_article_backfill_and_new_import_preserve_direction_order_and_citations(self):
        older = self.historical_graph_fixture()
        self.make_v2_archive(older)
        before = self.archive.read_bytes()
        older_id = older["revision_id"]
        old_trace = read_claim_evidence(self.archive, older_id, "claim:test-relation")
        with self.assertRaisesRegex(ValueError, "Run save"):
            read_article(self.archive, older_id, "concept:attention")
        self.assertEqual(self.archive.read_bytes(), before)

        current = load_preview()
        revision = archive_preview(self.archive)
        self.assertEqual(archive_preview(self.archive), revision)
        indexed = self.archive.read_bytes()
        self.assertEqual(read_claim_evidence(self.archive, older_id, "claim:test-relation"), old_trace)
        for bundle, claim_id in ((older, "claim:test-relation"), (current, "claim:attention-in-transformer")):
            claim = bundle["claims"][claim_id]
            relation = claim["relation"]
            edge = {"edge_id": relation["id"], "predicate": relation["predicate"],
                    "subject_id": claim["subject_id"], "object_id": relation["object_id"], "claim_id": claim_id}
            for article_id in (edge["subject_id"], edge["object_id"]):
                with self.subTest(revision=bundle["revision_id"], article=article_id):
                    article = read_article(self.archive, bundle["revision_id"], article_id)
                    self.assertEqual(article, {**bundle["articles"][article_id], "locale": "en",
                                               "revision_id": bundle["revision_id"], "article_id": article_id,
                                               "review_status": "needs_review", "edges": [edge]})
                    support_id = article["edges"][0]["claim_id"]
                    trace = read_claim_evidence(self.archive, article["revision_id"], support_id)
                    anchor = claim["evidence"][0]
                    source = bundle["sources"][anchor["source_id"]]
                    self.assertEqual(trace["evidence"], [dict(anchor, source=source)])
        for missing_revision, missing_article in ((revision, "architecture:test-model"),
                                                  ("revision:missing", "concept:attention")):
            with self.assertRaisesRegex(ValueError, "Unknown article"):
                read_article(self.archive, missing_revision, missing_article)
        self.assertEqual(self.archive.read_bytes(), indexed)

    def test_edge_requires_local_endpoints_and_support_from_its_own_subject(self):
        revision = archive_preview(self.archive)
        self.save_fixture(self.historical_graph_fixture())
        with closing(sqlite3.connect(self.archive)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            # The historical target and claim exist, but only in the other revision.
            for column, value in (("object_id", "architecture:test-model"),
                                  ("claim_id", "claim:test-relation"),
                                  ("subject_id", "concept:missing"),
                                  ("claim_id", "claim:transformer-encoder-decoder")):
                with self.subTest(column=column, value=value):
                    with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                        db.execute(f"UPDATE draft_edges SET {column} = ? WHERE revision_id = ?", (value, revision))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                db.execute("""INSERT INTO draft_article_claims VALUES (?, 'concept:attention',
                              'claim:transformer-encoder-decoder', 2)""", (revision,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "CHECK"):
                db.execute("UPDATE draft_edges SET predicate = 'built_on' WHERE revision_id = ?", (revision,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v2_upgrade_rolls_back_graph_index_on_revision_conflict(self):
        bundle = load_preview()
        revision = bundle["revision_id"]
        self.make_v2_archive(bundle)
        before = self.archive.read_bytes()
        bundle["articles"]["concept:attention"]["title"] = "Changed title with the same revision ID"
        with self.assertRaisesRegex(ValueError, "already identifies"):
            self.save_fixture(bundle)
        self.assertEqual(self.archive.read_bytes(), before)
        trace = read_claim_evidence(self.archive, revision, "claim:attention-in-transformer")
        self.assertEqual(trace["evidence"][0]["pdf_page"], 5)
        self.assertEqual(archive_preview(self.archive), revision)
        self.assertEqual(read_article(self.archive, revision, "concept:attention")["title"], "Attention")

    def test_revision_without_relation_has_no_incident_edges(self):
        archive_preview(self.archive)
        other = load_preview()
        other["revision_id"] = "revision:test-no-relation"
        del other["claims"]["claim:attention-in-transformer"]["relation"]
        revision = self.save_fixture(other)
        for article_id, article in other["articles"].items():
            result = read_article(self.archive, revision, article_id)
            self.assertEqual(result["edges"], [])
            self.assertEqual(result["claim_ids"], article["claim_ids"])

    def test_article_lookup_returns_only_incident_edges(self):
        bundle = self.historical_graph_fixture()
        bundle["articles"]["concept:test-component"] = {
            "title": "Test component", "claim_ids": ["claim:test-component"], "reading_prompt": "Test prompt",
        }
        bundle["claims"]["claim:test-component"] = {
            "subject_id": "concept:test-component", "kind": "author_claim", "statement": "Synthetic component.",
            "relation": {"id": "edge:test-component", "predicate": "part_of", "object_id": "architecture:test-model"},
            "evidence": [{"source_id": "source:test-graph", "section": "1", "pdf_page": 1}],
        }
        revision = self.save_fixture(bundle)
        original_edge = bundle["claims"]["claim:test-relation"]["relation"]["id"]
        for article_id, expected in (("concept:attention", [original_edge]),
                                     ("concept:test-component", ["edge:test-component"]),
                                     ("architecture:test-model", [original_edge, "edge:test-component"])):
            with self.subTest(article=article_id):
                edges = read_article(self.archive, revision, article_id)["edges"]
                self.assertEqual([edge["edge_id"] for edge in edges], expected)

    def test_invalid_legacy_snapshot_rolls_back_backfill_and_version(self):
        valid = load_preview()
        invalid = load_preview()
        invalid["revision_id"] = "revision:invalid"
        invalid["claims"]["claim:attention-in-transformer"]["evidence"][0]["source_id"] = "source:absent"
        self.make_v1_archive(valid, invalid)
        before = self.archive.read_bytes()
        with self.assertRaisesRegex(ValueError, "known source"):
            archive_preview(self.archive)
        self.assertEqual(self.archive.read_bytes(), before)
        self.assertEqual(read_revision(self.archive, valid["revision_id"]), valid)

    def test_interrupted_index_write_rolls_back_new_snapshot_and_allows_retry(self):
        original_id = archive_preview(self.archive)
        other = load_preview()
        other["revision_id"] = "revision:test-retry"

        def omit_sources(db, bundle):
            index_bundle(db, dict(bundle, sources={}))

        with patch("knowledge.revisions.index_bundle", omit_sources):
            with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                self.save_fixture(other)
        with closing(sqlite3.connect(self.archive)) as db:
            for table in ("draft_revisions", "draft_claims", "draft_sources", "draft_evidence"):
                self.assertEqual(db.execute(f"SELECT DISTINCT revision_id FROM {table}").fetchall(),
                                 [(original_id,)])
        other_id = self.save_fixture(other)
        trace = read_claim_evidence(self.archive, other_id, "claim:attention-in-transformer")
        self.assertEqual(trace["evidence"][0]["pdf_page"], 5)

    def test_failed_first_insert_rolls_back_schema_and_can_retry(self):
        connect = sqlite3.connect

        def deny_insert(action, table, column, database, source):
            if action == sqlite3.SQLITE_INSERT and table == "draft_revisions":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        def interrupted_connect(*args, **kwargs):
            db = connect(*args, **kwargs)
            db.set_authorizer(deny_insert)
            return db

        with patch("knowledge.revisions.sqlite3.connect", interrupted_connect):
            with self.assertRaises(sqlite3.DatabaseError):
                archive_preview(self.archive)
        with closing(connect(self.archive)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_schema").fetchone())
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
        revision_id = archive_preview(self.archive)
        self.assertEqual(read_revision(self.archive, revision_id), load_preview())
