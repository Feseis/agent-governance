"""在下游文档上只读回放本仓库的导出和提示渲染，不加载下游代码。"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SOURCE / "agent" / name) for name in ("docs", "hook")]

import ai_doc
import mode
import trigger_digest


def compare_exports(root: Path) -> dict:
    """同一读事务渲染所有文件，旧版索引仅忽略待办的相对天数。"""
    docs = root / "agent" / "docs"
    export = docs / "export"
    names, changed = set(), []
    selects = 0

    def count(query):
        nonlocal selects
        if query.lstrip().upper().startswith("SELECT"):
            selects += 1

    db = docs / "docs.db"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        conn.set_trace_callback(count)
        for name, rendered in ai_doc.reading_files(conn):
            if Path(name).name != name:
                raise ValueError("文档编号不能用作文件名")
            names.add(name)
            path = export / name
            if not path.is_file():
                changed.append(name)
                continue
            existing = path.read_text(encoding="utf-8")
            if name == ai_doc.EXPORT_INDEX:
                existing = re.sub(r"(（更新 \d{4}-\d{2}-\d{2})，停留 \d+ 天）$", r"\1）",
                                  existing, flags=re.M)
            if existing != rendered:
                changed.append(name)
    extra = {path.name for path in export.glob("*.md")} - names
    return {"files": len(names), "selects": selects, "different": sorted(extra.union(changed))}


def measure(root: Path) -> dict:
    """提示长度按当前源码和目标索引估算，排除机器本地挂起账本。"""
    triggers = trigger_digest.render_root(root)
    brief = mode._brief_summary(root)
    text = triggers.get("text", "")
    counts = {}
    for name in ("plan", "build"):
        counts[name] = {
            "fixed": len(mode.render_context(name)),
            "regular": len(mode.render_context(name, triggers=text)),
            "first": len(mode.render_context(name, brief=brief, triggers=text)),
        }
    return {"exports": compare_exports(root), "context_chars": counts,
            "triggers": triggers["detail"], "brief_available": bool(brief)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True, help="已有 docs.db 和 export 的仓库")
    args = parser.parse_args()
    try:
        result = measure(args.target.resolve())
    except (OSError, ValueError, sqlite3.Error) as exc:
        print("回放失败，请检查文档库和导出目录：%s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["exports"]["different"]))


if __name__ == "__main__":
    sys.exit(main())
