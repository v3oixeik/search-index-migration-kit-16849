# Search Index Migration Kit

Harbor task for pid 16849. Migrate a legacy v1 inverted index to v2
with stemming, stopwords, BM25 ranking, 4 shards, synonym expansion,
facet filtering, incremental upsert and delete, and atomic batch
commit with rollback.

Target failure mode first: naive v1 to v2 migration fails silently,
losing recall, breaking ranking ties, dropping docs with empty
fields, and corrupting the index when a batch fails midway.

## Layout

- `instruction.md`: task spec and invariants
- `workspace/search_migrate/`: baseline application code
- `workspace/data/`: seeded synthetic data, seed 16849, 120 docs
- `tests/`: stdlib unittest behavior tests
- `solution/`: reference patch, alternative patch, solve script
- `verification/`: run_all.sh, mutation runner, negative controls,
  license scan, milestone replay, and real run logs
- `milestones/DAG.json`: M1 to M4 dependency graph
- `checkpoints/`: per milestone state files

## Quick start

Run tests from the repo root:

```
python3 -m unittest discover -s tests -v
```

Run the full local verification:

```
bash verification/run_all.sh
```

Build the container (requires Docker on the host):

```
docker compose build --no-cache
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

Scale check:

```
python3 verification/scale_check.py --root .
scale check: 2000 docs built in 0.0669s, query in 0.0027s, verify errors 0
```

The scale report records 2000 generated docs, index N 2000,
avgdl 22.0, query top doc scale-1960 with score
2.131342070567377, shard sizes 544, 492, 479, and 485, and zero
verify errors. The exact build and query times vary by machine.
The report in `verification/scale_report.json` records the
measured times from the run that produced it.

## Solution

Apply the reference patch with `bash solution/solve.sh` from a
fresh copy of the baseline workspace. The alternative patch in
`solution/alt_impl.patch` is a distinct second implementation that
passes the same behavior tests.

## License and provenance

MIT license, see `LICENSE`. Provenance, SPDX inventory, and the
explicit grant covering AI model training, evaluation, and
modification are in `PROVENANCE.md`. All data is original synthetic
work seeded 16849. No real customer data, no personal data, no
private material. Repo owner: v3oixeik.
