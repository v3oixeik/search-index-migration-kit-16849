# Model trial report

Two scripted solvers, each using only instruction.md.
Neither solver read the reference patch.

## TF only solver

The solver lowercased and split tokens, used TF ranking, and
kept the baseline single shard migration.

Result: 25 passed, 48 failed, 73 total, score 3.42 out of 10.
Duration: 0.771 seconds.

Failed tests:

- test_build_search_verify_roundtrip
- test_upsert_and_delete_via_cli
- test_empty_body_doc_kept
- test_empty_title_and_body_doc_kept
- test_empty_title_doc_kept
- test_facet_index
- test_upsert_new_doc
- test_rollback_bad_checkpoint_fails
- test_search_corrupt_index_fails
- test_verify_corrupt_fails
- test_bm25_exact_book_query
- test_bm25_exact_camera_query
- test_bm25_exact_headphones_query
- test_bm25_exact_laptop_battery_query
- test_checkpoint_after_delete_content
- test_checkpoint_after_upsert_content
- test_cli_search_output_format
- test_cli_search_topk_output_count
- test_corrupt_json_build_fails_cli
- test_corrupt_json_search_fails_cli
- test_corrupt_json_upsert_fails_cli
- test_duplicate_doc_ids_last_wins
- test_synonym_chain_expansion_transitive
- test_synonym_chain_in_built_index
- test_unknown_facet_category_empty
- test_unknown_facet_tag_empty
- test_upsert_missing_title_and_body_raises
- test_upsert_only_stopwords_doc
- test_upsert_only_stopwords_search_excludes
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

## Stem only solver

The solver fixed normalization, stopwords, and stemming as
the instruction specifies, but kept baseline TF ranking,
single shard, no synonym expansion, no facet index, no
atomic batch, and no strict verify.

Result: 31 passed, 42 failed, 73 total, score 4.25 out of 10.
Duration: 0.789 seconds.

Failed tests:

- test_build_search_verify_roundtrip
- test_upsert_and_delete_via_cli
- test_empty_body_doc_kept
- test_empty_title_and_body_doc_kept
- test_empty_title_doc_kept
- test_facet_index
- test_upsert_new_doc
- test_rollback_bad_checkpoint_fails
- test_search_corrupt_index_fails
- test_verify_corrupt_fails
- test_bm25_exact_book_query
- test_bm25_exact_camera_query
- test_bm25_exact_headphones_query
- test_bm25_exact_laptop_battery_query
- test_checkpoint_after_delete_content
- test_checkpoint_after_upsert_content
- test_cli_search_output_format
- test_cli_search_topk_output_count
- test_corrupt_json_build_fails_cli
- test_corrupt_json_search_fails_cli
- test_corrupt_json_upsert_fails_cli
- test_duplicate_doc_ids_last_wins
- test_synonym_chain_expansion_transitive
- test_synonym_chain_in_built_index
- test_unknown_facet_category_empty
- test_unknown_facet_tag_empty
- test_upsert_missing_title_and_body_raises
- test_upsert_only_stopwords_doc
- test_upsert_only_stopwords_search_excludes
- test_atomic_batch_rollback_on_bad_record
- test_bm25_exact_formula
- test_bm25_matches_index_scores
- test_checkpoint_content
- test_expand_synonyms_asymmetric_input
- test_shards_partition_and_deterministic
- test_synonym_map_symmetric_and_expansion
- test_upsert_bad_record_raises
- test_verify_index_clean_and_corrupt
- test_facet_filter
- test_ranking_matches_exact_bm25
- test_synonym_recall
- test_tie_break_doc_id_ascending

## Analysis

TF only failures by area: {"atomic": 2, "bm25": 7, "checkpoint": 3, "cli": 10, "facet": 4, "other": 5, "shard": 1, "synonym": 5, "tokenizer": 8, "verify": 3}

Stem only failures by area: {"atomic": 2, "bm25": 7, "checkpoint": 3, "cli": 10, "facet": 4, "other": 5, "shard": 1, "synonym": 5, "tokenizer": 2, "verify": 3}

Stemming alone recovers 6 of the 8 tokenizer group
failures: the stem only solver passes all 6 direct
tokenizer tests the TF only solver fails, and it also
recovers stemmed postings. The 2 remaining tokenizer
group failures are the stopwords upsert tests, which
also need the migration rebuild to count a stopwords
only doc as length zero. Stemming alone lifts the
score from 3.42 to 4.25, a gain of 6 tests.
It does not recover BM25 scores, because TF ranking stays in
place. It does not recover synonym recall, because no synonym
expansion is built. It does not recover facet filtering,
sharding, atomic rollback, checkpoint content, or strict
verify, because those live in the migration, query, and CLI
modules the stem only solver never fixed. Each missing piece
costs its own test group, so a solver must fix tokenizer,
BM25, synonyms, facets, sharding, atomicity, and verify
together to pass. The task therefore discriminates a naive
migration from a correct one, and it also discriminates a
tokenizer only fix from a full migration fix.
