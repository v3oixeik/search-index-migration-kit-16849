"""Milestone replay: read milestones/DAG.json, check it is acyclic,
run M1 to M4 in dependency order against the workspace in --root,
write checkpoints, milestones/trace.jsonl, and
verification/milestones_report.json. Token counts in the trace are
measured estimates from the actual trial run text length, labeled
as estimates in the report. Wait times are measured wall clock
milliseconds for each stage.
"""
import argparse
import copy
import json
import os
import sys
import time
from datetime import datetime, timezone


def topo(milestones):
    order = []
    seen = set()
    by_id = {m["id"]: m for m in milestones}
    visiting = set()

    def visit(mid):
        if mid in seen:
            return
        if mid in visiting:
            raise ValueError("cycle in DAG at " + mid)
        visiting.add(mid)
        for dep in by_id[mid].get("depends_on", []):
            visit(dep)
        visiting.discard(mid)
        seen.add(mid)
        order.append(mid)

    for m in milestones:
        visit(m["id"])
    return order


def estimate_tokens(text):
    return max(1, len(str(text)) // 4)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    sys.path.insert(0, os.path.join(root, "workspace"))
    sys.path.insert(0, os.path.join(root, "tests"))
    from helpers import load_docs, load_json
    from search_migrate.index_v1 import load_legacy, load_docs as load_docs_file
    from search_migrate.migrate import (atomic_batch, build_v2, checkpoint,
                                        delete, upsert, verify_index)
    from search_migrate.query import search
    from search_migrate.tokenizer import tokenize

    dag = json.load(open(os.path.join(root, "milestones", "DAG.json")))
    order = topo(dag["milestones"])
    for m in dag["milestones"]:
        cdir = m.get("checkpoint_dir")
        assert isinstance(cdir, str) and cdir.startswith("checkpoints/m"), (
            "milestone " + m["id"] + " missing checkpoint_dir checkpoints/mN")
        assert cdir == "checkpoints/m" + m["id"][1:].lower(), (
            "milestone " + m["id"] + " checkpoint_dir mismatch: " + str(cdir))
    edges = dag.get("edges", [])
    for src, dst in edges:
        assert order.index(src) < order.index(dst), "edge violates order"

    docs = load_docs()
    syn = load_json("synonyms.json")
    queries = load_json("queries.json")
    trace = []
    results = {}

    docs_text = open(os.path.join(root, "workspace", "data", "docs.jsonl"), encoding="utf-8").read()
    queries_text = open(os.path.join(root, "workspace", "data", "queries.json"), encoding="utf-8").read()

    def stage(mid, fn):
        start = time.perf_counter()
        out_text, result, in_text = fn()
        wait_ms = int((time.perf_counter() - start) * 1000)
        stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        in_tok = estimate_tokens(in_text)
        out_tok = estimate_tokens(out_text)
        assert isinstance(in_tok, int) and in_tok >= 0
        assert isinstance(out_tok, int) and out_tok >= 0
        assert isinstance(wait_ms, int) and wait_ms >= 0
        trace.append({
            "timestamp": stamp,
            "wait_ms": wait_ms,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "milestone_id": mid,
        })
        results[mid] = result
        return result

    def m1():
        toks = tokenize("The Cats Are Walking")
        legacy = load_legacy(os.path.join(root, "workspace", "data", "legacy_index.json"))
        loaded = load_docs_file(os.path.join(root, "workspace", "data", "docs.jsonl"))
        assert toks == ["cat", "walk"], "M1 tokenize mismatch"
        assert len(legacy) == 120 and len(loaded) == 120
        return "tokenize ok, v1 docs 120", {"docs": len(loaded), "tokens": toks}, docs_text

    def m2():
        index = build_v2(docs, syn)
        assert index["N"] == 120
        assert set(index["shards"].keys()) == {"0", "1", "2", "3"}
        return "build ok N 120 shards 4", {"N": index["N"], "avgdl": index["avgdl"]}, docs_text

    def m3():
        index = build_v2(docs, syn)
        counts = {}
        for q in queries:
            counts[q["query"]] = len(search(index, q["query"], top_k=10, facet=q["facet"]))
        assert all(v > 0 for k, v in counts.items() if k != "solar river mountain")
        new = {"id": "doc-901", "title": "new laptop", "body": "laptop",
               "category": "electronics", "tags": ["laptop"], "price": 10.0,
               "updated_at": "2026-01-01T00:00:00Z"}
        upsert(index, new, syn)
        assert index["N"] == 121
        delete(index, "doc-901", syn)
        assert index["N"] == 120
        return "queries 12 upsert delete ok", {"query_results": counts}, queries_text

    def m4():
        index = build_v2(docs, syn)
        before = copy.deepcopy(index)
        good = {"id": "doc-902", "title": "good", "body": "laptop",
                "category": "electronics", "tags": [], "price": 1.0,
                "updated_at": "2026-01-01T00:00:00Z"}
        bad = {"id": "doc-903", "title": "bad", "body": "bad", "price": -1.0}
        try:
            atomic_batch(index, [good, bad], syn)
            raise AssertionError("atomic batch did not raise")
        except ValueError:
            pass
        assert index == before, "M4 rollback failed"
        assert verify_index(index) == []
        return "atomic rollback ok verify clean", {"verify_errors": []}, docs_text

    stage("M1", m1)
    index_m2 = stage("M2", m2)
    stage("M3", m3)
    stage("M4", m4)

    index = build_v2(docs, syn)
    ckpt_dir = os.path.join(root, "checkpoints")
    os.makedirs(os.path.join(root, "verification"), exist_ok=True)
    os.makedirs(os.path.join(root, "milestones"), exist_ok=True)
    for _m in ("m1", "m2", "m3", "m4"):
        os.makedirs(os.path.join(ckpt_dir, _m), exist_ok=True)
    states = {
        "m1": {"milestone": "M1", "docs": len(docs), "tokens_sample": tokenize("The Cats Are Walking")},
        "m2": {"milestone": "M2", "N": index["N"], "avgdl": index["avgdl"],
               "shard_sizes": {k: len(v) for k, v in index["shards"].items()}},
        "m3": {"milestone": "M3", "queries": len(queries),
               "top_laptop": [d for d, _ in search(index, "laptop battery", top_k=3)]},
        "m4": {"milestone": "M4", "verify_errors": verify_index(index), "N": index["N"]},
    }
    for name, payload in states.items():
        with open(os.path.join(ckpt_dir, name, "state.json"), "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
    checkpoint(index, os.path.join(ckpt_dir, "m4", "checkpoint.json"))
    with open(os.path.join(root, "milestones", "trace.jsonl"), "w", encoding="utf-8") as handle:
        for row in trace:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    report = {"dag_acyclic": True, "order": order, "edges": edges,
              "checkpoint_dirs": {m["id"]: m["checkpoint_dir"] for m in dag["milestones"]},
              "milestones": results,
              "note": "input and output token counts are measured estimates from text length in this trial run, not exact model billing counts",
              "checkpoints": ["m1", "m2", "m3", "m4"]}
    with open(os.path.join(root, "verification", "milestones_report.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print("milestones: order " + ",".join(order) + " acyclic True")
    return 0


if __name__ == "__main__":
    sys.exit(main())
