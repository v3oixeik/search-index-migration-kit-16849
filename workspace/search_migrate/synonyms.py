"""Synonym map: symmetric closure and transitive expansion.

The input map may list a pair in one direction only. The
stored map is always symmetric: every listed pair appears in
both directions. Expansion follows the symmetric map
transitively with a breadth first walk, so a chain of links
reaches every term reachable from the query term, and the
result is sorted and duplicate free. The stored map itself
only holds direct pairs; the transitive walk happens at
query time, which keeps the stored map small and explicit.
"""

from collections import deque


def symmetric_synonyms(synonyms):
    out = {}
    for key, values in (synonyms or {}).items():
        for value in values:
            out.setdefault(key, set()).add(value)
            out.setdefault(value, set()).add(key)
    return {k: sorted(v) for k, v in out.items()}


def synonym_pairs(synonyms):
    mapping = symmetric_synonyms(synonyms)
    pairs = set()
    for key, values in mapping.items():
        for value in values:
            pairs.add(tuple(sorted((key, value))))
    return sorted(pairs)


def closure_of(term, synonyms):
    mapping = symmetric_synonyms(synonyms)
    seen = [term]
    queue = deque([term])
    while queue:
        current = queue.popleft()
        for nxt in mapping.get(current, []):
            if nxt not in seen:
                seen.append(nxt)
                queue.append(nxt)
    return sorted(seen)


def expand_synonyms(terms, synonyms):
    mapping = symmetric_synonyms(synonyms)
    seen = []
    queue = deque(list(terms))
    while queue:
        term = queue.popleft()
        if term in seen:
            continue
        seen.append(term)
        for nxt in mapping.get(term, []):
            if nxt not in seen and nxt not in queue:
                queue.append(nxt)
    return sorted(seen)


def has_synonym(term, synonyms):
    mapping = symmetric_synonyms(synonyms)
    return term in mapping


def synonyms_for(term, synonyms):
    mapping = symmetric_synonyms(synonyms)
    return list(mapping.get(term, []))


def merge_synonym_maps(left, right):
    merged = {}
    for mapping in (left or {}, right or {}):
        for key, values in mapping.items():
            merged.setdefault(key, set()).update(values)
    return {k: sorted(v) for k, v in merged.items()}
