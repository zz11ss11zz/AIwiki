"""SQLite schema for the gateway's dedicated private inbox file."""

APPLICATION_ID = 0x454E4359  # ENCY in the SQLite file header
SCHEMA_VERSION = 14

CREATE_JOBS = """CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY, status TEXT NOT NULL, visibility TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    payload TEXT NOT NULL, fingerprint TEXT NOT NULL, idem_key TEXT UNIQUE
)"""


def migrate_jobs(db):
    """Called inside job_transaction. Serialize the version check with the DDL."""
    db.execute("BEGIN IMMEDIATE")
    owner = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if (owner, version) == (APPLICATION_ID, SCHEMA_VERSION):
        return
    if (owner, version) == (0, 0):
        _install_jobs(db)
    elif owner != APPLICATION_ID or not 1 <= version < SCHEMA_VERSION:
        raise ValueError("Unsupported inbox database identity or schema version")

    if version < 2:
        _install_proposals(db)
    if version < 3:
        db.execute("ALTER TABLE proposals ADD COLUMN worker_evidence TEXT")
    if version < 4:
        _install_correction_requests(db)
    if version < 5:
        _install_proposal_revisions(db)
    if version < 6:
        db.execute("""ALTER TABLE proposal_correction_requests ADD COLUMN
                      target_revision_id TEXT REFERENCES proposal_revisions(revision_id)""")
    if version < 7:
        _install_evidence_assessments(db)
    if version < 8:
        _install_revision_decisions(db)
    if version < 9:
        db.execute("""CREATE TABLE proposal_decision_withdrawals (
            revision_id TEXT PRIMARY KEY NOT NULL REFERENCES proposal_revision_decisions(revision_id),
            rationale TEXT NOT NULL,
            recorded_at TEXT NOT NULL
        )""")
    if version < 10:
        _install_proposal_comparisons(db)
    if version < 11:
        _install_proposal_receipts(db)
    if version < 12:
        db.execute("""CREATE TABLE reflection_concept_links (
            job_id TEXT NOT NULL REFERENCES jobs(job_id),
            revision_id TEXT NOT NULL,
            concept_id TEXT NOT NULL CHECK (concept_id GLOB 'concept:*'),
            rationale TEXT NOT NULL,
            evidence_needed TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility = 'private'),
            PRIMARY KEY (job_id, revision_id, concept_id)
        )""")
    if version < 13:
        db.execute("""CREATE TABLE reflection_learning_actions (
            sequence INTEGER PRIMARY KEY,
            action_id TEXT NOT NULL UNIQUE,
            job_id TEXT NOT NULL,
            revision_id TEXT NOT NULL,
            concept_id TEXT NOT NULL,
            action_kind TEXT NOT NULL CHECK (action_kind IN ('read', 'compare', 'experiment', 'revisit', 'defer')),
            instruction TEXT NOT NULL,
            rationale TEXT NOT NULL,
            suggested_at TEXT NOT NULL,
            completed_at TEXT,
            visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility = 'private'),
            FOREIGN KEY (job_id, revision_id, concept_id)
                REFERENCES reflection_concept_links(job_id, revision_id, concept_id)
        )""")
        db.execute("CREATE INDEX learning_actions_by_job ON reflection_learning_actions(job_id, sequence)")
    if version < 14:
        _install_experiment_attempts(db)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _install_experiment_attempts(db):
    # The composite reference also prevents changing a cited experiment into another action kind.
    db.execute("CREATE UNIQUE INDEX learning_action_kind ON reflection_learning_actions(action_id, action_kind)")
    db.execute("""CREATE TABLE experiment_attempts (
        sequence INTEGER PRIMARY KEY,
        attempt_id TEXT NOT NULL UNIQUE,
        action_id TEXT NOT NULL,
        action_kind TEXT NOT NULL DEFAULT 'experiment' CHECK (action_kind = 'experiment'),
        attempted_on TEXT NOT NULL,
        tested_version TEXT,
        outcome TEXT NOT NULL CHECK (outcome IN ('succeeded', 'failed', 'inconclusive')),
        observations TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility = 'private'),
        FOREIGN KEY (action_id, action_kind) REFERENCES reflection_learning_actions(action_id, action_kind)
    )""")
    db.execute("CREATE INDEX attempts_by_action ON experiment_attempts(action_id, sequence)")


