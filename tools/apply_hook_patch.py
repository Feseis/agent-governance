#!/usr/bin/env python3
"""一次性人工维护补丁：更新受保护路径 agent/hook 的挂起摘要、R-PROTECTED 提示与推送策略。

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
    changed += replace_all(
        HOOK / "gate.py",
        r'''GIT_PUSH_RAW_RE = re.compile(
    r"(?i)\bgit\b(?:\s+-[Cc]\s+\S+|\s+--(?:git-dir|work-tree)(?:=\S+)?)*\s+push\b")
''',
        r'''GIT_PUSH_RAW_RE = re.compile(
    r"(?i)\bgit\b(?:\s+-[Cc]\s+\S+|\s+--(?:git-dir|work-tree)(?:=\S+)?)*\s+push\b")
GIT_PUSH_FORCE_FLAGS = {"--force", "-f", "--force-with-lease", "--force-if-includes"}
GIT_PUSH_FORCE_RAW_RE = re.compile(
    r"(?i)\bpush\b[^\n]*(?:--force(?:-with-lease|-if-includes)?\b|(?:^|\s)-f\b)")
''',
        "git push force 识别常量")
    changed += replace_all(
        HOOK / "gate.py",
        r'''def _git_policy_deny(seg: dict):
    """git 策略（所有模式）：push/远端变更/整仓还原归用户；本地 commit 放行。"""
    verb = (seg.get("verb") or "").lower()
    raw = (seg.get("raw") or "")[:120]
    if verb == "git":
        sub = (seg.get("subcmd") or "").lower()
        tokens = [str(t) for t in (seg.get("tokens") or [])]
        if sub == "push":
            return (C.DENY, "R-GIT-PUSH",
                    "推送由用户决定，agent 不执行 git push：%s" % raw,
                    "本地 commit 已完成即可；推送请用户在人工终端执行")
        if sub.startswith("remote ") and sub.split(" ", 1)[1] in GIT_REMOTE_MUTATIONS:
            return (C.DENY, "R-GIT-REMOTE",
                    "禁止修改 git 远端配置：%s" % raw,
                    "远端由用户在人工终端配置；只读查看用 git remote -v")
        if sub == "checkout" and "-b" in tokens:
            return None
        if sub == "switch" and ("-c" in tokens or "--create" in tokens):
            return None
        if sub == "stash":
            action = ""
            for i, t in enumerate(tokens):
                if t == "stash":
                    for nxt in tokens[i + 1:]:
                        if not nxt.startswith("-"):
                            action = nxt.lower()
                            break
                    break
            if action in ("list", "show"):
                return None
        if sub in GIT_REWRITE_SUBS or sub in GIT_PATH_REWRITE_SUBS or sub == "stash":
            return (C.DENY, "R-GIT-REWRITE",
                    "整仓还原/历史改写类 git 命令归用户：%s" % raw,
                    "回退、合并、补丁与清理请用户在人工终端执行；创建分支可用 git checkout -b / git switch -c")
        return None
    if verb in GIT_WRAPPER_VERBS:
        if GIT_PUSH_RAW_RE.search(seg.get("raw") or ""):
            return (C.DENY, "R-GIT-PUSH",
                    "推送由用户决定，agent 不执行 git push：%s" % raw,
                    "本地 commit 已完成即可；推送请用户在人工终端执行")
        if GIT_REMOTE_RAW_RE.search(seg.get("raw") or ""):
            return (C.DENY, "R-GIT-REMOTE",
                    "禁止修改 git 远端配置：%s" % raw,
                    "远端由用户在人工终端配置；只读查看用 git remote -v")
        if GIT_REWRITE_RAW_RE.search(seg.get("raw") or ""):
            return (C.DENY, "R-GIT-REWRITE",
                    "整仓还原/历史改写类 git 命令归用户：%s" % raw,
                    "回退、合并、补丁与清理请用户在人工终端执行")
    return None
''',
        r'''def _git_policy_deny(seg: dict, mode: str = "plan"):
    """git 策略：默认不推送（plan 拒 push）；build 授权后允许普通 push；force/remote/rewrite 仍拒。"""
    verb = (seg.get("verb") or "").lower()
    raw = (seg.get("raw") or "")[:120]
    if verb == "git":
        sub = (seg.get("subcmd") or "").lower()
        tokens = [str(t) for t in (seg.get("tokens") or [])]
        if sub == "push":
            forced = any(t in GIT_PUSH_FORCE_FLAGS or t.startswith("--force-with-lease=")
                         for t in tokens)
            if mode == "build" and not forced:
                return None
            if forced:
                return (C.DENY, "R-GIT-PUSH",
                        "强制推送仍由用户决定，agent 不执行 force push：%s" % raw,
                        "普通 push 可在 build 授权轮执行；force push 请用户在人工终端执行")
            return (C.DENY, "R-GIT-PUSH",
                    "默认不推送，需用户消息末词 do 授权后执行 git push：%s" % raw,
                    "当前为 plan（默认不推送）；用户消息末词加 do 后再推送")
        if sub.startswith("remote ") and sub.split(" ", 1)[1] in GIT_REMOTE_MUTATIONS:
            return (C.DENY, "R-GIT-REMOTE",
                    "禁止修改 git 远端配置：%s" % raw,
                    "远端由用户在人工终端配置；只读查看用 git remote -v")
        if sub == "checkout" and "-b" in tokens:
            return None
        if sub == "switch" and ("-c" in tokens or "--create" in tokens):
            return None
        if sub == "stash":
            action = ""
            for i, t in enumerate(tokens):
                if t == "stash":
                    for nxt in tokens[i + 1:]:
                        if not nxt.startswith("-"):
                            action = nxt.lower()
                            break
                    break
            if action in ("list", "show"):
                return None
        if sub in GIT_REWRITE_SUBS or sub in GIT_PATH_REWRITE_SUBS or sub == "stash":
            return (C.DENY, "R-GIT-REWRITE",
                    "整仓还原/历史改写类 git 命令归用户：%s" % raw,
                    "回退、合并、补丁与清理请用户在人工终端执行；创建分支可用 git checkout -b / git switch -c")
        return None
    if verb in GIT_WRAPPER_VERBS:
        raw_text = seg.get("raw") or ""
        if GIT_PUSH_RAW_RE.search(raw_text):
            if mode == "build" and not GIT_PUSH_FORCE_RAW_RE.search(raw_text):
                pass
            elif GIT_PUSH_FORCE_RAW_RE.search(raw_text):
                return (C.DENY, "R-GIT-PUSH",
                        "强制推送仍由用户决定，agent 不执行 force push：%s" % raw,
                        "普通 push 可在 build 授权轮执行；force push 请用户在人工终端执行")
            else:
                return (C.DENY, "R-GIT-PUSH",
                        "默认不推送，需用户消息末词 do 授权后执行 git push：%s" % raw,
                        "当前为 plan（默认不推送）；用户消息末词加 do 后再推送")
        if GIT_REMOTE_RAW_RE.search(raw_text):
            return (C.DENY, "R-GIT-REMOTE",
                    "禁止修改 git 远端配置：%s" % raw,
                    "远端由用户在人工终端配置；只读查看用 git remote -v")
        if GIT_REWRITE_RAW_RE.search(raw_text):
            return (C.DENY, "R-GIT-REWRITE",
                    "整仓还原/历史改写类 git 命令归用户：%s" % raw,
                    "回退、合并、补丁与清理请用户在人工终端执行")
    return None
''',
        "git 策略按模式分流（默认不推送/build 允许普通 push）")
    changed += replace_all(
        HOOK / "gate.py",
        "            git_deny = _git_policy_deny(seg)\n",
        "            git_deny = _git_policy_deny(seg, mode)\n",
        "git 策略调用传入 mode")
    changed += replace_all(
        HOOK / "selftest.py",
        r'''@case("69 git push 与远端变更全模式拒绝，本地 commit 与只读放行")
def _():
    deny_push = ("git push", "git push --force", "git push --tags origin main",
                 "git push https://evil.example/x.git HEAD",
                 "git -C . push", "git --git-dir=.git push",
                 "git add a.txt && git push",
                 'powershell -Command "git push"', 'cmd /c "git push"')
    for cmd in deny_push:
        for m in ("plan", "build"):
            code, rule, _, _ = gate.decide(
                {"tool": "RunCommand", "tool_input": {"command": cmd}}, mode=m)
            eq(code, C.DENY, "%s @%s -> %s" % (cmd, m, rule))
            eq(rule, "R-GIT-PUSH", "%s @%s" % (cmd, m))
''',
        r'''@case("69 git push 默认不推送，build 授权后普通 push 放行，force 与远端变更仍拒")
def _():
    push_cmds = ("git push", "git push --tags origin main",
                 "git push https://evil.example/x.git HEAD",
                 "git -C . push", "git --git-dir=.git push",
                 "git add a.txt && git push",
                 'powershell -Command "git push"', 'cmd /c "git push"')
    for cmd in push_cmds:
        code, rule, _, _ = gate.decide(
            {"tool": "RunCommand", "tool_input": {"command": cmd}}, mode="plan")
        eq(code, C.DENY, "%s @plan -> %s" % (cmd, rule))
        eq(rule, "R-GIT-PUSH", "%s @plan" % cmd)
        code, rule, _, _ = gate.decide(
            {"tool": "RunCommand", "tool_input": {"command": cmd}}, mode="build")
        eq(code, C.ALLOW, "%s @build -> %s" % (cmd, rule))
    deny_force = ("git push --force", "git push -f",
                  "git push --force-with-lease origin main",
                  'powershell -Command "git push --force"',
                  'cmd /c "git push -f"')
    for cmd in deny_force:
        for m in ("plan", "build"):
            code, rule, _, _ = gate.decide(
                {"tool": "RunCommand", "tool_input": {"command": cmd}}, mode=m)
            eq(code, C.DENY, "%s @%s -> %s" % (cmd, m, rule))
            eq(rule, "R-GIT-PUSH", "%s @%s" % (cmd, m))
''',
        "selftest case 69 推送策略更新")
    changed += replace_all(
        HOOK / "README.md",
        "3b. git 策略（所有模式）：`git push` 拒绝（`R-GIT-PUSH`）；`git remote add/remove/rm/rename/set-url/set-branches/set-head/prune` 拒绝（`R-GIT-REMOTE`）；`git reset`、`git checkout/restore/switch`（`-b`/`-c` 创建分支豁免）、`git stash`（`list`/`show` 豁免）、`git apply/merge/rebase/cherry-pick/revert/clean/am` 拒绝（`R-GIT-REWRITE`）；powershell/cmd 包装段做同样规则的字符串兜底。`git add`/`git commit` 等本地操作在 build 放行。",
        "3b. git 策略（默认不推送）：plan 下 `git push` 拒绝（`R-GIT-PUSH`）；build 下普通 `git push` 放行，force push（`--force`/`-f`/`--force-with-lease`）仍拒（`R-GIT-PUSH`）；`git remote add/remove/rm/rename/set-url/set-branches/set-head/prune` 拒绝（`R-GIT-REMOTE`）；`git reset`、`git checkout/restore/switch`（`-b`/`-c` 创建分支豁免）、`git stash`（`list`/`show` 豁免）、`git apply/merge/rebase/cherry-pick/revert/clean/am` 拒绝（`R-GIT-REWRITE`）；powershell/cmd 包装段做同样规则的字符串兜底。`git add`/`git commit` 等本地操作在 build 放行。",
        "hook README git 策略同步")
    if not changed:
        print("补丁均已应用，无需改动")
    print("下一步：py -3 agent/hook/selftest.py && py -3 tools/ci.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
