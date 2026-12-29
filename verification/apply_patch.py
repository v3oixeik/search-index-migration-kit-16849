"""Pure Python unified diff applier, stdlib only.

Applies a unified diff such as solution/reference.patch to the
baseline tree in --root, with no git, no patch binary, and no
network. This is the applier used by verification/run_all.sh,
solution/solve.sh, verification/mutation.py,
verification/neg_controls.py, and verification/scale_check.py,
so the whole verification runs in a plain python:3.12-slim
container, which ships neither git nor patch.

Usage:
    python3 verification/apply_patch.py [--root DIR] PATCHFILE

Each file section is applied by hunk: context lines must match
the baseline exactly, removed lines must match and are dropped,
added lines are inserted. A mismatch raises an error and leaves
that file unchanged.
"""
import argparse
import os
import re
import sys

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

def _strip_prefix(path):
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path

def apply_patch(root, patch_path):
    with open(patch_path, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    i = 0
    applied = []
    while i < len(lines):
        line = lines[i]
        if not line.startswith("diff --git "):
            i += 1
            continue
        i += 1
        old_path = None
        new_path = None
        while i < len(lines) and not lines[i].startswith("@@"):
            header = lines[i]
            if header.startswith("--- "):
                old_path = header[4:].strip().split("\t")[0]
            elif header.startswith("+++ "):
                new_path = header[4:].strip().split("\t")[0]
            i += 1
        if new_path is None:
            raise ValueError("patch section without +++ header at line " + str(i))
        if new_path == "/dev/null":
            if old_path in (None, "/dev/null"):
                raise ValueError("patch section deletes an unknown file")
            target = os.path.join(root, _strip_prefix(old_path))
            if os.path.exists(target):
                os.remove(target)
            applied.append(_strip_prefix(old_path) + " (deleted)")
            continue
        rel = _strip_prefix(new_path)
        target = os.path.join(root, rel)
        if old_path == "/dev/null":
            orig = []
        else:
            with open(target, encoding="utf-8") as handle:
                orig = handle.read().splitlines()
        out = []
        orig_idx = 0
        while i < len(lines) and lines[i].startswith("@@"):
            match = HUNK_RE.match(lines[i])
            if not match:
                raise ValueError("bad hunk header: " + lines[i])
            old_start = int(match.group(1))
            i += 1
            while orig_idx < old_start - 1:
                out.append(orig[orig_idx])
                orig_idx += 1
            while i < len(lines) and lines[i][:1] in (" ", "-", "+", "\\"):
                hunk_line = lines[i]
                if hunk_line.startswith("\\"):
                    i += 1
                    continue
                kind = hunk_line[0]
                text = hunk_line[1:]
                if kind == " ":
                    if orig_idx >= len(orig) or orig[orig_idx] != text:
                        raise ValueError(
                            "context mismatch in " + rel + " at line "
                            + str(orig_idx + 1) + ": expected " + repr(text))
                    out.append(orig[orig_idx])
                    orig_idx += 1
                elif kind == "-":
                    if orig_idx >= len(orig) or orig[orig_idx] != text:
                        raise ValueError(
                            "removed line mismatch in " + rel + " at line "
                            + str(orig_idx + 1) + ": expected " + repr(text))
                    orig_idx += 1
                else:
                    out.append(text)
                i += 1
        out.extend(orig[orig_idx:])
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("\n".join(out) + "\n")
        applied.append(rel)
    return applied

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("patch", help="unified diff file to apply")
    parser.add_argument("--root", default=".", help="baseline tree to patch")
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    applied = apply_patch(root, args.patch)
    print("applied patch " + args.patch + " to " + ", ".join(applied))
    return 0

if __name__ == "__main__":
    sys.exit(main())