def _install_proposal_receipts(db):
    db.execute("""CREATE TABLE proposal_receipts (
        sequence INTEGER PRIMARY KEY,
        proposal_id TEXT NOT NULL UNIQUE REFERENCES proposals(proposal_id)
    )""")
    # Older inboxes recorded only the implicit row order of the append-only proposals.
    db.execute("""INSERT INTO proposal_receipts (proposal_id)
                  SELECT proposal_id FROM proposals ORDER BY rowid""")
    db.execute("""CREATE TRIGGER record_proposal_receipt AFTER INSERT ON proposals
                  BEGIN INSERT INTO proposal_receipts (proposal_id) VALUES (NEW.proposal_id); END""")


def _install_proposal_comparisons(db):
    db.execute("""CREATE TABLE proposal_comparisons (
        sequence INTEGER PRIMARY KEY,
        comparison_id TEXT NOT NULL UNIQUE,
        first_proposal_id TEXT NOT NULL REFERENCES proposals(proposal_id),
        second_proposal_id TEXT NOT NULL REFERENCES proposals(proposal_id),
        finding TEXT NOT NULL CHECK (finding IN ('agree', 'conflict')),
        rationale TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        CHECK (first_proposal_id <> second_proposal_id)
    )""")
    db.execute("""CREATE INDEX comparisons_by_pair
                  ON proposal_comparisons(first_proposal_id, second_proposal_id, sequence)""")


def _install_revision_decisions(db):
    # SQLite requires a unique parent key for the same-edit foreign key below.
    db.execute("""CREATE UNIQUE INDEX assessment_for_edit
                  ON proposal_evidence_assessments(revision_id, assessment_id)""")
    db.execute("""CREATE TABLE proposal_revision_decisions (
        revision_id TEXT PRIMARY KEY NOT NULL,
        last_assessment_id TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK (outcome IN ('approved', 'rejected')),
        rationale TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        FOREIGN KEY (revision_id, last_assessment_id)
            REFERENCES proposal_evidence_assessments(revision_id, assessment_id)
    )""")


