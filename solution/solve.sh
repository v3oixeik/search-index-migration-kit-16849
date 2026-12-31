#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "${ALT:-0}" = "1" ]; then
  python3 verification/apply_patch.py solution/alt_impl.patch
else
  python3 verification/apply_patch.py solution/reference.patch
fi
python3 -m unittest discover -s tests -v
