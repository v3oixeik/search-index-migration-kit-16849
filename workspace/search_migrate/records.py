"""Document record helpers: validation, text extraction, keys, copies.

A record is a plain mapping with a string id, title and body
fields, an optional category, a list of tags, a numeric price,
and an updated timestamp. Validation is the single gate every
ingest path uses: build, upsert, and atomic batch all call
validate_record, so a bad record can never enter an index
through one path and slip past another. Copies are deep in
the tag list only, which keeps the helper cheap and explicit.
"""

import copy

from .errors import BadRecordError


def validate_record(doc):
    if not isinstance(doc, dict):
        raise BadRecordError("record must be an object")
    doc_id = doc.get("id")
    if not isinstance(doc_id, str) or not doc_id.strip():
        raise BadRecordError("record lacks a non empty string id")
    if "title" not in doc and "body" not in doc:
        raise BadRecordError("record lacks title and body fields")
    if "price" in doc:
        price = doc["price"]
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise BadRecordError("record price must be a number")
        if price < 0:
            raise BadRecordError("record price must not be negative")
    return doc


def doc_id(doc):
    return doc.get("id") if isinstance(doc, dict) else None


def doc_text(doc):
    if not isinstance(doc, dict):
        return ""
    return (doc.get("title") or "") + " " + (doc.get("body") or "")


def doc_title(doc):
    return doc.get("title") or "" if isinstance(doc, dict) else ""


def doc_body(doc):
    return doc.get("body") or "" if isinstance(doc, dict) else ""


def doc_category(doc):
    return doc.get("category") if isinstance(doc, dict) else None


def doc_tags(doc):
    if not isinstance(doc, dict):
        return []
    tags = doc.get("tags") or []
    return list(tags) if isinstance(tags, list) else []


def price_of(doc):
    if not isinstance(doc, dict):
        return None
    return doc.get("price")


def is_empty_doc(doc):
    return not doc_text(doc).strip()


def doc_key(doc):
    return (doc_id(doc),)


def sort_docs(docs):
    return sorted(docs, key=lambda d: str(d.get("id", "")))


def copy_doc(doc):
    out = copy.copy(doc)
    if isinstance(doc.get("tags"), list):
        out["tags"] = list(doc["tags"])
    return out


def copy_docs(docs):
    return [copy_doc(d) for d in docs]


def record_summary(doc):
    return {
        "id": doc_id(doc),
        "category": doc_category(doc),
        "tags": doc_tags(doc),
        "price": price_of(doc),
        "empty": is_empty_doc(doc),
        "text_len": len(doc_text(doc)),
    }


def docs_by_id(docs):
    out = {}
    for doc in docs:
        validate_record(doc)
        out[doc["id"]] = doc
    return out


def count_by_category(docs):
    counts = {}
    for doc in docs:
        cat = doc_category(doc)
        if cat:
            counts[cat] = counts.get(cat, 0) + 1
    return counts
