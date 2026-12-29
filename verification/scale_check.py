"""Scale check: build an index from a generated 2000 doc deterministic
extension of the seeded data in a temp directory, time the build and
a query, and write verification/scale_report.json in the repo root
given by --root. The 2000 docs are generated at run time from seed
16849 and are not added to the repo data. The check applies the
reference patch to a temp copy first, so it measures the fixed
migration, not the baseline.
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

VOCAB = ["laptop", "camera", "book", "garden", "kitchen", "phone",
         "watch", "chair", "bicycle", "headphones", "solar", "river",
         "mountain", "notebook", "photo", "novel", "audio", "mobile",
         "guide", "harbor", "summit", "trail", "lunar", "forest"]
CATEGORIES = ["electronics", "home", "outdoor", "books", "kitchen"]


def generate_docs(count, seed=16849):
    rng = random.Random(seed)
    docs = []
    for i in range(count):
        topic = VOCAB[i % 12]
        body_words = [rng.choice(VOCAB) for _ in range(18)]
        body_words.insert(0, topic)
        docs.append({
            "id": "scale-" + str(i + 1).zfill(4),
            "title": topic + " guide " + str(i + 1),
            "body": " ".join(body_words),
            "category": CATEGORIES[i % len(CATEGORIES)],
            "tags": [topic, CATEGORIES[i % len(CATEGORIES)]],
            "price": round(rng.uniform(10.0, 99.0), 2),
            "updated_at": "2026-01-01T00:00:00Z",
        })
    return docs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    docs = generate_docs(2000)
    with tempfile.TemporaryDirectory() as tmp:
        for sub in ("workspace", "tests", "solution"):
            shutil.copytree(os.path.join(root, sub), os.path.join(tmp, sub))
        proc = subprocess.run(
            [sys.executable, os.path.join(root, "verification", "apply_patch.py"),
             "--root", tmp, os.path.join(tmp, "solution", "reference.patch")],
            capture_output=True, text=True)
        if proc.returncode != 0:
            print("scale check: reference patch failed to apply: " + proc.stderr[:200], file=sys.stderr)
            return 1
        sys.path.insert(0, os.path.join(tmp, "workspace"))
        from search_migrate.migrate import build_v2, verify_index
        from search_migrate.query import search
        syn = json.load(open(os.path.join(tmp, "workspace", "data", "synonyms.json")))
        start = time.perf_counter()
        index = build_v2(docs, syn)
        build_s = time.perf_counter() - start
        start = time.perf_counter()
        results = search(index, "laptop battery", top_k=10)
        query_s = time.perf_counter() - start
        errors = verify_index(index)
        shard_sizes = {k: len(v) for k, v in index["shards"].items()}
    report = {
        "timestamp": stamp,
        "seed": 16849,
        "generated_docs": 2000,
        "index_N": index["N"],
        "avgdl": index["avgdl"],
        "build_seconds": round(build_s, 6),
        "query_seconds": round(query_s, 6),
        "query": "laptop battery",
        "query_top_k": 10,
        "query_results": len(results),
        "query_top_score": results[0][1] if results else None,
        "query_top_doc": results[0][0] if results else None,
        "shard_sizes": shard_sizes,
        "verify_errors": errors,
        "docs_in_repo": False,
        "note": "docs generated at run time in a temp directory from seed 16849, not stored in repo data",
    }
    out = os.path.join(root, "verification", "scale_report.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print("scale check: 2000 docs built in " + str(round(build_s, 4)) +
          "s, query in " + str(round(query_s, 6)) + "s, verify errors " + str(len(errors)))
    return 0 if index["N"] == 2000 and not errors and len(results) == 10 else 1


if __name__ == "__main__":
    sys.exit(main())
