"""安装自检：确认 hook 真的接上了，而不是只拷了文件。

用法：
  python agent/hook/doctor.py
  python agent/hook/doctor.py --last 10
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import _common as C
import proc_guard


def _line(label: str, value: str) -> None:
    print("%-12s %s" % (label, value))


def agents_issues(root: Path) -> list:
    """检查 AGENTS.md 的形态（行数/占位符/禁用章节）。"""
    path = Path(root) / "AGENTS.md"
    if not path.exists():
        return ["未找到 AGENTS.md"]
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    issues = []
    if len(lines) > 100:
        issues.append("超过 100 行：%d 行" % len(lines))
    placeholders = sorted(set(re.findall(r"\{\{[^}]+\}\}", text)))
    if placeholders:
        issues.append("残留占位符：%s" % ", ".join(placeholders))
    bad_heads = [ln.strip() for ln in lines
                 if re.match(r"^##\s+", ln) and re.search(r"(状态|进度|概览)", ln)]
    if bad_heads:
        issues.append("含状态/进度/概览章节：%s" % "；".join(bad_heads))
    return issues


def audit_stats(sd: Path) -> int:
    path = Path(sd) / C.AUDIT_NAME
    if not path.exists():
        print("还没有审计记录")
        return 0
    decisions = defaultdict(int)
    rules = defaultdict(int)
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        total += 1
        d = rec.get("decision") or "unknown"
        decisions[d] += 1
        if d in ("deny", "error"):
            rules[rec.get("rule") or "(无规则名)"] += 1
    print("审计统计：%d 条" % total)
    print("  放行 %d / 拒绝 %d / 异常 %d" % (
        decisions.get("allow", 0), decisions.get("deny", 0), decisions.get("error", 0)))
    if rules:
        print("按规则：")
        for rule, n in sorted(rules.items(), key=lambda kv: (-kv[1], kv[0])):
            print("  %-24s %d" % (rule, n))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="agent-kit doctor", allow_abbrev=False)
    p.add_argument("--last", type=int, default=5, help="显示最近几条审计")
    p.add_argument("--window", type=int, default=10,
                   help="审计新鲜度窗口（分钟），超过即判定 hook 未接线")
    p.add_argument("--stats", action="store_true",
                   help="只输出审计统计（放行/拒绝/按规则计数）")
    args = p.parse_args()

    if args.stats:
        return audit_stats(C.state_dir(create=False))

    ok = True

    _line("python", "%s (%d.%d)" % (sys.executable or "?", sys.version_info.major,
                                    sys.version_info.minor))
    if sys.version_info < (3, 9):
        _line("错误", "需要 Python 3.9+")
        ok = False

    root = C.repo_root()
    _line("repo", str(root))

    if (root / "AGENTS.md").exists():
        issues = agents_issues(root)
        _line("AGENTS.md", "通过" if not issues else "不通过：%s" % "；".join(issues))
        if issues:
            ok = False
    else:
        _line("AGENTS.md", "未找到（跳过形态检查）")

    sd = C.state_dir(create=False)
    _line("state", str(sd) if sd.exists() else "%s（尚未创建）" % sd)

    cfg = C.load_config()
    _line("config", json.dumps({k: cfg.get(k) for k in
                                ("mode_ttl_min", "allow_network", "protected_paths",
                                 "proc_nopid_stale_hours", "proc_retention_days")},
                               ensure_ascii=False))

    manual = C.load_mode(C.MANUAL_SESSION)
    slots = C.list_modes()
    ttl = float(cfg.get("mode_ttl_min") or 0)
    if not manual and not slots:
        _line("mode", "无状态（按 plan 处理）")
    else:
        if manual:
            age = int(time.time() - float(manual.get("ts") or 0))
            if ttl <= 0:
                state_txt = "不限时（下一条用户消息重判）"
            else:
                state_txt = ("已超过 %d 分钟上限" % int(ttl) if age > ttl * 60
                             else "在 %d 分钟上限内" % int(ttl))
            _line("mode", "manual=%s，设置于 %d 秒前，%s" % (
                manual.get("mode"), age, state_txt))
        else:
            _line("mode", "会话槽 %d 个 / 上限 %d（manual 无）" % (
                len(slots), C.MODE_MAX_SLOTS))
        for st in slots[:5]:
            age = int(time.time() - float(st.get("ts") or 0))
            _line("会话", "%s %s，%d 秒前" % (
                str(st.get("session_id") or "")[:16], st.get("mode"), age))
        if len(slots) > 5:
            _line("", "其余 %d 个会话槽略" % (len(slots) - 5))
        if (C.state_dir(create=False) / C.MODE_NAME).exists():
            _line("提示", "发现旧状态 mode.json，已忽略；mode.py reset 可清理")

    items = proc_guard.pending(save=False)
    running = [i for i in items if i.get("alive") is True]
    confirm = [i for i in items if i.get("alive") is None and not i.get("stale")]
    stale = [i for i in items if i.get("stale")]
    _line("进程", "%d 运行中 / %d 待确认 / %d 过期无 pid（已忽略）" % (
        len(running), len(confirm), len(stale)))
    if confirm:
        _line("提示", "%d 个无 pid 登记待人工确认；先 py -3 agent/hook/proc_guard.py check --read-only 核对，确认无用后在人工终端执行 py -3 agent/hook/proc_guard.py clear --stale（或 clear）清理（--strict 计入残留）" % len(confirm))
    if stale:
        _line("提示", "%d 个过期无 pid 登记已忽略；人工终端执行 py -3 agent/hook/proc_guard.py clear --stale 清理（下次登记长时进程时也会自动清理）" % len(stale))

    audit_path = sd / C.AUDIT_NAME
    if audit_path.exists():
        lines = [ln for ln in audit_path.read_text(encoding="utf-8", errors="replace")
                 .strip().splitlines() if ln.strip()]
        _line("审计", "%d 条" % len(lines))
        for line in lines[-args.last:]:
            print("  " + line)
        newest = None
        newest_host = None
        for line in lines:
            try:
                rec = json.loads(line)
                ts = datetime.strptime(rec.get("ts", ""), "%Y-%m-%dT%H:%M:%S")
            except Exception:
                continue
            if newest is None or ts > newest:
                newest = ts
            if rec.get("host") and (newest_host is None or ts > newest_host):
                newest_host = ts
        if newest is None:
            _line("提示", "审计里没有可解析的时间戳")
        elif newest_host is None:
            _line("最近判定", "%.1f 分钟前，但全部来自手工调用" % (
                (datetime.now() - newest).total_seconds() / 60))
            _line("提示", "没有宿主调用记录：Hook 很可能没启用，")
            _line("", "去 设置 > Hooks 确认项目 Hook 已启用、目录已信任")
            ok = False
        else:
            age_min = (datetime.now() - newest_host).total_seconds() / 60
            fresh = age_min <= args.window
            _line("最近判定", "%.1f 分钟前（窗口 %d 分钟）" % (age_min, args.window))
            if not fresh:
                _line("提示", "窗口内没有宿主调用：Hook 可能被停用，")
                _line("", "去 设置 > Hooks 确认开关状态")
                ok = False
    else:
        _line("审计", "还没有记录")
        _line("提示", "Hook 可能没接上：发一次工具调用后再跑一遍本命令")
        ok = False

    print("\n判定：%s" % ("通过" if ok else "未通过，先按上面的提示排查"))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
