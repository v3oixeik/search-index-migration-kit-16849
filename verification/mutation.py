"""AST and source mutation runner.

Creates a temp copy of the repo, applies solution/reference.patch,
then applies one source mutant at a time and runs the unittest suite.
A mutant is detected when the suite fails. Writes
verification/mutation_report.json in the repo root given by --root.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

MUTANTS = [
    ("mut01", "search_migrate/tokenizer.py",
     '_SUFFIXES = ("ing", "ed", "es", "s")', '_SUFFIXES = ("ed", "es", "s")',
     "stemming drops ing handling"),
    ("mut02", "search_migrate/tokenizer.py",
     "if raw in STOPWORDS:", "if False:",
     "stopwords no longer dropped"),
    ("mut03", "search_migrate/tokenizer.py",
     'lowered = str(text).lower()', 'lowered = str(text)',
     "normalization no longer lowercases"),
    ("mut04", "search_migrate/tokenizer.py",
     'if word.endswith("ss"):', 'if False:',
     "ss stem guard removed"),
    ("mut05", "search_migrate/migrate.py",
     "return int(digest, 16) % num_shards", "return 0",
     "sharding collapses to shard 0"),
    ("mut06", "search_migrate/migrate.py", "K1 = 1.5", "K1 = 2.5",
     "BM25 k1 changed"),
    ("mut07", "search_migrate/migrate.py", "B = 0.75", "B = 0.0",
     "BM25 b changed"),
    ("mut08", "search_migrate/migrate.py",
     "(N - df + 0.5) / (df + 0.5)", "(N - df + 0.5) / (df + 1.5)",
     "BM25 idf denominator changed"),
    ("mut09", "search_migrate/migrate.py",
     "return idf * tf * (K1 + 1.0) / denom", "return float(tf)",
     "BM25 replaced by raw TF"),
    ("mut10", "search_migrate/migrate.py",
     "out.setdefault(value, set()).add(key)", "pass",
     "synonym map no longer symmetric"),
    ("mut11", "search_migrate/migrate.py",
     "return sorted(seen)", "return sorted(terms)",
     "synonym expansion returns input only"),
    ("mut12", "search_migrate/query.py",
     "elif doc.get(key) != val:", "elif False:",
     "facet filter never rejects"),
    ("mut13", "search_migrate/query.py",
     "sorted(scores.items(), key=lambda item: (-item[1], item[0]))",
     "sorted(scores.items(), key=lambda item: (-item[1], item[0]), reverse=True)",
     "ranking order reversed"),
    ("mut14", "search_migrate/query.py",
     "return ranked[:top_k]", "return ranked",
     "top-k limit ignored"),
    ("mut15", "search_migrate/query.py", "if offset:", "if False:",
     "offset pagination ignored"),
    ("mut16", "search_migrate/migrate.py",
     "def atomic_batch(index, records, synonyms=None):\n    for rec in records:\n        _validate_record(rec)",
     "def atomic_batch(index, records, synonyms=None):\n    for rec in records:\n        pass",
     "atomic batch validation removed"),
    ("mut17", "search_migrate/migrate.py",
     "def upsert(index, doc, synonyms=None):\n    _validate_record(doc)",
     "def upsert(index, doc, synonyms=None):\n    pass",
     "upsert validation removed"),
    ("mut18", "search_migrate/migrate.py",
     '"N": index.get("N", 0),', '"N": 0,',
     "checkpoint records zero docs"),
    ("mut19", "search_migrate/migrate.py",
     "def verify_index(index):\n    errors = []",
     "def verify_index(index):\n    return []",
     "verify always passes"),
    ("mut20", "search_migrate/migrate.py",
     "doc_len[doc_id] = len(toks)", "doc_len[doc_id] = 1",
     "doc lengths forced to one"),
    ("mut21", "search_migrate/migrate.py",
     "(sum(doc_len.values()) / len(doc_len)) if doc_len else 0.0", "1.0",
     "average length forced to one"),
    ("mut22", "search_migrate/migrate.py",
     'index["docs"].pop(doc_id, None)', "pass",
     "delete no longer removes docs"),
    ("mut23", "search_migrate/query.py",
     "terms = tokenize(query_text)", "terms = str(query_text).lower().split()",
     "query terms no longer tokenized"),
    ("mut24", "search_migrate/cli.py",
     "errors = verify_index(index)", "errors = []",
     "CLI verify ignores errors"),
    ("mut25", "search_migrate/cli.py",
     'if not isinstance(data, dict) or data.get("version") != 2:',
     "if False:",
     "rollback checkpoint check removed"),
    ("mut26", "search_migrate/tokenizer.py",
     're.sub(r"[^a-z0-9]+", " ", lowered)', "lowered",
     "punctuation no longer stripped"),
    ("mut27", "search_migrate/migrate.py",
     "denom = tf + K1 * (1.0 - B + B * doc_len / avgdl)", "denom = tf + K1",
     "BM25 length normalization removed"),
    ("mut28", "search_migrate/migrate.py",
     'facets["category"].setdefault(cat, []).append(doc_id)', "pass",
     "category facet index empty"),
    ("mut29", "search_migrate/migrate.py", "NUM_SHARDS = 4", "NUM_SHARDS = 1",
     "shard count forced to one"),
    ("mut30", "search_migrate/tokenizer.py",
     '_SUFFIXES = ("ing", "ed", "es", "s")', '_SUFFIXES = ("s", "es", "ed", "ing")',
     "stem suffix order changed"),
]


def run_tests(workdir):
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                          cwd=workdir, capture_output=True, text=True)
    return proc.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    results = []
    detected = 0
    for mut_id, rel, old, new, desc in MUTANTS:
        with tempfile.TemporaryDirectory() as tmp:
            for sub in ("workspace", "tests", "solution"):
                shutil.copytree(os.path.join(root, sub), os.path.join(tmp, sub))
            proc = subprocess.run(["git", "apply", "solution/reference.patch"],
                                  cwd=tmp, capture_output=True, text=True)
            if proc.returncode != 0:
                results.append({"id": mut_id, "description": desc, "detected": False,
                                "error": "reference patch failed to apply"})
                continue
            path = os.path.join(tmp, "workspace", rel)
            text = open(path, encoding="utf-8").read()
            if old not in text:
                results.append({"id": mut_id, "description": desc, "detected": False,
                                "error": "mutant anchor not found"})
                continue
            open(path, "w", encoding="utf-8").write(text.replace(old, new, 1))
            rc = run_tests(tmp)
            is_detected = rc != 0
            detected += 1 if is_detected else 0
            results.append({"id": mut_id, "description": desc, "detected": is_detected,
                            "returncode": rc})
    total = len(results)
    rate = detected / total if total else 0.0
    report = {"mutants": total, "detected": detected, "undetected": total - detected,
              "detection_rate": rate, "results": results}
    out = os.path.join(root, "verification", "mutation_report.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
    print("mutation: " + str(detected) + "/" + str(total) + " detected, detection rate " + str(round(rate, 4)))
    return 0 if rate >= 0.85 else 1


if __name__ == "__main__":
    sys.exit(main())
