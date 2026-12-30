#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 audit/verify_all.py
sha256sum -c verification/SHA256SUMS
echo "run_all complete"
