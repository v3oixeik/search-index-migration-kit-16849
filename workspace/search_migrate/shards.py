"""Shard assignment: deterministic hash partition over four shards.

Shard assignment uses the MD5 hex digest of the doc id, taken
as an integer modulo the shard count. The same id always lands
in the same shard, and every id lands in exactly one shard, so
the shards partition the doc set. Building shards is a single
pass over sorted ids, which keeps the shard lists sorted and
the whole assignment reproducible across runs and machines.
"""

import hashlib


def shard_for_md5(doc_id, num_shards=4):
    digest = hashlib.md5(str(doc_id).encode("utf-8")).hexdigest()
    return int(digest, 16) % num_shards


def shard_for(doc_id, num_shards=4):
    return shard_for_md5(doc_id, num_shards)


def build_shards(doc_ids, num_shards=4):
    shards = {str(i): [] for i in range(num_shards)}
    for doc_id in sorted(doc_ids):
        shards[str(shard_for(doc_id, num_shards))].append(doc_id)
    for key in shards:
        shards[key] = sorted(shards[key])
    return shards


def shard_sizes(shards):
    return {k: len(v) for k, v in shards.items()}


def shard_of(doc_id, num_shards=4):
    return str(shard_for(doc_id, num_shards))


def shards_partition(doc_ids, shards):
    merged = []
    for ids in shards.values():
        merged.extend(ids)
    return sorted(merged) == sorted(doc_ids) and len(merged) == len(set(merged))


def shard_for_all(doc_ids, num_shards=4):
    return {doc_id: shard_for(doc_id, num_shards) for doc_id in doc_ids}
