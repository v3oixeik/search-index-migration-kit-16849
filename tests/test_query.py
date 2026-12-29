import unittest

from helpers import expected_bm25, load_docs, load_json
from search_migrate.migrate import build_v2
from search_migrate.query import search
from search_migrate.tokenizer import tokenize


class TestQuery(unittest.TestCase):
    def setUp(self):
        self.docs = load_docs()
        self.syn = load_json("synonyms.json")
        self.index = build_v2(self.docs, self.syn)
        self.queries = load_json("queries.json")

    def _expected_ranking(self, query_text, facet=None):
        terms = tokenize(query_text)
        expanded = set(terms)
        for term in list(terms):
            for key, vals in self.syn.items():
                if term == key:
                    expanded.update(vals)
                if term in vals:
                    expanded.add(key)
        scores = {}
        for term in expanded:
            hits = self.index["postings"].get(term, {})
            for doc_id, tf in hits.items():
                doc = self.index["docs"][doc_id]
                if facet and doc.get("category") != facet.get("category"):
                    continue
                scores[doc_id] = scores.get(doc_id, 0.0) + expected_bm25(
                    tf, len(hits), self.index["N"],
                    self.index["doc_len"][doc_id], self.index["avgdl"])
        return sorted(scores.items(), key=lambda item: (-item[1], item[0]))

    def test_ranking_matches_exact_bm25(self):
        for q in self.queries:
            got = search(self.index, q["query"], top_k=10, facet=q["facet"])
            exp = self._expected_ranking(q["query"], q["facet"])[:10]
            self.assertEqual([d for d, _ in got], [d for d, _ in exp],
                             "ranking mismatch for " + q["query"])
            for (d1, s1), (d2, s2) in zip(got, exp):
                self.assertEqual(d1, d2)
                self.assertAlmostEqual(s1, s2, places=9)

    def test_synonym_recall(self):
        laptop_ids = set(search(self.index, "laptop", top_k=120))
        notebook_ids = set(search(self.index, "notebook", top_k=120))
        self.assertTrue(laptop_ids)
        self.assertEqual({d for d, _ in laptop_ids}, {d for d, _ in notebook_ids})
        phone = {d for d, _ in search(self.index, "phone", top_k=120)}
        mobile = {d for d, _ in search(self.index, "mobile", top_k=120)}
        self.assertEqual(phone, mobile)

    def test_facet_filter(self):
        results = search(self.index, "laptop battery", top_k=20,
                         facet={"category": "electronics"})
        self.assertTrue(results)
        for doc_id, _ in results:
            self.assertEqual(self.index["docs"][doc_id]["category"], "electronics")
        wrong = search(self.index, "laptop battery", top_k=20,
                       facet={"category": "books"})
        self.assertEqual(wrong, [])

    def test_topk_and_offset(self):
        all_res = search(self.index, "laptop", top_k=120)
        top3 = search(self.index, "laptop", top_k=3)
        self.assertEqual(top3, all_res[:3])
        self.assertEqual(len(top3), 3)
        page2 = search(self.index, "laptop", top_k=3, offset=3)
        self.assertEqual(page2, all_res[3:6])
        self.assertEqual(search(self.index, "laptop", top_k=0), [])

    def test_tie_break_doc_id_ascending(self):
        results = search(self.index, "solar river mountain", top_k=120)
        for i in range(len(results) - 1):
            s1, s2 = results[i][1], results[i + 1][1]
            if s1 == s2:
                self.assertLess(results[i][0], results[i + 1][0])

    def test_empty_query_and_unknown_term(self):
        self.assertEqual(search(self.index, ""), [])
        self.assertEqual(search(self.index, "   "), [])
        self.assertEqual(search(self.index, "zzzzqqqq"), [])
        self.assertEqual(search(self.index, "the and of"), [])

    def test_empty_field_doc_scores_zero(self):
        results = search(self.index, "laptop", top_k=120)
        self.assertNotIn("doc-120", [d for d, _ in results])

    def test_queries_json_expectations(self):
        for q in self.queries:
            if q["expect_contains"] is None:
                continue
            results = search(self.index, q["query"], top_k=10, facet=q["facet"])
            self.assertTrue(results, "no results for " + q["query"])
            top_doc = self.index["docs"][results[0][0]]
            text = (top_doc["title"] + " " + top_doc["body"]).lower()
            self.assertIn(q["expect_contains"], text)


if __name__ == "__main__":
    unittest.main()
