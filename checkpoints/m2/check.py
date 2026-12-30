#!/usr/bin/env python3
"""Checkpoint M2: shard and BM25 migrate on the fixed source."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workspace"))

from search_migrate.index_v1 import load_docs, load_json_file
from search_migrate.migrate import build_v2, verify_index
from search_migrate.query import search

data_dir = ROOT / "workspace" / "data"
docs = load_docs(str(data_dir / "docs.jsonl"))
syn = load_json_file(str(data_dir / "synonyms.json"))
index = build_v2(docs, syn)
queries = load_json_file(str(data_dir / "queries.json"))
first_query = queries[0]["query"]
results = search(index, first_query, top_k=3)
result = {
    "milestone": "M2",
    "N": index["N"],
    "avgdl": index["avgdl"],
    "shard_sizes": {k: len(v) for k, v in index["shards"].items()},
    "postings_terms": len(index["postings"]),
    "top_score": results[0][1] if results else 0.0,
    "verify_errors": verify_index(index),
}
assert result["N"] == 120
assert abs(result["avgdl"] - 22.225) < 1e-9
assert sum(result["shard_sizes"].values()) == 120
assert len(result["shard_sizes"]) == 4
assert result["verify_errors"] == []
assert results and results[0][1] > 0
print(json.dumps(result, sort_keys=True))
