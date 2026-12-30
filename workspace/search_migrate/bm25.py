"""BM25 scoring: idf, length normalization, term score.

The formula is fixed by the contract: idf is the natural log
of one plus (N minus df plus 0.5) divided by (df plus 0.5),
and the term factor is tf times (k1 plus 1) divided by tf
plus k1 times (1 minus b plus b times doc length divided by
average length). A zero tf, a zero corpus, or a zero average
length scores zero. Length norms are precomputed per doc so
a search pass can reuse one norm per doc instead of dividing
on every term hit.
"""

import math

K1 = 1.5
B = 0.75


def idf_value(df, N):
    return math.log(1.0 + (N - df + 0.5) / (df + 0.5))


def length_norm(doc_len, avgdl, k1=K1, b=B):
    if avgdl <= 0:
        return float(k1)
    return k1 * (1.0 - b + b * doc_len / avgdl)


def precompute_norms(doc_len, avgdl, k1=K1, b=B):
    norms = {}
    for doc_id, length in doc_len.items():
        norms[doc_id] = length_norm(length, avgdl, k1, b)
    return norms


def bm25_score(tf, df, N, doc_len, avgdl, k1=K1, b=B):
    if tf <= 0 or N <= 0 or avgdl <= 0:
        return 0.0
    idf = idf_value(df, N)
    denom = tf + length_norm(doc_len, avgdl, k1, b)
    return idf * tf * (k1 + 1.0) / denom


def bm25_with_norm(tf, df, N, norm, k1=K1):
    if tf <= 0 or N <= 0:
        return 0.0
    idf = idf_value(df, N)
    return idf * tf * (k1 + 1.0) / (tf + norm)


def score_doc(term_hits, doc_id, N, doc_len, avgdl):
    total = 0.0
    for term, hits in term_hits.items():
        if doc_id not in hits:
            continue
        total += bm25_score(hits[doc_id], len(hits), N,
                            doc_len.get(doc_id, 0), avgdl)
    return total
