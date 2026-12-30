#!/usr/bin/env python3
"""Checkpoint M1: legacy v1 load on the starting source."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workspace"))

from search_migrate.index_v1 import load_docs, load_legacy, raw_term_frequencies

data_dir = ROOT / "workspace" / "data"
docs = load_docs(str(data_dir / "docs.jsonl"))
legacy = load_legacy(str(data_dir / "legacy_index.json"))
freq = raw_term_frequencies(docs[0]["title"] + " " + docs[0]["body"])
result = {
    "milestone": "M1",
    "docs": len(docs),
    "legacy_docs": len(legacy),
    "first_doc_terms": len(freq),
    "first_doc_id": docs[0]["id"],
}
assert result["docs"] == 120
assert result["legacy_docs"] == 120
assert result["first_doc_terms"] > 0
print(json.dumps(result, sort_keys=True))
