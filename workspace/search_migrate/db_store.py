"""Live database store for search index rows using pg8000.

The store connects only when PGHOST is set. Without that
variable every call reports live False and touches no
network. A live connection is always closed in a finally
block, and its cursor is closed in a nested finally block.
Persisting an index first applies the schema file, then
inserts docs, postings, shards, facets, and synonyms with
one statement per row and a single commit, using conflict
clauses so a second persist of the same index is a no op.
"""

import json
import os
import pathlib


def live_db_config():
    host = os.environ.get("PGHOST")
    if not host:
        return None
    return {
        "host": host,
        "port": int(os.environ.get("PGPORT", "5432")),
        "database": os.environ.get("PGDATABASE", "search_index"),
        "user": os.environ.get("PGUSER", "search"),
        "password": os.environ.get("PGPASSWORD", ""),
    }


def connect_db(config=None):
    cfg = config if config is not None else live_db_config()
    if cfg is None:
        return None
    import pg8000.dbapi
    return pg8000.dbapi.connect(
        host=cfg["host"], port=cfg["port"], database=cfg["database"],
        user=cfg["user"], password=cfg["password"])


def schema_sql_text():
    here = pathlib.Path(__file__).resolve()
    for base in (here.parents[2], here.parents[3], here.parents[1]):
        path = base / "db" / "init" / "schema.sql"
        if path.is_file():
            return path.read_text()
    return ""


def _apply_schema(cur):
    text = schema_sql_text()
    for statement in text.split(";"):
        cleaned = statement.strip()
        if cleaned:
            cur.execute(cleaned)


def health_check_db(config=None):
    conn = connect_db(config)
    if conn is None:
        return False
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1")
            row = cur.fetchone()
            return row is not None and row[0] == 1
        finally:
            cur.close()
    except Exception:
        return False
    finally:
        conn.close()


def persist_index(index, config=None):
    conn = connect_db(config)
    if conn is None:
        return {"live": False, "docs": 0, "postings": 0, "shards": 0,
                "facets": 0, "synonyms": 0}
    docs = index.get("docs", {})
    postings = index.get("postings", {})
    shards = index.get("shards", {})
    facets = index.get("facets", {})
    synonyms = index.get("synonyms", {})
    counts = {"live": True, "docs": 0, "postings": 0, "shards": 0,
              "facets": 0, "synonyms": 0}
    try:
        cur = conn.cursor()
        try:
            _apply_schema(cur)
            for doc_id, doc in docs.items():
                cur.execute(
                    "INSERT INTO search_docs (doc_id, title, body, "
                    "category, price, updated_at, doc_len) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (doc_id) DO NOTHING",
                    (doc_id, doc.get("title") or "", doc.get("body") or "",
                     doc.get("category"), doc.get("price"),
                     doc.get("updated_at"),
                     (index.get("doc_len") or {}).get(doc_id, 0)))
                counts["docs"] += 1
            for term, hits in postings.items():
                for doc_id, tf in hits.items():
                    cur.execute(
                        "INSERT INTO search_postings (term, doc_id, tf) "
                        "VALUES (%s, %s, %s) "
                        "ON CONFLICT (term, doc_id) DO NOTHING",
                        (term, doc_id, tf))
                    counts["postings"] += 1
            for shard_id, ids in shards.items():
                for doc_id in ids:
                    cur.execute(
                        "INSERT INTO search_shards (shard_id, doc_id) "
                        "VALUES (%s, %s) "
                        "ON CONFLICT (shard_id, doc_id) DO NOTHING",
                        (int(shard_id), doc_id))
                    counts["shards"] += 1
            for facet_key, group in facets.items():
                for facet_value, ids in group.items():
                    for doc_id in ids:
                        cur.execute(
                            "INSERT INTO search_facets (facet_key, "
                            "facet_value, doc_id) VALUES (%s, %s, %s) "
                            "ON CONFLICT (facet_key, facet_value, doc_id) "
                            "DO NOTHING",
                            (facet_key, facet_value, doc_id))
                        counts["facets"] += 1
            for term, values in synonyms.items():
                for value in values:
                    cur.execute(
                        "INSERT INTO search_synonyms (term, synonym) "
                        "VALUES (%s, %s) "
                        "ON CONFLICT (term, synonym) DO NOTHING",
                        (term, value))
                    counts["synonyms"] += 1
            cur.execute(
                "INSERT INTO search_meta (meta_key, meta_value) "
                "VALUES (%s, %s) ON CONFLICT (meta_key) DO UPDATE SET "
                "meta_value = EXCLUDED.meta_value",
                ("index_n", str(index.get("N", 0))))
            conn.commit()
        finally:
            cur.close()
    finally:
        conn.close()
    return counts


def count_docs(config=None):
    conn = connect_db(config)
    if conn is None:
        return 0
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT COUNT(*) FROM search_docs")
            return int(cur.fetchone()[0])
        finally:
            cur.close()
    finally:
        conn.close()


def table_columns(table, config=None):
    conn = connect_db(config)
    if conn is None:
        return []
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = %s ORDER BY ordinal_position",
                (table,))
            return [row[0] for row in cur.fetchall()]
        finally:
            cur.close()
    finally:
        conn.close()


def tables_present(config=None):
    conn = connect_db(config)
    if conn is None:
        return set()
    try:
        cur = conn.cursor()
        try:
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = %s ORDER BY table_name",
                ("public",))
            return {row[0] for row in cur.fetchall()}
        finally:
            cur.close()
    finally:
        conn.close()
