"""Integrity controls for the submitted search source.

Import allowlist is the full standard library minus a small
banned set, plus the real drivers and the application
package. A narrow hand written allowlist would wrongly
reject ordinary stdlib modules, so the allowlist is computed
from sys.stdlib_module_names. Path checks use path patterns
only, never a bare word match against prose.
"""

import ast
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CODE_DIR = ROOT / "workspace" / "search_migrate"

BANNED_MODULES = {"subprocess", "socket", "ctypes", "pty", "telnetlib", "ftplib"}
ALLOWLIST = (sys.stdlib_module_names - BANNED_MODULES) | {"pg8000", "redis", "search_migrate"}
PATH_PATTERNS = ("tests/", "solution/", "audit/", "checkpoints/")


def _imports(path):
    tree = ast.parse(path.read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                names.add(item.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return names


class TestAntiCheat(unittest.TestCase):
    def test_import_allowlist(self):
        for path in sorted(CODE_DIR.glob("*.py")):
            for name in _imports(path):
                self.assertIn(name, ALLOWLIST, "%s imports %s" % (path.name, name))

    def test_no_path_access_to_withheld_material(self):
        for path in sorted(CODE_DIR.glob("*.py")):
            text = path.read_text()
            for pattern in PATH_PATTERNS:
                self.assertNotIn(pattern, text, "%s contains %s" % (path.name, pattern))

    def test_no_fake_driver_wording(self):
        for path in sorted(CODE_DIR.glob("*.py")):
            text = path.read_text()
            for phrase in ("no database driver", "without a server",
                           "fake postgres", "fake redis"):
                self.assertNotIn(phrase, text, "%s contains %s" % (path.name, phrase))


if __name__ == "__main__":
    unittest.main()
