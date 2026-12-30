"""Live cache store for search results using redis.

The store connects only when REDIS_HOST is set. Without that
variable every call uses a small in memory mapping for local
unit runs and touches no network. A live client is always
closed in a finally block, and each key is written once per
call with setex, so a repeated write cannot double count a
cached entry. The search result set is also recorded in one
set of cached keys, which lets a caller list what is cached
without scanning the whole key space.
"""

import json
import os

_MEMORY = {}
_MEMORY_SETS = {}


def live_cache_config():
    host = os.environ.get("REDIS_HOST")
    if not host:
        return None
    return {
        "host": host,
        "port": int(os.environ.get("REDIS_PORT", "6379")),
        "db": int(os.environ.get("REDIS_DB", "0")),
    }


def cache_client(config=None):
    cfg = config if config is not None else live_cache_config()
    if cfg is None:
        return None
    import redis
    return redis.Redis(host=cfg["host"], port=cfg["port"], db=cfg["db"],
                       socket_timeout=5, decode_responses=True)


def cache_health(config=None):
    client = cache_client(config)
    if client is None:
        return False
    try:
        return bool(client.ping())
    except Exception:
        return False
    finally:
        client.close()


def cache_search_result(key, results, ttl=3600, prefix="search:result:",
                        config=None):
    client = cache_client(config)
    full_key = prefix + str(key)
    payload = json.dumps(results, sort_keys=True, default=str)
    if client is None:
        _MEMORY[full_key] = payload
        _MEMORY_SETS.setdefault("search:keys", set()).add(full_key)
        return {"live": False, "cached": 1}
    try:
        client.ping()
        client.setex(full_key, ttl, payload)
        client.sadd("search:keys", full_key)
        return {"live": True, "cached": 1}
    finally:
        client.close()


def get_cached_search(key, prefix="search:result:", config=None):
    client = cache_client(config)
    full_key = prefix + str(key)
    if client is None:
        raw = _MEMORY.get(full_key)
        return json.loads(raw) if raw is not None else None
    try:
        raw = client.get(full_key)
        return json.loads(raw) if raw is not None else None
    finally:
        client.close()


def cache_index_meta(meta, ttl=3600, config=None):
    client = cache_client(config)
    if client is None:
        _MEMORY["search:meta"] = json.dumps(meta, sort_keys=True, default=str)
        return {"live": False, "cached": 1}
    try:
        client.setex("search:meta", ttl,
                     json.dumps(meta, sort_keys=True, default=str))
        return {"live": True, "cached": 1}
    finally:
        client.close()


def cache_stats(config=None):
    client = cache_client(config)
    if client is None:
        return {"live": False, "total_commands_processed": 0}
    try:
        info = client.info("stats")
        return {"live": True,
                "total_commands_processed": int(info.get("total_commands_processed", 0))}
    finally:
        client.close()


def delete_cached_search(key, prefix="search:result:", config=None):
    client = cache_client(config)
    full_key = prefix + str(key)
    if client is None:
        return _MEMORY.pop(full_key, None) is not None
    try:
        return bool(client.delete(full_key))
    finally:
        client.close()