def _install_evidence_assessments(db):
    db.execute("""CREATE TABLE proposal_evidence_assessments (
        sequence INTEGER PRIMARY KEY,
        assessment_id TEXT NOT NULL UNIQUE,
        revision_id TEXT NOT NULL REFERENCES proposal_revisions(revision_id),
        citation TEXT NOT NULL,
        finding TEXT NOT NULL CHECK (finding IN ('supports', 'contradicts', 'insufficient')),
        rationale TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX assessments_by_revision ON proposal_evidence_assessments(revision_id, sequence)")


def _install_proposal_revisions(db):
    db.execute("""CREATE TABLE proposal_revisions (
        sequence INTEGER PRIMARY KEY,
        revision_id TEXT NOT NULL UNIQUE,
        request_id TEXT NOT NULL REFERENCES proposal_correction_requests(request_id),
        suggested_change TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX revisions_by_request ON proposal_revisions(request_id, sequence)")


def _install_correction_requests(db):
    db.execute("""CREATE TABLE proposal_correction_requests (
        sequence INTEGER PRIMARY KEY,
        request_id TEXT NOT NULL UNIQUE,
        proposal_id TEXT NOT NULL REFERENCES proposals(proposal_id),
        feedback TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX corrections_by_proposal ON proposal_correction_requests(proposal_id, sequence)")


def _install_proposals(db):
    db.execute("""CREATE TABLE proposals (
        proposal_id TEXT PRIMARY KEY NOT NULL,
        job_id TEXT NOT NULL REFERENCES jobs(job_id),
        base_claim TEXT NOT NULL,
        suggested_change TEXT NOT NULL,
        visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility = 'private'),
        review_status TEXT NOT NULL DEFAULT 'needs_review' CHECK (review_status = 'needs_review')
    )""")


def _install_jobs(db):
    tables = db.execute("""SELECT name FROM sqlite_schema
                           WHERE type IN ('table', 'view') AND name NOT GLOB 'sqlite_*'""")
    names = {row[0] for row in tables}
    if not names:
        db.execute(CREATE_JOBS)
    elif names not in ({"jobs"}, {"jobs", "job_processing"}) or not _is_bootstrap_jobs(db):
        raise ValueError("Unrecognized unversioned inbox schema")
    if "job_processing" in names:
        _check_worker_processing(db)

    if db.execute("SELECT 1 FROM jobs WHERE visibility COLLATE BINARY IS NOT 'private' LIMIT 1").fetchone():
        raise ValueError("Existing inbox jobs must have private visibility")

    # Preserve the eight-column layout, including the old gateway's positional INSERT.
    for name, event in (("insert", "INSERT"), ("update", "UPDATE OF visibility")):
        db.execute(f"""CREATE TRIGGER jobs_private_{name}
                       BEFORE {event} ON jobs WHEN NEW.visibility COLLATE BINARY IS NOT 'private'
                       BEGIN SELECT RAISE(ABORT, 'Inbox jobs must remain private'); END""")
    db.execute(f"PRAGMA application_id = {APPLICATION_ID}")


def _check_worker_processing(db):
    columns = db.execute("""SELECT name, upper(type), "notnull", pk, hidden, dflt_value
                            FROM pragma_table_xinfo('job_processing') ORDER BY cid""")
    if [tuple(row) for row in columns] != [
        ("job_id", "TEXT", 0, 1, 0, None),
        ("attempts", "INTEGER", 1, 0, 0, None),
        ("lease_token", "TEXT", 0, 0, 0, None),
        ("eligible_at", "REAL", 1, 0, 0, None),
        ("result", "TEXT", 0, 0, 0, None),
    ]:
        raise ValueError("Unrecognized worker processing schema")

    references = db.execute("""SELECT "table", "from", "to", on_update, on_delete
                               FROM pragma_foreign_key_list('job_processing')""")
    if [tuple(row) for row in references] != [("jobs", "job_id", "job_id", "NO ACTION", "NO ACTION")]:
        raise ValueError("Unrecognized worker processing schema")

    # Upstream connections did not enable foreign keys. SQLite also permits NULL
    # in this TEXT PRIMARY KEY. Every existing result or lease needs a parent job.
    if db.execute("""SELECT 1 FROM job_processing AS p WHERE NOT EXISTS (
                         SELECT 1 FROM jobs WHERE jobs.job_id = p.job_id) LIMIT 1""").fetchone():
        raise ValueError("Worker processing rows must belong to an existing inbox job")


def _is_bootstrap_jobs(db):
    columns = db.execute("PRAGMA table_info(jobs)").fetchall()
    names = [column["name"] for column in columns]
    if names != ["job_id", "status", "visibility", "created_at", "updated_at",
                 "payload", "fingerprint", "idem_key"]:
        return False
    for column in columns:
        required = column["name"] not in ("job_id", "idem_key")
        primary = column["name"] == "job_id"
        if (column["type"].upper(), column["notnull"], column["pk"]) != ("TEXT", required, primary):
            return False
    # A composite or partial index would allow duplicate idempotency keys.
    for index in db.execute("PRAGMA index_list(jobs)"):
        if index["unique"] and not index["partial"]:
            keys = db.execute("SELECT name FROM pragma_index_info(?)", (index["name"],))
            if [row[0] for row in keys] == ["idem_key"]:
                return True
    return False
