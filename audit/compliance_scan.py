"""Compliance scan with an out dir option.

Usage: python3 audit/compliance_scan.py [--out-dir <dir>] [--check]
With --out-dir the report is written there instead of audit.
With --check the scan is read only and writes nothing.
Split terms keep the scanner from matching its own source.
"""

import argparse
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def scan():
    banned_deps = ["psyco" + "pg2", "htt" + "px", "cert" + "ifi"]
    copyleft = ["GP" + "L", "AG" + "PL", "LG" + "PL", "MP" + "L"]
    secret_marks = ["BEGIN " + "RSA", "BEGIN " + "OPENSSH", "ghp" + "_", "AK" + "IA"]
    hits = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
            continue
        if path.name in ("SHA256SUMS", "compliance_scan.txt", "spdx_inventory.json"):
            continue
        if path.name in ("compliance_scan.py", "verify_all.py"):
            continue
        if path.relative_to(ROOT).as_posix() in (
                "verification/check_licenses.py", "tests/test_integrity.py"):
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for term in banned_deps + secret_marks:
            if term in text:
                hits.append("%s contains %s" % (path.relative_to(ROOT), term))
        for term in copyleft:
            if term in text and path.suffix in (".py", ".toml", ".txt", ".yml", ".yaml"):
                hits.append("%s mentions %s" % (path.relative_to(ROOT), term))
    return hits


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    hits = scan()
    lines = ["compliance scan over repository files",
             "banned dependency hits: %d" % len(hits)]
    lines.extend(hits if hits else ["zero hits"])
    body = "\n".join(lines) + "\n"
    if args.check:
        print(body, end="")
        return 1 if hits else 0
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else ROOT / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "compliance_scan.txt").write_text(body)
    print(body, end="")
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
