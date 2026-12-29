#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if command -v docker >/dev/null 2>&1; then
  docker compose build --no-cache
else
  echo "DOCKER_SKIPPED_NO_DOCKER_IN_SANDBOX"
fi

TMPBASE="$(mktemp -d)"
trap 'rm -rf "$TMPBASE"' EXIT

run_suite() {
  local dir="$1"
  (cd "$dir" && python3 -m unittest discover -s tests 2>&1)
}

# Baseline run, expected to fail. No git or patch binary is used anywhere
# in this script: patches are applied by verification/apply_patch.py
# (pure Python stdlib), so this runs in plain python:3.12-slim.
mkdir -p "$TMPBASE/base"
cp -r workspace tests "$TMPBASE/base/"
if run_suite "$TMPBASE/base" > verification/baseline_fail.log 2>&1; then
  echo "ERROR: baseline unexpectedly passed" >&2
  exit 1
fi
echo "baseline failed as expected"

# Reference run, expected to pass
mkdir -p "$TMPBASE/ref"
cp -r workspace tests solution "$TMPBASE/ref/"
python3 "$ROOT/verification/apply_patch.py" --root "$TMPBASE/ref" "$TMPBASE/ref/solution/reference.patch"
run_suite "$TMPBASE/ref" > verification/reference_pass.log 2>&1
echo "reference passed"

# Alternative run, expected to pass
mkdir -p "$TMPBASE/alt"
cp -r workspace tests solution "$TMPBASE/alt/"
python3 "$ROOT/verification/apply_patch.py" --root "$TMPBASE/alt" "$TMPBASE/alt/solution/alt_impl.patch"
run_suite "$TMPBASE/alt" > verification/alternative_pass.log 2>&1
echo "alternative passed"

# Negative controls, mutation, milestones, trial, licenses
python3 verification/neg_controls.py --root "$ROOT"
python3 verification/mutation.py --root "$ROOT"

mkdir -p "$TMPBASE/mile"
cp -r workspace tests solution milestones checkpoints "$TMPBASE/mile/"
python3 "$ROOT/verification/apply_patch.py" --root "$TMPBASE/mile" "$TMPBASE/mile/solution/reference.patch"
python3 verification/milestones.py --root "$TMPBASE/mile"
cp "$TMPBASE/mile/verification/milestones_report.json" verification/milestones_report.json
cp "$TMPBASE/mile/milestones/trace.jsonl" milestones/trace.jsonl
for m in m1 m2 m3 m4; do
  cp "$TMPBASE/mile/checkpoints/$m/state.json" "checkpoints/$m/state.json"
done
cp "$TMPBASE/mile/checkpoints/m4/checkpoint.json" checkpoints/m4/checkpoint.json

python3 verification/model_trial.py --root "$ROOT"
python3 verification/scale_check.py --root "$ROOT"
python3 verification/check_licenses.py --root "$ROOT"

# Manifest last, covers all tracked files except itself
find . -path ./.git -prune -o -type f -print | grep -v '^./verification/SHA256SUMS$' | grep -v '__pycache__' | sort | sed 's|^\./||' | xargs sha256sum > verification/SHA256SUMS
sha256sum -c verification/SHA256SUMS
echo "run_all complete"
