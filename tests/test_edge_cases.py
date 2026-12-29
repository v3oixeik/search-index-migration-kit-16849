import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import expected_bm25, load_docs, load_json
from search_migrate.migrate import (atomic_batch, build_v2, checkpoint,
                                    delete, expand_synonyms, upsert,
                                    verify_index)
from search_migrate.query import search

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.join(ROOT, "workspace")
DATA = os.path.join(WS, "data")


def run_cli(args):
    env = dict(os.environ)
    env["PYTHONPATH"] = WS
    return subprocess.run(
        [sys.executable, "-m", "search_migrate.cli"] + args,
        capture_output=True, text=True, env=env, cwd=ROOT)


class TestEdgeCases(unittest.TestCase):
    def setUp(self):
        self.docs = load_docs()
        self.syn = load_json("synonyms.json")
        self.index = build_v2(self.docs, self.syn)

    def test_empty_title_and_body_doc_kept(self):
        doc = {"id": "doc-900", "title": "", "body": "",
               "category": "books", "tags": ["book"], "price": 1.0,
               "updated_at": "2026-01-01T00:00:00Z"}
        index = build_v2(self.docs + [doc], self.syn)
        self.assertIn("doc-900", index["docs"])
        self.assertEqual(index["doc_len"]["doc-900"], 0)
        self.assertEqual(index["N"], 121)
        all_ids = [d for ids in index["shards"].values() for d in ids]
        self.assertIn("doc-900", all_ids)
        self.assertIn("doc-900", index["facets"]["category"]["books"])
        self.assertEqual(verify_index(index), [])
        self.assertNotIn("doc-900", [d for d, _ in search(index, "book", top_k=200)])

    def test_empty_title_doc_kept(self):
        self.assertEqual(self.index["docs"]["doc-119"]["title"], "")
        self.assertTrue(self.index["doc_len"]["doc-119"] > 0)
        self.assertIn("doc-119", self.index["facets"]["category"]["books"])

    def test_empty_body_doc_kept(self):
        self.assertEqual(self.index["docs"]["doc-120"]["body"], "")
        self.assertEqual(self.index["doc_len"]["doc-120"], 5)
        self.assertIn("doc-120", self.index["facets"]["tag"]["phone"])

    def test_duplicate_doc_ids_last_wins(self):
        docs = [{"id": "dup-1", "title": "laptop", "body": "laptop",
                 "category": "electronics", "tags": [], "price": 1.0},
                {"id": "dup-1", "title": "camera", "body": "camera",
                 "category": "home", "tags": [], "price": 2.0}]
        index = build_v2(docs, {})
        self.assertEqual(index["N"], 1)
        self.assertEqual(index["docs"]["dup-1"]["title"], "camera")
        self.assertIn("camera", index["postings"])
        self.assertNotIn("laptop", index["postings"])
        self.assertEqual(verify_index(index), [])

    def test_unknown_facet_category_empty(self):
        self.assertEqual(search(self.index, "laptop", facet={"category": "no-such"}), [])
        self.assertEqual(search(self.index, "laptop battery", top_k=20,
                                facet={"category": "no-such"}), [])

    def test_unknown_facet_tag_empty(self):
        self.assertEqual(search(self.index, "laptop", facet={"tag": "no-such"}), [])
        self.assertEqual(search(self.index, "camera", facet={"tag": "no-such"}), [])

    def test_facet_tag_filter(self):
        results = search(self.index, "laptop", top_k=20, facet={"tag": "laptop"})
        self.assertTrue(results)
        for doc_id, _ in results:
            self.assertIn("laptop", self.index["docs"][doc_id]["tags"])

    def test_topk_larger_than_result_count(self):
        all_res = search(self.index, "laptop", top_k=120)
        bigger = search(self.index, "laptop", top_k=999)
        self.assertEqual(bigger, all_res)
        self.assertEqual(len(bigger), 12)

    def test_offset_beyond_results_empty(self):
        self.assertEqual(search(self.index, "laptop", top_k=10, offset=999), [])
        self.assertEqual(search(self.index, "laptop", top_k=10, offset=12), [])

    def test_offset_at_exact_end_empty(self):
        all_res = search(self.index, "laptop", top_k=120)
        self.assertEqual(search(self.index, "laptop", top_k=10, offset=len(all_res)), [])

    def test_synonym_chain_expansion_transitive(self):
        chain = {"a": ["b"], "b": ["c"]}
        expanded = expand_synonyms(["a"], chain)
        self.assertIn("b", expanded)
        self.assertIn("c", expanded)
        self.assertIn("a", expanded)
        back = expand_synonyms(["c"], chain)
        self.assertIn("a", back)
        self.assertIn("b", back)

    def test_synonym_chain_in_built_index(self):
        chain = {"laptop": ["notebook"], "notebook": ["computer"]}
        expanded = expand_synonyms(["laptop"], chain)
        self.assertEqual(expanded, ["computer", "laptop", "notebook"])
        built = build_v2(self.docs[:5], chain)
        self.assertIn("notebook", built["synonyms"].get("laptop", []))
        self.assertIn("computer", built["synonyms"].get("notebook", []))
        self.assertIn("laptop", built["synonyms"].get("notebook", []))

    def test_upsert_only_stopwords_doc(self):
        doc = {"id": "doc-901", "title": "the and of", "body": "",
               "category": "books", "tags": [], "price": 1.0,
               "updated_at": "2026-01-01T00:00:00Z"}
        upsert(self.index, doc, self.syn)
        self.assertEqual(self.index["N"], 121)
        self.assertEqual(self.index["doc_len"]["doc-901"], 0)
        self.assertEqual(verify_index(self.index), [])

    def test_upsert_only_stopwords_search_excludes(self):
        doc = {"id": "doc-901", "title": "the and of", "body": "the",
               "category": "books", "tags": [], "price": 1.0,
               "updated_at": "2026-01-01T00:00:00Z"}
        upsert(self.index, doc, self.syn)
        self.assertNotIn("doc-901", [d for d, _ in search(self.index, "laptop", top_k=200)])
        self.assertEqual(search(self.index, "the and of"), [])

    def test_delete_missing_doc_noop(self):
        before = copy.deepcopy(self.index)
        delete(self.index, "doc-9999", self.syn)
        self.assertEqual(self.index, before)
        self.assertEqual(self.index["N"], 120)
        self.assertEqual(verify_index(self.index), [])

    def test_upsert_missing_title_and_body_raises(self):
        with self.assertRaises(ValueError):
            upsert(self.index, {"id": "doc-903", "price": 1.0}, self.syn)
        with self.assertRaises(ValueError):
            atomic_batch(self.index, [{"id": "doc-904", "price": 1.0}], self.syn)

    def test_corrupt_json_build_fails_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.jsonl")
            open(bad, "w").write("{not json\n")
            out = os.path.join(tmp, "index.json")
            r = run_cli(["build", bad, out])
            self.assertNotEqual(r.returncode, 0)

    def test_corrupt_json_upsert_fails_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "index.json")
            r = run_cli(["build", os.path.join(DATA, "docs.jsonl"), out])
            self.assertEqual(r.returncode, 0, r.stderr)
            bad = os.path.join(tmp, "bad.json")
            open(bad, "w").write("garbage")
            r = run_cli(["upsert", out, bad])
            self.assertNotEqual(r.returncode, 0)

    def test_corrupt_json_search_fails_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            open(bad, "w").write("{not json")
            r = run_cli(["search", bad, "laptop"])
            self.assertNotEqual(r.returncode, 0)

    def test_cli_search_output_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "index.json")
            r = run_cli(["build", os.path.join(DATA, "docs.jsonl"), out,
                         "--synonyms", os.path.join(DATA, "synonyms.json")])
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run_cli(["search", out, "laptop battery", "--top-k", "3"])
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = [ln for ln in r.stdout.strip().splitlines() if ln]
            self.assertEqual(len(lines), 3)
            scores = []
            for ln in lines:
                parts = ln.split("\t")
                self.assertEqual(len(parts), 2)
                self.assertTrue(parts[0].startswith("doc-"))
                scores.append(float(parts[1]))
            self.assertEqual(scores, sorted(scores, reverse=True))
            self.assertAlmostEqual(scores[0], 9.037525700220097, places=9)

    def test_cli_search_topk_output_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "index.json")
            run_cli(["build", os.path.join(DATA, "docs.jsonl"), out,
                     "--synonyms", os.path.join(DATA, "synonyms.json")])
            r = run_cli(["search", out, "laptop", "--top-k", "5"])
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = [ln for ln in r.stdout.strip().splitlines() if ln]
            self.assertEqual(len(lines), 5)

    def test_checkpoint_after_upsert_content(self):
        doc = {"id": "doc-901", "title": "new laptop guide", "body": "laptop battery",
               "category": "electronics", "tags": ["laptop"], "price": 42.0,
               "updated_at": "2026-01-01T00:00:00Z"}
        upsert(self.index, doc, self.syn)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cp.json")
            checkpoint(self.index, path)
            data = json.load(open(path))
            self.assertEqual(data["version"], 2)
            self.assertEqual(data["N"], 121)
            self.assertIn("doc-901", data["doc_ids"])
            self.assertEqual(sum(data["shard_sizes"].values()), 121)
            self.assertAlmostEqual(data["avgdl"], self.index["avgdl"], places=9)

    def test_checkpoint_after_delete_content(self):
        delete(self.index, "doc-001", self.syn)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cp.json")
            checkpoint(self.index, path)
            data = json.load(open(path))
            self.assertEqual(data["N"], 119)
            self.assertNotIn("doc-001", data["doc_ids"])
            self.assertEqual(sum(data["shard_sizes"].values()), 119)
            self.assertEqual(data["doc_ids"], sorted(data["doc_ids"]))

    def test_idempotent_rebuild_after_delete(self):
        delete(self.index, "doc-001", self.syn)
        first = copy.deepcopy(self.index)
        rebuilt = build_v2([d for d in self.docs if d["id"] != "doc-001"], self.syn)
        self.assertEqual(self.index["postings"], rebuilt["postings"])
        self.assertEqual(self.index["shards"], rebuilt["shards"])
        self.assertEqual(self.index["facets"], rebuilt["facets"])
        self.assertEqual(self.index["doc_len"], rebuilt["doc_len"])
        self.assertEqual(self.index["avgdl"], rebuilt["avgdl"])
        self.assertEqual(self.index["N"], rebuilt["N"])
        delete(self.index, "doc-002", self.syn)
        rebuilt2 = build_v2([d for d in self.docs if d["id"] not in ("doc-001", "doc-002")], self.syn)
        self.assertEqual(self.index["postings"], rebuilt2["postings"])
        self.assertEqual(self.index["shards"], rebuilt2["shards"])
        self.assertEqual(first["N"] - 1, self.index["N"])

    def test_bm25_exact_camera_query(self):
        results = search(self.index, "camera photo lens", top_k=3)
        self.assertEqual([d for d, _ in results], ["doc-002", "doc-012", "doc-022"])
        for _, score in results:
            self.assertAlmostEqual(score, 10.164739169634522, places=9)

    def test_bm25_exact_book_query(self):
        results = search(self.index, "book novel story", top_k=3)
        self.assertEqual([d for d, _ in results], ["doc-004", "doc-014", "doc-024"])
        for _, score in results:
            self.assertAlmostEqual(score, 10.439170035582528, places=9)

    def test_bm25_exact_headphones_query(self):
        results = search(self.index, "headphones audio music", top_k=3)
        self.assertEqual([d for d, _ in results], ["doc-003", "doc-013", "doc-023"])
        for _, score in results:
            self.assertAlmostEqual(score, 10.164739169634522, places=9)

    def test_bm25_exact_laptop_battery_query(self):
        results = search(self.index, "laptop battery", top_k=3)
        self.assertEqual([d for d, _ in results], ["doc-001", "doc-011", "doc-021"])
        for _, score in results:
            self.assertAlmostEqual(score, 9.037525700220097, places=9)
        doc_score = dict(results)["doc-001"]
        laptop = expected_bm25(3, 12, 120, 25, 22.225)
        notebook = expected_bm25(2, 12, 120, 25, 22.225)
        battery = expected_bm25(2, 23, 120, 25, 22.225)
        self.assertAlmostEqual(doc_score, laptop + notebook + battery, places=9)

    def test_empty_query_variants(self):
        self.assertEqual(search(self.index, ""), [])
        self.assertEqual(search(self.index, None), [])
        self.assertEqual(search(self.index, "   "), [])
        self.assertEqual(search(self.index, "the and of"), [])
        self.assertEqual(search(self.index, "zzzzqqqq"), [])

    def test_build_empty_doc_list(self):
        index = build_v2([], {})
        self.assertEqual(index["N"], 0)
        self.assertEqual(index["avgdl"], 0.0)
        self.assertEqual(index["docs"], {})
        self.assertEqual(verify_index(index), [])
        self.assertEqual(search(index, "laptop"), [])


if __name__ == "__main__":
    unittest.main()
