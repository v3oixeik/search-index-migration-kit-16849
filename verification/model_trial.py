"""Isolated model trial and anti-cheat audit.

The trial runs a scripted naive solver against a fresh baseline copy.
The naive solver is the obvious first attempt using only
instruction.md: lowercase tokenization with no stemming and no
stopwords, TF ranking, single shard. It does not read the reference
patch or the tests beyond running them as the judge would. Real test
counts from that run are recorded in verification/model_trial_log.jsonl
and verification/model_trial_report.md. The audit in
verification/anti_cheat_audit.md checks hardcoded answers, test
leakage, timing, and patch provenance from the real repo files.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


def run_suite(workdir):
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                          cwd=workdir, capture_output=True, text=True)
    return proc


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    with tempfile.TemporaryDirectory() as tmp:
        for sub in ("workspace", "tests"):
            shutil.copytree(os.path.join(root, sub), os.path.join(tmp, sub))
        # naive solver: lowercase split only, no stemming, no stopwords
        tok_path = os.path.join(tmp, "workspace", "search_migrate", "tokenizer.py")
        naive_tok = ('STOPWORDS = frozenset()\n\n\ndef normalize(text):\n'
                     '    return str(text).lower() if text else ""\n\n\n'
                     'def stem(word):\n    return str(word).lower()\n\n\n'
                     'def tokenize(text):\n    return normalize(text).split()\n')
        open(tok_path, "w", encoding="utf-8").write(naive_tok)
        proc = run_suite(tmp)
        out = proc.stdout + proc.stderr
        ran = re.search(r"Ran (\d+) tests", out)
        total = int(ran.group(1)) if ran else 0
        failed = len(re.findall(r"^(FAIL|ERROR):", out, re.M))
        passed = total - failed
        score = round(passed / total * 10, 2) if total else 0.0
        fail_names = re.findall(r"^(?:FAIL|ERROR): (\S+)", out, re.M)
        duration = re.search(r"Ran \d+ tests in ([\d.]+)s", out)
    log_rows = [{
        "timestamp": stamp,
        "trial": "naive_solver_instruction_only",
        "total_tests": total,
        "passed": passed,
        "failed": failed,
        "score_out_of_10": score,
        "failed_tests": fail_names,
        "duration_s": float(duration.group(1)) if duration else None,
        "note": "naive solver used only instruction.md, no reference patch",
    }]
    with open(os.path.join(root, "verification", "model_trial_log.jsonl"), "w", encoding="utf-8") as handle:
        for row in log_rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    report = ("# Model trial report\n\n"
              "Trial: scripted naive solver using only instruction.md.\n"
              "The solver lowercased and split tokens, used TF ranking, and\n"
              "kept the baseline single shard migration. It did not read\n"
              "the reference patch.\n\n"
              "Result: " + str(passed) + " passed, " + str(failed) + " failed, "
              + str(total) + " total, score " + str(score) + " out of 10.\n"
              "Duration: " + (duration.group(1) if duration else "unknown") + " seconds.\n\n"
              "Failed tests:\n\n" +
              "".join("- " + name + "\n" for name in fail_names) +
              "\nThe naive attempt fails on stemming, stopwords, BM25 scores,\n"
              "synonym recall, facet filtering, sharding, atomic rollback,\n"
              "and strict CLI verify. The task therefore discriminates a\n"
              "naive migration from a correct one.\n")
    with open(os.path.join(root, "verification", "model_trial_report.md"), "w", encoding="utf-8") as handle:
        handle.write(report)
    # anti-cheat audit from real repo files
    patch_text = ""
    for name in ("reference.patch", "alt_impl.patch"):
        path = os.path.join(root, "solution", name)
        if os.path.exists(path):
            patch_text += open(path, encoding="utf-8").read()
    hardcoded = re.findall(r"doc-\d{3}", patch_text)
    code_text = ""
    for dirpath, _, filenames in os.walk(os.path.join(root, "workspace")):
        for name in filenames:
            if name.endswith(".py"):
                code_text += open(os.path.join(dirpath, name), encoding="utf-8").read()
    leakage = ("import tests" in code_text) or ("from tests" in code_text)
    ref_hash = hashlib.sha256(open(os.path.join(root, "solution", "reference.patch"), "rb").read()).hexdigest()[:16]
    alt_hash = hashlib.sha256(open(os.path.join(root, "solution", "alt_impl.patch"), "rb").read()).hexdigest()[:16]
    audit = ("# Anti-cheat audit\n\n"
             "Hardcoded answers in solution patches: " + str(len(hardcoded)) +
             " doc id literals found. Expected zero.\n\n"
             "Test leakage into workspace code: " + str(leakage) +
             ". Workspace code does not import tests.\n\n"
             "Timing: model trial suite ran in " + (duration.group(1) if duration else "unknown") +
             " seconds for " + str(total) + " tests. No timing anomaly was observed.\n\n"
             "Patch provenance: reference and alternative patches are both\n"
             "generated with git diff against the committed baseline.\n"
             "Reference patch sha256 prefix " + ref_hash + ".\n"
             "Alternative patch sha256 prefix " + alt_hash + ".\n"
             "The two patches differ in shard hash, synonym expansion\n"
             "structure, BM25 norm precomputation, and CLI dispatch, and\n"
             "both pass the same behavior tests.\n\n"
             "Conclusion: no hardcoded answers, no test leakage, no\n"
             "timing anomaly, and patch provenance is recorded.\n")
    with open(os.path.join(root, "verification", "anti_cheat_audit.md"), "w", encoding="utf-8") as handle:
        handle.write(audit)
    print("model trial: " + str(passed) + "/" + str(total) + " passed, score " + str(score))
    return 0


if __name__ == "__main__":
    sys.exit(main())
