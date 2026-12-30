# Search Index Migration Kit

## Target subsystem and failure mode

Legacy v1 inverted index migration to v2 fails silently. v1 stores raw
terms with no stemming, no stopwords, TF only, single shard, no facet
filter, no incremental update, no rollback. Migrating naively loses
recall, breaks ranking ties, drops docs with empty fields, and corrupts
the index when a batch fails midway.

Deterministic verification plan: seeded synthetic data, exact BM25
scores, exact top-k order, idempotent reindex, atomic batch commit
with rollback, plus live Postgres, Redis, and HTTP checks in the
verify service. Every check below is run by `audit/verify_all.py`
and by the unittest suite in `tests/`.

## Architecture

Code lives in `workspace/search_migrate/` using Python 3.12.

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
- `config.py`, `errors.py`, `records.py`: run configuration, the
  error catalogue, and record validation and text extraction.
- `synonyms.py`, `facets.py`, `shards.py`, `bm25.py`, `postings.py`:
  symmetric synonym maps, facet indexes, deterministic shard
  assignment, BM25 scoring, and stemmed postings.
- `checkpoint_store.py`, `digest.py`, `sqlgen.py`: checkpoint
  payloads with digest, canonical index digests, and SQL
  statements matching the container schema.
- `db_store.py`: real Postgres persistence through pg8000.dbapi.
  It connects only when PGHOST is set, applies the schema in
  `db/init/schema.sql`, inserts docs, postings, shards, facets,
  and synonyms, and closes every connection in a finally block.
- `cache_store.py`: real Redis caching through redis.Redis. It
  connects only when REDIS_HOST is set, uses ping, setex, get,
  delete, and sadd, and falls back to a small in memory mapping
  only when no Redis host is configured.
- `http_service.py`: real HTTP service through ThreadingHTTPServer.
  It listens on a TCP port and exposes GET /health, which checks
  live Postgres SELECT 1 and live Redis PING, plus POST /search
  and POST /build business endpoints.
- `service.py`: the orchestrator. It imports and at runtime calls
  every business module, builds the index, searches a sample
  query, writes a checkpoint, digests the index, renders SQL,
  persists to the live database when configured, caches the
  search result, and exercises the CLI entry.

## Live infrastructure

Real drivers are pinned in `requirements.lock`: pg8000==1.31.2
(BSD-3-Clause) and redis==5.2.1 (MIT). The Dockerfile installs
them with pip install from requirements.lock and packs only
requirements.lock, the starting business source in workspace,
db/init, fixtures, and instruction.md.

`docker-compose.yml` defines an internal isolated network and
five services: db is postgres:16.4-alpine with a pg_isready
healthcheck, cache is redis:7.2-alpine with a redis-cli ping
healthcheck, api is the real HTTP service with a /health
healthcheck, solve mounts only the starting source, and verify
depends on db, cache, and api being healthy, sets PGHOST=db,
REDIS_HOST=cache, API_BASE_URL=http://api:8080, and
REQUIRE_LIVE_INFRA=1, and runs the full suite including the
live integration tests.

The schema in `db/init/schema.sql` is the single SQL file for
the package. It defines search_docs, search_postings,
search_shards, search_facets, search_synonyms,
search_checkpoints, and search_meta, and it runs clean on
PostgreSQL 16.4.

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
10. Live persistence writes the same docs, postings, shards,
    facets, and synonyms to Postgres that the in memory index
    holds, and the cached search result matches the live search.
11. GET /health reports live database and cache health, and
    POST /search and POST /build return the same results as the
    in process search and build entries.

## Data dictionary

All data is original synthetic work seeded 16849. No real names, no
personal data, no real customer data.

### docs.jsonl

One JSON object per line, 120 lines, one doc per line.

- `id`: string, unique doc id, form `doc-001` through `doc-120`.
  Required, non empty.
- `title`: string, short title. May be empty. doc-119 has an empty
  title and a non empty body.
- `body`: string, document text. May be empty. doc-120 has a non
  empty title and an empty body. No doc has both fields empty.
- `category`: string, one of `books`, `electronics`, `home`,
  `kitchen`, `outdoor`. Each category holds exactly 24 docs.
- `tags`: list of strings, 3 tags per doc, drawn from topic words
  and category words.
- `price`: number, 10.15 to 99.87 in the seeded set. Must be
  non negative. A negative price makes a record bad.
- `updated_at`: string, ISO timestamp, for example
  `2026-01-02T00:00:00Z`.

