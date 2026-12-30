"""Stepwise milestone replay with measured exit criteria.

M1 runs against the shipped legacy baseline. M2 to M4 run in a
temporary copy after the reference patch, in DAG order, each as
its own subprocess running the checkpoint verify script in
checkpoints/mX/verify.sh so state cannot leak between steps.
Every measured value in audit/milestones_report.json comes
from that subprocess run. No trial trace file is used here.
"""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run_checkpoint(tree, milestone):
    script = tree / "checkpoints" / milestone.lower() / "verify.sh"
    assert script.exists(), script
    assert script.stat().st_mode & 0o111, "checkpoint script must be executable"
    start = time.time()
    proc = subprocess.run([str(script)], cwd=tree,
                          capture_output=True, text=True, timeout=180)
    elapsed_ms = round((time.time() - start) * 1000, 1)
    measured = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.returncode == 0 else {}
    return {"exit_code": proc.returncode, "duration_ms": elapsed_ms,
            "measured": measured, "stderr_tail": proc.stderr.strip()[-300:]}


def main():
    start = time.time()
    dag = json.loads((ROOT / "milestones/DAG.json").read_text())
    nodes = {n["id"]: n for n in dag["milestones"]}
    assert set(nodes) == {"M1", "M2", "M3", "M4"}, nodes.keys()
    for node in dag["milestones"]:
        checkpoint = node.get("checkpoint") or node.get("checkpoint_dir")
        assert checkpoint is not None, node
        folder = ROOT / checkpoint
        assert folder.is_dir(), checkpoint
        script = folder / "verify.sh"
        assert script.exists() and script.stat().st_mode & 0o111, script
        assert script.read_text().startswith("#!"), script
    remaining = dict(nodes)
    order = []
    while remaining:
        ready = [mid for mid, n in remaining.items()
                 if all(dep in order for dep in n["depends_on"])]
        assert ready, "cycle in milestone DAG"
        for mid in sorted(ready):
            order.append(mid)
            del remaining[mid]
    report = {"order": order, "steps": {}}
    with tempfile.TemporaryDirectory() as tmp:
        legacy = pathlib.Path(tmp) / "legacy"
        shutil.copytree(ROOT, legacy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        report["steps"]["M1"] = run_checkpoint(legacy, "M1")
        assert report["steps"]["M1"]["exit_code"] == 0, report["steps"]["M1"]
        fixed = pathlib.Path(tmp) / "fixed"
        shutil.copytree(ROOT, fixed, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        proc = subprocess.run(["git", "apply", "solution/reference.patch"],
                              cwd=fixed, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        for milestone in ("M2", "M3", "M4"):
            report["steps"][milestone] = run_checkpoint(fixed, milestone)
            assert report["steps"][milestone]["exit_code"] == 0, report["steps"][milestone]
    report["elapsed_s"] = round(time.time() - start, 3)
    (ROOT / "audit/milestones_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
