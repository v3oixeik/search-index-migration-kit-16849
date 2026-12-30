#!/usr/bin/env python3
"""Checkpoint M4: atomicity rollback and verify on the fixed source."""
import copy
import contextlib
import io
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workspace"))

from search_migrate import cli as cli_module
from search_migrate.index_v1 import load_docs, load_json_file
from search_migrate.migrate import atomic_batch, build_v2, checkpoint, verify_index

data_dir = ROOT / "workspace" / "data"
docs = load_docs(str(data_dir / "docs.jsonl"))
syn = load_json_file(str(data_dir / "synonyms.json"))
index = build_v2(docs, syn)
before = copy.deepcopy(index)
good = {"id": "doc-901", "title": "good laptop", "body": "laptop",
        "category": "electronics", "tags": [], "price": 10.0,
        "updated_at": "2026-01-01T00:00:00Z"}
bad = {"id": "doc-902", "title": "bad", "body": "bad", "price": -5.0}
raised = False
try:
    atomic_batch(index, [good, bad], syn)
except ValueError:
    raised = True
rollback_held = index == before
with tempfile.TemporaryDirectory() as tmp:
    cp_path = str(pathlib.Path(tmp) / "cp.json")
    checkpoint(index, cp_path)
    with open(cp_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    bad_path = str(pathlib.Path(tmp) / "bad.json")
    with open(bad_path, "w", encoding="utf-8") as handle:
        json.dump({"version": 1, "N": 0}, handle)
    with contextlib.redirect_stderr(io.StringIO()):
        cli_code = cli_module.main(["rollback", bad_path, str(pathlib.Path(tmp) / "out.json")])
result = {
    "milestone": "M4",
    "N": index["N"],
    "atomic_raised": raised,
    "rollback_held": rollback_held,
    "checkpoint_N": payload["N"],
    "checkpoint_doc_ids": len(payload["doc_ids"]),
    "checkpoint_avgdl": payload["avgdl"],
    "verify_errors": verify_index(index),
    "cli_rollback_bad_code": cli_code,
}
assert result["atomic_raised"] and result["rollback_held"]
assert result["checkpoint_N"] == 120 and result["checkpoint_doc_ids"] == 120
assert abs(result["checkpoint_avgdl"] - 22.225) < 1e-9
assert result["verify_errors"] == []
assert result["cli_rollback_bad_code"] == 2
print(json.dumps(result, sort_keys=True))
