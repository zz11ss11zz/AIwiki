"""Revision-local article membership and claim-backed directed edges."""


def create_article_index(db):
    db.execute("""CREATE TABLE draft_articles (
        revision_id TEXT NOT NULL REFERENCES draft_revisions(revision_id),
        article_id TEXT NOT NULL, title TEXT NOT NULL, reading_prompt TEXT NOT NULL,
        locale TEXT NOT NULL CHECK (locale = 'en'),
        review_status TEXT NOT NULL CHECK (review_status = 'needs_review'),
        PRIMARY KEY (revision_id, article_id)
    )""")
    # SQLite requires a unique parent key for the claim and its attributed subject.
    db.execute("""CREATE UNIQUE INDEX draft_claims_by_subject
                  ON draft_claims (revision_id, subject_id, claim_id)""")
    db.execute("""CREATE TABLE draft_article_claims (
        revision_id TEXT NOT NULL, article_id TEXT NOT NULL, claim_id TEXT NOT NULL,
        position INTEGER NOT NULL CHECK (position >= 0),
        PRIMARY KEY (revision_id, article_id, claim_id),
        UNIQUE (revision_id, article_id, position),
        FOREIGN KEY (revision_id, article_id) REFERENCES draft_articles(revision_id, article_id),
        FOREIGN KEY (revision_id, article_id, claim_id)
            REFERENCES draft_claims(revision_id, subject_id, claim_id)
    )""")
    db.execute("""CREATE TABLE draft_edges (
        revision_id TEXT NOT NULL, edge_id TEXT NOT NULL,
        subject_id TEXT NOT NULL CHECK (subject_id GLOB 'concept:*'),
        predicate TEXT NOT NULL CHECK (predicate = 'part_of'),
        object_id TEXT NOT NULL CHECK (object_id GLOB 'architecture:*'),
        claim_id TEXT NOT NULL,
        PRIMARY KEY (revision_id, edge_id), UNIQUE (revision_id, claim_id),
        FOREIGN KEY (revision_id, subject_id, claim_id)
            REFERENCES draft_article_claims(revision_id, article_id, claim_id),
        FOREIGN KEY (revision_id, object_id) REFERENCES draft_articles(revision_id, article_id)
    )""")
    db.execute("CREATE INDEX draft_edges_by_subject ON draft_edges (revision_id, subject_id)")
    db.execute("CREATE INDEX draft_edges_by_object ON draft_edges (revision_id, object_id)")


def index_articles(db, bundle):
    revision = bundle["revision_id"]
    db.executemany("""INSERT INTO draft_articles
                      (revision_id, article_id, title, reading_prompt, locale, review_status)
                      VALUES (?, ?, ?, ?, ?, ?)""",
                   ((revision, article_id, article["title"], article["reading_prompt"],
                     bundle["locale"], bundle["review_status"])
                    for article_id, article in bundle["articles"].items()))
    for article_id, article in bundle["articles"].items():
        for position, claim_id in enumerate(article["claim_ids"]):
            db.execute("""INSERT INTO draft_article_claims
                          (revision_id, article_id, claim_id, position) VALUES (?, ?, ?, ?)""",
                       (revision, article_id, claim_id, position))
            relation = bundle["claims"][claim_id].get("relation")
            if relation is not None:
                db.execute("""INSERT INTO draft_edges
                              (revision_id, edge_id, subject_id, predicate, object_id, claim_id)
                              VALUES (?, ?, ?, ?, ?, ?)""",
                           (revision, relation["id"], article_id, relation["predicate"],
                            relation["object_id"], claim_id))


def lookup_article(db, revision, article_id):
    article = db.execute("""SELECT revision_id, article_id, title, reading_prompt, locale, review_status
                            FROM draft_articles WHERE revision_id = ? AND article_id = ?""",
                         (revision, article_id)).fetchone()
    if article is None:
        raise ValueError("Unknown article in the requested draft revision")
    claims = db.execute("""SELECT claim_id FROM draft_article_claims
                           WHERE revision_id = ? AND article_id = ? ORDER BY position""",
                        (revision, article_id))
    edges = db.execute("""SELECT edge_id, subject_id, predicate, object_id, claim_id
                          FROM draft_edges WHERE revision_id = ? AND (subject_id = ? OR object_id = ?)
                          ORDER BY edge_id""", (revision, article_id, article_id))
    return {**dict(article), "claim_ids": [row["claim_id"] for row in claims],
            "edges": [dict(row) for row in edges]}
