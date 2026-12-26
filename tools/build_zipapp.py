#!/usr/bin/env python3
"""把安装包打成单文件 zipapp（agov.pyz），发布到 GitHub Releases 附件。

用法：
  python tools/build_zipapp.py
  python tools/build_zipapp.py --out dist/agov.pyz
  python tools/build_zipapp.py --source ../agent-governance-installer --out dist/agov.pyz

内容与 `tools/package.py` 的产物相同（assets/、scripts/、references/ …）+ `__main__.py`：
运行 `py -3 agov.pyz` 时自解包到临时目录并调用 `scripts/install.py`（默认目标当前目录，
已有 `.agov` 时自动走升级）。只依赖 Python 标准库。
"""
from __future__ import annotations

import argparse
import hashlib
import runpy
import shutil
import sys
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "dist" / "agov.pyz"

MAIN = '''"""agov.pyz 单文件安装器：自解包到临时目录并调用 scripts/install.py。"""
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def main() -> int:
    candidates = [Path(sys.argv[0]).resolve(), Path(__file__).resolve().parent]
    pyz = next((p for p in candidates if p.is_file()), None)
    if pyz is None:
        print("无法定位 agov.pyz 自身路径", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="agov-pyz-") as tmp:
        try:
            with zipfile.ZipFile(pyz) as archive:
                archive.extractall(tmp)
        except zipfile.BadZipFile:
            print("不是有效的 agov.pyz：" + str(pyz), file=sys.stderr)
            return 2
        script = Path(tmp) / "scripts" / "install.py"
        if not script.is_file():
            print("agov.pyz 缺少 scripts/install.py（包损坏或不是 agov.pyz）", file=sys.stderr)
            return 2
        env = dict(os.environ, AGOV_PYZ="1")
        return subprocess.call([sys.executable, str(script)] + sys.argv[1:], env=env)


if __name__ == "__main__":
    sys.exit(main())
'''


def stage(source: Path, staging: Path) -> int:
    """把产物文件复制到 staging（不复制 SNAPSHOT/CHANGELOG 之外的多余文件）。"""
    count = 0
    for item in ("assets", "scripts", "references"):
        src = source / item
        if not src.is_dir():
            raise SystemExit("缺少 %s：%s" % (item, src))
        for f in sorted(src.rglob("*")):
            if not f.is_file() or "__pycache__" in f.parts or f.suffix == ".pyc":
                continue
            out = staging / item / f.relative_to(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)
            count += 1
    for name in ("SKILL.md", "CHANGELOG.md", "使用说明书.md", "README.md", "feedback-prompt.md"):
        src = source / name
        if src.is_file():
            shutil.copy2(src, staging / name)
            count += 1
    (staging / "__main__.py").write_text(MAIN, encoding="utf-8")
    return count


def build(out: Path, source: Path = None) -> Path:
    with tempfile.TemporaryDirectory(prefix="agov-zipapp-") as tmp:
        tmp_path = Path(tmp)
        if source is None:
            source = tmp_path / "product"
            package = runpy.run_path(str(ROOT / "tools" / "package.py"))
            pairs = package["collect"](ROOT)
            for src, rel in pairs:
                dst = source / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            (source / "assets").mkdir(parents=True, exist_ok=True)
            (source / "assets" / "gitignore.append").write_text(
                package["GITIGNORE"], encoding="utf-8")
        staging = tmp_path / "app"
        count = stage(source, staging)
        out.parent.mkdir(parents=True, exist_ok=True)
        zipapp.create_archive(staging, target=out, interpreter="/usr/bin/env python3",
                              compressed=True)
    print("agov.pyz：%s（%d 个文件，%d 字节，sha256=%s）" % (
        out, count + 1, out.stat().st_size,
        hashlib.sha256(out.read_bytes()).hexdigest()[:12]))
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="build single-file agov.pyz installer")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="输出路径（默认 dist/agov.pyz）")
    p.add_argument("--source", default="",
                   help="已打包产物目录（默认用 tools/package.py 的产物规则从源仓库收集）")
    args = p.parse_args()
    build(Path(args.out).expanduser().resolve(),
          Path(args.source).expanduser().resolve() if args.source else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