### queries.json

A JSON list of 12 objects, one per seeded query.

- `query`: string, the query text as typed, for example
  `laptop battery`.
- `facet`: object or null. When present it has one key, `category`,
  with a category value. Null means no facet filter.
- `expect_contains`: string or null. When present, the top result
  doc must contain this word in its title or body. Null means no
  expectation is stated, as in the `solar river mountain` query.

### synonyms.json

A JSON object mapping a term to a list of synonym terms.

- Keys are plain terms, for example `laptop`, `notebook`, `phone`.
- Values are lists of plain terms, for example `laptop` maps to
  `notebook` and `notebook` maps to `laptop`.
- The map in the file is already symmetric for its 6 pairs:
  laptop and notebook, phone and mobile, book and novel, camera
  and photo, headphones and audio, bicycle and cycle.
- The v2 synonym map must be symmetric even when the input map is
  one way only, and expansion must follow chains transitively:
  `a` to `b` to `c` expands `a` to `a`, `b`, and `c`.

### legacy_index.json

A JSON object mapping a doc id to a term frequency object.

- Keys are doc ids, for example `doc-001`.
- Values are objects mapping a raw v1 term to an integer count.
  v1 terms are raw lowercase split tokens with no stemming and no
  stopword removal, so `laptops` and `laptop` are distinct v1 terms.
- The file is derived from docs.jsonl by the generator. It is the
  v1 export to migrate from, not a v2 answer. Do not copy its raw
  counts into v2 postings.

## Worked BM25 example

Query `laptop battery`, doc `doc-001`, corpus N 120, average doc
length avgdl 22.225, doc-001 length 25. Tokenized query terms are
`laptop` and `battery`. Synonym expansion adds `notebook`, because
`laptop` maps to `notebook` in synonyms.json. The BM25 constants
are k1 1.5 and b 0.75, so the length factor for doc-001 is
1.5 times (0.25 plus 0.75 times 25 divided by 22.225), which is
1.640466816647919.

Term `laptop`: tf 3, df 12, idf ln(1 plus (120 minus 12 plus 0.5)
divided by (12 plus 0.5)) = 2.2700619012884857. Score =
2.2700619012884857 times 3 times 2.5 divided by
(3 plus 1.640466816647919) = 3.668911972085199.

Term `notebook`: tf 2, df 12, idf 2.2700619012884857. Score =
2.2700619012884857 times 2 times 2.5 divided by
(2 plus 1.640466816647919) = 3.117817048774422.

Term `battery`: tf 2, df 23, idf ln(1 plus (120 minus 23 plus 0.5)
divided by (23 plus 0.5)) = 1.6387901244466276. Score =
1.6387901244466276 times 2 times 2.5 divided by
(2 plus 1.640466816647919) = 2.250796679360476.

Total for doc-001 = 3.668911972085199 plus 3.117817048774422 plus
2.250796679360476 = 9.037525700220097. This total was computed from
the actual seeded data and verified by running the reference code:
`search` on the built index returns doc-001 first for
`laptop battery` with score 9.037525700220097. Docs doc-011,
doc-021, doc-031, and doc-041 have the same score and the same
length, so they follow doc-001 in doc id order under the tie break.

Three more exact query totals, verified the same way:

- Query `camera photo lens`, top docs doc-002, doc-012, doc-022,
  each with score 10.164739169634522. Note `lens` stems to `len`.
- Query `book novel story`, top docs doc-004, doc-014, doc-024,
  each with score 10.439170035582528.
- Query `headphones audio music`, top docs doc-003, doc-013,
  doc-023, each with score 10.164739169634522. Note `headphones`
  stems to `headphon`, so the synonym link is reached through
  the `audio` term, not through the stemmed form.

## Grading rubric

Total 100 points, weights per area:

- Tokenizer, 15 points: lowercase, punctuation strip, stopwords,
  stemming, ss guard, short word guard.
- BM25 ranking, 20 points: exact idf, exact tf factor, exact
  scores to 1e-9, deterministic tie break, top-k, offset.
- Synonyms, 10 points: symmetric map, expansion, transitive
  chains, recall for synonym only docs.
- Facets, 10 points: category index, tag index, exact filter,
  unknown facet value returns no results.
- Sharding and idempotency, 10 points: 4 shards, partition,
  determinism, identical reindex, identical rebuild after delete.
- Incremental, atomic, checkpoint, verify, 20 points: upsert
  replace, upsert new, delete, delete of a missing doc, atomic
  batch rollback, checkpoint content, strict verify.
