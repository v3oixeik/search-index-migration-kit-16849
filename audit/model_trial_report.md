# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 19726 / 3523 | 74.383 s | edited 3 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 17722 / 41 | 4.765 s | edited 0 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 19146 / 3790 | 79.276 s | edited 3 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 17252 / 1739 | 38.644 s | edited 2 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 56.293 s | exit 1; FAIL test_live_integration.py::test_live_db_persist_and_count (suite_test_live_integration_workspace.TestLiveIntegration.test_live_db_persist_and_count) / RESULT passed=87 failed=3 skipped=0 elapsed_s=18.237 |

## Calibration Summary

- Total API-metered tokens consumed: `73846` input tokens, `9093` output tokens.
- Distinct files modified autonomously by the blind model: `8` (`workspace/search_migrate/checkpoint_store.py, workspace/search_migrate/cli.py, workspace/search_migrate/db_store.py, workspace/search_migrate/http_service.py, workspace/search_migrate/migrate.py, workspace/search_migrate/query.py, workspace/search_migrate/synonyms.py, workspace/search_migrate/tokenizer.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`27513` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; FAIL test_live_integration.py::test_live_db_persist_and_count (suite_test_live_integration_workspace.TestLiveIntegration.test_live_db_persist_and_count) | RESULT passed=87 failed=3 skipped=0 elapsed_s=18.237`).
