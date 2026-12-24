"""Archive and reopen checked-in reader drafts in a dedicated local database."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from knowledge.article_index import create_article_index, index_articles, lookup_article
from knowledge.claim_index import create_index, index_bundle, lookup_evidence
from knowledge.preview import identifier, load_preview, print_preview, unique_keys, validate


APPLICATION_ID = 0x454E4452  # ENDR, distinct from the gateway inbox
SCHEMA_VERSION = 3


def _archive_uri(path, mode):
    path = Path(path).resolve()
    inbox = Path(os.environ.get("ENCY4AI_DB", ".local/inbox.sqlite3")).resolve()
    if path == inbox:
        raise ValueError("The draft archive requires a separate file from the inbox")
    return f"{path.as_uri()}?mode={mode}"


def _schema_version(db, *, allow_empty=False):
    owner = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if owner == APPLICATION_ID and 1 <= version <= SCHEMA_VERSION:
        return version
    if allow_empty and (owner, version) == (0, 0):
        if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone() is None:
            return 0
    raise ValueError("Unrecognized draft archive or unsupported schema version")


def _decode_snapshot(revision_id, snapshot):
    bundle = json.loads(snapshot, object_pairs_hook=unique_keys)
    validate(bundle)
    if bundle["revision_id"] != revision_id:
        raise ValueError("Stored draft does not match the requested revision ID")
    return bundle


def _prepare_archive(db):
    version = _schema_version(db, allow_empty=True)
    if version == SCHEMA_VERSION:
        return
    if version == 0:
        db.execute("""CREATE TABLE draft_revisions (
            revision_id TEXT PRIMARY KEY NOT NULL, snapshot TEXT NOT NULL
        )""")
        db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    if version < 2:
        create_index(db)
    create_article_index(db)
    for revision_id, snapshot in db.execute("SELECT revision_id, snapshot FROM draft_revisions"):
        bundle = _decode_snapshot(revision_id, snapshot)
        if version < 2:
            index_bundle(db, bundle)
        index_articles(db, bundle)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def archive_preview(path):
    """Append the validated preview, or reuse an identical stored revision."""
    bundle = load_preview()
    revision_id = bundle["revision_id"]
    snapshot = json.dumps(bundle, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with closing(sqlite3.connect(_archive_uri(path, "rwc"), uri=True)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        _prepare_archive(db)
        row = db.execute("SELECT snapshot FROM draft_revisions WHERE revision_id = ?",
                         (revision_id,)).fetchone()
        if row is None:
            db.execute("INSERT INTO draft_revisions (revision_id, snapshot) VALUES (?, ?)",
                       (revision_id, snapshot))
            index_bundle(db, bundle)
            index_articles(db, bundle)
        elif row[0] != snapshot:
            raise ValueError("This revision ID already identifies a different draft")
    return revision_id


def read_revision(path, revision_id):
    """Read a specific stored edition, including its own claims and locators."""
    identifier(revision_id, {"revision"})
    with closing(sqlite3.connect(_archive_uri(path, "ro"), uri=True)) as db:
        _schema_version(db)
        row = db.execute("SELECT snapshot FROM draft_revisions WHERE revision_id = ?",
                         (revision_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown draft revision ID")
    return _decode_snapshot(revision_id, row[0])


def read_claim_evidence(path, revision_id, claim_id):
    """Trace a single draft claim to the source editions archived with it."""
    identifier(revision_id, {"revision"})
    identifier(claim_id, {"claim"})
    with closing(sqlite3.connect(_archive_uri(path, "ro"), uri=True)) as db:
        if _schema_version(db) == 1:
            raise ValueError("Run save to index this v1 draft archive before looking up evidence")
        db.row_factory = sqlite3.Row
        return lookup_evidence(db, revision_id, claim_id)


def read_article(path, revision_id, article_id):
    """Read an article and its incoming and outgoing edges in one archived revision."""
    identifier(revision_id, {"revision"})
    identifier(article_id, {"concept", "architecture"})
    with closing(sqlite3.connect(_archive_uri(path, "ro"), uri=True)) as db:
        if _schema_version(db) < 3:
            raise ValueError("Run save to index articles in this draft archive")
        db.row_factory = sqlite3.Row
        return lookup_article(db, revision_id, article_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("save", help="archive the checked-in preview and print its revision ID")
    save.add_argument("database", type=Path)
    show = commands.add_parser("show", help="show an archived revision and its evidence")
    show.add_argument("database", type=Path)
    show.add_argument("revision_id")
    evidence = commands.add_parser("evidence", help="trace one claim to its archived sources")
    evidence.add_argument("database", type=Path)
    evidence.add_argument("revision_id")
    evidence.add_argument("claim_id")
    article = commands.add_parser("article", help="show one article and its directed edges")
    article.add_argument("database", type=Path)
    article.add_argument("revision_id")
    article.add_argument("article_id")
    args = parser.parse_args()
    try:
        if args.command == "save":
            print(archive_preview(args.database))
        elif args.command == "show":
            print_preview(read_revision(args.database, args.revision_id))
        elif args.command == "evidence":
            trace = read_claim_evidence(args.database, args.revision_id, args.claim_id)
            print(json.dumps(trace, ensure_ascii=False, indent=2))
        else:
            result = read_article(args.database, args.revision_id, args.article_id)
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
