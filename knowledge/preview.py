"""Validate the checked-in English reader fixture without opening inbox storage."""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit


PREVIEW = Path(__file__).with_name("fixtures") / "reader-preview.v1.json"


def fields(record, *required, optional=()):
    if (not isinstance(record, dict) or not set(required) <= record.keys()
            or record.keys() - set(required) - set(optional)):
        raise ValueError(f"Expected fields {required} with optional fields {optional}")


def require_text(record, *keys):
    for key in keys:
        if not isinstance(record[key], str) or not record[key].strip():
            raise ValueError(f"Expected text in {key}")


def identifier(value, prefixes):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z]+:[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError("Invalid identifier")
    if value.split(":", 1)[0] not in prefixes:
        raise ValueError("Unexpected identifier type")


def records(bundle, key, *prefixes):
    table = bundle[key]
    if not isinstance(table, dict) or not table:
        raise ValueError(f"Expected a nonempty {key} object")
    for item_id in table:
        identifier(item_id, prefixes)
    return table


def validate(bundle):
    fields(bundle, "schema_version", "revision_id", "review_status", "locale",
           "articles", "claims", "sources")
    if type(bundle["schema_version"]) is not int or bundle["schema_version"] != 1:
        raise ValueError("Expected preview schema version 1")
    if bundle["review_status"] != "needs_review" or bundle["locale"] != "en":
        raise ValueError("Expected the English needs_review preview")
    identifier(bundle["revision_id"], {"revision"})
    articles = records(bundle, "articles", "concept", "architecture")
    claims = records(bundle, "claims", "claim")
    sources = records(bundle, "sources", "source")

    for source in sources.values():
        fields(source, "title", "attribution", "edition", "url")
        require_text(source, "title", "attribution", "edition", "url")
        url = urlsplit(source["url"])
        if url.scheme != "https" or not url.hostname or url.username is not None:
            raise ValueError("Expected an HTTPS source link without credentials")

    edges = set()
    for claim in claims.values():
        fields(claim, "subject_id", "kind", "statement", "evidence", optional=("relation",))
        require_text(claim, "subject_id", "statement")
        subject = claim["subject_id"]
        if subject not in articles or claim["kind"] != "author_claim":
            raise ValueError("Expected an attributed claim about a preview article")
        if not isinstance(claim["evidence"], list) or not claim["evidence"]:
            raise ValueError("Each claim needs evidence")
        for anchor in claim["evidence"]:
            fields(anchor, "source_id", "section", "pdf_page")
            require_text(anchor, "source_id", "section")
            if anchor["source_id"] not in sources or not re.fullmatch(r"[1-9][0-9]*(?:\.[0-9]+)*", anchor["section"]):
                raise ValueError("Evidence requires a known source and numbered section")
            if type(anchor["pdf_page"]) is not int or anchor["pdf_page"] < 1:
                raise ValueError("PDF pages are positive integers")

        if "relation" in claim:
            relation = claim["relation"]
            fields(relation, "id", "predicate", "object_id")
            identifier(relation["id"], {"edge"})
            identifier(relation["object_id"], {"architecture"})
            if (relation["id"] in edges or relation["object_id"] not in articles
                    or not subject.startswith("concept:") or relation["predicate"] != "part_of"):
                raise ValueError("Expected a unique concept-to-architecture part_of edge")
            edges.add(relation["id"])

    listed = set()
    for article_id, article in articles.items():
        fields(article, "title", "claim_ids", "reading_prompt")
        require_text(article, "title", "reading_prompt")
        if not isinstance(article["claim_ids"], list) or not article["claim_ids"]:
            raise ValueError("Each article needs at least one claim")
        for claim_id in article["claim_ids"]:
            identifier(claim_id, {"claim"})
            if (claim_id not in claims or claim_id in listed
                    or claims[claim_id]["subject_id"] != article_id):
                raise ValueError("An article must list its own claims exactly once")
            listed.add(claim_id)
    if listed != claims.keys():
        raise ValueError("Unlisted claim")


def unique_keys(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON key in preview")
    return record


def load_preview():
    bundle = json.loads(PREVIEW.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    validate(bundle)
    return bundle


def print_preview(preview):
    print(f"{preview['revision_id']} ({preview['review_status']})")
    for article in preview["articles"].values():
        print(article["title"])
        for claim_id in article["claim_ids"]:
            claim = preview["claims"][claim_id]
            print(" ", claim["statement"])
            for anchor in claim["evidence"]:
                source = preview["sources"][anchor["source_id"]]
                print(f"    {source['edition']}, §{anchor['section']}, PDF p. {anchor['pdf_page']}")
                print(f"    {source['url']}#page={anchor['pdf_page']}")
            if "relation" in claim:
                edge = claim["relation"]
                print(f"    {claim['subject_id']} --{edge['predicate']}--> {edge['object_id']}")


if __name__ == "__main__":
    print_preview(load_preview())
