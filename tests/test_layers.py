"""Layer tests: service orchestration, helpers, offline live
stores, and real TCP HTTP. These tests fail on the broken
starting source and pass after either patch.
"""

import ast
import json
import os
import pathlib
import sys
import threading
import unittest
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "workspace"))

from helpers import expected_bm25, load_docs, load_json

ROOT = pathlib.Path(__file__).resolve().parents[1]
CODE_DIR = ROOT / "workspace" / "search_migrate"


class TestLayers(unittest.TestCase):
    def setUp(self):
        self.docs = load_docs()
        self.syn = load_json("synonyms.json")

    def test_service_end_to_end_exact_ranking(self):
        from search_migrate.config import SearchConfig
        from search_migrate.service import run_search_migration
        cfg = SearchConfig(query_text="laptop battery", top_k=3)
        result = run_search_migration(self.docs, self.syn, cfg)
        self.assertEqual(result["N"], 120)
        self.assertAlmostEqual(result["avgdl"], 22.225, places=9)
        self.assertTrue(result["verify_clean"])
        self.assertEqual(result["result_count"], 3)
        self.assertEqual([d for d, _ in result["results"]],
                         ["doc-001", "doc-011", "doc-021"])
        self.assertAlmostEqual(result["results"][0][1], 9.037525700220097, places=9)
        self.assertTrue(result["all_checks_passed"])
        self.assertEqual(result["persistence"]["live"], bool(os.environ.get("PGHOST")))
        self.assertEqual(result["cache_result"]["live"], bool(os.environ.get("REDIS_HOST")))
        self.assertEqual(result["db_ok"], bool(os.environ.get("PGHOST")))
        self.assertEqual(result["cache_ok"], bool(os.environ.get("REDIS_HOST")))

    def test_service_digest_stable_and_cli_codes(self):
        from search_migrate.service import run_search_migration
        first = run_search_migration(self.docs[:10], self.syn)
        second = run_search_migration(self.docs[:10], self.syn)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["cli"]["build"], 0)
        self.assertEqual(first["cli"]["verify"], 0)
        self.assertEqual(first["cli"]["rollback"], 0)

    def test_config_and_errors(self):
        from search_migrate.config import SearchConfig
        from search_migrate.errors import BadRecordError, describe_code, is_known_code
        from search_migrate.records import validate_record
        cfg = SearchConfig()
        self.assertEqual(cfg.num_shards, 4)
        self.assertEqual(cfg.k1, 1.5)
        self.assertEqual(cfg.with_top_k(5).top_k, 5)
        with self.assertRaises(ValueError):
            SearchConfig.from_mapping({"no_such_key": 1})
        with self.assertRaises(BadRecordError):
            validate_record({"id": "x", "title": "t", "body": "b", "price": -1.0})
        self.assertTrue(is_known_code("bad_record"))
        self.assertEqual(describe_code("bad_record"), "record is not a valid document")

    def test_helpers_tokenizer_synonyms_facets_shards_bm25(self):
        from search_migrate.bm25 import bm25_score
        from search_migrate.facets import build_facets, facet_ok
        from search_migrate.postings import avg_length, build_postings
        from search_migrate.shards import build_shards, shard_for
        from search_migrate.synonyms import expand_synonyms, symmetric_synonyms
        from search_migrate.tokenizer import stem, tokenize
        self.assertEqual(tokenize("The Cats Are Walking"), ["cat", "walk"])
        self.assertEqual(stem("batteries"), "batteri")
        self.assertEqual(expand_synonyms(["a"], {"a": ["b"], "b": ["c"]}),
                         ["a", "b", "c"])
        self.assertIn("notebook", symmetric_synonyms(self.syn)["laptop"])
        facets = build_facets(self.docs)
        self.assertEqual(facets["category"]["electronics"],
                         sorted(d["id"] for d in self.docs if d["category"] == "electronics"))
        self.assertTrue(facet_ok(self.docs[0], None))
        shards = build_shards([d["id"] for d in self.docs], 4)
        self.assertEqual(sorted(sum(shards.values(), [])), sorted(d["id"] for d in self.docs))
        self.assertEqual(shard_for("doc-001"), shard_for("doc-001"))
        postings, doc_len = build_postings(self.docs)
        self.assertAlmostEqual(avg_length(doc_len), 22.225, places=9)
        self.assertAlmostEqual(bm25_score(2, 5, 120, 20, 15.0),
                               expected_bm25(2, 5, 120, 20, 15.0), places=9)

    def test_checkpoint_digest_sqlgen(self):
        from search_migrate.checkpoint_store import checkpoint_payload, validate_checkpoint
        from search_migrate.digest import digest_changes_on_field, docs_digest, index_digest
        from search_migrate.migrate import build_v2
        from search_migrate.sqlgen import (all_insert_statements, doc_table_ddl,
                                           doc_values_literal, insert_doc_sql)
        index = build_v2(self.docs, self.syn)
        payload = checkpoint_payload(index)
        self.assertEqual(payload["N"], 120)
        self.assertTrue(validate_checkpoint(payload))
        self.assertEqual(index_digest(index), docs_digest(self.docs))
        self.assertTrue(digest_changes_on_field(self.docs, "title", "changed title value"))
        self.assertIn("search_docs", insert_doc_sql())
        self.assertIn("search_docs", doc_table_ddl())
        self.assertIn("search_docs", doc_values_literal(self.docs[0], 25))
        self.assertEqual(set(all_insert_statements().keys()),
                         {"docs", "postings", "shards", "facets", "synonyms",
                          "checkpoints", "meta"})

    def test_db_cache_offline_fallback(self):
        from search_migrate.cache_store import (cache_health, cache_search_result,
                                                cache_stats, get_cached_search)
        from search_migrate.db_store import health_check_db, persist_index
        from search_migrate.migrate import build_v2
        index = build_v2(self.docs[:3], self.syn)
        if os.environ.get("PGHOST"):
            persisted = persist_index(index)
            self.assertTrue(persisted["live"])
            self.assertEqual(persisted["docs"], 3)
            self.assertTrue(health_check_db())
        else:
            self.assertEqual(persist_index(index), {"live": False, "docs": 0, "postings": 0,
                                                    "shards": 0, "facets": 0, "synonyms": 0})
            self.assertFalse(health_check_db())
        if os.environ.get("REDIS_HOST"):
            self.assertTrue(cache_health())
            stats = cache_stats()
            self.assertTrue(stats["live"])
            self.assertGreaterEqual(stats["total_commands_processed"], 0)
            out = cache_search_result("offline-key", [["a", 1.0]], ttl=60)
            self.assertTrue(out["live"])
            self.assertEqual(get_cached_search("offline-key"), [["a", 1.0]])
        else:
            self.assertFalse(cache_health())
            self.assertEqual(cache_stats(), {"live": False, "total_commands_processed": 0})
            out = cache_search_result("offline-key", [["a", 1.0]], ttl=60)
            self.assertFalse(out["live"])
            self.assertEqual(get_cached_search("offline-key"), [["a", 1.0]])

    def test_http_server_real_tcp(self):
        from search_migrate.http_service import create_server, health_payload, make_handler
        from search_migrate.migrate import build_v2
        from search_migrate.query import search
        index = build_v2(self.docs, self.syn)

        def process_search(payload):
            results = search(index, payload.get("query", ""),
                             top_k=int(payload.get("top_k", 10)))
            return {"results": [[d, s] for d, s in results], "count": len(results)}

        def process_build(payload):
            built = build_v2(payload.get("docs", []), payload.get("synonyms", {}))
            return {"N": built["N"], "avgdl": built["avgdl"]}

        def health_check():
            return health_payload(False, False)

        handler = make_handler(process_search, process_build, health_check)
        server = create_server("127.0.0.1", 0, handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            base = "http://127.0.0.1:%d" % port
            with urllib.request.urlopen(base + "/health", timeout=5) as resp:
                health = json.loads(resp.read().decode())
            self.assertEqual(health["status"], "degraded")
            body = json.dumps({"query": "laptop battery", "top_k": 3}).encode()
            req = urllib.request.Request(base + "/search", data=body,
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                payload = json.loads(resp.read().decode())
            self.assertEqual(payload["count"], 3)
            self.assertEqual(payload["results"][0][0], "doc-001")
            body = json.dumps({"docs": self.docs[:2], "synonyms": {}}).encode()
            req = urllib.request.Request(base + "/build", data=body,
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                built = json.loads(resp.read().decode())
            self.assertEqual(built["N"], 2)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_file_helpers(self):
        from search_migrate import cli
        with self.subTest("helpers exist"):
            self.assertTrue(callable(cli.build_index_file))
            self.assertTrue(callable(cli.search_index_file))
        with __import__("tempfile").TemporaryDirectory() as tmp:
            docs_path = os.path.join(tmp, "docs.jsonl")
            with open(docs_path, "w", encoding="utf-8") as handle:
                for doc in self.docs:
                    handle.write(json.dumps(doc, sort_keys=True) + "\n")
            out_path = os.path.join(tmp, "index.json")
            syn_path = os.path.join(ROOT, "workspace", "data", "synonyms.json")
            self.assertEqual(cli.build_index_file(docs_path, out_path, syn_path), 0)
            results = cli.search_index_file(out_path, "laptop battery", top_k=3)
            self.assertEqual([d for d, _ in results], ["doc-001", "doc-011", "doc-021"])

    def test_service_imports_every_module(self):
        reachable = {"service"}
        queue = ["service"]
        while queue:
            name = queue.pop()
            path = CODE_DIR / (name + ".py")
            if not path.is_file():
                continue
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 1:
                    target = node.module or (node.names[0].name if node.names else None)
                    if target and target not in reachable:
                        reachable.add(target)
                        queue.append(target)
        expected = {p.stem for p in CODE_DIR.glob("*.py")} - {"service", "__init__"}
        missing = expected - reachable
        self.assertEqual(missing, set(), "service does not reach %s" % (missing,))

    def test_no_orphan_modules_static(self):
        reachable = {"service"}
        queue = ["service"]
        while queue:
            name = queue.pop()
            path = CODE_DIR / (name + ".py")
            if not path.is_file():
                continue
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 1:
                    target = node.module or (node.names[0].name if node.names else None)
                    if target and target not in reachable:
                        reachable.add(target)
                        queue.append(target)
        all_modules = {p.stem for p in CODE_DIR.glob("*.py")} - {"__init__"}
        self.assertEqual(all_modules - reachable, set(),
                         "orphan modules %s" % (all_modules - reachable,))


if __name__ == "__main__":
    unittest.main()
