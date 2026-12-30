"""SQL generation matching the container schema.

The schema file defines seven tables with the same keys and
checks as the Python contract. This module renders the
parameterised insert statements and literal insert values
for those tables, so a loader can move a migration run into
the database without hand writing SQL per row. Literals are
escaped by doubling single quotes, integers render as plain
numbers, and missing optional text renders as NULL. The
generated statements name the same tables and columns as
the schema, and the DDL fragment here mirrors its primary
keys for review purposes.
"""

TABLE_DOCS = "search_docs"
TABLE_POSTINGS = "search_postings"
TABLE_SHARDS = "search_shards"
TABLE_FACETS = "search_facets"
TABLE_SYNONYMS = "search_synonyms"
TABLE_CHECKPOINTS = "search_checkpoints"
TABLE_META = "search_meta"


def _literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    raise ValueError("unsupported literal type: %r" % (type(value),))


def insert_doc_sql():
    return ("INSERT INTO %s (doc_id, title, body, category, price, "
            "updated_at, doc_len) VALUES ($1, $2, $3, $4, $5, $6, $7) "
            "ON CONFLICT (doc_id) DO NOTHING;" % TABLE_DOCS)


def insert_posting_sql():
    return ("INSERT INTO %s (term, doc_id, tf) VALUES ($1, $2, $3) "
            "ON CONFLICT (term, doc_id) DO NOTHING;" % TABLE_POSTINGS)


def insert_shard_sql():
    return ("INSERT INTO %s (shard_id, doc_id) VALUES ($1, $2) "
            "ON CONFLICT (shard_id, doc_id) DO NOTHING;" % TABLE_SHARDS)


def insert_facet_sql():
    return ("INSERT INTO %s (facet_key, facet_value, doc_id) "
            "VALUES ($1, $2, $3) "
            "ON CONFLICT (facet_key, facet_value, doc_id) DO NOTHING;"
            % TABLE_FACETS)


def insert_synonym_sql():
    return ("INSERT INTO %s (term, synonym) VALUES ($1, $2) "
            "ON CONFLICT (term, synonym) DO NOTHING;" % TABLE_SYNONYMS)


def insert_checkpoint_sql():
    return ("INSERT INTO %s (checkpoint_id, payload) VALUES ($1, $2) "
            "ON CONFLICT (checkpoint_id) DO NOTHING;" % TABLE_CHECKPOINTS)


def upsert_meta_sql():
    return ("INSERT INTO %s (meta_key, meta_value) VALUES ($1, $2) "
            "ON CONFLICT (meta_key) DO UPDATE SET meta_value = "
            "EXCLUDED.meta_value;" % TABLE_META)


def doc_values_literal(doc, doc_len):
    rendered = ", ".join((
        _literal(doc.get("id")),
        _literal(doc.get("title") or ""),
        _literal(doc.get("body") or ""),
        _literal(doc.get("category")),
        _literal(doc.get("price")),
        _literal(doc.get("updated_at")),
        _literal(doc_len),
    ))
    return "INSERT INTO %s VALUES (%s);" % (TABLE_DOCS, rendered)


def posting_values_literal(term, doc_id, tf):
    rendered = ", ".join((_literal(term), _literal(doc_id), _literal(tf)))
    return "INSERT INTO %s VALUES (%s);" % (TABLE_POSTINGS, rendered)


def doc_table_ddl():
    return ("CREATE TABLE IF NOT EXISTS search_docs (doc_id TEXT "
            "PRIMARY KEY, title TEXT NOT NULL DEFAULT '', body TEXT "
            "NOT NULL DEFAULT '', category TEXT, price DOUBLE PRECISION, "
            "updated_at TEXT, doc_len INTEGER NOT NULL DEFAULT 0);")


def all_insert_statements():
    return {
        "docs": insert_doc_sql(),
        "postings": insert_posting_sql(),
        "shards": insert_shard_sql(),
        "facets": insert_facet_sql(),
        "synonyms": insert_synonym_sql(),
        "checkpoints": insert_checkpoint_sql(),
        "meta": upsert_meta_sql(),
    }


def all_table_names():
    return [TABLE_DOCS, TABLE_POSTINGS, TABLE_SHARDS, TABLE_FACETS,
            TABLE_SYNONYMS, TABLE_CHECKPOINTS, TABLE_META]
