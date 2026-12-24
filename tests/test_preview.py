import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from knowledge.preview import load_preview, validate


class ReaderPreviewTest(unittest.TestCase):
    def test_reader_can_trace_the_scoped_edge_to_the_paper(self):
        preview = load_preview()
        article = preview["articles"]["concept:attention"]
        claim = preview["claims"][article["claim_ids"][1]]
        self.assertEqual(claim["relation"]["predicate"], "part_of")
        target = preview["articles"][claim["relation"]["object_id"]]
        self.assertEqual(target["title"], "Transformer")
        evidence, = claim["evidence"]
        source = preview["sources"][evidence["source_id"]]
        self.assertEqual((source["title"], evidence["section"], evidence["pdf_page"]),
                         ("Attention Is All You Need", "3.2.3", 5))
        self.assertIn("NIPS 2017", source["edition"])
        self.assertEqual(preview["review_status"], "needs_review")

    def test_rejects_broken_links_scope_and_private_fields(self):
        attention = ("articles", "concept:attention")
        claim = ("claims", "claim:attention-in-transformer")
        anchor = claim + ("evidence", 0)
        source = ("sources", "source:vaswani-nips-2017")
        cases = [
            (("schema_version",), True),
            (("review_status",), "published"),
            (attention + ("claim_ids",), ["claim:unknown"]),
            (attention + ("claim_ids",), ["claim:transformer-encoder-decoder"]),
            (attention + ("claim_ids",), ["claim:attention-in-transformer"]),
            (claim + ("kind",), "verified"),
            (claim + ("evidence",), []),
            (anchor + ("source_id",), "source:unknown"),
            (anchor + ("section",), " "),
            (anchor + ("pdf_page",), 0),
            (source + ("edition",), ""),
            (source + ("url",), "file:///fixture"),
            (claim + ("relation", "object_id"), "architecture:unknown"),
            (claim + ("relation", "object_id"), "concept:attention"),
            (claim + ("relation", "predicate"), "prerequisite_for"),
            (("inbox",), []),
            (attention + ("note",), "synthetic"),
            (anchor + ("payload",), "synthetic"),
        ]
        for path, value in cases:
            with self.subTest(path=path, value=value):
                preview = load_preview()
                record = preview
                for key in path[:-1]:
                    record = record[key]
                record[path[-1]] = value
                with self.assertRaises(ValueError):
                    validate(preview)

    def test_duplicate_json_ids_are_rejected_before_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.json"
            path.write_text('{"claims":{"claim:one":{}, "claim:one":{}}}', encoding="utf-8")
            with patch("knowledge.preview.PREVIEW", path):
                with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                    load_preview()

    def test_preview_is_independent_of_private_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "inbox.sqlite3"
            db_path.write_text("synthetic-private-marker", encoding="utf-8")
            with patch.dict(os.environ, ENCY4AI_DB=str(db_path)), patch("sqlite3.connect") as connect:
                self.assertNotIn("synthetic-private-marker", json.dumps(load_preview()))
                connect.assert_not_called()
