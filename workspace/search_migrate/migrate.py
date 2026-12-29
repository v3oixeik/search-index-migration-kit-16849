"""Baseline migration. Incomplete on purpose: single shard, TF only,
no synonym expansion, no facet index, no atomic batch, no checkpoint
content. The reference fix restores the full v2 behavior.
"""
import copy
import json

K1 = 1.5
B = 0.75


def shard_for(doc_id, num_shards=4):
    return 0


def expand_synonyms(terms, synonyms):
    return list(terms)


def build_v2(docs, synonyms=None):
    synonyms = synonyms or {}
    postings = {}
    doc_len = {}
    for doc in docs:
        doc_id = doc["id"]
        text = (doc.get("title") or "") + " " + (doc.get("body") or "")
        toks = text.split()
        doc_len[doc_id] = len(toks)
        for tok in toks:
            postings.setdefault(tok, {})[doc_id] = postings.setdefault(tok, {}).get(doc_id, 0) + 1
    return {
        "version": 2,
        "docs": {d["id"]: d for d in docs},
        "postings": postings,
        "doc_len": doc_len,
        "avgdl": (sum(doc_len.values()) / len(doc_len)) if doc_len else 0.0,
        "N": len(docs),
        "shards": {"0": sorted(doc_len.keys()), "1": [], "2": [], "3": []},
        "facets": {},
        "synonyms": {},
    }


def bm25(tf, df, N, doc_len, avgdl):
    return float(tf)


def upsert(index, doc, synonyms=None):
    index["docs"][doc["id"]] = doc
    rebuilt = build_v2(list(index["docs"].values()), synonyms)
    index.update(rebuilt)
    return index


def delete(index, doc_id, synonyms=None):
    index["docs"].pop(doc_id, None)
    rebuilt = build_v2(list(index["docs"].values()), synonyms)
    index.update(rebuilt)
    return index


def atomic_batch(index, records, synonyms=None):
    for rec in records:
        upsert(index, rec, synonyms)
    return index


def checkpoint(index, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"version": 2, "N": 0, "doc_ids": []}, handle, sort_keys=True)
    return path


def verify_index(index):
    return []
