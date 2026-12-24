import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

from api.job_migrations import SCHEMA_VERSION, migrate_jobs
from api.server import Handler, OPENAPI, init_db, job_transaction, queue_job, validate


# Freeze the layout shipped before the first migration, independent of the new schema.
BOOTSTRAP = """CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY, status TEXT NOT NULL, visibility TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, payload TEXT NOT NULL,
    fingerprint TEXT NOT NULL, idem_key TEXT UNIQUE)"""

# Upstream api/server.py at 1f7e7349, alongside the original jobs layout.
WORKER_PROCESSING = """CREATE TABLE job_processing (
    job_id TEXT PRIMARY KEY REFERENCES jobs(job_id), attempts INTEGER NOT NULL,
    lease_token TEXT, eligible_at REAL NOT NULL, result TEXT)"""
WORKER_INDEX = "CREATE INDEX jobs_queue ON jobs(status, created_at, job_id)"


def deny_version_write(action, name, value, database, source):
    if action == sqlite3.SQLITE_PRAGMA and name == "user_version" and value is not None:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


class JobMigrationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "inbox.sqlite3"
        self.payload = validate({"text": "合成测试", "note": "fixture"})

    def assert_visibility_guard(self):
        with job_transaction(self.path) as db:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "remain private"):
                db.execute("""INSERT INTO jobs VALUES
                              ('other', 'queued', 'public', '', '', '', '', NULL)""")
            with self.assertRaisesRegex(sqlite3.IntegrityError, "remain private"):
                db.execute("UPDATE jobs SET visibility='public'")
            self.assertEqual(db.execute("SELECT visibility FROM jobs").fetchone()[0], "private")

    def test_legacy_upgrade_preserves_job_replay_and_visibility(self):
        with job_transaction(self.path) as db:
            db.execute(BOOTSTRAP)
        code, job = queue_job(self.path, self.payload, "original")
        self.assertEqual(code, 202)
        with job_transaction(self.path) as db:
            original = tuple(db.execute("SELECT * FROM jobs").fetchone())

        init_db(self.path)
        init_db(self.path)

        with job_transaction(self.path) as db:
            self.assertEqual(tuple(db.execute("SELECT * FROM jobs").fetchone()), original)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
        self.assertEqual(queue_job(self.path, self.payload, "original"), (200, job))
        self.assertEqual(queue_job(self.path, validate({"text": "different"}), "original")[0], 409)
        self.assertEqual(set(job), {"job_id", "status", "visibility", "created_at", "updated_at"})
        self.assert_visibility_guard()

    def test_worker_upgrade_preserves_leases_retries_results_and_v1_responses(self):
        records = [
            ("queued", None),
            ("queued", (1, None, 105.5, None)),
            ("extracting", (2, "fixture-lease", 130.5, None)),
            ("proposed", (1, None, 101.5, '{"status": "proposed", "fixture": "合成"}')),
            ("deferred", (1, None, 101.5, '{"status": "deferred_private_input"}')),
            ("failed", (3, None, 102.5, '{"status": "model_unavailable"}')),
        ]
        with job_transaction(self.path) as db:
            db.execute(BOOTSTRAP)
            db.execute(WORKER_PROCESSING)
            db.execute(WORKER_INDEX)
        jobs = []
        for i, (status, processing) in enumerate(records):
            _, job = queue_job(self.path, self.payload, str(i))
            jobs.append(job | {"status": status})
            with job_transaction(self.path) as db:
                db.execute("UPDATE jobs SET status=? WHERE job_id=?", (status, job["job_id"]))
                if processing is not None:
                    db.execute("INSERT INTO job_processing VALUES (?,?,?,?,?)", (job["job_id"], *processing))

        def snapshot(db):
            return (db.execute("SELECT * FROM jobs ORDER BY job_id").fetchall(),
                    db.execute("SELECT * FROM job_processing ORDER BY job_id").fetchall(),
                    db.execute("SELECT sql FROM sqlite_schema WHERE name='jobs_queue'").fetchone())

        with job_transaction(self.path) as db:
            before = snapshot(db)
        init_db(self.path)
        init_db(self.path)
        with job_transaction(self.path) as db:
            self.assertEqual(snapshot(db), before)
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assert_visibility_guard()

        def get(path):
            handler = object.__new__(Handler)
            handler.path = path
            handler.server = SimpleNamespace(db_path=self.path, token="fixture")
            handler.headers = {"Authorization": "Bearer fixture"}
            handler.reply = Mock()
            handler.do_GET()
            handler.reply.assert_called_once()
            return handler.reply.call_args.args

        schema = json.loads(OPENAPI.read_text(encoding="utf-8"))["components"]["schemas"]["Job"]
        for i, job in enumerate(jobs):
            with self.subTest(status=job["status"], i=i):
                self.assertEqual(queue_job(self.path, self.payload, str(i)), (200, job))
                path = "/api/v1/jobs/" + job["job_id"]
                self.assertEqual(get(path), (200, job))
                processing = records[i][1]
                raw = processing[-1] if processing else None
                expected = (200, job | {"result": json.loads(raw)}) if raw else (202, job)
                self.assertEqual(get(path + "/result"), expected)
                self.assertEqual(set(job), {"job_id", "status", "visibility", "created_at", "updated_at"})
                self.assertIn(job["status"], schema["properties"]["status"]["enum"])
        self.assertEqual(queue_job(self.path, validate({"text": "different"}), "0")[0], 409)

    def test_worker_lease_can_finish_after_interrupted_upgrade_and_retry(self):
        with job_transaction(self.path) as db:
            db.execute(BOOTSTRAP)
            db.execute(WORKER_PROCESSING)
            db.execute(WORKER_INDEX)
        _, job = queue_job(self.path, self.payload, "leased")
        with job_transaction(self.path) as db:
            db.execute("UPDATE jobs SET status='extracting' WHERE job_id=?", (job["job_id"],))
            db.execute("INSERT INTO job_processing VALUES (?,2,'fixture-lease',130.5,NULL)", (job["job_id"],))
            before = list(db.iterdump())
        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.path) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.path) as db:
            self.assertEqual(list(db.iterdump()), before)
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)

        init_db(self.path)
        with job_transaction(self.path) as db:
            # The worker finishes only while its lease token and deadline still match.
            updated = db.execute("""UPDATE job_processing SET lease_token=NULL, eligible_at=?, result=?
                                    WHERE job_id=? AND lease_token=? AND eligible_at > ?""",
                                 (120, '{"status":"proposed"}', job["job_id"], "fixture-lease", 120))
            self.assertEqual(updated.rowcount, 1)
            db.execute("UPDATE jobs SET status='proposed' WHERE job_id=?", (job["job_id"],))
        self.assertEqual(queue_job(self.path, self.payload, "leased"), (200, job | {"status": "proposed"}))

    def test_worker_schema_and_unattached_results_rejected_atomically(self):
        bad_schema = "Unrecognized worker processing schema"
        missing_job = "Worker processing rows must belong to an existing inbox job"
        cases = [
            ("wrong-column", WORKER_PROCESSING.replace("eligible_at REAL", "eligible_at TEXT"), (), bad_schema),
            ("missing-pk", WORKER_PROCESSING.replace(" PRIMARY KEY", ""), (), bad_schema),
            ("missing-fk", WORKER_PROCESSING.replace(" REFERENCES jobs(job_id)", ""), (), bad_schema),
            ("missing-parent", WORKER_PROCESSING, ("absent",), missing_job),
            ("null-parent", WORKER_PROCESSING, (None,), missing_job),
        ]
        for name, schema, orphan_ids, error in cases:
            with self.subTest(name=name):
                path = self.path.with_name(name)
                with job_transaction(path) as db:
                    db.execute("PRAGMA foreign_keys = OFF")  # Upstream connection default.
                    db.execute(BOOTSTRAP)
                    db.execute(schema)
                    db.execute(WORKER_INDEX)
                    for job_id in orphan_ids:
                        db.execute("INSERT INTO job_processing VALUES (?,1,NULL,0,'fixture result')", (job_id,))
                    original = list(db.iterdump())
                with self.assertRaisesRegex(ValueError, f"^{error}$"):
                    init_db(path)
                with job_transaction(path) as db:
                    self.assertEqual(list(db.iterdump()), original)
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
                    self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], 0)

    def test_simultaneous_fresh_starts_install_one_schema(self):
        barrier = Barrier(2)

        def start():
            barrier.wait(timeout=5)
            init_db(self.path)

        with ThreadPoolExecutor(max_workers=2) as pool:
            starts = [pool.submit(start) for _ in range(2)]
            for task in starts:
                task.result()
        self.assertEqual(queue_job(self.path, self.payload, None)[0], 202)
        self.assert_visibility_guard()

    def test_interrupted_v1_upgrade_preserves_jobs_and_guards_then_retries(self):
        with job_transaction(self.path) as db:
            db.execute(BOOTSTRAP)
            for name, event in (("insert", "INSERT"), ("update", "UPDATE OF visibility")):
                db.execute(f"""CREATE TRIGGER jobs_private_{name} BEFORE {event} ON jobs
                               WHEN NEW.visibility COLLATE BINARY IS NOT 'private'
                               BEGIN SELECT RAISE(ABORT, 'Inbox jobs must remain private'); END""")
            db.execute("PRAGMA application_id = 0x454E4359")
            db.execute("PRAGMA user_version = 1")
        _, original = queue_job(self.path, self.payload, "original")

        with self.assertRaises(sqlite3.DatabaseError), job_transaction(self.path) as db:
            db.set_authorizer(deny_version_write)
            migrate_jobs(db)
        with job_transaction(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_schema WHERE name='proposals'").fetchone())
        init_db(self.path)
        init_db(self.path)
        self.assert_visibility_guard()
        self.assertEqual(queue_job(self.path, self.payload, "original"), (200, original))
        with job_transaction(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM proposals").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)

    def test_legacy_visibility_conflict_preserves_original_row(self):
        with job_transaction(self.path) as db:
            db.execute(BOOTSTRAP)
            db.execute("""INSERT INTO jobs VALUES
                          ('id', 'queued', 'public', '', '', ?, '', NULL)""", (self.payload,))
        with self.assertRaisesRegex(ValueError, "^Existing inbox jobs must have private visibility$"):
            init_db(self.path)
        with job_transaction(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            row = db.execute("SELECT visibility, payload FROM jobs").fetchone()
            self.assertEqual(tuple(row), ("public", self.payload))

    def test_interrupted_migration_rolls_back_ddl_then_retries(self):
        # Simulate failure at the last write, after the table, triggers and file ID.
        with self.assertRaises(sqlite3.DatabaseError):
            with job_transaction(self.path) as db:
                db.set_authorizer(deny_version_write)
                migrate_jobs(db)
        with job_transaction(self.path) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(), [])
            self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
        init_db(self.path)
        self.assertEqual(queue_job(self.path, self.payload, None)[0], 202)

    def test_other_database_and_newer_version_are_left_intact(self):
        cases = [
            ("foreign", "PRAGMA application_id=123", 0, 123),
            ("future", f"PRAGMA user_version={SCHEMA_VERSION + 1}", SCHEMA_VERSION + 1, 0),
            ("wrong-table", "CREATE TABLE another (value TEXT)", 0, 0),
            ("incompatible-jobs", BOOTSTRAP.replace("idem_key TEXT UNIQUE", "idem_key TEXT"), 0, 0),
        ]
        for name, setup, version, owner in cases:
            with self.subTest(name=name):
                path = self.path.with_name(name)
                with job_transaction(path) as db:
                    db.execute(setup)
                    schema = db.execute("SELECT * FROM sqlite_schema").fetchall()
                with self.assertRaises(ValueError):
                    init_db(path)
                with job_transaction(path) as db:
                    self.assertEqual(db.execute("SELECT * FROM sqlite_schema").fetchall(), schema)
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], version)
                    self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0], owner)
