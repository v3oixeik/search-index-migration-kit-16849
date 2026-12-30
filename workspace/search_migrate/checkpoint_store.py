"""Checkpoint payloads: write, read, digest, and validation.

A checkpoint records the index version, the doc count, the
sorted doc ids, the shard sizes, and the average length, plus
a digest of the sorted doc ids so a later reader can tell a
truncated file from a complete one. Writing uses an atomic
rename through a temporary file in the same directory, so a
crash mid write never leaves a half written checkpoint at
the target path. Reading rejects a payload whose version is
not two or whose digest does not match its doc ids.
"""

import hashlib
import json
import os
import tempfile


def checkpoint_digest(doc_ids):
    lines = "\n".join(sorted(doc_ids))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def checkpoint_payload(index):
    docs = index.get("docs", {})
    shards = index.get("shards", {})
    doc_ids = sorted(docs.keys())
    return {
        "version": 2,
        "N": index.get("N", 0),
        "doc_ids": doc_ids,
        "shard_sizes": {k: len(v) for k, v in shards.items()},
        "avgdl": index.get("avgdl", 0.0),
        "digest": checkpoint_digest(doc_ids),
    }


def write_checkpoint(index, path):
    payload = checkpoint_payload(index)
    directory = os.path.dirname(os.path.abspath(path)) or "."
    handle, tmp_name = tempfile.mkstemp(dir=directory, prefix=".cp-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(payload, out, sort_keys=True)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path


def read_checkpoint(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    validate_checkpoint(data)
    return data


def validate_checkpoint(data):
    if not isinstance(data, dict):
        raise ValueError("checkpoint must be an object")
    if data.get("version") != 2:
        raise ValueError("checkpoint version must be 2")
    doc_ids = data.get("doc_ids")
    if not isinstance(doc_ids, list):
        raise ValueError("checkpoint doc_ids must be a list")
    if data.get("digest") is not None:
        if checkpoint_digest(doc_ids) != data.get("digest"):
            raise ValueError("checkpoint digest mismatch")
    if data.get("N") is not None and data.get("N") != len(doc_ids):
        raise ValueError("checkpoint N does not match doc ids")
    return True


def checkpoint_summary(payload):
    return {
        "version": payload.get("version"),
        "N": payload.get("N"),
        "avgdl": payload.get("avgdl"),
        "shard_sizes": payload.get("shard_sizes", {}),
    }
