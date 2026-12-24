# Public knowledge corpus

Placeholder for reviewed, attributed wiki articles and source metadata. Follow docs/KNOWLEDGE.md. No verified seed entries yet. Never commit private submissions, drafts, secrets or unlicensed source copies.

## Core migration notes for issue #1

## Local reader preview v1

Read [fixtures/reader-preview.v1.json](fixtures/reader-preview.v1.json) as UTF-8 JSON. From the repository root, `python -m knowledge.preview` validates the file and prints each article’s claims and locators. Python consumers can use `from knowledge.preview import load_preview`. The loader reads this one repository file. The gateway has no route to it.

| Field | Shape and reader behavior |
|---|---|
| `schema_version`, `revision_id` | Integer `1` selects this shape. The revision ID identifies this edition of the whole preview, including every article and edge. Keep entity IDs stable across content revisions. |
| `locale`, `review_status` | Strings `en` and `needs_review` apply to the entire bundle. All claims are candidates. Keep this fixture in local preview tooling until an authorized editorial review. |
| `articles[id]` | `title`, ordered `claim_ids[]`, and `reading_prompt`. Use the first claim’s statement as the overview. The prompt is an editorial reading suggestion. |
| `claims[id]` | `subject_id`, `kind` (`author_claim`), `statement`, nonempty `evidence[]`, and an optional `relation`. Statements paraphrase the source. |
| `evidence[]` item | `source_id`, numbered `section` string and one-based integer `pdf_page` in that source’s edition. Open its PDF at `#page=<pdf_page>`. |
| `relation` | `id`, `predicate`, `object_id`. Draw the arrow from the containing claim’s subject to its object. Use the claim’s statement for the explanation and its evidence for the edition and scope. V1 supports `part_of` from concept to architecture. |
| `sources[id]` | `title`, `attribution`, `edition`, `url`. Each source ID identifies one edition. |

For example, follow `concept:attention` → `claim:attention-in-transformer` → `source:vaswani-nips-2017`. Its edge points to `architecture:transformer`. The evidence describes attention in the original model on PDF page 5. [Vaswani et al., section 3.2.3](https://proceedings.neurips.cc/paper_files/paper/2017/file/3f5ee243547dee91fbd053c1c4a845aa-Paper.pdf#page=5)

Validation rejects unknown fields, duplicate JSON keys, dangling references, missing evidence and publication status changes. The input is hand-curated from a public primary source. Free text still needs editorial and privacy review. Private records belong in the separate inbox. The preview contains no source copy or personal progress. A breaking shape change needs a new schema version. Roll back the fixture and validator together to a matching revision.

## Reopen a draft by revision ID

From the repository root, save the checked-in preview in a dedicated local SQLite archive. Use a directory under the local operator's control. This example uses a disposable directory.

```bash
draft_dir=$(mktemp -d)
revision_id=$(python -m knowledge.revisions save "$draft_dir/drafts.sqlite3")
python -m knowledge.revisions show "$draft_dir/drafts.sqlite3" "$revision_id"
```

`save` imports the fixed fixture through its validator. Each row holds the complete v1 bundle under its revision ID. An identical import returns the original ID. Reusing an ID after changing a claim, its order, a locator or any other content raises an error. Assign a new revision ID to archive a changed draft. Each edition preserves the stable entity IDs, source metadata and locators it contained at import.

`show` opens the archive read-only and validates the requested snapshot before displaying it. To revisit an earlier draft, pass its original revision ID. For the checked-in edition the output includes `needs_review` and the attention relationship with its evidence in §3.2.3, PDF page 5. [Vaswani et al., 2017 proceedings edition](https://proceedings.neurips.cc/paper_files/paper/2017/file/3f5ee243547dee91fbd053c1c4a845aa-Paper.pdf#page=5)

The archive has its own application ID. Its commands reject the configured inbox path and incompatible databases. Local operators with file access can read the historical drafts through the CLI and Python library. The reader and REST v1 continue to use their existing inputs.

## Trace one claim in an archived revision

After running the save example above, request a single claim from that revision.

```bash
python -m knowledge.revisions evidence "$draft_dir/drafts.sqlite3" "$revision_id" claim:attention-in-transformer
```

The JSON result gives the subject, attributed statement, claim kind and `needs_review` status. Each evidence item carries its original section, PDF page and source metadata in the order used by the claim. For this example the locator is §3.2.3, PDF page 5 in the 2017 conference edition. Python callers can use `knowledge.revisions.read_claim_evidence(path, revision_id, claim_id)`. Both IDs are required. A missing match raises `ValueError`. [Proceedings paper](https://proceedings.neurips.cc/paper_files/paper/2017/file/3f5ee243547dee91fbd053c1c4a845aa-Paper.pdf#page=5)

Archive schema v2 introduced indexes for claims, source editions and ordered evidence. Foreign keys link each evidence row to a claim and source in the same revision. The `evidence` command reads v2 and v3 archives directly.

## Follow a directed edge from either article

After saving the preview, look up both ends of its relationship in the same archive.

```bash
python -m knowledge.revisions article "$draft_dir/drafts.sqlite3" "$revision_id" concept:attention
python -m knowledge.revisions article "$draft_dir/drafts.sqlite3" "$revision_id" architecture:transformer
python -m knowledge.revisions evidence "$draft_dir/drafts.sqlite3" "$revision_id" claim:attention-in-transformer
```

`article` returns the title, reading prompt, locale, draft status, ordered claim IDs and all one-hop edges for that article. Edges are ordered by edge ID. Both articles in the demo return `concept:attention → part_of → architecture:transformer`. Pass an edge's `claim_id` and the article's `revision_id` to `evidence` for the attributed statement, source edition and locators. An article with no incident edges returns an empty `edges` array. An unknown article or revision raises `ValueError` in the Python entry point `knowledge.revisions.read_article(path, revision_id, article_id)` and exits with an error in the CLI.

Archive schema v3 stores articles, ordered article-to-claim references and directed edges. Composite foreign keys bind each edge to its target article and its subject's supporting claim in that revision. The `article` command opens v3 archives read-only. The existing `show` command can read all three formats.

For an existing v1 or v2 archive, keep a consistent SQLite backup before running `save`. The command validates each historical snapshot and builds its missing indexes in the same transaction as the current import. A conflicting revision, invalid snapshot or failed insert rolls back the upgrade. Repeating a successful save reuses the original revision. For application rollback, open the pre-upgrade backup with its matching writer and retain the v3 file for revisions added after the upgrade. Run `python -m unittest -v tests.test_draft_revisions` to exercise upgrades on disposable databases.
