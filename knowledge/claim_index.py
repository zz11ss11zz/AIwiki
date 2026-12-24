"""Revision-local claim and citation index derived from validated draft bundles."""


def create_index(db):
    db.execute("""CREATE TABLE draft_claims (
        revision_id TEXT NOT NULL REFERENCES draft_revisions(revision_id),
        claim_id TEXT NOT NULL, review_status TEXT NOT NULL CHECK (review_status = 'needs_review'),
        subject_id TEXT NOT NULL, kind TEXT NOT NULL, statement TEXT NOT NULL,
        PRIMARY KEY (revision_id, claim_id)
    )""")
    db.execute("""CREATE TABLE draft_sources (
        revision_id TEXT NOT NULL REFERENCES draft_revisions(revision_id),
        source_id TEXT NOT NULL, title TEXT NOT NULL, attribution TEXT NOT NULL,
        edition TEXT NOT NULL, url TEXT NOT NULL, PRIMARY KEY (revision_id, source_id)
    )""")
    db.execute("""CREATE TABLE draft_evidence (
        revision_id TEXT NOT NULL, claim_id TEXT NOT NULL,
        position INTEGER NOT NULL CHECK (position >= 0),
        source_id TEXT NOT NULL, section TEXT NOT NULL,
        pdf_page TEXT NOT NULL CHECK (pdf_page GLOB '[1-9]*' AND pdf_page NOT GLOB '*[^0-9]*'),
        PRIMARY KEY (revision_id, claim_id, position),
        FOREIGN KEY (revision_id, claim_id) REFERENCES draft_claims(revision_id, claim_id),
        FOREIGN KEY (revision_id, source_id) REFERENCES draft_sources(revision_id, source_id)
    )""")


def index_bundle(db, bundle):
    revision_id = bundle["revision_id"]
    db.executemany("""INSERT INTO draft_sources
                      (revision_id, source_id, title, attribution, edition, url)
                      VALUES (?, ?, ?, ?, ?, ?)""",
                   ((revision_id, source_id, source["title"], source["attribution"],
                     source["edition"], source["url"])
                    for source_id, source in bundle["sources"].items()))
    for claim_id, claim in bundle["claims"].items():
        db.execute("""INSERT INTO draft_claims
                      (revision_id, claim_id, review_status, subject_id, kind, statement)
                      VALUES (?, ?, ?, ?, ?, ?)""",
                   (revision_id, claim_id, bundle["review_status"], claim["subject_id"],
                    claim["kind"], claim["statement"]))
        for position, anchor in enumerate(claim["evidence"]):
            # The v1 preview accepts positive page numbers beyond SQLite's signed integer range.
            db.execute("""INSERT INTO draft_evidence
                          (revision_id, claim_id, position, source_id, section, pdf_page)
                          VALUES (?, ?, ?, ?, ?, ?)""",
                       (revision_id, claim_id, position, anchor["source_id"],
                        anchor["section"], str(anchor["pdf_page"])))


def lookup_evidence(db, revision_id, claim_id):
    rows = db.execute("""SELECT c.review_status, c.subject_id, c.kind, c.statement,
                                e.section, e.pdf_page, s.source_id, s.title, s.attribution,
                                s.edition, s.url
                         FROM draft_claims c
                         JOIN draft_evidence e USING (revision_id, claim_id)
                         JOIN draft_sources s USING (revision_id, source_id)
                         WHERE c.revision_id = ? AND c.claim_id = ?
                         ORDER BY e.position""", (revision_id, claim_id)).fetchall()
    if not rows:
        raise ValueError("Unknown claim in the requested draft revision")
    claim = {key: rows[0][key] for key in ("review_status", "subject_id", "kind", "statement")}
    evidence = []
    for row in rows:
        source = {key: row[key] for key in ("title", "attribution", "edition", "url")}
        evidence.append({"source_id": row["source_id"], "section": row["section"],
                         "pdf_page": int(row["pdf_page"]), "source": source})
    return {"revision_id": revision_id, "claim_id": claim_id, **claim, "evidence": evidence}
