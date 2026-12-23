#!/usr/bin/env python3
"""一次性人工维护补丁：更新受保护路径 agent/hook 的挂起摘要与 R-PROTECTED 提示。

用法（须由用户在人工终端执行，agent 不直接写 agent/hook）：
  py -3 tools/apply_hook_patch.py
应用后验证：
  py -3 agent/hook/selftest.py
  py -3 tools/ci.py
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "agent" / "hook"


def replace_all(path: Path, old: str, new: str, label: str) -> bool:
    text = path.read_text(encoding="utf-8")
    if new in text:
        print("已应用：%s" % label)
        return False
    if old not in text:
        raise SystemExit("未找到预期片段：%s（%s）" % (label, path))
    count = text.count(old)
    updated = text.replace(old, new)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(updated)
    print("已更新：%s（%d 处）" % (label, count))
    return True


def main() -> int:
    changed = 0
    changed += replace_all(
        HOOK / "pending.py",
        '    compact = ["%s[%s]" % (i["id"], i["kind"]) for i in items]\n',
        '    def compact_label(item):\n'
        '        label = "%s[%s]" % (item["id"], item["kind"])\n'
        '        if item.get("target"):\n'
        '            target = item["target"]\n'
        '            if len(target) > 24:\n'
        '                target = target[:23] + "…"\n'
        '            label += "→" + target\n'
        '        return label\n'
        '\n'
        '    compact = [compact_label(i) for i in items]\n',
        "pending.summary 压缩保留 target")
    changed += replace_all(
        HOOK / "gate.py",
        '"受保护路径对 agent 只读，仅放行查看与诊断命令"',
        '"受保护路径对 agent 只读：请在人工终端执行或出补丁交用户应用；普通文件写入需用户消息末词加 do 授权"',
        "R-PROTECTED 提示附人工终端指引与末词授权提醒")
    changed += replace_all(
        HOOK / "selftest.py",
        '    for cmd, want in deny:\n'
        '        code, rule, _, _ = gate.decide(\n'
        '            {"tool": "RunCommand", "tool_input": {"command": cmd}}, mode="build")\n'
        '        eq(code, C.DENY, "%s -> %s" % (cmd, rule))\n'
        '        eq(rule, want, cmd)\n',
        '    for cmd, want in deny:\n'
        '        code, rule, _, hint = gate.decide(\n'
        '            {"tool": "RunCommand", "tool_input": {"command": cmd}}, mode="build")\n'
        '        eq(code, C.DENY, "%s -> %s" % (cmd, rule))\n'
        '        eq(rule, want, cmd)\n'
        '        if want == "R-PROTECTED" and ("人工终端" not in hint or "do" not in hint):\n'
        '            raise AssertionError("R-PROTECTED 提示应含下一步指引与末词授权提醒：%s" % hint)\n',
        "selftest 拒绝循环提示断言")
    changed += replace_all(
        HOOK / "selftest.py",
        '    pending.add_item("todo", "后续补齐排序规则", target="tile-art")\n'
        '    for m in ("plan", "build"):\n',
        '    pending.add_item("todo", "后续补齐排序规则", target="tile-art")\n'
        '    compact = pending.summary(limit=1, max_chars=70)\n'
        '    if "→tile-art" not in compact:\n'
        '        raise AssertionError("挂起摘要压缩应保留 target：%s" % compact)\n'
        '    for m in ("plan", "build"):\n',
        "selftest case 71 压缩 target 断言")
    if not changed:
        print("补丁均已应用，无需改动")
    print("下一步：py -3 agent/hook/selftest.py && py -3 tools/ci.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
