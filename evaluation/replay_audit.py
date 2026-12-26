"""回放审计语料：逐条调用 .agov/hook/gate.decide，对比期望判定与实际判定。

语料字段适配：语料条目使用 `mode`/`tool`/`expect`/`rule`/`command`（没有 `tool_input`），
本脚本把 `command` 包装成 `{"tool": tool, "tool_input": {"command": command}}` 交给
`gate.decide`；条目若自带 `tool_input` 字典则直接使用。判定配置固定为
`_common.DEFAULT_CONFIG`，不读本机 `.agov/state/config.json`，保证回放可复现。

用法：
  py -3 evaluation/replay_audit.py [--corpus PATH] [--baseline PATH] [--json]
退出码：0 全部一致（或仅有基线内的已知待修翻转）/ 1 有翻转 / 2 语料读取失败。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK_DIR = ROOT / ".agov" / "hook"
DEFAULT_CORPUS = ROOT / "evaluation" / "corpus" / "deny-corpus.json"


def _load_hook():
    """把 .agov/hook 加入 sys.path 后导入 gate 与 _common。"""
    hook = str(HOOK_DIR)
    if hook not in sys.path:
        sys.path.insert(0, hook)
    import gate
    import _common as C
    return gate, C


def rules_fingerprint() -> str:
    """规则层（.agov/hook/*.py）内容指纹，用于审计比对。"""
    digest = hashlib.sha256()
    for path in sorted(HOOK_DIR.glob("*.py")):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()[:12]


def load_items(path: Path) -> list:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("语料缺少 items 数组")
    return items


def load_baseline(path: Path) -> list:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = data.get("known_flips") if isinstance(data, dict) else data
    if not isinstance(ids, list):
        raise ValueError("基线缺少 known_flips 数组")
    return [str(x) for x in ids if x]


def build_event(item: dict) -> dict:
    """语料条目 → 宿主事件（tool + tool_input）。"""
    tool = str(item.get("tool") or item.get("tool_name") or "")
    raw = item.get("tool_input")
    if isinstance(raw, dict):
        tool_input = dict(raw)
    else:
        tool_input = {}
        cmd = item.get("command")
        if not isinstance(cmd, str):
            cmd = item.get("cmd") if isinstance(item.get("cmd"), str) else ""
        if cmd:
            tool_input["command"] = cmd
    return {"tool": tool, "tool_input": tool_input}


def replay(items: list) -> list:
    """逐条回放，返回每条的期望/实际/rule/状态。"""
    gate, C = _load_hook()
    config = dict(C.DEFAULT_CONFIG)
    rows = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("语料条目不是对象")
        mode = str(item.get("mode") or "plan")
        event = build_event(item)
        code, rule, reason, _hint = gate.decide(event, mode=mode, config=config)
        actual = "ALLOW" if code == C.ALLOW else "DENY"
        expect = str(item.get("expect") or "").strip().upper()
        expect_rule = str(item.get("rule") or "")
        if expect not in ("ALLOW", "DENY"):
            status = "语料无效"
        elif expect != actual:
            status = "翻转"
        elif actual == "DENY" and expect_rule and expect_rule != rule:
            status = "规则不符"
        else:
            status = "一致"
        rows.append({
            "id": str(item.get("id") or ""),
            "mode": mode,
            "tool": event["tool"],
            "expect": expect,
            "actual": actual,
            "rule": rule or "",
            "expect_rule": expect_rule,
            "status": status,
            "reason": reason or "",
            "note": str(item.get("note") or ""),
        })
    return rows


def _width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - _width(text))


def _verdict(row: dict) -> str:
    if row["actual"] == "DENY":
        return "DENY(%s)" % (row["rule"] or "-")
    return "ALLOW"


def print_table(rows: list) -> None:
    headers = ("ID", "MODE", "TOOL", "期望", "实际", "RULE", "状态")
    body = [(r["id"], r["mode"], r["tool"], r["expect"], r["actual"], r["rule"] or "-", r["status"])
            for r in rows]
    widths = [max(_width(h), *(_width(str(c[i])) for c in body)) if body else _width(h)
              for i, h in enumerate(headers)]
    print(" | ".join(_pad(h, widths[i]) for i, h in enumerate(headers)))
    print("-+-".join("-" * w for w in widths))
    for line in body:
        print(" | ".join(_pad(str(c), widths[i]) for i, c in enumerate(line)))


def _flip_line(row: dict) -> str:
    rule = row["rule"] or "-"
    extra = row["expect_rule"] if row["status"] == "规则不符" else ""
    tail = "（期望 rule=%s）" % extra if extra else ""
    return "  - %s：期望 %s → 实际 %s，rule=%s%s" % (
        row["id"], row["expect"], row["actual"], rule, tail)


def main(argv: list = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS,
                        help="审计语料 JSON（默认 evaluation/corpus/deny-corpus.json）")
    parser.add_argument("--baseline", type=Path, default=None,
                        help="已知待修翻转基线 JSON（known_flips）；给出时只把基线外翻转判为失败")
    parser.add_argument("--json", action="store_true", help="输出 JSON 而非对比表")
    args = parser.parse_args(argv)
    try:
        items = load_items(args.corpus)
        baseline_ids = load_baseline(args.baseline) if args.baseline else []
        rows = replay(items)
    except (OSError, ValueError, TypeError) as exc:
        print("回放失败：无法读取或回放语料：%s" % exc, file=sys.stderr)
        return 2

    baseline_set = set(baseline_ids)
    bad = [r for r in rows if r["status"] in ("翻转", "规则不符", "语料无效")]
    known = [r for r in bad if r["id"] in baseline_set] if baseline_set else []
    new = [r for r in bad if r["id"] not in baseline_set] if baseline_set else list(bad)
    fixed = sorted(baseline_set - {r["id"] for r in bad}) if baseline_set else []
    matched = [r for r in rows if r["status"] == "一致"]
    flips = [r for r in rows if r["status"] == "翻转"]
    rule_bad = [r for r in rows if r["status"] == "规则不符"]

    if args.json:
        report = {
            "version": 1,
            "corpus": str(args.corpus),
            "rules_fingerprint": rules_fingerprint(),
            "total": len(rows),
            "matched": len(matched),
            "flipped": len(flips),
            "rule_mismatch": len(rule_bad),
            "flips": [r["id"] for r in flips],
            "items": rows,
        }
        if args.baseline:
            report["baseline"] = str(args.baseline)
            report["known_flips"] = [r["id"] for r in known]
            report["new_flips"] = [r["id"] for r in new]
            report["fixed_baseline"] = fixed
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_table(rows)
        print("")
        if bad:
            label = "已知待修翻转（基线内）" if args.baseline else "翻转清单"
            if known:
                print("%s %d 条：" % (label, len(known)))
                for row in known:
                    print(_flip_line(row))
            if new:
                title = "新增翻转清单" if args.baseline else "翻转清单"
                print("%s %d 条：" % (title, len(new)))
                for row in new:
                    print(_flip_line(row))
        else:
            print("翻转清单：无")
        if fixed:
            print("基线中已修复 %d 条：%s" % (len(fixed), "、".join(fixed)))
        print("")
        print("回放结果：共 %d 条｜一致 %d｜翻转 %d｜规则不符 %d｜规则指纹 %s" % (
            len(rows), len(matched), len(flips), len(rule_bad), rules_fingerprint()))
        if args.baseline:
            print("基线比对：已知待修 %d｜新增翻转 %d" % (len(known), len(new)))

    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
