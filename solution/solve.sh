#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 verification/apply_patch.py solution/reference.patch
python3 -m unittest discover -s tests -v
