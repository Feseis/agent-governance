#!/usr/bin/env python3
"""统一校验入口：自动探测并顺序执行目标仓库中存在的检查，缺失项显式标注跳过。

用法：
  python scripts/check_all.py --target <repo>
退出码：0 全部通过（含显式跳过）/ 1 有失败 / 2 参数或目标目录错误
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402


def run_check(label, args, timeout=180):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable] + [str(a) for a in args],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", env=env, timeout=timeout)
    except OSError as exc:
        return False, "无法执行：%s" % exc, []
    output = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    return proc.returncode == 0, (lines[-1] if lines else "完成"), lines


def main() -> int:
    p = argparse.ArgumentParser(description="run all available agent-governance checks in a repo",
                                allow_abbrev=False)
    p.add_argument("--target", default=".", help="目标仓库根目录（默认当前目录）")
    p.add_argument("--skill-dir", default="",
                   help="技能包根目录（默认取 AGENT_GOVERNANCE_SKILL_DIR 或本脚本所在包）")
    args = p.parse_args()
    HERE = _paths.scripts_dir(_paths.skill_root(getattr(args, "skill_dir", "")))

    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        print("目标目录不存在：%s" % target, file=sys.stderr)
        return 2

    checks = []
    agent_dir = target / ".agov"
    if agent_dir.is_dir():
        checks.append(("compile", ["-m", "compileall", "-q", str(agent_dir)]))
    else:
        checks.append(("compile", None, "未找到 .agov/"))

    hook_selftest = target / ".agov" / "hook" / "selftest.py"
    if hook_selftest.is_file():
        checks.append(("hook selftest", [hook_selftest]))
    else:
        checks.append(("hook selftest", None, "未找到 .agov/hook/selftest.py"))

    docs_selftest = target / ".agov" / "docs" / "selftest_docs.py"
    if docs_selftest.is_file():
        checks.append(("docs selftest", [docs_selftest]))
    else:
        checks.append(("docs selftest", None, "未找到 .agov/docs/selftest_docs.py"))

    ai_doc = target / ".agov" / "docs" / "ai_doc.py"
    docs_db = target / ".agov" / "docs" / "docs.db"
    if ai_doc.is_file() and docs_db.is_file():
        checks.append(("ai_doc check", [ai_doc, "check"]))
    elif not ai_doc.is_file():
        checks.append(("ai_doc check", None, "未找到 .agov/docs/ai_doc.py"))
    else:
        checks.append(("ai_doc check", None, "docs.db 不存在，跳过"))

    if (target / ".agov" / "knowledge").is_dir():
        script = HERE / "check_knowledge.py"
        if script.is_file():
            checks.append(("check_knowledge", [script, "--target", target]))
        else:
            checks.append(("check_knowledge", None, "未找到 scripts/check_knowledge.py"))
    else:
        checks.append(("check_knowledge", None, "未找到 .agov/knowledge"))

    verify = HERE / "verify.py"
    if verify.is_file():
        checks.append(("verify", [verify, "--target", target]))
    else:
        checks.append(("verify", None, "未找到 scripts/verify.py"))

    print("[check_all] 目标：%s" % target)
    passed = failed = skipped = 0
    width = max(len(name) for name, *_ in checks)
    for item in checks:
        name, cmd = item[0], item[1]
        if cmd is None:
            skipped += 1
            print("SKIP  %-*s  %s" % (width, name, item[2]))
            continue
        ok, tail, lines = run_check(name, cmd)
        if ok:
            passed += 1
            print("PASS  %-*s  %s" % (width, name, tail))
        else:
            failed += 1
            print("FAIL  %-*s  %s" % (width, name, tail))
            for line in lines[-12:]:
                print("      %s" % line)
    print("\n汇总：通过 %d / 失败 %d / 跳过 %d" % (passed, failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
