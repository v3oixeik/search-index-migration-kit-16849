-- Search index migration schema. PostgreSQL 16 dialect.
-- One table per stored shape: docs, postings, shards, facets,
-- synonyms, checkpoints, and index meta.
CREATE TABLE IF NOT EXISTS search_docs (
    doc_id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    category TEXT,
    price DOUBLE PRECISION,
    updated_at TEXT,
    doc_len INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_search_docs_category ON search_docs (category);

CREATE TABLE IF NOT EXISTS search_postings (
    term TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    tf INTEGER NOT NULL CHECK (tf > 0),
    PRIMARY KEY (term, doc_id)
);
CREATE INDEX IF NOT EXISTS idx_search_postings_doc ON search_postings (doc_id);

CREATE TABLE IF NOT EXISTS search_shards (
    shard_id INTEGER NOT NULL CHECK (shard_id >= 0),
    doc_id TEXT NOT NULL,
    PRIMARY KEY (shard_id, doc_id)
);

CREATE TABLE IF NOT EXISTS search_facets (
    facet_key TEXT NOT NULL,
    facet_value TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    PRIMARY KEY (facet_key, facet_value, doc_id)
);

CREATE TABLE IF NOT EXISTS search_synonyms (
    term TEXT NOT NULL,
    synonym TEXT NOT NULL,
    PRIMARY KEY (term, synonym)
);

CREATE TABLE IF NOT EXISTS search_checkpoints (
    checkpoint_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS search_meta (
    meta_key TEXT PRIMARY KEY,
    meta_value TEXT NOT NULL
);
