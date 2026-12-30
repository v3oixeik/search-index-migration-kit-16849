"""Full local verification. No Docker daemon is required locally.

Container definitions ship for reproducible runs elsewhere.
Every log written here comes from a subprocess run in this
process. Use --out-dir <dir> to write reports outside audit.
The checksum manifest is always verification/SHA256SUMS.
"""

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
AUDIT = ROOT / "audit"


def run(cmd, cwd):
    start = time.time()
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=900)
    return proc, round(time.time() - start, 3)


def copy_tree(tmp, name):
    tree = pathlib.Path(tmp) / name
    shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return tree


def suite_case(tmp, name, patch):
    tree = copy_tree(tmp, name)
    if patch:
        proc, _ = run(["git", "apply", patch], tree)
        assert proc.returncode == 0, proc.stderr
    proc, elapsed = run([sys.executable, "audit/run_tests.py", str(tree)], tree)
    result = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT")]
    body = proc.stdout + proc.stderr
    body += "EXIT %d ELAPSED_S %s\n" % (proc.returncode, elapsed)
    return proc.returncode, (result[-1] if result else "RESULT missing"), body


def sha256sums():
    entries = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel == "verification/SHA256SUMS":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append("%s  %s" % (digest, rel))
    manifest = ROOT / "verification" / "SHA256SUMS"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("\n".join(entries) + "\n")
    return len(entries)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else AUDIT
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {}
    with tempfile.TemporaryDirectory() as tmp:
        code, line, body = suite_case(tmp, "nop", None)
        (out_dir / "nop_result.txt").write_text(body)
        summary["nop"] = {"exit": code, "result": line}
        code, line, body = suite_case(tmp, "oracle", "solution/reference.patch")
        (out_dir / "oracle_result.txt").write_text(body)
        summary["oracle"] = {"exit": code, "result": line}
        code, line, body = suite_case(tmp, "alt", "solution/alt_impl.patch")
        (out_dir / "alt_impl_result.txt").write_text(body)
        summary["alt_impl"] = {"exit": code, "result": line}
    proc, elapsed = run([sys.executable, "audit/run_negative_controls.py"], ROOT)
    (out_dir / "negative_controls.txt").write_text(
        proc.stdout + proc.stderr + "EXIT %d ELAPSED_S %s\n" % (proc.returncode, elapsed))
    summary["negative_controls"] = {"exit": proc.returncode}
    proc, elapsed = run([sys.executable, "audit/run_mutants.py"], ROOT)
    summary["mutants"] = {"exit": proc.returncode, "elapsed_s": elapsed,
                          "report": json.loads((AUDIT / "mutation_report.json").read_text())}
    proc, elapsed = run([sys.executable, "audit/verify_milestones.py"], ROOT)
    summary["milestones"] = {"exit": proc.returncode,
                             "report": json.loads((AUDIT / "milestones_report.json").read_text())}
    digests = []
    for _ in range(2):
        proc, _e = run([sys.executable, "-c",
                        "import sys, json; sys.path.insert(0, 'workspace'); "
                        "from search_migrate.digest import docs_digest; "
                        "docs = [json.loads(l) for l in open('workspace/data/docs.jsonl')]; "
                        "print(docs_digest(docs))"], ROOT)
        digests.append(proc.stdout.strip())
    (out_dir / "repro_hashes.txt").write_text(
        "run1 %s\nrun2 %s\nidentical %s\n" % (digests[0], digests[1], digests[0] == digests[1]))
    summary["repro"] = {"digests": digests, "identical": digests[0] == digests[1]}
    spdx = json.loads((AUDIT / "spdx_inventory.json").read_text())
    (out_dir / "spdx_inventory.json").write_text(json.dumps(spdx, indent=2) + "\n")
    proc, elapsed = run([sys.executable, "audit/compliance_scan.py",
                         "--out-dir", str(out_dir)], ROOT)
    hits = []
    scan_path = out_dir / "compliance_scan.txt"
    if scan_path.is_file():
        for line in scan_path.read_text().splitlines():
            if line.startswith("zero hits"):
                hits = []
            elif " contains " in line or " mentions " in line:
                hits.append(line)
    summary["compliance_hits"] = hits
    summary["compliance_exit"] = proc.returncode
    proc, elapsed = run([sys.executable, "verification/check_licenses.py",
                         "--root", "."], ROOT)
    summary["licenses_exit"] = proc.returncode
    summary["sha256_files"] = sha256sums()
    ok = (summary["nop"]["exit"] != 0 and summary["oracle"]["exit"] == 0
          and summary["alt_impl"]["exit"] == 0
          and summary["negative_controls"]["exit"] == 0
          and summary["mutants"]["exit"] == 0 and summary["milestones"]["exit"] == 0
          and summary["repro"]["identical"] and not hits
          and proc.returncode == 0 and summary["licenses_exit"] == 0)
    summary["all_ok"] = ok
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
