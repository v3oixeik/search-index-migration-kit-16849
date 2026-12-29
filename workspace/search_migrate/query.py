"""Baseline query. Incomplete on purpose: TF ranking, no facet
filter, no synonym expansion, no deterministic tie break.
"""
from .migrate import bm25


def search(index, query_text, top_k=10, facet=None, offset=0):
    if not query_text or not str(query_text).strip():
        return []
    terms = str(query_text).lower().split()
    scores = {}
    postings = index.get("postings", {})
    for term in terms:
        for doc_id, tf in postings.get(term, {}).items():
            scores[doc_id] = scores.get(doc_id, 0.0) + float(tf)
    ranked = sorted(scores.items(), key=lambda item: -item[1])
    if offset:
        ranked = ranked[offset:]
    return ranked[:top_k]
