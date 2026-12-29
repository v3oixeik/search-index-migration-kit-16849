import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.join(ROOT, "workspace")
DATA = os.path.join(WS, "data")


def run_cli(args, cwd=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = WS
    return subprocess.run(
        [sys.executable, "-m", "search_migrate.cli"] + args,
        capture_output=True, text=True, env=env, cwd=cwd or ROOT)


class TestCLI(unittest.TestCase):
    def test_build_search_verify_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "index.json")
            r = run_cli(["build", os.path.join(DATA, "docs.jsonl"), out,
                         "--synonyms", os.path.join(DATA, "synonyms.json")])
            self.assertEqual(r.returncode, 0, r.stderr)
            index = json.load(open(out))
            self.assertEqual(index["N"], 120)
            r = run_cli(["verify", out])
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run_cli(["search", out, "laptop battery", "--top-k", "3"])
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = [ln for ln in r.stdout.strip().splitlines() if ln]
            self.assertEqual(len(lines), 3)
            self.assertTrue(all(ln.split("\t")[0].startswith("doc-") for ln in lines))

    def test_verify_corrupt_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            open(bad, "w").write("{not json")
            r = run_cli(["verify", bad])
            self.assertNotEqual(r.returncode, 0)
            good = os.path.join(tmp, "good.json")
            run_cli(["build", os.path.join(DATA, "docs.jsonl"), good])
            data = json.load(open(good))
            data["N"] = 999
            json.dump(data, open(good, "w"))
            r = run_cli(["verify", good])
            self.assertNotEqual(r.returncode, 0)

    def test_search_corrupt_index_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.json")
            open(bad, "w").write("garbage")
            r = run_cli(["search", bad, "laptop"])
            self.assertNotEqual(r.returncode, 0)

    def test_rollback_bad_checkpoint_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "cp.json")
            json.dump({"version": 1, "N": 0}, open(bad, "w"))
            r = run_cli(["rollback", bad, os.path.join(tmp, "out.json")])
            self.assertNotEqual(r.returncode, 0)

    def test_upsert_and_delete_via_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "index.json")
            run_cli(["build", os.path.join(DATA, "docs.jsonl"), out])
            doc = {"id": "doc-777", "title": "new laptop", "body": "laptop battery",
                   "category": "electronics", "tags": ["laptop"], "price": 5.0,
                   "updated_at": "2026-01-01T00:00:00Z"}
            doc_path = os.path.join(tmp, "doc.json")
            json.dump(doc, open(doc_path, "w"))
            r = run_cli(["upsert", out, doc_path])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.load(open(out))["N"], 121)
            r = run_cli(["delete", out, "doc-777"])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.load(open(out))["N"], 120)


if __name__ == "__main__":
    unittest.main()
