"""Error catalogue for search migration.

Every failure mode in the migration has one stable code, one
human readable message, and one exception type. Callers match
on the code, not on free text, so a wording change cannot
silently change control flow. Bad records raise BadRecordError,
a corrupt stored index raises CorruptIndexError, and a bad
checkpoint raises CheckpointError. All three derive from
SearchError, which derives from ValueError, so existing code
that catches ValueError keeps working.
"""

ERROR_CODES = {
    "bad_record": "record is not a valid document",
    "bad_id": "record lacks a non empty string id",
    "bad_fields": "record lacks title and body fields",
    "bad_price": "record price must be a non negative number",
    "corrupt_index": "stored index is corrupt or inconsistent",
    "bad_version": "index version must be 2",
    "bad_checkpoint": "checkpoint payload is not valid",
    "bad_query": "query text is not valid",
    "bad_config": "configuration value is not valid",
}


class SearchError(ValueError):
    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or describe_code(code))


class BadRecordError(SearchError):
    def __init__(self, message=None):
        super().__init__("bad_record", message)


class CorruptIndexError(SearchError):
    def __init__(self, message=None):
        super().__init__("corrupt_index", message)


class CheckpointError(SearchError):
    def __init__(self, message=None):
        super().__init__("bad_checkpoint", message)


def describe_code(code):
    return ERROR_CODES.get(code, "unknown search error")


def is_known_code(code):
    return code in ERROR_CODES


def error_code_index(code):
    keys = sorted(ERROR_CODES)
    return keys.index(code) if code in ERROR_CODES else -1


def raise_bad_record(message):
    raise BadRecordError(message)


def raise_corrupt(message):
    raise CorruptIndexError(message)


def raise_checkpoint(message):
    raise CheckpointError(message)


def count_codes(errors):
    counts = {}
    for item in errors:
        code = item if isinstance(item, str) else getattr(item, "code", "unknown")
        counts[code] = counts.get(code, 0) + 1
    return counts


def describe_errors(errors):
    return [describe_code(item) if isinstance(item, str) else str(item)
            for item in errors]
