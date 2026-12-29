import unittest

from helpers import load_docs
from search_migrate.tokenizer import STOPWORDS, normalize, stem, tokenize


class TestTokenizer(unittest.TestCase):
    def test_normalize_lowercases_and_strips_punctuation(self):
        self.assertEqual(normalize("Hello, World!"), "hello world")
        self.assertEqual(normalize("LAPTOP-2026"), "laptop 2026")
        self.assertEqual(normalize(None), "")

    def test_stopwords_dropped(self):
        self.assertEqual(tokenize("the laptop and the camera"), ["laptop", "camera"])
        self.assertIn("the", STOPWORDS)
        self.assertIn("and", STOPWORDS)

    def test_stem_suffixes(self):
        self.assertEqual(stem("cats"), "cat")
        self.assertEqual(stem("boxes"), "box")
        self.assertEqual(stem("walked"), "walk")
        self.assertEqual(stem("walking"), "walk")
        self.assertEqual(stem("bakes"), "bak")

    def test_stem_guards(self):
        self.assertEqual(stem("class"), "class")
        self.assertEqual(stem("cat"), "cat")
        self.assertEqual(stem("is"), "is")
        self.assertEqual(stem("run"), "run")

    def test_tokenize_full_sentence(self):
        self.assertEqual(tokenize("The Cats Are Walking"), ["cat", "walk"])
        self.assertEqual(tokenize(""), [])
        self.assertEqual(tokenize("   "), [])

    def test_tokenize_stems_query_terms(self):
        self.assertEqual(tokenize("laptops batteries"), ["laptop", "batteri"])
        self.assertEqual(tokenize("cameras"), ["camera"])


if __name__ == "__main__":
    unittest.main()
