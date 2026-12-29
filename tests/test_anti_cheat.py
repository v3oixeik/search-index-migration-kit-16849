import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE_DIR = os.path.join(ROOT, "workspace", "search_migrate")


class TestAntiCheat(unittest.TestCase):
    def _code(self):
        text = ""
        for name in os.listdir(CODE_DIR):
            if name.endswith(".py"):
                text += open(os.path.join(CODE_DIR, name), encoding="utf-8").read() + "\n"
        return text

    def test_no_hardcoded_doc_ids_in_solution_code(self):
        code = self._code()
        self.assertNotRegex(code, r"doc-\d{3}")
        self.assertNotIn("doc-001", code)

    def test_no_hardcoded_rankings(self):
        code = self._code()
        self.assertNotIn("laptop battery", code)
        self.assertNotIn("expected_top", code.lower())

    def test_solution_code_does_not_import_tests(self):
        code = self._code()
        self.assertNotIn("import tests", code)
        self.assertNotIn("from tests", code)
        self.assertNotIn("test_query", code)

    def test_no_secret_or_credential_strings(self):
        code = self._code()
        lowered = code.lower()
        self.assertNotIn("api_key", lowered)
        self.assertNotIn("password", lowered)
        self.assertNotIn("access_token", lowered)
        self.assertNotIn("secret", lowered)

    def test_no_banned_punctuation_in_code(self):
        code = self._code()
        for cp in [0x2014, 0x2013, 0x2011, 0x2022, 0x2192, 0x2190]:
            self.assertNotIn(chr(cp), code)


if __name__ == "__main__":
    unittest.main()
