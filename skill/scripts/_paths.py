#!/usr/bin/env python3
"""技能包位置解析：--skill-dir > 环境变量 AGENT_GOVERNANCE_SKILL_DIR > 脚本所在包。

用法（各分发脚本共用）：
  import _paths
  root = _paths.skill_root(args.skill_dir)      # Path
  scripts = _paths.scripts_dir(root)
  assets = _paths.require_assets(root)          # 缺包时给可读提示并退出 2
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ENV = "AGENT_GOVERNANCE_SKILL_DIR"


def _looks_like_skill(path: Path) -> bool:
    return (path / "SKILL.md").is_file() or (path / "assets" / ".agov").is_dir()


def skill_root(explicit: str = "") -> Path:
    """解析技能包根目录；显式/环境变量指向非法目录时报可读错误（退出码 2）。"""
    for source, raw in (("--skill-dir", explicit), (ENV, os.environ.get(ENV, ""))):
        val = str(raw or "").strip()
        if not val:
            continue
        p = Path(val).expanduser().resolve()
        if p.is_dir() and _looks_like_skill(p):
            return p
        print("[agent-governance] %s 指向的不是技能包目录：%s（应包含 SKILL.md 或 assets/.agov）"
              % (source, p), file=sys.stderr)
        raise SystemExit(2)
    return Path(__file__).resolve().parents[1]


def scripts_dir(root: Path) -> Path:
    return Path(root) / "scripts"


def require_assets(root: Path) -> Path:
    assets = Path(root) / "assets"
    if not (assets / ".agov").is_dir():
        print("[agent-governance] 安装源缺失：%s" % (assets / ".agov"), file=sys.stderr)
        print("  源仓库请先打包：py -3 tools/package.py --to ..\\agent-governance-installer", file=sys.stderr)
        print("  再用产物目录执行，或设置 %s 指向技能包目录" % ENV, file=sys.stderr)
        raise SystemExit(2)
    return assets
