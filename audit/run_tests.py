"""Test runner. Compatible with unittest TestCases and plain test functions.

Usage: python3 audit/run_tests.py [repo_root]
Prints one line per test plus a summary. Exit 1 on any failure.
Skipped live tests count as passed offline.
"""

import importlib.util
import io
import pathlib
import sys
import time
import traceback
import unittest


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    root = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "workspace"))
    sys.path.insert(0, str(root / "tests"))
    for name in list(sys.modules):
        if name.startswith("search_migrate") or name.startswith("helpers"):
            del sys.modules[name]
    passed = []
    failed = []
    skipped = []
    start = time.time()
    for test_file in sorted((root / "tests").glob("test_*.py")):
        module = load_module("suite_%s_%s" % (test_file.stem, root.name), test_file)
        suite = unittest.TestLoader().loadTestsFromModule(module)
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        result = runner.run(suite)
        for test in result.skipped:
            skipped.append("%s::%s" % (test_file.name, test[0]))
            print("SKIP %s::%s" % (test_file.name, test[0]))
        for test, _err in result.failures + result.errors:
            failed.append("%s::%s" % (test_file.name, test))
            print("FAIL %s::%s" % (test_file.name, test))
        ran = result.testsRun
        bad = len(result.failures) + len(result.errors) + len(result.skipped)
        ok_count = ran - bad
        passed.extend(["%s::case%d" % (test_file.name, i) for i in range(ok_count)])
        for name in sorted(dir(module)):
            if not name.startswith("test_"):
                continue
            fn = getattr(module, name)
            if not callable(fn) or isinstance(fn, type):
                continue
            try:
                fn()
                passed.append("%s::%s" % (test_file.name, name))
                print("PASS %s::%s" % (test_file.name, name))
            except Exception:
                failed.append("%s::%s" % (test_file.name, name))
                print("FAIL %s::%s" % (test_file.name, name))
                traceback.print_exc(limit=3)
    elapsed = time.time() - start
    print("RESULT passed=%d failed=%d skipped=%d elapsed_s=%.3f" % (len(passed), len(failed), len(skipped), elapsed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
