"""Postings and doc lengths: stemmed token frequencies per doc.

Postings map each stemmed token to a mapping of doc id to
term frequency in that doc. Doc length is the token count
after normalization, stopword removal, and stemming, so a
doc with only stopwords has length zero and contributes no
postings. Average length is the mean doc length, zero for an
empty corpus. Merging two posting maps adds frequencies for
shared term and doc pairs.
"""

from .records import doc_text
from .tokenizer import tokenize


def build_postings(docs):
    postings = {}
    doc_len = {}
    for doc in sorted(docs, key=lambda d: str(d.get("id", ""))):
        doc_id = doc.get("id")
        toks = tokenize(doc_text(doc))
        doc_len[doc_id] = len(toks)
        for tok in toks:
            postings.setdefault(tok, {})[doc_id] = postings.setdefault(tok, {}).get(doc_id, 0) + 1
    return postings, doc_len


def doc_lengths(docs):
    lengths = {}
    for doc in docs:
        lengths[doc.get("id")] = len(tokenize(doc_text(doc)))
    return lengths


def avg_length(doc_len):
    if not doc_len:
        return 0.0
    return sum(doc_len.values()) / len(doc_len)


def term_df(postings, term):
    return len(postings.get(term, {}))


def posting_terms(index):
    return sorted((index.get("postings") or {}).keys())


def merge_postings(left, right):
    out = {}
    for postings in (left, right):
        for term, hits in postings.items():
            target = out.setdefault(term, {})
            for doc_id, tf in hits.items():
                target[doc_id] = target.get(doc_id, 0) + tf
    return out


def doc_tokens(doc):
    return tokenize(doc_text(doc))
