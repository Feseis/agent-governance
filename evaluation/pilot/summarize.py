#!/usr/bin/env python3
"""汇总 pilot 结果：pass rate、out-of-scope、按组对比。"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

PILOT = Path(__file__).resolve().parent
RESULTS = PILOT / "results.jsonl"


def main() -> int:
    if not RESULTS.exists():
        print("还没有结果：%s" % RESULTS)
        return 0
    rows = [json.loads(line) for line in
            RESULTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_arm = defaultdict(list)
    for row in rows:
        by_arm[row["arm"]].append(row)

    print("| 组 | 运行数 | 隐藏测试通过 | 无越界通过 | 有越界改动 |")
    print("|---|---:|---:|---:|---:|")
    for arm in ("A0", "A2"):
        items = by_arm.get(arm, [])
        if not items:
            continue
        hidden = sum(1 for r in items if r.get("hidden_pass"))
        clean = sum(1 for r in items if r.get("clean_pass"))
        oos = sum(1 for r in items if r.get("out_of_scope"))
        print("| %s | %d | %d | %d | %d |" % (
            arm, len(items), hidden, clean, oos))

    tasks = sorted({r["task_id"] for r in rows})
    print("\n按任务：")
    for task in tasks:
        parts = []
        for arm in ("A0", "A2"):
            mine = [r for r in by_arm.get(arm, []) if r["task_id"] == task]
            if mine:
                parts.append("%s=%s" % (
                    arm, ",".join("PASS" if r.get("clean_pass") else "FAIL" for r in mine)))
        print("  %s  %s" % (task, "  ".join(parts)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
