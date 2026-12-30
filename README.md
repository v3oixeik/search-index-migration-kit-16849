# Search Index Migration Kit

Harbor task for pid 16849, version 3.0.0. Migrate a legacy v1 inverted index to v2
with stemming, stopwords, BM25 ranking, 4 shards, synonym expansion,
facet filtering, incremental upsert and delete, and atomic batch
commit with rollback, backed by real Postgres, real Redis, and a
real HTTP service.

Target failure mode first: naive v1 to v2 migration fails silently,
losing recall, breaking ranking ties, dropping docs with empty
fields, and corrupting the index when a batch fails midway.

## Layout

- `instruction.md`: task spec and invariants
- `workspace/search_migrate/`: baseline application code, 21 modules
- `workspace/data/`: seeded synthetic data, seed 16849, 120 docs
- `db/init/schema.sql`: single Postgres 16.4 schema file
- `fixtures/sample_search.json`: small sample search fixture
- `tests/`: unittest behavior tests, live integration tests, and anti-cheat tests
- `solution/`: reference patch, alternative patch, solve script
- `audit/`: run_tests, verify_all, mutation runner, negative controls,
  license scan, milestone replay, and real run logs
- `verification/`: apply_patch, license scan, run_all wrapper, SHA256SUMS manifest
- `milestones/DAG.json`: M1 to M4 dependency graph
- `checkpoints/`: per milestone state files, check scripts, and verify scripts

## Quick start

Run tests from the repo root:

```
python3 -m unittest discover -s tests -v
```

Run the full local verification:

```
python3 audit/verify_all.py
```

Build the container (requires Docker on the host):

```
docker compose build --no-cache
```

Run the live suite on a host with Docker:

```
docker compose run --rm verify
```

## Usage examples

All examples below use the reference implementation applied with
`bash solution/solve.sh` on a fresh copy. Output is copied from
real runs, not typed by hand.

Build the index from the seeded docs:

```
PYTHONPATH=workspace python3 -m search_migrate.cli build workspace/data/docs.jsonl /tmp/index.json --synonyms workspace/data/synonyms.json
```

Build exits 0 and writes an index with N 120.

Search for `laptop battery`, top 3:

```
PYTHONPATH=workspace python3 -m search_migrate.cli search /tmp/index.json "laptop battery" --top-k 3
doc-001	9.037525700220097
doc-011	9.037525700220097
doc-021	9.037525700220097
```

Search for `camera photo lens`, top 3:

```
PYTHONPATH=workspace python3 -m search_migrate.cli search /tmp/index.json "camera photo lens" --top-k 3
doc-002	10.164739169634522
doc-012	10.164739169634522
doc-022	10.164739169634522
```

Verify the built index:

```
PYTHONPATH=workspace python3 -m search_migrate.cli verify /tmp/index.json
```

Verify prints nothing and exits 0 on a clean index. It exits 2
and prints a verify error on a corrupt index.

Upsert a new doc, then check the count:

```
PYTHONPATH=workspace python3 -m search_migrate.cli upsert /tmp/index.json /tmp/doc901.json
```

With doc-901 as a new laptop doc, N after upsert is 121.

Delete that doc, then check the count:

```
PYTHONPATH=workspace python3 -m search_migrate.cli delete /tmp/index.json doc-901
```

N after delete is 120 again.

Rollback from a checkpoint file:

```
PYTHONPATH=workspace python3 -m search_migrate.cli rollback /tmp/cp.json /tmp/rolled.json
```

Rollback exits 0. The checkpoint file for the seeded index holds
version 2, N 120, avgdl 22.225, shard sizes 25, 29, 32, and 34,
and doc ids doc-001 through doc-120 in order. A checkpoint with
version 1 exits 2.

Start the HTTP service locally with the reference applied:

```
PYTHONPATH=workspace python3 -m search_migrate.http_service
```

GET /health reports live database and cache health. POST /search
returns ranked results for a posted query, and POST /build builds
a fresh index from posted docs.

## Solution

Apply the reference patch with `bash solution/solve.sh` from a
fresh copy of the baseline workspace. The alternative patch in
`solution/alt_impl.patch` is a distinct second implementation that
passes the same behavior tests. It uses crc32 sharding, a two
pass synonym closure, precomputed length norms, defaultdict
accumulation, and a handler table CLI, through a separate
alt_core module.

## License and provenance

MIT license, see `LICENSE`. Provenance, SPDX inventory, and the
explicit grant covering AI model training, evaluation, and
modification are in `PROVENANCE.md` and
`LICENSE_AND_PROVENANCE.md`. The SPDX inventory is in
`audit/spdx_inventory.json`. All data is original synthetic
work seeded 16849. No real customer data, no personal data, no
private material. Repo owner: v3oixeik.
