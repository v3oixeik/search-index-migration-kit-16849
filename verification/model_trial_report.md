# Model trial report

Trial: scripted naive solver using only instruction.md.
The solver lowercased and split tokens, used TF ranking, and
kept the baseline single shard migration. It did not read
the reference patch.

Result: 17 passed, 26 failed, 43 total, score 3.95 out of 10.
Duration: 0.374 seconds.

Failed tests:

- test_build_search_verify_roundtrip
- test_upsert_and_delete_via_cli
- test_facet_index
- test_upsert_new_doc
- test_rollback_bad_checkpoint_fails
- test_search_corrupt_index_fails
- test_verify_corrupt_fails
- test_atomic_batch_rollback_on_bad_record
- test_bm25_exact_formula
- test_bm25_matches_index_scores
- test_checkpoint_content
- test_expand_synonyms_asymmetric_input
- test_postings_use_stemmed_tokens
- test_shards_partition_and_deterministic
- test_synonym_map_symmetric_and_expansion
- test_upsert_bad_record_raises
- test_verify_index_clean_and_corrupt
- test_facet_filter
- test_ranking_matches_exact_bm25
- test_synonym_recall
- test_tie_break_doc_id_ascending
- test_normalize_lowercases_and_strips_punctuation
- test_stem_suffixes
- test_stopwords_dropped
- test_tokenize_full_sentence
- test_tokenize_stems_query_terms

The naive attempt fails on stemming, stopwords, BM25 scores,
synonym recall, facet filtering, sharding, atomic rollback,
and strict CLI verify. The task therefore discriminates a
naive migration from a correct one.
