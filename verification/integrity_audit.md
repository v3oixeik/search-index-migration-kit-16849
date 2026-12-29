# Integrity audit

Hardcoded answers in solution patches: 0 doc id literals found. Expected zero.

Test leakage into workspace code: False. Workspace code does not import tests.

Timing: TF only trial suite ran in 0.757 seconds for 73 tests. No timing anomaly was observed.

Patch provenance: reference and alternative patches are both
generated as unified diffs against the committed baseline.
Reference patch sha256 prefix fab4db532b1eea97.
Alternative patch sha256 prefix 54635115051d96d3.
The two patches differ in shard hash, synonym expansion
structure, BM25 norm precomputation, and CLI dispatch, and
both pass the same behavior tests.

Conclusion: no hardcoded answers, no test leakage, no
timing anomaly, and patch provenance is recorded.
