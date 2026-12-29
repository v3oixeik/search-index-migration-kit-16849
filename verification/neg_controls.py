"""Negative controls: apply at least 3 partial or incomplete patches
to a fresh baseline copy and check each one FAILS the test suite.
Writes verification/neg_controls.log in the repo root given by --root.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

REF_DIR = "/tmp/neg_ref_cache"
ROOT_APPLIER = os.path.join(os.path.dirname(os.path.abspath(__file__)))


def run_tests(workdir):
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                          cwd=workdir, capture_output=True, text=True)
    return proc.returncode, proc.stderr


def apply_patch(workdir, patch_name):
    applier = os.path.join(ROOT_APPLIER, "apply_patch.py")
    proc = subprocess.run([sys.executable, applier, "--root", workdir,
                           os.path.join(workdir, "solution", patch_name)],
                          capture_output=True, text=True)
    return proc.returncode == 0


def replace_in(workdir, rel, old, new):
    path = os.path.join(workdir, "workspace", rel)
    text = open(path, encoding="utf-8").read()
    assert old in text, "anchor missing in " + rel
    open(path, "w", encoding="utf-8").write(text.replace(old, new, 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    lines = []
    controls = []

    def control(name, setup):
        with tempfile.TemporaryDirectory() as tmp:
            for sub in ("workspace", "tests", "solution"):
                shutil.copytree(os.path.join(root, sub), os.path.join(tmp, sub))
            setup(tmp)
            rc, err = run_tests(tmp)
            rejected = rc != 0
            controls.append({"name": name, "rejected": rejected, "returncode": rc})
            lines.append(name + ": " + ("REJECTED" if rejected else "NOT REJECTED") +
                         " returncode=" + str(rc))

    def empty_patch(tmp):
        pass

    def only_stemming(tmp):
        ref = os.path.join(root, "solution")
        # copy only the reference tokenizer over the baseline
        import subprocess as sp
        sp.run([sys.executable, os.path.join(ROOT_APPLIER, "apply_patch.py"),
                "--root", tmp, os.path.join(tmp, "solution", "reference.patch")],
               capture_output=True)
        # restore every file except tokenizer to baseline by re-extracting
        # from the root baseline workspace
        for name in ("migrate.py", "query.py", "cli.py"):
            shutil.copy(os.path.join(root, "workspace", "search_migrate", name),
                        os.path.join(tmp, "workspace", "search_migrate", name))

    def only_bm25_no_synonyms(tmp):
        apply_patch(tmp, "reference.patch")
        replace_in(tmp, "search_migrate/migrate.py",
                   "return sorted(seen)", "return sorted(terms)")

    def hardcoded_topk(tmp):
        apply_patch(tmp, "reference.patch")
        replace_in(tmp, "search_migrate/query.py",
                   "ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))",
                   "ranked = sorted(scores.items(), key=lambda item: item[0])")

    control("empty_patch", empty_patch)
    control("only_stemming", only_stemming)
    control("only_bm25_without_synonyms", only_bm25_no_synonyms)
    control("hardcoded_topk_by_doc_id", hardcoded_topk)

    rejected = sum(1 for c in controls if c["rejected"])
    lines.append("neg_controls: " + str(rejected) + "/" + str(len(controls)) + " rejected")
    log_path = os.path.join(root, "verification", "neg_controls.log")
    with open(log_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if rejected == len(controls) else 1


if __name__ == "__main__":
    sys.exit(main())
