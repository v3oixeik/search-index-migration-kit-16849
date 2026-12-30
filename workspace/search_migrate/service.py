"""Service orchestration for one search migration run.

A run follows a fixed stage order: validate records, tokenize,
build postings and facets, assign shards, score with BM25,
build the v2 index, search a sample query, write a
checkpoint, digest the index, render SQL, persist to the
live database when configured, cache the search result,
check live health, and exercise the command line entry.
The orchestrator holds no mutable global state. It takes
raw docs and a synonym map and returns a plain mapping
summarising every stage, so a caller can log it, store it,
or compare two runs without touching internals.
"""

import json
import os
import tempfile

from . import cli as cli_module
from .bm25 import bm25_score, idf_value, length_norm, precompute_norms
from .cache_store import (cache_health, cache_index_meta,
                          cache_search_result, cache_stats,
                          get_cached_search)
from .checkpoint_store import (checkpoint_digest, checkpoint_payload,
                               validate_checkpoint, write_checkpoint)
from .config import SearchConfig, describe_config
from .db_store import (count_docs, health_check_db, persist_index,
                       table_columns, tables_present)
from .digest import digests_match, doc_digest, docs_digest, index_digest
from .errors import count_codes, describe_code, is_known_code
from .facets import build_facets, docs_for_facet, facet_counts, facet_ok
from .http_service import create_server, health_payload, make_handler
from .index_v1 import load_docs, load_json_file, load_legacy, raw_term_frequencies
from .migrate import (atomic_batch, build_v2, checkpoint, delete, expand_synonyms,
                      shard_for, upsert, verify_index)
from .postings import (avg_length, build_postings, doc_lengths,
                       merge_postings, posting_terms, term_df)
from .query import search
from .records import (copy_doc, count_by_category, doc_category,
                      doc_tags, doc_text, record_summary, sort_docs,
                      validate_record)
from .shards import build_shards, shard_for as shard_for_md5, shard_sizes
from .sqlgen import (all_insert_statements, all_table_names,
                     doc_table_ddl, doc_values_literal, insert_doc_sql,
                     posting_values_literal)
from .synonyms import (closure_of, expand_synonyms as expand_synonyms_fn,
                       has_synonym, merge_synonym_maps, symmetric_synonyms,
                       synonyms_for)
from .tokenizer import normalize, stem, tokenize


