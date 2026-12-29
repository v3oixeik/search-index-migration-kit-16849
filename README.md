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
