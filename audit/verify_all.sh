#!/bin/sh
# Run the full local verification, then check the checksum manifest.
set -eu
cd "$(dirname "$0")/.."
python3 audit/verify_all.py
sha256sum -c verification/SHA256SUMS
