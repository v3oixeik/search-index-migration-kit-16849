"""Run configuration for one search migration run.

A run is driven by one SearchConfig object. Defaults match the
contract in the instruction: four shards, BM25 k1 1.5 and b 0.75,
top ten results, a one hour cache lifetime, and the search
database name used by the live store. Callers that need a
different shard count or result limit build a config with those
fields set, and every stage reads the same object, so a run
cannot disagree with itself about the constants it used.
Config objects are plain values and compare by mapping.
"""

DEFAULT_NUM_SHARDS = 4
DEFAULT_K1 = 1.5
DEFAULT_B = 0.75
DEFAULT_TOP_K = 10
DEFAULT_CACHE_TTL = 3600
DEFAULT_DB_NAME = "search_index"
DEFAULT_CACHE_PREFIX = "search:"
DEFAULT_API_PORT = 8080


class SearchConfig:
    def __init__(self, num_shards=DEFAULT_NUM_SHARDS, k1=DEFAULT_K1,
                 b=DEFAULT_B, top_k=DEFAULT_TOP_K,
                 cache_ttl=DEFAULT_CACHE_TTL, db_name=DEFAULT_DB_NAME,
                 cache_prefix=DEFAULT_CACHE_PREFIX,
                 query_text="", api_port=DEFAULT_API_PORT):
        if not isinstance(num_shards, int) or isinstance(num_shards, bool):
            raise ValueError("num_shards must be an integer")
        if num_shards <= 0:
            raise ValueError("num_shards must be positive")
        if not isinstance(k1, (int, float)) or isinstance(k1, bool):
            raise ValueError("k1 must be a number")
        if k1 <= 0:
            raise ValueError("k1 must be positive")
        if not isinstance(b, (int, float)) or isinstance(b, bool):
            raise ValueError("b must be a number")
        if b < 0 or b > 1:
            raise ValueError("b must be between zero and one")
        if not isinstance(top_k, int) or isinstance(top_k, bool):
            raise ValueError("top_k must be an integer")
        if top_k < 0:
            raise ValueError("top_k must not be negative")
        if not isinstance(cache_ttl, int) or isinstance(cache_ttl, bool):
            raise ValueError("cache_ttl must be an integer")
        if cache_ttl <= 0:
            raise ValueError("cache_ttl must be positive")
        if not isinstance(db_name, str) or not db_name:
            raise ValueError("db_name must be a non empty string")
        if not isinstance(cache_prefix, str):
            raise ValueError("cache_prefix must be a string")
        if not isinstance(query_text, str):
            raise ValueError("query_text must be a string")
        self.num_shards = num_shards
        self.k1 = float(k1)
        self.b = float(b)
        self.top_k = top_k
        self.cache_ttl = cache_ttl
        self.db_name = db_name
        self.cache_prefix = cache_prefix
        self.query_text = query_text
        self.api_port = api_port

    @classmethod
    def from_mapping(cls, values):
        if not isinstance(values, dict):
            raise ValueError("config input must be a mapping")
        known = {"num_shards", "k1", "b", "top_k", "cache_ttl",
                 "db_name", "cache_prefix", "query_text", "api_port"}
        unknown = sorted(set(values) - known)
        if unknown:
            raise ValueError("unknown config keys: %s" % (unknown,))
        return cls(
            num_shards=values.get("num_shards", DEFAULT_NUM_SHARDS),
            k1=values.get("k1", DEFAULT_K1),
            b=values.get("b", DEFAULT_B),
            top_k=values.get("top_k", DEFAULT_TOP_K),
            cache_ttl=values.get("cache_ttl", DEFAULT_CACHE_TTL),
            db_name=values.get("db_name", DEFAULT_DB_NAME),
            cache_prefix=values.get("cache_prefix", DEFAULT_CACHE_PREFIX),
            query_text=values.get("query_text", ""),
            api_port=values.get("api_port", DEFAULT_API_PORT),
        )

    def to_mapping(self):
        return {
            "num_shards": self.num_shards,
            "k1": self.k1,
            "b": self.b,
            "top_k": self.top_k,
            "cache_ttl": self.cache_ttl,
            "db_name": self.db_name,
            "cache_prefix": self.cache_prefix,
            "query_text": self.query_text,
            "api_port": self.api_port,
        }

    def with_top_k(self, top_k):
        values = self.to_mapping()
        values["top_k"] = top_k
        return SearchConfig.from_mapping(values)

    def with_query(self, query_text):
        values = self.to_mapping()
        values["query_text"] = query_text
        return SearchConfig.from_mapping(values)

    def with_shards(self, num_shards):
        values = self.to_mapping()
        values["num_shards"] = num_shards
        return SearchConfig.from_mapping(values)

    def __eq__(self, other):
        if not isinstance(other, SearchConfig):
            return NotImplemented
        return self.to_mapping() == other.to_mapping()

    def __repr__(self):
        return ("SearchConfig(num_shards=%r, k1=%r, b=%r, top_k=%r, "
                "db_name=%r)" % (self.num_shards, self.k1, self.b,
                                 self.top_k, self.db_name))


def default_config():
    return SearchConfig()


def describe_config(config):
    return ("shards %d, k1 %.2f, b %.2f, top_k %d, cache ttl %d, "
            "database %s" % (config.num_shards, config.k1, config.b,
                             config.top_k, config.cache_ttl,
                             config.db_name))
