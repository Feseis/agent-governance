#!/usr/bin/env python3
"""把 agent-governance 打包成 skill 产物目录。

单向：源 → 产物。不做同步、不检测漂移；要更新就重新打包覆盖。

用法：
  python tools/package.py --to ../agent-governance-installer
  python tools/package.py --to ../agent-governance-installer --commit   # 重建后提交并推送产物仓库（有远端时）
  python tools/package.py --to ../agent-governance-installer --dry-run

产物结构：
  README.md                  （包导航：定位、目录地图、安装/升级、边界）
  AGENTS.md                  （AI 薄索引：只放包卡与路由）
  SKILL.md
  CHANGELOG.md               （来自 skill/CHANGELOG.md）
  使用说明书.md
  feedback-prompt.md         （来自 prompts/06-反馈.md，下游反馈提示词）
  what-is-agent-governance.html     （来自 docs/what-is-agent-governance.html，对外标识页）
  install.cmd                （双击安装入口）
  references/*.md
  scripts/*.py
  assets/.agov/{hook,docs}
  assets/.agov/knowledge/    （来自 .agov/knowledge）
  assets/.agov/CHANGELOG.md  （来自 skill/CHANGELOG.md，随 install 进目标仓库）
  assets/hooks/trae.json
  assets/hooks/codex.json
  assets/hooks/workbuddy.json
  assets/hooks/pi.ts
  assets/AGENTS.md.template
  assets/UPSTREAM.md.template
  assets/gitignore.append
  assets/SNAPSHOT.txt
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_TOOLS_DIR = str(Path(__file__).resolve().parent)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
from gitops import GitOpError, commit_all, dirty_lines, push_repo  # noqa: E402
OWNED = ("README.md", "AGENTS.md", "SKILL.md", "CHANGELOG.md", "install.cmd",
         "使用说明书.md", "what-is-agent-governance.html",
         "references", "scripts", "assets")

DIRS = [
    ("skill/references", "references", None),
    ("skill/scripts", "scripts", None),
    (".agov/hook", "assets/.agov/hook",
     lambda p: p.suffix == ".py" or p.name == "README.md"),
    (".agov/docs", "assets/.agov/docs",
     lambda p: p.name in ("ai_doc.py", "retrieval.py", "status_model.py", "schema.sql",
                          "selftest_docs.py", "view_template.html", "preview_template.html")),
    (".agov/knowledge", "assets/.agov/knowledge", None),
]

FILES = [
    ("skill/SKILL.md", "SKILL.md"),
    ("skill/CHANGELOG.md", "CHANGELOG.md"),
    ("skill/CHANGELOG.md", "assets/.agov/CHANGELOG.md"),
    ("skill/assets/installer-README.md", "README.md"),
    ("skill/assets/installer-AGENTS.md", "AGENTS.md"),
    ("skill/assets/install.cmd", "install.cmd"),
    ("docs/使用说明书.md", "使用说明书.md"),
    ("prompts/06-反馈.md", "feedback-prompt.md"),
    ("docs/what-is-agent-governance.html", "what-is-agent-governance.html"),
    ("skill/assets/example-AGENTS.md", "assets/example-AGENTS.md"),
    ("skill/assets/UPSTREAM.md.template", "assets/UPSTREAM.md.template"),
    ("AGENTS.md.template", "assets/AGENTS.md.template"),
    (".trae/hooks.json", "assets/hooks/trae.json"),
    (".codex/hooks.json", "assets/hooks/codex.json"),
    ("skill/assets/hooks/workbuddy.json", "assets/hooks/workbuddy.json"),
    ("skill/assets/hooks/pi.ts", "assets/hooks/pi.ts"),
]

GITIGNORE = (".agov/state/\n.agov/.install-journal.json\n.agov/.install-lock.db*\n"
             ".agov/docs/docs.db\n.agov/docs/docs.db-*\n"
             ".agov/docs/backup/\n.agov/view/\n__pycache__/\nAGENTS.md.bak-*\n")


def sha12(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def guard_target(target: Path) -> None:
    if target == ROOT:
        raise SystemExit("目标不能是源目录本身")
    if ROOT in target.parents:
        raise SystemExit("目标不能放在源目录内部")
    if target in ROOT.parents:
        raise SystemExit("目标不能是源目录的上级")


def collect(target: Path) -> list:
    """返回 [(源文件, 产物内相对路径)]，并校验源存在。"""
    pairs = []
    for src_rel, dst_rel, filt in DIRS:
        src = ROOT / src_rel
        if not src.is_dir():
            raise SystemExit("缺少源目录：%s" % src)
        for f in sorted(src.rglob("*")):
            if f.is_dir():
                continue
            if "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            if filt and not filt(f):
                continue
            pairs.append((f, Path(dst_rel) / f.relative_to(src)))
    for src_rel, dst_rel in FILES:
        src = ROOT / src_rel
        if not src.exists():
            raise SystemExit("缺少源文件：%s" % src)
        pairs.append((src, Path(dst_rel)))
    return pairs


def write_snapshot(target: Path, pairs: list) -> None:
    entries = [(sha12(target / rel), str(rel).replace("\\", "/")) for _, rel in pairs]
    gi = target / "assets" / "gitignore.append"
    entries.append((sha12(gi), "assets/gitignore.append"))
    entries.sort(key=lambda x: x[1])
    lines = [
        "agent-governance skill snapshot",
        "files: %d（不含本文件）" % len(entries),
        "",
    ]
    for digest, rel in entries:
        lines.append("%s  %s" % (digest, rel))
    (target / "assets" / "SNAPSHOT.txt").write_text("\n".join(lines) + "\n",
                                                    encoding="utf-8")


def commit_product_dir(target: Path) -> int:
    """重建后提交产物仓库（仅 --commit）：提交后按 commit 后直接 push 口径推送，有远端时执行。"""
    if not (target / ".git").exists():
        print("产物提交：跳过（非 git 仓库）")
        return 0
    message = "chore: 同步 %s 产物" % datetime.now().strftime("%Y-%m-%d")
    try:
        dirty = dirty_lines(target)
        if dirty:
            print("提交产物仓库（%d 项）：%s" % (len(dirty), message))
            short = commit_all(target, message)
            print("  产物已提交：%s %s" % (short, message))
        else:
            print("产物仓库：工作区干净，无需提交")
    except GitOpError as exc:
        print("产物仓库提交失败：%s" % exc, file=sys.stderr)
        return 1
    res = push_repo(target, "产物仓库", prefix="[package]")
    return 1 if res.get("status") == "fail" else 0


def main() -> int:
    p = argparse.ArgumentParser(description="package agent-governance as a skill")
    p.add_argument("--to", required=True, help="产物目录（会被覆盖式重建）")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--skip-selftest", action="store_true")
    p.add_argument("--commit", action="store_true",
                   help="产物目录为 git 仓库时自动提交并按 commit 后直接 push 口径推送（有远端时）")
    args = p.parse_args()

    target = Path(args.to).expanduser().resolve()
    guard_target(target)
    pairs = collect(target)

    print("源：%s" % ROOT)
    print("时间：%s" % datetime.now().isoformat(timespec="seconds"))
    print("产物：%s" % target)
    print("文件：%d 个" % (len(pairs) + 2))   # +gitignore +SNAPSHOT
    for _, rel in pairs:
        print("  + %s" % str(rel).replace("\\", "/"))

    if args.dry_run:
        print("\ndry-run：未落盘")
        return 0

    # 对外标识页必须与规则真源同源，过期或缺失直接拒绝打包
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    check = subprocess.run([sys.executable, str(ROOT / "tools" / "build_whatis.py"), "--check"],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env)
    tail = (check.stdout or check.stderr or "").strip().splitlines()
    print("\n标识页：%s" % (tail[-1] if tail else "无输出"))
    if check.returncode != 0:
        print("标识页与规则真源不一致，先运行 py -3 tools/build_whatis.py 重新生成")
        return 1

    if not args.skip_selftest:
        selftest = ROOT / ".agov" / "hook" / "selftest.py"
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        proc = subprocess.run([sys.executable, str(selftest)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env)
        tail = (proc.stdout or "").strip().splitlines()
        print("\n自检：%s" % (tail[-1] if tail else "无输出"))
        if proc.returncode != 0:
            print("自检未通过，不产出")
            return 1

    target.mkdir(parents=True, exist_ok=True)
    for name in OWNED:                       # 只清自己的产物，不动用户别的文件
        path = target / name
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    for old in ("what-is-agent-kit.html",):  # 旧项目名产物文件
        p = target / old
        if p.exists():
            p.unlink()

    for src, rel in pairs:
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.suffix.lower() == ".cmd":
            data = src.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            out.write_bytes(data)
        else:
            shutil.copy2(src, out)

    (target / "assets").mkdir(parents=True, exist_ok=True)
    (target / "assets" / "gitignore.append").write_text(GITIGNORE, encoding="utf-8")
    write_snapshot(target, pairs)

    if args.commit:
        rc = commit_product_dir(target)
        if rc != 0:
            print("\n文件已写入，但产物仓库提交/推送失败")
            return 1

    print("\n完成：%s" % target)
    print("下一步：python %s --target <临时空目录>" % (target / "scripts" / "verify.py"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
