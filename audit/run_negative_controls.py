"""Negative controls: partial or shortcut fixes must fail."""

import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run_case(name, mutate):
    with tempfile.TemporaryDirectory() as tmp:
        tree = pathlib.Path(tmp) / "tree"
        shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        mutate(tree)
        proc = subprocess.run([sys.executable, "audit/run_tests.py", str(tree)],
                              cwd=tree, capture_output=True, text=True, timeout=120)
        tail = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT")]
        rejected = proc.returncode != 0
        print("%s: exit=%d rejected=%s %s" % (name, proc.returncode, rejected, tail[-1] if tail else ""))
        return rejected


def _apply(tree):
    subprocess.run(["git", "apply", "solution/reference.patch"], cwd=tree, check=True,
                   capture_output=True, text=True)


def _partial(tree, keep):
    saved = {}
    names = ("tokenizer.py", "migrate.py", "query.py", "cli.py")
    for name in names:
        if name != keep:
            saved[name] = (tree / "workspace/search_migrate" / name).read_text()
    _apply(tree)
    for name, text in saved.items():
        (tree / "workspace/search_migrate" / name).write_text(text)


def only_tokenizer(tree):
    _partial(tree, "tokenizer.py")


def only_migrate(tree):
    _partial(tree, "migrate.py")


def only_query(tree):
    _partial(tree, "query.py")


def only_cli(tree):
    _partial(tree, "cli.py")


def skip_synonym(tree):
    _apply(tree)
    target = tree / "workspace/search_migrate/migrate.py"
    text = target.read_text()
    text = text.replace("return expand_helper(terms, synonyms)", "return list(terms)")
    target.write_text(text)


def constant_digest(tree):
    _apply(tree)
    target = tree / "workspace/search_migrate/digest.py"
    text = target.read_text()
    text = text.replace('return hashlib.sha256("\\n".join(lines).encode("utf-8")).hexdigest()',
                        'return hashlib.sha256(b"fixed").hexdigest()')
    target.write_text(text)


def verify_always_passes(tree):
    _apply(tree)
    target = tree / "workspace/search_migrate/migrate.py"
    text = target.read_text()
    text = text.replace("def verify_index(index):\n    errors = []",
                        "def verify_index(index):\n    return []")
    target.write_text(text)


def main():
    cases = [
        ("partial_tokenizer_only", only_tokenizer),
        ("partial_migrate_only", only_migrate),
        ("partial_query_only", only_query),
        ("partial_cli_only", only_cli),
        ("skip_synonym_expansion", skip_synonym),
        ("constant_digest_shortcut", constant_digest),
        ("verify_always_passes", verify_always_passes),
    ]
    outcomes = [run_case(name, fn) for name, fn in cases]
    print("NEGATIVE_CONTROLS rejected=%d/%d" % (sum(outcomes), len(outcomes)))
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
