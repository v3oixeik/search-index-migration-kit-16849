"""Canonical digests for docs and indexes.

A digest must be stable under input order and sensitive to
every field in a kept doc. This module defines the canonical
projection once: sort docs by id, render each doc as one
compact JSON line with sorted keys, and hash the newline
joined lines with SHA 256. The empty set hashes to the SHA
256 of an empty string. Two indexes with the same docs in a
different build order therefore share one digest, while a
one field change in any doc changes the digest.
"""

import hashlib
import json


def canonical_doc_lines(docs):
    lines = []
    for doc in sorted(docs, key=lambda d: str(d.get("id", ""))):
        lines.append(json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str))
    return lines


def doc_digest(doc):
    line = json.dumps(doc, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


def index_digest(index):
    docs = list((index.get("docs") or {}).values())
    lines = canonical_doc_lines(docs)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def docs_digest(docs):
    lines = canonical_doc_lines(list(docs))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def digests_match(left, right):
    if isinstance(left, dict) and isinstance(right, dict):
        return index_digest(left) == index_digest(right)
    return docs_digest(left) == docs_digest(right)


def empty_digest():
    return hashlib.sha256(b"").hexdigest()


def digest_changes_on_field(docs, field, new_value):
    if not docs:
        return False
    changed = [dict(d) for d in docs]
    changed[0][field] = new_value
    return docs_digest(docs) != docs_digest(changed)
