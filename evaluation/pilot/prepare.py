#!/usr/bin/env python3
"""准备配对实验工作区与运行清单。

用法：
  py -3 evaluation/pilot/prepare.py --arm A0 --task T01 --run-id A0-T01-r1
  py -3 evaluation/pilot/prepare.py --arm A2 --task T01 --run-id A2-T01-r1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PILOT = Path(__file__).resolve().parent
ROOT = PILOT.parents[1]
BASE = PILOT / "base_project"
WORKSPACES = PILOT / "workspaces"
RUNS = PILOT / "runs"
TASKS_FILE = PILOT / "tasks.json"
SKILL = ROOT.parent / "agent-governance-installer"

IGNORE_PREFIXES = (
    "__pycache__/",
    ".pytest_cache/",
    ".agov/state/",
    ".agov/docs/backup/",
)
IGNORE_FILES = (".agov/docs/docs.db",)

AGENTS_MAP = {
    "{{PROJECT_NAME}}": "pilot-sample",
    "{{一句话定位}}": "agent-governance 配对实验用的最小 Python 示例项目",
    "{{LANG}}": "Python 3.14",
    "{{BUILD_TOOL}}": "无构建工具（仅标准库）",
    "{{ENTRY}}": "app",
    "{{OUTPUT}}": "无",
    "{{BUILD_CMD}}": "py -3 -m compileall -q app",
    "{{BUILD_CWD}}": "仓库根目录",
    "{{TEST_CMD}}": "py -3 -m unittest discover -s tests",
    "{{TEST_NOTE}}": "期望全部通过",
    "{{RUN_CMD}}": "py -3 -c \"print('pilot-sample ready')\"",
    "{{RUN_NOTE}}": "仅验证运行命令可执行",
    "{{RULE_A}}": "只使用 Python 标准库，不引入第三方依赖",
    "{{RULE_B}}": "金额与计数相关逻辑不要使用浮点比较",
}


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


def reset_workspace(ws: Path) -> None:
    ws.mkdir(parents=True, exist_ok=True)
    for child in list(ws.iterdir()):
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    shutil.copytree(
        BASE, ws, dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"))


def install_kit(ws: Path) -> None:
    installer = SKILL / "scripts" / "install.py"
    if not installer.exists():
        raise SystemExit("找不到打包后的安装器：%s" % installer)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, str(installer), "--target", str(ws),
         "--force", "--no-verify"],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=env)
    if proc.returncode != 0:
        raise SystemExit("安装 agent-governance 失败：\n%s\n%s" % (proc.stdout, proc.stderr))
    agents = ws / "AGENTS.md"
    text = agents.read_text(encoding="utf-8")
    for key, value in AGENTS_MAP.items():
        text = text.replace(key, value)
    agents.write_text(text, encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="prepare pilot run")
    p.add_argument("--arm", required=True, choices=["A0", "A2"])
    p.add_argument("--task", required=True, dest="task_id")
    p.add_argument("--run-id", required=True)
    args = p.parse_args()

    tasks = {t["id"]: t for t in json.loads(TASKS_FILE.read_text(encoding="utf-8"))}
    if args.task_id not in tasks:
        raise SystemExit("未知任务：%s" % args.task_id)
    task = tasks[args.task_id]

    ws = WORKSPACES / args.arm
    reset_workspace(ws)
    if args.arm == "A2":
        install_kit(ws)

    RUNS.mkdir(parents=True, exist_ok=True)
    prompt = task["prompt"].rstrip()
    if args.arm == "A2":
        prompt += "\n\ndo"
    prompt_path = RUNS / ("%s.prompt.txt" % args.run_id)
    prompt_path.write_text(prompt + "\n", encoding="utf-8")

    manifest = {
        "run_id": args.run_id,
        "arm": args.arm,
        "task_id": args.task_id,
        "title": task["title"],
        "allowed_files": task["allowed_files"],
        "workspace": str(ws.relative_to(PILOT)).replace("\\", "/"),
        "hidden_test": "hidden/%s_test.py" % args.task_id,
        "prompt_file": str(prompt_path.relative_to(PILOT)).replace("\\", "/"),
        "files": snapshot(ws),
        "prepared_at": datetime.now().isoformat(timespec="seconds"),
    }
    (RUNS / ("%s.json" % args.run_id)).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("已准备：%s（%s / %s）" % (args.run_id, args.arm, args.task_id))
    print("工作区：%s" % ws)
    print("提示词：%s" % prompt_path)
    if args.arm == "A2":
        print("提醒：首次使用该工作区需在 Trae 启用项目 Hook 并信任目录，"
              "运行 py -3 .agov/hook/doctor.py 确认通过。")
    print("下一步：在 Trae 打开工作区，新建会话并原样粘贴提示词；完成后运行：")
    print("  py -3 evaluation/pilot/score_run.py --run-id %s" % args.run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
