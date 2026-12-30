"""Semantic mutation runner.

Each mutant edits one behavior in a reference patched copy and
runs the full behavior suite in a subprocess. A mutant is detected
when the suite exits non zero. Writes audit/mutation_report.json.
"""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
CODE = "workspace/search_migrate"

MUTANTS = [
    ("stem_ing_removed", "tokenizer.py", '_SUFFIXES = ("ing", "ed", "es", "s")', '_SUFFIXES = ("ed", "es", "s")'),
    ("stopwords_ignored", "tokenizer.py", "if raw in STOPWORDS:", "if False:"),
    ("normalize_no_lower", "tokenizer.py", "lowered = str(text).lower()", "lowered = str(text)"),
    ("stem_ss_guard_removed", "tokenizer.py", 'if word.endswith("ss"):', "if False:"),
    ("punctuation_kept", "tokenizer.py", 're.sub(r"[^a-z0-9]+", " ", lowered)', "lowered"),
    ("suffix_order_changed", "tokenizer.py", '_SUFFIXES = ("ing", "ed", "es", "s")', '_SUFFIXES = ("s", "es", "ed", "ing")'),
    ("shard_collapses", "shards.py", "return int(digest, 16) % num_shards", "return 0"),
    ("bm25_k1_changed", "bm25.py", "K1 = 1.5", "K1 = 2.5"),
    ("bm25_b_changed", "bm25.py", "B = 0.75", "B = 0.0"),
    ("bm25_idf_changed", "bm25.py", "(N - df + 0.5) / (df + 0.5)", "(N - df + 0.5) / (df + 1.5)"),
    ("bm25_becomes_tf", "bm25.py", "return idf * tf * (k1 + 1.0) / denom", "return float(tf)"),
    ("bm25_length_norm_removed", "bm25.py", "return k1 * (1.0 - b + b * doc_len / avgdl)", "return float(k1)"),
    ("synonym_not_symmetric", "synonyms.py", "out.setdefault(value, set()).add(key)", "pass"),
    ("synonym_expansion_input_only", "synonyms.py", "return sorted(seen)", "return sorted(terms)"),
    ("synonym_chain_stops", "synonyms.py", "if nxt not in seen and nxt not in queue:\n                queue.append(nxt)", "if nxt not in seen and nxt not in queue:\n                pass"),
    ("facet_tag_ignored", "facets.py", 'if val not in doc_tags(doc):', "if False:"),
    ("facet_category_empty", "facets.py", 'facets["category"].setdefault(cat, []).append(doc_id)', "pass"),
    ("facet_tag_empty", "facets.py", 'facets["tag"].setdefault(tag, []).append(doc_id)', "pass"),
    ("ranking_reversed", "query.py", "ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))", "ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]), reverse=True)"),
    ("topk_ignored", "query.py", "return ranked[:top_k]", "return ranked"),
    ("offset_ignored", "query.py", "if offset:", "if False:"),
    ("query_no_tokenize", "query.py", "terms = tokenize(query_text)", "terms = str(query_text).lower().split()"),
    ("query_fixed_term", "query.py", "terms = tokenize(query_text)", 'terms = ["laptop"]'),
    ("atomic_validation_removed", "migrate.py", "def atomic_batch(index, records, synonyms=None):\n    for rec in records:\n        _validate_record(rec)", "def atomic_batch(index, records, synonyms=None):\n    for rec in records:\n        pass"),
    ("upsert_validation_removed", "migrate.py", "def upsert(index, doc, synonyms=None):\n    _validate_record(doc)", "def upsert(index, doc, synonyms=None):\n    pass"),
    ("checkpoint_n_zero", "migrate.py", '"N": payload["N"]', '"N": 0'),
    ("verify_always_passes", "migrate.py", "def verify_index(index):\n    errors = []", "def verify_index(index):\n    return []"),
    ("doc_len_forced_one", "postings.py", "doc_len[doc_id] = len(toks)", "doc_len[doc_id] = 1"),
    ("avgdl_forced_one", "migrate.py", "(sum(doc_len.values()) / len(doc_len)) if doc_len else 0.0", "1.0"),
    ("delete_noop", "migrate.py", 'index["docs"].pop(doc_id, None)', "pass"),
    ("shard_count_one", "migrate.py", "NUM_SHARDS = 4", "NUM_SHARDS = 1"),
    ("cli_verify_ignored", "cli.py", "errors = verify_index(index)", "errors = []"),
    ("cli_rollback_unchecked", "cli.py", 'if not isinstance(data, dict) or data.get("version") != 2:', "if False:"),
    ("record_price_negative_allowed", "records.py", "if price < 0:", "if price < -1:"),
    ("record_id_check_removed", "records.py", 'if not isinstance(doc_id, str) or not doc_id.strip():', "if False:"),
    ("postings_raw_tokens", "postings.py", "toks = tokenize(doc_text(doc))", "toks = doc_text(doc).split()"),
    ("docs_digest_fixed", "digest.py", 'def docs_digest(docs):\n    lines = canonical_doc_lines(list(docs))\n    return hashlib.sha256("\\n".join(lines).encode("utf-8")).hexdigest()', 'def docs_digest(docs):\n    lines = canonical_doc_lines(list(docs))\n    return hashlib.sha256(b"fixed").hexdigest()'),
    ("index_digest_fixed", "digest.py", 'return hashlib.sha256("\\n".join(lines).encode("utf-8")).hexdigest()', 'return hashlib.sha256(b"fixed").hexdigest()'),
    ("error_desc_wrong", "errors.py", 'return ERROR_CODES.get(code, "unknown search error")', 'return "unknown"'),
    ("config_shards_one", "config.py", "DEFAULT_NUM_SHARDS = 4", "DEFAULT_NUM_SHARDS = 1"),
]


def fresh_reference_copy(base):
    dest = pathlib.Path(base) / "tree"
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    subprocess.run(["git", "apply", "solution/reference.patch"], cwd=dest,
                   check=True, capture_output=True, text=True)
    return dest


def main():
    start = time.time()
    results = []
    for name, filename, old, new in MUTANTS:
        with tempfile.TemporaryDirectory() as tmp:
            tree = fresh_reference_copy(tmp)
            target = tree / CODE / filename
            text = target.read_text()
            if old not in text:
                results.append({"mutant": name, "status": "not_applied"})
                print("NOT_APPLIED %s" % name)
                continue
            target.write_text(text.replace(old, new, 1))
            proc = subprocess.run([sys.executable, "audit/run_tests.py", str(tree)],
                                  cwd=tree, capture_output=True, text=True, timeout=120)
            status = "killed" if proc.returncode != 0 else "survived"
            results.append({"mutant": name, "file": filename, "status": status})
            print("%s %s" % (status.upper(), name))
    killed = sum(1 for r in results if r["status"] == "killed")
    report = {
        "mutants_total": len(results),
        "killed": killed,
        "survived": sum(1 for r in results if r["status"] == "survived"),
        "kill_rate": round(killed / len(results), 4) if results else 0,
        "elapsed_s": round(time.time() - start, 3),
        "results": results,
    }
    (ROOT / "audit/mutation_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("mutants_total", "killed", "survived", "kill_rate", "elapsed_s")}))
    return 0 if report["kill_rate"] >= 0.95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
