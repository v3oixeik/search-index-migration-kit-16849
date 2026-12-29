import copy
import math
import unittest

from helpers import expected_bm25, load_docs, load_json
from search_migrate.migrate import (atomic_batch, bm25, build_v2, checkpoint,
                                    delete, expand_synonyms, shard_for,
                                    upsert, verify_index)
from search_migrate.tokenizer import tokenize


class TestMigrate(unittest.TestCase):
    def setUp(self):
        self.docs = load_docs()
        self.syn = load_json("synonyms.json")
        self.index = build_v2(self.docs, self.syn)

    def test_shards_partition_and_deterministic(self):
        shards = self.index["shards"]
        self.assertEqual(set(shards.keys()), {"0", "1", "2", "3"})
        all_ids = [d for ids in shards.values() for d in ids]
        self.assertEqual(sorted(all_ids), sorted(d["id"] for d in self.docs))
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual(len([s for s in shards.values() if s]), 4)
        again = build_v2(self.docs, self.syn)
        self.assertEqual(again["shards"], self.index["shards"])
        for doc_id in [d["id"] for d in self.docs]:
            self.assertEqual(shard_for(doc_id), shard_for(doc_id))

    def test_bm25_exact_formula(self):
        self.assertAlmostEqual(bm25(2, 5, 120, 20, 15.0),
                               expected_bm25(2, 5, 120, 20, 15.0), places=9)
        self.assertAlmostEqual(bm25(1, 1, 120, 10, 15.0),
                               expected_bm25(1, 1, 120, 10, 15.0), places=9)
        self.assertEqual(bm25(0, 5, 120, 20, 15.0), 0.0)
        self.assertEqual(bm25(2, 5, 120, 20, 0.0), 0.0)
        # k1 and b are fixed: a different k1 must change the score
        self.assertNotAlmostEqual(bm25(3, 10, 120, 30, 15.0),
                                  math.log(1 + (120 - 10 + 0.5) / 10.5) * 3 * 2.5 / (3 + 2.0 * (0.25 + 0.75 * 2.0)),
                                  places=6)

    def test_bm25_matches_index_scores(self):
        term = "laptop"
        hits = self.index["postings"][term]
        for doc_id, tf in list(hits.items())[:3]:
            got = bm25(tf, len(hits), self.index["N"],
                       self.index["doc_len"][doc_id], self.index["avgdl"])
            self.assertAlmostEqual(got, expected_bm25(tf, len(hits), self.index["N"],
                                   self.index["doc_len"][doc_id], self.index["avgdl"]), places=9)

    def test_synonym_map_symmetric_and_expansion(self):
        self.assertIn("notebook", self.index["synonyms"].get("laptop", []))
        self.assertIn("laptop", self.index["synonyms"].get("notebook", []))
        expanded = expand_synonyms(["laptop"], self.syn)
        self.assertIn("notebook", expanded)
        self.assertIn("laptop", expanded)
        expanded2 = expand_synonyms(["notebook"], self.syn)
        self.assertIn("laptop", expanded2)
        self.assertEqual(expand_synonyms(["garden"], self.syn), ["garden"])

    def test_expand_synonyms_asymmetric_input(self):
        one_way = {"laptop": ["notebook"]}
        self.assertIn("notebook", expand_synonyms(["laptop"], one_way))
        self.assertIn("laptop", expand_synonyms(["notebook"], one_way))
        built = build_v2(self.docs[:5], one_way)
        self.assertIn("laptop", built["synonyms"].get("notebook", []))

    def test_facet_index(self):
        facets = self.index["facets"]
        self.assertIn("electronics", facets["category"])
        laptop_ids = sorted(d["id"] for d in self.docs if d["category"] == "electronics")
        self.assertEqual(facets["category"]["electronics"], laptop_ids)
        self.assertIn("laptop", facets["tag"])
        self.assertEqual(facets["tag"]["laptop"],
                         sorted(d["id"] for d in self.docs if "laptop" in d["tags"]))

    def test_empty_field_docs_kept(self):
        self.assertIn("doc-120", self.index["docs"])
        self.assertIn("doc-119", self.index["docs"])
        all_ids = [d for ids in self.index["shards"].values() for d in ids]
        self.assertIn("doc-120", all_ids)
        self.assertIn("doc-119", all_ids)
        self.assertEqual(self.index["N"], 120)

    def test_postings_use_stemmed_tokens(self):
        self.assertIn("laptop", self.index["postings"])
        self.assertNotIn("laptops", self.index["postings"])
        self.assertIn("camera", self.index["postings"])
        toks = tokenize("laptops walking")
        self.assertEqual(toks, ["laptop", "walk"])

    def test_upsert_replaces_and_delete_removes(self):
        doc = dict(self.docs[0])
        doc["body"] = "zebra quantum orchard"
        upsert(self.index, doc, self.syn)
        self.assertIn("zebra", self.index["postings"])
        self.assertEqual(self.index["N"], 120)
        delete(self.index, doc["id"], self.syn)
        self.assertEqual(self.index["N"], 119)
        self.assertNotIn(doc["id"], self.index["docs"])
        all_ids = [d for ids in self.index["shards"].values() for d in ids]
        self.assertNotIn(doc["id"], all_ids)
        self.assertEqual(verify_index(self.index), [])

    def test_upsert_bad_record_raises(self):
        with self.assertRaises(ValueError):
            upsert(self.index, {"id": "doc-904", "title": "bad", "body": "bad", "price": -1.0}, self.syn)
        with self.assertRaises(ValueError):
            upsert(self.index, {"title": "no id", "body": "x"}, self.syn)

    def test_upsert_new_doc(self):
        new = {"id": "doc-999", "title": "new laptop guide", "body": "laptop battery",
               "category": "electronics", "tags": ["laptop"], "price": 42.0,
               "updated_at": "2026-01-01T00:00:00Z"}
        upsert(self.index, new, self.syn)
        self.assertEqual(self.index["N"], 121)
        self.assertIn("doc-999", self.index["facets"]["category"]["electronics"])
        self.assertEqual(verify_index(self.index), [])

    def test_atomic_batch_rollback_on_bad_record(self):
        before = copy.deepcopy(self.index)
        good = {"id": "doc-901", "title": "good laptop", "body": "laptop",
                "category": "electronics", "tags": [], "price": 10.0,
                "updated_at": "2026-01-01T00:00:00Z"}
        bad = {"id": "doc-902", "title": "bad", "body": "bad", "price": -5.0}
        with self.assertRaises(ValueError):
            atomic_batch(self.index, [good, bad], self.syn)
        self.assertEqual(self.index, before)
        with self.assertRaises(ValueError):
            atomic_batch(self.index, [{"title": "no id", "body": "x"}], self.syn)
        self.assertEqual(self.index, before)

    def test_atomic_batch_success_applies_all(self):
        recs = [{"id": "doc-901", "title": "good laptop", "body": "laptop",
                 "category": "electronics", "tags": ["laptop"], "price": 10.0,
                 "updated_at": "2026-01-01T00:00:00Z"},
                {"id": "doc-902", "title": "good camera", "body": "camera",
                 "category": "home", "tags": ["camera"], "price": 20.0,
                 "updated_at": "2026-01-01T00:00:00Z"}]
        atomic_batch(self.index, recs, self.syn)
        self.assertEqual(self.index["N"], 122)
        self.assertIn("doc-901", self.index["docs"])
        self.assertIn("doc-902", self.index["docs"])
        self.assertEqual(verify_index(self.index), [])

    def test_checkpoint_content(self):
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cp.json")
            checkpoint(self.index, path)
            import json
            with open(path) as fh:
                data = json.load(fh)
            self.assertEqual(data["version"], 2)
            self.assertEqual(data["N"], 120)
            self.assertEqual(data["doc_ids"], sorted(d["id"] for d in self.docs))
            self.assertEqual(sum(data["shard_sizes"].values()), 120)
            self.assertAlmostEqual(data["avgdl"], self.index["avgdl"], places=9)

    def test_verify_index_clean_and_corrupt(self):
        self.assertEqual(verify_index(self.index), [])
        bad = copy.deepcopy(self.index)
        bad["postings"]["laptop"] = {}
        self.assertTrue(verify_index(bad))
        bad2 = copy.deepcopy(self.index)
        bad2["N"] = 999
        self.assertTrue(verify_index(bad2))
        bad3 = copy.deepcopy(self.index)
        bad3["shards"]["0"] = bad3["shards"]["0"] + bad3["shards"]["1"]
        self.assertTrue(verify_index(bad3))


if __name__ == "__main__":
    unittest.main()
