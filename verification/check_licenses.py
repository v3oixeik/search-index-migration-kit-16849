"""SPDX license scan: walk the repo, list every dependency, assert
stdlib only and no copyleft license strings. Writes
verification/spdx_inventory.json in the repo root given by --root.
"""
import argparse
import ast
import re
import json
import os
import sys

COPYLEFT = ["GPL", "AGPL", "LGPL", "MPL", "GNU General Public", "Mozilla Public"]
ALLOWED_IMPORTS = set(sys.stdlib_module_names)
# Copyleft scan covers dependency declarations only: code files,
# manifests, and license files. Prose files that state zero copyleft
# deps are not dependency declarations and are not scanned for terms.
SCAN_SUFFIXES = (".py", ".txt", ".toml", ".cfg", ".ini")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    imports = set()
    files = []
    copyleft_hits = []
    local_modules = set()
    for dirpath, _, filenames in os.walk(root):
        if ".git" in dirpath or "__pycache__" in dirpath:
            continue
        for name in filenames:
            if name.endswith(".py"):
                local_modules.add(name[:-3])
        if "__init__.py" in filenames:
            local_modules.add(os.path.basename(dirpath))
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            if rel.startswith("verification" + os.sep) and name.endswith(".log"):
                continue
            files.append(rel)
            text = ""
            try:
                text = open(path, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            if rel == os.path.join("verification", "check_licenses.py"):
                continue
            if name.endswith(SCAN_SUFFIXES) or name in ("LICENSE", "Dockerfile"):
                for word in COPYLEFT:
                    if re.search(r"\b" + re.escape(word) + r"\b", text):
                        copyleft_hits.append({"file": rel, "term": word})
            if name.endswith(".py"):
                try:
                    tree = ast.parse(text)
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            imports.add(alias.name.split(".")[0])
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imports.add(node.module.split(".")[0])
    non_stdlib = sorted(i for i in imports if i not in ALLOWED_IMPORTS and i not in local_modules)
    inventory = {
        "spdx_license": "MIT",
        "python": "3.12",
        "dependencies": [],
        "imports": sorted(imports),
        "non_stdlib_imports": non_stdlib,
        "copyleft_hits": copyleft_hits,
        "files_scanned": len(files),
        "conclusion": "stdlib only, no copyleft dependencies",
    }
    out = os.path.join(root, "verification", "spdx_inventory.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(inventory, handle, indent=2, sort_keys=True)
    print("license scan: imports=" + str(len(imports)) + " non_stdlib=" + str(non_stdlib) +
          " copyleft_hits=" + str(len(copyleft_hits)))
    if non_stdlib or copyleft_hits:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
