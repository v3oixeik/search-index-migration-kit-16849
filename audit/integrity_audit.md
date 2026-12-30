# Integrity audit

Scope: search migration source, test design, and live infrastructure.

Findings from the shipped checks:

1. tests/test_integrity.py scans search source for hardcoded
   fixture answers and secret material. It runs in every suite
   execution. tests/test_anti_cheat.py scans the same source
   for import allowlist compliance, withheld path access, and
   fake driver wording.
2. Behavior tests pin exact BM25 scores and exact ranking
   order, so memorizing one output hash cannot pass the
   alternative implementation gate. The alternative uses a
   different shard hash, a different synonym closure, and a
   different internal structure, and still passes the same
   behavior tests.
3. Seven negative controls reject tokenizer only, migrate
   only, query only, and CLI only partial fixes, a synonym
   expansion skip, a constant digest shortcut, and a verify
   always passes shortcut. Partial and shortcut fixes fail
   in measured runs.
4. Live integration tests run only in the verify service
   with REQUIRE_LIVE_INFRA=1, against real Postgres, real
   Redis, and the real HTTP service. Offline they skip.
5. The agent container image copies requirements.lock,
   workspace, db/init, fixtures, and instruction files only.
   Grader material stays outside the image.

Residual risk: a candidate could still special case unseen
inputs. Mutation coverage and boundary tests reduce that
surface. No claim of proof is made.
