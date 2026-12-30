#!/bin/sh
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/../.."
tmp_file="$(mktemp)"
python3 -B "checkpoints/m3/check.py" > "$tmp_file" 2>&1
code=$?
if [ "$code" -ne 0 ]; then
  cat "$tmp_file"
  rm -f "$tmp_file"
  exit 1
fi
cat "$tmp_file"
rm -f "$tmp_file"
exit 0
