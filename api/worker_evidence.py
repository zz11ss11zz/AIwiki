"""Resolve private worker records against their original inputs."""

import hashlib
import json
import re

from api.server import validate


def _distinct_keys(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate key")
    return record


def deferred_reflection_text(payload, result):
    try:
        capture = json.loads(payload, object_pairs_hook=_distinct_keys)
        marker = json.loads(result, object_pairs_hook=_distinct_keys)
        if marker != {"status": "deferred_private_input", "stage": "knowledge_synthesis"}:
            raise ValueError
        validate(capture)
        return capture["text"]
    except (KeyError, TypeError, ValueError, RecursionError):
        raise ValueError("A deferred private reflection is required") from None


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 4000:
        raise ValueError("Expected worker text")
    value.encode("utf-8")
    return value


def _extract(candidate, extracted_id, subject_id):
    if not isinstance(extracted_id, str) or not re.fullmatch(r"claim-[1-9][0-9]*", extracted_id):
        raise ValueError("Expected an extraction ID")
    digest = candidate["digest"]
    for key, target in (("claim_ids", extracted_id), ("entity_ids", subject_id)):
        if not isinstance(digest[key], list) or target not in digest[key]:
            raise ValueError("Missing digest reference")
    claims = candidate["extraction"]["claims"]
    if not isinstance(claims, list):
        raise ValueError("Missing extraction")
    claim, = [item for item in claims if item["id"] == extracted_id]
    if claim["kind"] != "author_claim":
        raise ValueError("Expected an attributed claim")
    return claim


def _resolve_locator(locator, paragraphs):
    if not isinstance(paragraphs, (list, tuple)) or not all(isinstance(p, str) for p in paragraphs):
        raise ValueError("Expected normalized source paragraphs")
    number, start, end = locator["paragraph"], locator["start"], locator["end"]
    if type(number) is not int or not 1 <= number <= len(paragraphs):
        raise ValueError("Unknown paragraph")
    paragraph = paragraphs[number - 1]
    quote = _text(locator["quote"])
    if (type(start) is not int or type(end) is not int or start < 0 or end != start + len(quote)
            or paragraph.find(quote) != start or paragraph.find(quote, start + 1) != -1):
        raise ValueError("Unresolved quote")
    encoded = json.dumps(paragraphs, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return {"paragraph": number, "start": start, "end": end, "quote": quote,
            "snapshot_sha256": hashlib.sha256(encoded).hexdigest()}


def resolve_worker_claim(payload, result, extracted_id, subject_id, snapshot):
    try:
        job = json.loads(payload, object_pairs_hook=_distinct_keys)
        result = json.loads(result, object_pairs_hook=_distinct_keys)
        candidate = result["proposal"]
        if (result["status"] != "proposed" or candidate["visibility"] != "private"
                or candidate["review_status"] != "needs_review" or "thought" in candidate):
            raise ValueError("Expected a private source proposal")
        url = snapshot["url"]
        if (not isinstance(url, str) or not url or "text" in job
                or candidate["source_url"] != url or job["url"] != url):
            raise ValueError("Source mismatch")
        claim = _extract(candidate, extracted_id, subject_id)
        locator = _resolve_locator(claim["evidence"], snapshot["paragraphs"])
        model = candidate["models"]["source_extraction"]
        return _text(claim["statement"]), {
            "source_url": url, "extracted_id": extracted_id, "kind": claim["kind"], **locator,
            "extraction_model": {"provider": _text(model["provider"]), "model": _text(model["model"])},
        }
    except (KeyError, TypeError, ValueError, RecursionError):
        # Stored results and operator snapshots may contain private text.
        raise ValueError("Worker claim or source evidence could not be resolved") from None