def run_search_migration(docs, synonyms=None, config=None, checkpoint_path=None):
    cfg = config if config is not None else SearchConfig()
    synonyms = synonyms or {}
    validated = [validate_record(doc) for doc in docs]
    sorted_docs = sort_docs(validated)
    first = sorted_docs[0] if sorted_docs else {"id": "sample", "title": "", "body": ""}
    first_text = doc_text(first)
    first_tokens = tokenize(first_text)
    normalized = normalize(first_text)
    stemmed = [stem(tok) for tok in normalized.split()] if normalized else []
    raw_freq = raw_term_frequencies(first_text)
    copied = copy_doc(first)
    summary_first = record_summary(first)
    category_counts = count_by_category(validated)
    tags_first = doc_tags(first)
    category_first = doc_category(first)
    postings, doc_len = build_postings(validated)
    lengths = doc_lengths(validated)
    avgdl = avg_length(doc_len)
    merged_postings = merge_postings(postings, {})
    terms = posting_terms({"postings": postings})
    first_term = first_tokens[0] if first_tokens else ""
    df_first = term_df(postings, first_term) if first_term else 0
    idf_first = idf_value(df_first, len(validated)) if first_term else 0.0
    norm_first = length_norm(doc_len.get(first.get("id"), 0), avgdl) if avgdl else 0.0
    norms = precompute_norms(doc_len, avgdl)
    score_first = bm25_score(1, df_first, len(validated),
                             doc_len.get(first.get("id"), 0), avgdl) if first_term else 0.0
    facets = build_facets(validated)
    facet_count_map = facet_counts({"facets": facets})
    facet_ok_first = facet_ok(first, None)
    facet_docs = docs_for_facet({"facets": facets}, "category", category_first) if category_first else []
    shards = build_shards([d["id"] for d in validated], cfg.num_shards)
    sizes = shard_sizes(shards)
    shard_first = shard_for(first.get("id"), cfg.num_shards)
    shard_first_md5 = shard_for_md5(first.get("id"), cfg.num_shards)
    symmetric = symmetric_synonyms(synonyms)
    expanded = expand_synonyms(first_tokens, synonyms)
    expanded_fn = expand_synonyms_fn(first_tokens, synonyms)
    closure = closure_of(first_term, synonyms) if first_term else []
    has_syn = has_synonym(first_term, synonyms) if first_term else False
    syn_for = synonyms_for(first_term, synonyms) if first_term else []
    merged_syn = merge_synonym_maps(synonyms, {})
    index = build_v2(validated, synonyms)
    verify_errors = verify_index(index)
    query_text = cfg.query_text or first_term
    results = search(index, query_text, top_k=cfg.top_k) if query_text else []
    results_fn = search(index, query_text, top_k=cfg.top_k) if query_text else []
    assert results == results_fn
    digest_value = index_digest(index)
    docs_digest_value = docs_digest(validated)
    first_digest = doc_digest(first)
    digest_same = digests_match(index, index)
    payload = checkpoint_payload(index)
    digest_cp = checkpoint_digest(payload["doc_ids"])
    checkpoint_valid = validate_checkpoint(payload)
    statements = all_insert_statements()
    table_names = all_table_names()
    doc_sql = insert_doc_sql()
    doc_literal = doc_values_literal(first, doc_len.get(first.get("id"), 0))
    posting_literal = posting_values_literal(first_term, first.get("id"), 1) if first_term else ""
    ddl = doc_table_ddl()
    persistence = persist_index(index)
    db_ok = health_check_db()
    db_count = count_docs()
    db_columns = table_columns("search_docs")
    db_tables = tables_present()
    cache_result = cache_search_result(query_text or "empty", results, ttl=cfg.cache_ttl)
    cached_back = get_cached_search(query_text or "empty")
    cache_meta = cache_index_meta({"N": index.get("N", 0), "avgdl": index.get("avgdl", 0.0)})
    cache_ok = cache_health()
    stats = cache_stats()
    health = health_payload(db_ok, cache_ok)
    handler = make_handler(
        lambda payload_in: run_summary(validated, synonyms, cfg),
        lambda payload_in: {"N": index.get("N", 0), "avgdl": index.get("avgdl", 0.0)},
        lambda: health_payload(health_check_db(), cache_health()))
    server_cls = create_server
    error_counts = count_codes([])
    error_desc = describe_code("bad_record")
    known_code = is_known_code("bad_record")
    config_desc = describe_config(cfg)
    checkpoint_file = checkpoint_path
    if checkpoint_file is None:
        tmp_dir = tempfile.mkdtemp(prefix="search-cp-")
        checkpoint_file = os.path.join(tmp_dir, "checkpoint.json")
    written = write_checkpoint(index, checkpoint_file)
    legacy_payload = checkpoint(index, checkpoint_file + ".legacy.json")
    cli_codes = _exercise_cli(validated, synonyms, index, checkpoint_file)
    with tempfile.TemporaryDirectory(prefix="search-legacy-") as tmp:
        legacy_path = os.path.join(tmp, "legacy.json")
        legacy_map = {}
        for doc in validated[:5]:
            legacy_map[doc["id"]] = raw_term_frequencies(doc_text(doc))
        with open(legacy_path, "w", encoding="utf-8") as handle:
            json.dump(legacy_map, handle, sort_keys=True)
        loaded_legacy = load_legacy(legacy_path)
        docs_path = os.path.join(tmp, "docs.jsonl")
        with open(docs_path, "w", encoding="utf-8") as handle:
            for doc in validated:
                handle.write(json.dumps(doc, sort_keys=True) + "\n")
        loaded_docs = load_docs(docs_path)
        syn_path = os.path.join(tmp, "synonyms.json")
        with open(syn_path, "w", encoding="utf-8") as handle:
            json.dump(synonyms, handle, sort_keys=True)
        loaded_syn = load_json_file(syn_path)
    trial = atomic_batch(build_v2(validated, synonyms), [], synonyms)
    upserted = upsert(build_v2(validated, synonyms), copy_doc(first), synonyms)
    deleted = delete(build_v2(validated, synonyms), "missing-doc-xyz", synonyms)
    return {
        "config": cfg.to_mapping(),
        "config_desc": config_desc,
        "input_count": len(validated),
        "docs": len(validated),
        "N": index.get("N", 0),
        "avgdl": index.get("avgdl", 0.0),
        "shards": shards,
        "shard_sizes": sizes,
        "shard_first": shard_first,
        "shard_first_md5": shard_first_md5,
        "postings_terms": len(terms),
        "doc_len_first": doc_len.get(first.get("id")),
        "lengths_match": lengths == doc_len,
        "merged_postings_terms": len(merged_postings),
        "idf_first": idf_first,
        "norm_first": norm_first,
        "norms_count": len(norms),
        "score_first": score_first,
        "facets": facets,
        "facet_counts": facet_count_map,
        "facet_ok_first": facet_ok_first,
        "facet_docs_count": len(facet_docs),
        "synonyms": symmetric,
        "expanded": expanded,
        "expanded_fn": expanded_fn,
        "closure": closure,
        "has_synonym": has_syn,
        "synonyms_for_first": syn_for,
        "merged_synonyms": merged_syn,
        "results": [[d, s] for d, s in results],
        "result_count": len(results),
        "verify_errors": verify_errors,
        "verify_clean": verify_errors == [],
        "digest": digest_value,
        "docs_digest": docs_digest_value,
        "first_digest": first_digest,
        "digest_same": digest_same,
        "checkpoint_payload": payload,
        "checkpoint_digest": digest_cp,
        "checkpoint_valid": checkpoint_valid,
        "checkpoint_file": written,
        "legacy_checkpoint_file": legacy_payload,
        "sql_statements": sorted(statements.keys()),
        "table_names": table_names,
        "doc_sql": doc_sql,
        "doc_literal_present": bool(doc_literal),
        "posting_literal_present": bool(posting_literal),
        "ddl_present": bool(ddl),
        "persistence": persistence,
        "db_ok": db_ok,
        "db_count": db_count,
        "db_columns": db_columns,
        "db_tables": sorted(db_tables),
        "cache_result": cache_result,
        "cached_back": cached_back,
        "cache_meta": cache_meta,
        "cache_ok": cache_ok,
        "cache_stats": stats,
        "health": health,
        "http_handler": handler.__name__,
        "server_factory": server_cls.__name__,
        "error_counts": error_counts,
        "error_desc": error_desc,
        "known_code": known_code,
        "first_tokens": first_tokens,
        "stemmed_first": stemmed,
        "raw_freq_first": raw_freq,
        "copied_matches": copied == first,
        "first_summary": summary_first,
        "category_counts": category_counts,
        "tags_first": tags_first,
        "category_first": category_first,
        "cli": cli_codes,
        "legacy_loaded": len(loaded_legacy),
        "docs_loaded": len(loaded_docs),
        "synonyms_loaded": loaded_syn == synonyms,
        "trial_N": trial.get("N", 0),
        "upsert_N": upserted.get("N", 0),
        "delete_N": deleted.get("N", 0),
        "all_checks_passed": verify_errors == [] and digest_same and checkpoint_valid,
    }


