import io
import json
import sqlite3
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from api.server import Handler, init_db, job_transaction


class GatewayStorageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "queue.sqlite3"

    def test_handles_closed_before_replies(self):
        # Retain every real handle so garbage collection cannot hide a leak.
        handles = []
        connect = sqlite3.connect

        def track_connection(*args, **kwargs):
            handle = connect(*args, **kwargs)
            self.addCleanup(handle.close)
            handles.append(handle)
            return handle

        def check_closed():
            self.assertEqual(len(handles), 1)
            with self.assertRaises(sqlite3.ProgrammingError):
                handles.pop().execute("SELECT 1")

        def request(path, payload=None):
            handler = object.__new__(Handler)
            handler.path = path
            handler.server = SimpleNamespace(db_path=self.path, token="fixture")
            handler.headers = Message()
            handler.headers["Authorization"] = "Bearer fixture"
            handler.reply = Mock(side_effect=lambda *args: check_closed())
            if payload is None:
                handler.do_GET()
            else:
                body = json.dumps(payload).encode()
                handler.rfile = io.BytesIO(body)
                handler.headers["Content-Type"] = "application/json"
                handler.headers["Content-Length"] = str(len(body))
                handler.headers["Idempotency-Key"] = "fixture"
                handler.do_POST()
            handler.reply.assert_called_once()
            return handler.reply.call_args.args

        with patch("api.server.sqlite3.connect", side_effect=track_connection):
            init_db(self.path)
            check_closed()
            payload = {"text": "synthetic fixture"}
            code, job = request("/api/v1/inbox", payload)
            self.assertEqual(code, 202)
            self.assertEqual(request("/api/v1/inbox", payload), (200, job))
            self.assertEqual(request("/api/v1/inbox", {"text": "changed"})[0], 409)
            self.assertEqual(request("/api/v1/jobs/" + job["job_id"]), (200, job))

    def test_transaction_rolls_back_and_closes_on_error(self):
        with job_transaction(self.path) as db:
            db.execute("CREATE TABLE entries (value TEXT)")
            db.execute("INSERT INTO entries VALUES ('kept')")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with self.assertRaises(RuntimeError):
            with job_transaction(self.path) as db:
                db.execute("INSERT INTO entries VALUES ('rolled back')")
                raise RuntimeError("abort fixture transaction")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with job_transaction(self.path) as db:
            values = [row["value"] for row in db.execute("SELECT value FROM entries")]
        self.assertEqual(values, ["kept"])
