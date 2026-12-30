"""Facet index: category and tag lookups and facet matching.

A facet index groups doc ids by category value and by tag
value, each list sorted in doc id order. Building the index
is a single pass over docs in sorted id order, so the result
is deterministic. Matching a doc against a facet accepts a
mapping with one key, or a colon separated string, and treats
the tag and tags keys as membership in the doc tag list while
every other key is an exact field equality check.
"""

from .records import doc_category, doc_tags


def build_facets(docs):
    facets = {"category": {}, "tag": {}}
    for doc in sorted(docs, key=lambda d: str(d.get("id", ""))):
        doc_id = doc.get("id")
        cat = doc_category(doc)
        if cat:
            facets["category"].setdefault(cat, []).append(doc_id)
        for tag in doc_tags(doc):
            facets["tag"].setdefault(tag, []).append(doc_id)
    for group in facets.values():
        for key in group:
            group[key] = sorted(group[key])
    return facets


def facet_ok(doc, facet):
    if not facet:
        return True
    if isinstance(facet, str):
        key, _, val = facet.partition(":")
        facet = {key: val} if val else {}
    for key, val in facet.items():
        if key in ("tag", "tags"):
            if val not in doc_tags(doc):
                return False
        elif doc.get(key) != val:
            return False
    return True


def facet_values(index, key):
    group = (index.get("facets") or {}).get(key, {})
    return sorted(group.keys())


def docs_for_facet(index, key, value):
    group = (index.get("facets") or {}).get(key, {})
    return list(group.get(value, []))


def facet_counts(index):
    out = {}
    for key, group in (index.get("facets") or {}).items():
        out[key] = {name: len(ids) for name, ids in group.items()}
    return out