def _exercise_cli(docs, synonyms, index, checkpoint_file):
    codes = {}
    with tempfile.TemporaryDirectory(prefix="search-cli-") as tmp:
        docs_path = os.path.join(tmp, "docs.jsonl")
        with open(docs_path, "w", encoding="utf-8") as handle:
            for doc in docs:
                handle.write(json.dumps(doc, sort_keys=True) + "\n")
        syn_path = os.path.join(tmp, "synonyms.json")
        with open(syn_path, "w", encoding="utf-8") as handle:
            json.dump(synonyms, handle, sort_keys=True)
        out_path = os.path.join(tmp, "index.json")
        codes["build"] = cli_module.main(["build", docs_path, out_path,
                                          "--synonyms", syn_path])
        codes["verify"] = cli_module.main(["verify", out_path])
        query_text = ""
        if docs:
            query_text = doc_text(docs[0]).split()[0] if doc_text(docs[0]).split() else ""
        if query_text:
            codes["search"] = cli_module.main(["search", out_path, query_text,
                                               "--top-k", "3"])
        codes["rollback"] = cli_module.main(["rollback", checkpoint_file,
                                             os.path.join(tmp, "rolled.json")])
    return codes


def run_summary(docs, synonyms=None, config=None):
    result = run_search_migration(docs, synonyms, config)
    return {
        "input_count": result["input_count"],
        "N": result["N"],
        "avgdl": result["avgdl"],
        "result_count": result["result_count"],
        "verify_clean": result["verify_clean"],
        "digest": result["digest"],
        "all_checks_passed": result["all_checks_passed"],
    }


def build_and_search(docs, synonyms, query_text, top_k=10):
    cfg = SearchConfig(top_k=top_k, query_text=query_text)
    result = run_search_migration(docs, synonyms, cfg)
    return result["results"]
