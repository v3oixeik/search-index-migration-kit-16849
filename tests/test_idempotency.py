import copy
import unittest

from helpers import load_docs, load_json
from search_migrate.migrate import build_v2, delete, upsert


class TestIdempotency(unittest.TestCase):
    def setUp(self):
        self.docs = load_docs()
        self.syn = load_json("synonyms.json")

    def test_reindex_identical(self):
        a = build_v2(self.docs, self.syn)
        b = build_v2(self.docs, self.syn)
        self.assertEqual(a, b)

    def test_upsert_same_doc_twice_identical(self):
        index = build_v2(self.docs, self.syn)
        doc = dict(self.docs[0])
        upsert(index, doc, self.syn)
        first = copy.deepcopy(index)
        upsert(index, doc, self.syn)
        self.assertEqual(index, first)

    def test_delete_then_rebuild_stable(self):
        index = build_v2(self.docs, self.syn)
        delete(index, "doc-001", self.syn)
        first = copy.deepcopy(index)
        rebuilt = build_v2([d for d in self.docs if d["id"] != "doc-001"], self.syn)
        self.assertEqual(index["postings"], rebuilt["postings"])
        self.assertEqual(index["shards"], rebuilt["shards"])
        self.assertEqual(index["facets"], rebuilt["facets"])
        self.assertEqual(index["avgdl"], rebuilt["avgdl"])

    def test_build_after_empty_field_docs(self):
        index = build_v2(self.docs, self.syn)
        self.assertEqual(index["N"], 120)
        again = build_v2(self.docs, self.syn)
        self.assertEqual(index, again)


if __name__ == "__main__":
    unittest.main()
