# Search Index Migration Kit

## Target subsystem and failure mode

Legacy v1 inverted index migration to v2 fails silently. v1 stores raw
terms with no stemming, no stopwords, TF only, single shard, no facet
filter, no incremental update, no rollback. Migrating naively loses
recall, breaks ranking ties, drops docs with empty fields, and corrupts
the index when a batch fails midway.

Deterministic verification plan: seeded synthetic data, exact BM25
scores, exact top-k order, idempotent reindex, atomic batch commit
with rollback. Every check below is run by `verification/run_all.sh`
and by the stdlib unittest suite in `tests/`.

## Architecture

Code lives in `workspace/search_migrate/` using Python 3.12 stdlib only.

- `tokenizer.py`: normalize to lowercase, strip punctuation, drop
  stopwords, apply a light stemmer. Stemming strips a trailing `s`,
  `es`, `ed`, or `ing` only when the remaining stem is at least 3
  characters and the word is longer than the suffix plus 2.
  Guard words ending in `ss` are never stripped.
- `index_v1.py`: load the legacy JSONL docs and the legacy JSON
  index. v1 keeps raw term frequencies. Do not change v1 semantics.
- `migrate.py`: convert v1 docs to v2. Shard by doc id hash into 4
  shards. Compute BM25 with k1 1.5 and b 0.75. Build a symmetric
  synonym expansion map, a facet index keyed by category and tag,
  and per doc lengths with a corpus average length. Provide
  incremental upsert and delete, atomic batch with rollback on any
  bad record, and checkpoint write. A bad record is a record that
  is not an object, lacks a non empty string id, lacks title and
  body fields, or has a negative price.
- `query.py`: BM25 ranked search with synonym expansion, facet
  filter, deterministic tie break by doc id ascending, top-k, and
  offset pagination. Empty query returns an empty list. Docs with
  empty title and body stay in shards and facets and score zero
  for term queries.
- `cli.py`: commands `build`, `search`, `upsert`, `delete`,
  `verify`, `rollback`. CLI exits nonzero on corrupt input.
  `verify` exits nonzero when the index is corrupt or inconsistent.

## Invariants

1. Reindexing the same docs twice yields identical postings, shards,
   facet index, doc lengths, and average length.
2. Shards partition the doc set: every doc id appears in exactly
   one shard, shard assignment is deterministic across runs.
3. BM25 uses idf ln(1 plus (N minus df plus 0.5) divided by
   (df plus 0.5)) and tf factor tf times (k1 plus 1) divided by
   (tf plus k1 times (1 minus b plus b times doc length divided
   by average length)). Scores are exact to 1e-9.
4. Ties in score order by doc id ascending.
5. Synonym queries find docs that contain only the synonym term.
   Example: query `notebook` finds docs containing `laptop`.
6. Facet filter restricts results to docs whose category or tag
   matches the facet exactly.
7. Atomic batch: if any record in a batch is bad, the index is
   unchanged and the call raises ValueError.
8. Upsert of an existing doc replaces it; delete removes it from
   postings, shards, and facets; neither operation loses other docs.
9. Checkpoint files record version, doc count, sorted doc ids,
   shard sizes, and average length, and verify passes on them.

## Data

`workspace/data/` holds seeded synthetic data with seed 16849.
`docs.jsonl` has 120 docs with fields id, title, body, category,
tags, price, updated_at. No real names, no personal data, no real
customer data. `queries.json` has 12 queries with facet
expectations. `synonyms.json` maps synonym pairs. `legacy_index.json`
is the v1 export derived from the docs.

## Tasks

1. Fix `tokenizer.py` so tokenize lowercases, strips punctuation,
   drops stopwords, and stems as specified.
2. Fix `migrate.py` so sharding, BM25, synonym map, facet index,
   incremental upsert and delete, atomic batch rollback, checkpoint,
   and verify all meet the invariants.
3. Fix `query.py` so search uses BM25, synonym expansion, facet
   filter, deterministic tie break, top-k, and offset.
4. Fix `cli.py` so verify is strict and every command exits
   nonzero on corrupt input.
5. Keep v1 loading semantics unchanged. Keep stdlib only. Do not
   add third party dependencies. Do not hardcode query answers,
   doc ids, or expected rankings in solution code.

## Running tests

Run `python3 -m unittest discover -s tests -v` from the repo root.
Run `bash verification/run_all.sh` for the full local check.

## Acceptance

All tests in `tests/` pass. Baseline fails. Both reference and
alternative implementations pass the same behavior tests.
Mutation testing uses at least 24 mutants with detection rate at least
0.85, where a mutant is detected when the suite fails. Results use
the keys mutants, detected, undetected, and detection_rate, with
each result entry carrying detected true or false.
