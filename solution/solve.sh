#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
git apply solution/reference.patch
python3 -m unittest discover -s tests -v
