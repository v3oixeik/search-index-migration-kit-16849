#!/usr/bin/env python3
"""Checkpoint M3: query facets synonyms incremental on the fixed source."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workspace"))

from search_migrate.index_v1 import load_docs, load_json_file
from search_migrate.migrate import build_v2, delete, upsert, verify_index
from search_migrate.query import search

data_dir = ROOT / "workspace" / "data"
docs = load_docs(str(data_dir / "docs.jsonl"))
syn = load_json_file(str(data_dir / "synonyms.json"))
index = build_v2(docs, syn)
laptop = {d for d, _ in search(index, "laptop", top_k=120)}
notebook = {d for d, _ in search(index, "notebook", top_k=120)}
facet = search(index, "laptop battery", top_k=20, facet={"category": "electronics"})
new_doc = {"id": "doc-901", "title": "new laptop guide", "body": "laptop battery",
           "category": "electronics", "tags": ["laptop"], "price": 42.0,
           "updated_at": "2026-01-01T00:00:00Z"}
upsert(index, new_doc, syn)
after_upsert = index["N"]
delete(index, "doc-901", syn)
result = {
    "milestone": "M3",
    "synonym_recall_equal": laptop == notebook,
    "synonym_count": len(laptop),
    "facet_count": len(facet),
    "facet_all_electronics": all(index["docs"][d]["category"] == "electronics" for d, _ in facet),
    "after_upsert": after_upsert,
    "after_delete": index["N"],
    "verify_errors": verify_index(index),
}
assert result["synonym_recall_equal"] and result["synonym_count"] == 12
assert result["facet_count"] > 0 and result["facet_all_electronics"]
assert result["after_upsert"] == 121 and result["after_delete"] == 120
assert result["verify_errors"] == []
print(json.dumps(result, sort_keys=True))
