"""Live integration tests against real Postgres, Redis, and HTTP.

These tests run only when REQUIRE_LIVE_INFRA=1 or PGHOST is
set, which is the verify service in docker compose. Offline
they skip. When live they use native pg8000, native redis,
and urllib directly, never through a test double, to check
persisted rows, table structure, cache keys and TTL, command
growth, and real TCP HTTP end to end behavior.
"""

import json
import os
import pathlib
import sys
import unittest
import urllib.request
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "workspace"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")


def _db_config():
    return {
        "host": os.environ.get("PGHOST", "db"),
        "port": int(os.environ.get("PGPORT", "5432")),
        "database": os.environ.get("PGDATABASE", "search_index"),
        "user": os.environ.get("PGUSER", "search"),
        "password": os.environ.get("PGPASSWORD", ""),
    }


def _sample_docs():
    suffix = uuid.uuid4().hex[:8]
    return [
        {"id": "live-" + suffix + "-a", "title": "live sample guide",
         "body": "live sample guide text", "category": "books",
         "tags": ["live"], "price": 12.0,
         "updated_at": "2026-01-01T00:00:00Z"},
        {"id": "live-" + suffix + "-b", "title": "live sample second",
         "body": "live sample second text", "category": "books",
         "tags": ["live"], "price": 13.0,
         "updated_at": "2026-01-01T00:00:00Z"},
    ]


class TestLiveIntegration(unittest.TestCase):
    def setUp(self):
        if not LIVE:
            self.skipTest("live infra not configured")

    def test_live_db_persist_and_count(self):
        import pg8000.dbapi
        from search_migrate.db_store import count_docs, table_columns
        from search_migrate.service import run_search_migration
        columns = table_columns("search_docs")
        self.assertEqual(columns, ["doc_id", "title", "body", "category",
                                   "price", "updated_at", "doc_len"])
        before = count_docs()
        docs = _sample_docs()
        result = run_search_migration(docs, {})
        self.assertTrue(result["persistence"]["live"])
        self.assertEqual(result["persistence"]["docs"], 2)
        self.assertEqual(result["N"], 2)
        after = count_docs()
        self.assertEqual(after, before + 2)
        cfg = _db_config()
        conn = pg8000.dbapi.connect(**cfg)
        try:
            cur = conn.cursor()
            try:
                cur.execute("SELECT title FROM search_docs WHERE doc_id = %s",
                            (docs[0]["id"],))
                row = cur.fetchone()
            finally:
                cur.close()
        finally:
            conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "live sample guide")

    def test_live_db_tables_present(self):
        from search_migrate.db_store import tables_present
        tables = tables_present()
        for name in ("search_docs", "search_postings", "search_shards",
                     "search_facets", "search_synonyms",
                     "search_checkpoints", "search_meta"):
            self.assertIn(name, tables)

    def test_live_redis_keys_ttl_and_stats(self):
        import redis
        from search_migrate.cache_store import (cache_search_result,
                                                cache_stats,
                                                get_cached_search)
        client = redis.Redis(host=os.environ.get("REDIS_HOST", "cache"),
                             port=int(os.environ.get("REDIS_PORT", "6379")),
                             db=0, socket_timeout=5, decode_responses=True)
        try:
            before = int(client.info("stats")["total_commands_processed"])
            self.assertTrue(client.ping())
        finally:
            client.close()
        key = "live-" + uuid.uuid4().hex[:8]
        result = cache_search_result(key, [["live-x", 1.5]], ttl=3600)
        self.assertTrue(result["live"])
        self.assertEqual(get_cached_search(key), [["live-x", 1.5]])
        client = redis.Redis(host=os.environ.get("REDIS_HOST", "cache"),
                             port=int(os.environ.get("REDIS_PORT", "6379")),
                             db=0, socket_timeout=5, decode_responses=True)
        try:
            ttl = client.ttl("search:result:" + key)
            after = int(client.info("stats")["total_commands_processed"])
        finally:
            client.close()
        self.assertTrue(0 < ttl <= 3600)
        self.assertTrue(after > before)
        stats = cache_stats()
        self.assertTrue(stats["live"])
        self.assertTrue(stats["total_commands_processed"] >= after)

    def test_live_http_end_to_end(self):
        body = json.dumps({"query": "laptop", "top_k": 3}).encode()
        req = urllib.request.Request(API_BASE + "/search", data=body,
                                     headers={"Content-Type": "application/json"},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            payload = json.loads(resp.read().decode())
        self.assertEqual(payload["count"], 3)
        self.assertEqual(len(payload["results"]), 3)
        with urllib.request.urlopen(API_BASE + "/health", timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            health = json.loads(resp.read().decode())
        self.assertTrue(health["db_ok"])
        self.assertTrue(health["cache_ok"])
        self.assertEqual(health["status"], "ok")
        docs = _sample_docs()
        body = json.dumps({"docs": docs, "synonyms": {}}).encode()
        req = urllib.request.Request(API_BASE + "/build", data=body,
                                     headers={"Content-Type": "application/json"},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            built = json.loads(resp.read().decode())
        self.assertEqual(built["N"], 2)
        body = json.dumps({"query": "live sample", "top_k": 10}).encode()
        req = urllib.request.Request(API_BASE + "/search", data=body,
                                     headers={"Content-Type": "application/json"},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            payload = json.loads(resp.read().decode())
        self.assertEqual(payload["count"], 2)


if __name__ == "__main__":
    unittest.main()