- CLI, 10 points: build, search output format, upsert, delete,
  verify, rollback, nonzero exit on corrupt input.
- Integrity, 5 points: no hardcoded doc ids or rankings in
  solution code, no test imports in solution code, real drivers
  only from requirements.lock, live Postgres, Redis, and HTTP
  behavior matching the in process behavior.

A submission passes when every test in `tests/` passes, the
baseline fails, and both the reference and the alternative
implementation pass the same behavior tests.

## Milestones and acceptance criteria

Milestones form a DAG: M1, then M2, then M3, then M4. M2 depends
on M1. M3 depends on M2. M4 depends on M2 and M3. The replay in
`audit/verify_milestones.py` checks the DAG is acyclic and runs
the stages in dependency order.

- M1 tokenize and v1 load. Acceptance: `tokenize` lowercases,
  strips punctuation, drops stopwords, stems as specified, and
  keeps `class` unchanged; v1 loading returns the legacy docs
  and term frequencies unchanged.
- M2 shard and BM25 migrate. Acceptance: 4 shards partition the
  120 docs deterministically, postings use stemmed tokens, BM25
  matches the worked example for doc-001, avgdl is 22.225, and
  reindexing the same docs yields an identical index.
- M3 query facets synonyms incremental. Acceptance: every query
  in queries.json ranks as the exact BM25 ranking, synonym
  queries return the same doc set as the plain term, facet
  filters restrict to the facet value, top-k and offset page
  correctly, upsert replaces and delete removes without losing
  other docs.
- M4 atomicity rollback and verify. Acceptance: an atomic batch
  with one bad record leaves the index unchanged and raises
  ValueError, a checkpoint records version 2, N 120, sorted doc
  ids, shard sizes summing to 120, and avgdl 22.225, verify
  passes on a clean index and fails on a corrupt one, and the
  CLI verify and rollback commands exit nonzero on bad input.

## Failure modes and what a correct fix must preserve

- Silent recall loss: a fix that drops stemming or stopwords
  keeps the index building but loses synonym and stemmed matches.
  A correct fix must keep stemmed postings and stemmed query
  terms in step.
- Broken tie break: a fix that sorts by score only leaves ties
  in insertion order. A correct fix must sort by score descending
  then doc id ascending, every time.
- Dropped empty field docs: a fix that skips docs with an empty
  title or an empty body loses doc-119 or doc-120. A correct fix
  must keep both docs in docs, shards, and facets, with doc-119
  length 16 and doc-120 length 5.
- Corrupt batch midway: a fix that applies records one by one
  leaves a partial index when a later record is bad. A correct
  fix must validate every record first, then apply to a copy,
  then swap the copy in, so the original index is unchanged.
- Shard drift: a fix that hashes with a salted or random hash
  changes shard assignment between runs. A correct fix must use
  a deterministic hash and keep every doc in exactly one shard.
- Score drift: a fix that changes k1, b, or the idf formula
  keeps the order roughly right but fails exact scores. A correct
  fix must keep k1 1.5, b 0.75, and the idf formula in invariant 3.
- Facet leak: a fix that ignores the facet or matches it loosely
  returns docs from the wrong category. A correct fix must check
  the facet exactly, for category and for tag.
- Verify that always passes: a fix that leaves verify as a stub
  hides corrupt postings, shard, N, and avgdl errors. A correct
  fix must recompute postings, doc lengths, shards, N, and avgdl
  and report every mismatch.

## Time budget

Suggested budget for a solver working from this instruction, 180
minutes total: read the instruction and data, 20 minutes; fix
the tokenizer, 20 minutes; fix the migration, 60 minutes; fix
the query module, 30 minutes; fix the CLI, 20 minutes; run the
full verification and fix failures, 30 minutes.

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
5. Keep v1 loading semantics unchanged. Use only the pinned
   drivers in requirements.lock. Do not hardcode query answers,
   doc ids, or expected rankings in solution code.

## Running tests

Run `python3 -m unittest discover -s tests -v` from the repo root.
Run `python3 audit/verify_all.py` for the full local check.
Run `docker compose run --rm verify` on a host with Docker for
the live Postgres, Redis, and HTTP suite.

## Acceptance

All tests in `tests/` pass. Baseline fails. Both reference and
alternative implementations pass the same behavior tests.
Mutation testing uses at least 30 mutants with kill rate at
least 0.95, where a mutant is killed when the suite fails.
