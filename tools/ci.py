#!/usr/bin/env python3
"""本地全量校验：测试、AGENTS.md 形态、打包哈希、个人信息扫描、临时安装验证。

用法：
  python tools/ci.py
退出码：0 全过 / 1 有不通过
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
MECHANISM_WORDS = ("末词", "末 token", "do 结尾", "以 do 结尾", "以独立 do",
                   "末尾加 do", "末尾加 /do")
MECHANISM_RE = re.compile(r"(?<![A-Za-z])/do(?![A-Za-z])")
SNAP_HEADER_PATH_RE = re.compile(r"(?i)[a-z]:[\\/]+|/(?:Users|home)/")
PERSONAL_PATH_RE = re.compile(
    r"(?i)[a-z]:[\\/]+users[\\/]|/(?:Users|home)/[A-Za-z0-9._-]+")


class CiError(Exception):
    pass


def run(label: str, args: list) -> None:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    print("[ci] %s" % label)
    proc = subprocess.run(
        [PY] + [str(a) for a in args], cwd=str(ROOT),
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", env=env, timeout=180)
    if proc.returncode != 0:
        if proc.stdout:
            print(proc.stdout.rstrip())
        if proc.stderr:
            print(proc.stderr.rstrip(), file=sys.stderr)
        raise CiError("%s 失败（退出码 %d）" % (label, proc.returncode))
    lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
    print("  %s" % (lines[-1] if lines else "完成"))


def sha12(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def check_agents() -> None:
    print("[ci] AGENTS.md 形态")
    sys.path.insert(0, str(ROOT / "agent" / "hook"))
    try:
        import doctor                                       # noqa: E402
        issues = doctor.agents_issues(ROOT)
    finally:
        sys.path.pop(0)
    path = ROOT / "AGENTS.md"
    if path.exists():
        text = path.read_text(encoding="utf-8", errors="replace")
        leak = [w for w in MECHANISM_WORDS if w in text]
        if MECHANISM_RE.search(text) and "/do" not in leak:
            leak.append("/do")
        if leak:
            issues.append("出现判定机制词：" + "、".join(leak))
    if issues:
        raise CiError("AGENTS.md 形态不通过：" + "；".join(issues))
    print("  通过")


def check_snapshot(pkg: Path) -> None:
    print("[ci] SNAPSHOT 哈希校验")
    snap = pkg / "assets" / "SNAPSHOT.txt"
    if not snap.exists():
        raise CiError("缺少 SNAPSHOT.txt")
    entries = []
    for line in snap.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([0-9a-f]{12})\s+(.+)$", line)
        if m:
            entries.append((m.group(1), m.group(2).strip()))
    if not entries:
        raise CiError("SNAPSHOT.txt 没有文件条目")
    for digest, rel in entries:
        path = pkg / rel
        if not path.is_file():
            raise CiError("SNAPSHOT 指向的文件不存在：%s" % rel)
        if sha12(path) != digest:
            raise CiError("SNAPSHOT 哈希不一致：%s" % rel)
    actual = {p.relative_to(pkg).as_posix() for p in pkg.rglob("*") if p.is_file()}
    expected = {rel for _, rel in entries} | {"assets/SNAPSHOT.txt"}
    if actual != expected:
        raise CiError("产物文件清单不一致：多余 %s；缺少 %s" % (
            sorted(actual - expected), sorted(expected - actual)))
    print("  %d 个文件哈希一致" % len(entries))


def check_no_personal_paths(pkg: Path) -> None:
    print("[ci] 产物个人信息扫描")
    snap = pkg / "assets" / "SNAPSHOT.txt"
    for line in snap.read_text(encoding="utf-8").splitlines():
        if re.match(r"^[0-9a-f]{12}\s+(.+)$", line):
            continue
        if SNAP_HEADER_PATH_RE.search(line):
            raise CiError("SNAPSHOT 头部含本机路径：%s" % line)
    for path in sorted(pkg.rglob("*")):
        if not path.is_file() or path == snap:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hit = PERSONAL_PATH_RE.search(text)
        if hit:
            rel = path.relative_to(pkg).as_posix()
            raise CiError("产物含本机用户目录路径：%s（%s）" % (rel, hit.group(0)))
    print("  通过")


def check_source_no_personal_paths() -> None:
    print("[ci] 源码个人信息扫描")
    skip_dirs = {".git", ".screenshots", "__pycache__"}
    skip_prefixes = (
        "agent/state",
        "agent/docs/backup",
        "evaluation/pilot/workspaces",
        "evaluation/pilot/runs",
    )
    text_suffixes = {".md", ".py", ".json", ".sql", ".txt",
                     ".toml", ".yml", ".yaml", ".template"}
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if set(rel.parts[:-1]) & skip_dirs:
            continue
        rel_posix = rel.as_posix()
        if any(rel_posix == p or rel_posix.startswith(p + "/")
               for p in skip_prefixes):
            continue
        if rel.name.startswith(("AGENTS.md.bak-", "docs.db")):
            continue
        if path.suffix.lower() not in text_suffixes and rel.name != ".gitignore":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        hit = PERSONAL_PATH_RE.search(text)
        if hit:
            raise CiError("源码含本机用户目录路径：%s（%s）" % (
                rel_posix, hit.group(0)))
    print("  通过")


def smoke_install(pkg: Path, parent: Path) -> None:
    target = parent / "target"
    target.mkdir(parents=True, exist_ok=True)
    run("安装到临时空目录", [pkg / "scripts" / "install.py", "--target", target])
    agents = target / "AGENTS.md"
    text = agents.read_text(encoding="utf-8")
    agents.write_text(re.sub(r"\{\{[^}]+\}\}", "demo", text), encoding="utf-8")
    run("安装验证", [pkg / "scripts" / "verify.py", "--target", target])

    hooks_path = target / ".codex" / "hooks.json"
    installed = json.loads(hooks_path.read_text(encoding="utf-8"))
    legacy = {
        "UserPromptSubmit": "AGENT_KIT_HOST=1 py -3 agent/hook/mode.py set --stdin-json",
        "PreToolUse": "$env:AGENT_KIT_HOST='1'; py -3 agent/hook/gate.py",
    }
    custom = {"type": "command", "command": "echo custom-hook"}
    for event in legacy:
        installed["hooks"][event][0]["hooks"].append(custom)
    expected = json.dumps(installed, ensure_ascii=False)
    for event, command in legacy.items():
        entry = installed["hooks"][event][0]["hooks"][0]
        entry["command"] = command
        del entry["commandWindows"]
    hooks_path.write_text(json.dumps(installed), encoding="utf-8")

    upgrade = [pkg / "scripts" / "install.py", "--target", target, "--host", "codex"]
    run("原位升级旧 Codex 接线", upgrade)
    upgraded = hooks_path.read_bytes()
    if json.loads(upgraded) != json.loads(expected):
        raise CiError("Codex 接线升级结果异常或未保留自定义 hook")
    run("重复执行 Codex 接线升级", upgrade)
    if hooks_path.read_bytes() != upgraded:
        raise CiError("重复升级修改了 Codex 接线")


def main() -> int:
    tmp_root = None
    try:
        run("hook 自检", [ROOT / "agent" / "hook" / "selftest.py"])
        run("文档自检", [ROOT / "agent" / "docs" / "selftest_docs.py"])
        check_agents()
        run("文档协议一致性", [ROOT / "tools" / "check_consistency.py"])
        check_source_no_personal_paths()
        if (ROOT / "agent" / "docs" / "docs.db").exists():
            run("文档库校验", [ROOT / "agent" / "docs" / "ai_doc.py", "check", "--verify"])
        else:
            print("[ci] 文档库校验")
            print("  跳过（尚无 docs.db）")
        run("知识库校验", [ROOT / "skill" / "scripts" / "check_knowledge.py",
                          "--target", ROOT])

        tmp_root = Path(tempfile.mkdtemp(prefix="agkit-ci-"))
        pkg = tmp_root / "agent-kit-skill"
        run("打包", [ROOT / "tools" / "package.py", "--to", pkg])
        check_snapshot(pkg)
        check_no_personal_paths(pkg)
        smoke_install(pkg, tmp_root)
        print("\n全部通过")
        return 0
    except CiError as exc:
        print("\n失败：%s" % exc, file=sys.stderr)
        return 1
    finally:
        if tmp_root and tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
