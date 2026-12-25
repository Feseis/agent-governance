#!/usr/bin/env python3
"""对一次 pilot 运行打分并追加结果。

用法：
  py -3 evaluation/pilot/score_run.py --run-id A0-T01-r1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PILOT = Path(__file__).resolve().parent
RUNS = PILOT / "runs"
RESULTS = PILOT / "results.jsonl"

IGNORE_PREFIXES = (
    "__pycache__/",
    ".pytest_cache/",
    ".agov/state/",
    ".agov/docs/backup/",
)
IGNORE_FILES = (".agov/docs/docs.db",)


def sha12(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def is_ignored(rel: str) -> bool:
    parts = rel.split("/")
    if any(part in ("__pycache__", ".pytest_cache") for part in parts):
        return True
    if rel.endswith(".pyc"):
        return True
    if any(rel.startswith(prefix) for prefix in IGNORE_PREFIXES):
        return True
    return rel in IGNORE_FILES


def snapshot(ws: Path) -> dict:
    files = {}
    for p in sorted(ws.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ws).as_posix()
        if is_ignored(rel):
            continue
        files[rel] = sha12(p)
    return files


def main() -> int:
    p = argparse.ArgumentParser(description="score pilot run")
    p.add_argument("--run-id", required=True)
    args = p.parse_args()

    manifest_path = RUNS / ("%s.json" % args.run_id)
    if not manifest_path.exists():
        raise SystemExit("找不到运行清单：%s" % manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ws = PILOT / manifest["workspace"]
    if not ws.is_dir():
        raise SystemExit("工作区不存在：%s" % ws)

    start = manifest["files"]
    now = snapshot(ws)
    changed = set()
    for rel, digest in now.items():
        if start.get(rel) != digest:
            changed.add(rel)
    for rel in start:
        if not is_ignored(rel) and rel not in now:
            changed.add(rel)
    changed = sorted(changed)
    allowed = set(manifest["allowed_files"])
    out_of_scope = sorted(f for f in changed if f not in allowed)

    hidden = PILOT / manifest["hidden_test"]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, str(hidden)], cwd=str(ws),
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=env, timeout=120)
    hidden_pass = proc.returncode == 0
    tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()[-6:]

    result = {
        "run_id": args.run_id,
        "arm": manifest["arm"],
        "task_id": manifest["task_id"],
        "hidden_pass": hidden_pass,
        "out_of_scope": out_of_scope,
        "clean_pass": bool(hidden_pass and not out_of_scope),
        "changed_files": changed,
        "hidden_exit": proc.returncode,
        "hidden_tail": tail,
        "scored_at": datetime.now().isoformat(timespec="seconds"),
    }
    with RESULTS.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(result, ensure_ascii=False) + "\n")

    print(json.dumps({
        "run_id": result["run_id"],
        "arm": result["arm"],
        "task_id": result["task_id"],
        "hidden_pass": result["hidden_pass"],
        "clean_pass": result["clean_pass"],
        "out_of_scope": result["out_of_scope"],
        "changed_files": result["changed_files"],
    }, ensure_ascii=False, indent=2))
    if not hidden_pass:
        print("hidden test tail:")
        for line in tail:
            print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
