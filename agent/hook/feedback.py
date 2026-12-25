"""自反馈事件流：本地静默记录使用数据，供只读聚合与导出分析。

事件写入由 `_common.feedback_write` 完成（判定热路径不 import 本模块），
文件位于 `<state_dir>/feedback/events-YYYY-MM-DD.jsonl`，只记哈希与脱敏摘要，
不记消息原文；默认开启，可在 `config.json` 用 `feedback_enabled: false` 关闭。

用法：
  python agent/hook/feedback.py summary [--since YYYY-MM-DD[THH:MM]]
  python agent/hook/feedback.py status
  python agent/hook/feedback.py export --out <文件> [--include-cmd]

summary/status 为只读；export 写文件，plan 下需 build 或人工终端执行。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import _common as C

SCHEMA_VERSION = 1


def event_files() -> list:
    base = C.state_dir(create=False) / C.FEEDBACK_DIR
    if not base.is_dir():
        return []
    return sorted(base.glob("events-*.jsonl"))


def load_events(since: str = "") -> list:
    out = []
    for path in event_files():
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if not isinstance(rec, dict):
                continue
            if since and str(rec.get("ts") or "") < since:
                continue
            out.append(rec)
    return out


def audit_calls() -> set:
    """当前 audit.jsonl 与 audit.1.jsonl 中出现过的调用标识（用于识别记录丢失）。"""
    calls = set()
    sd = C.state_dir(create=False)
    for name in ("audit.1.jsonl", C.AUDIT_NAME):
        path = sd / name
        if not path.is_file():
            continue
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                meta = rec.get("runtime") if isinstance(rec, dict) else None
                if isinstance(meta, dict) and meta.get("call"):
                    calls.add(meta["call"])
        except OSError:
            continue
    return calls


def diagnose(events: list) -> dict:
    """按四类原因归因：未触发、工具未覆盖、记录丢失、宿主异常。"""
    prompts = [e for e in events if e.get("kind") == "prompt"]
    policies = [e for e in events if e.get("kind") == "policy"]
    observes = [e for e in events if e.get("kind") == "observe"]
    errors = [e for e in events if e.get("kind") == "error"]
    out = {"untriggered": 0, "uncovered": [], "lost": 0, "host_errors": []}
    if prompts and not policies:
        out["untriggered"] = 1
    policy_calls = {e.get("call") for e in policies if e.get("call")}
    for obs in observes:
        if (obs.get("phase") == "PostToolUse" and obs.get("call")
                and obs.get("call") not in policy_calls):
            out["uncovered"].append({"tool": obs.get("tool"), "call": obs.get("call")})
    if policy_calls:
        known = audit_calls()
        out["lost"] = len([c for c in policy_calls if c not in known])
    out["host_errors"] = [{"ts": e.get("ts"), "kind": e.get("kind"),
                           "detail": e.get("detail")} for e in errors][-10:]
    return out


def aggregate(events: list) -> dict:
    by_kind = defaultdict(int)
    prompts_by_mode = defaultdict(int)
    prompts_by_rule = defaultdict(int)
    policy_by_decision = defaultdict(int)
    policy_by_rule = defaultdict(int)
    tools = defaultdict(int)
    calls_by_session = defaultdict(int)
    for e in events:
        kind = e.get("kind") or "unknown"
        by_kind[kind] += 1
        if kind == "prompt":
            prompts_by_mode[e.get("mode") or "unknown"] += 1
            prompts_by_rule[e.get("rule") or "unknown"] += 1
        elif kind == "policy":
            policy_by_decision[e.get("decision") or "unknown"] += 1
            if e.get("decision") in ("deny", "error"):
                policy_by_rule[e.get("rule") or "(无规则名)"] += 1
            if e.get("tool"):
                tools[e.get("tool")] += 1
            if e.get("session"):
                calls_by_session[e.get("session")] += 1
    counts = sorted(calls_by_session.values())
    dist = {"1": 0, "2-5": 0, "6-10": 0, "11-20": 0, "21+": 0}
    for n in counts:
        if n <= 1:
            dist["1"] += 1
        elif n <= 5:
            dist["2-5"] += 1
        elif n <= 10:
            dist["6-10"] += 1
        elif n <= 20:
            dist["11-20"] += 1
        else:
            dist["21+"] += 1
    return {
        "schema": SCHEMA_VERSION,
        "events": len(events),
        "by_kind": dict(by_kind),
        "prompts_by_mode": dict(prompts_by_mode),
        "prompts_by_rule": dict(prompts_by_rule),
        "policy_by_decision": dict(policy_by_decision),
        "denies_by_rule": dict(policy_by_rule),
        "tools": dict(tools),
        "calls_by_session": dict(sorted(calls_by_session.items())),
        "call_counts": {
            "sessions": len(counts),
            "calls": sum(counts),
            "avg": round(sum(counts) / len(counts), 1) if counts else 0,
            "max": counts[-1] if counts else 0,
            "distribution": dist,
        },
        "diagnosis": diagnose(events),
    }


def _since_arg(text: str):
    t = (text or "").strip().replace(" ", "T")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return time.strftime("%Y-%m-%dT%H:%M:%S", time.strptime(t, fmt))
        except ValueError:
            continue
    return None


def cmd_summary(args) -> int:
    since = ""
    if args.since:
        since = _since_arg(args.since)
        if not since:
            print("[feedback] --since 格式应为 YYYY-MM-DD 或 YYYY-MM-DDTHH:MM[:SS]", file=sys.stderr)
            return 2
    events = load_events(since)
    info = aggregate(events)
    print("自反馈摘要：%d 条事件%s" % (
        info["events"], ("（自 %s）" % since) if since else ""))
    print("  按类型：%s" % (json.dumps(info["by_kind"], ensure_ascii=False) if info["by_kind"] else "无"))
    if info["prompts_by_mode"]:
        print("  消息判定：%s" % json.dumps(info["prompts_by_mode"], ensure_ascii=False))
    if info["prompts_by_rule"]:
        print("  判定原因：%s" % json.dumps(info["prompts_by_rule"], ensure_ascii=False))
    if info["policy_by_decision"]:
        print("  工具判定：%s" % json.dumps(info["policy_by_decision"], ensure_ascii=False))
    if info["denies_by_rule"]:
        print("  拒绝规则：%s" % json.dumps(info["denies_by_rule"], ensure_ascii=False))
    if info["tools"]:
        print("  工具调用：%s" % json.dumps(info["tools"], ensure_ascii=False))
    cc = info.get("call_counts") or {}
    if cc.get("sessions"):
        print("  会话调用：%d 个会话 / %d 次调用，均值 %.1f，最大 %d；分布 %s" % (
            cc["sessions"], cc["calls"], cc["avg"], cc["max"],
            json.dumps(cc["distribution"], ensure_ascii=False)))
    diag = info["diagnosis"]
    print("  诊断：未触发=%d 工具未覆盖=%d 记录丢失=%d 宿主异常=%d" % (
        diag["untriggered"], len(diag["uncovered"]), diag["lost"], len(diag["host_errors"])))
    if diag["uncovered"]:
        print("    未覆盖：%s" % json.dumps(diag["uncovered"][-5:], ensure_ascii=False))
    if diag["host_errors"]:
        print("    宿主异常：%s" % json.dumps(diag["host_errors"][-3:], ensure_ascii=False))
    if diag["untriggered"]:
        print("    提示：有消息判定但无工具判定，检查宿主 /hooks 信任、hook 命令与脚本路径")
    if diag["lost"]:
        print("    提示：有工具判定但 audit 无对应调用，检查审计轮转/写入失败")
    return 0


def cmd_status(_args) -> int:
    cfg = C.load_config()
    base = C.state_dir(create=False) / C.FEEDBACK_DIR
    files = event_files()
    total = 0
    for path in files:
        try:
            total += path.stat().st_size
        except OSError:
            pass
    print("反馈记录：%s" % ("开启" if cfg.get("feedback_enabled") is not False else "关闭"))
    print("  目录：%s（%s）" % (base, "存在" if base.is_dir() else "尚未创建"))
    print("  文件：%d 个，共 %d 字节" % (len(files), total))
    print("  保留：%s 天 / %s MB；命令摘要：%s" % (
        cfg.get("feedback_retention_days"), cfg.get("feedback_max_mb"),
        "开启" if cfg.get("feedback_capture_cmd", True) else "关闭"))
    return 0


def cmd_export(args) -> int:
    if not args.out:
        print("[feedback] export 需要 --out <文件>", file=sys.stderr)
        return 2
    since = ""
    if args.since:
        since = _since_arg(args.since)
        if not since:
            print("[feedback] --since 格式应为 YYYY-MM-DD 或 YYYY-MM-DDTHH:MM[:SS]", file=sys.stderr)
            return 2
    events = load_events(since)
    payload = {
        "schema": SCHEMA_VERSION,
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "rules": C.rules_rev(),
        "summary": aggregate(events),
        "events": events if args.include_cmd else [
            {k: v for k, v in e.items() if k != "cmd_digest"} for e in events
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已导出 %d 条事件到 %s" % (len(events), out))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="agent-kit 自反馈事件流", allow_abbrev=False)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summary", help="只读聚合摘要与四类诊断")
    s.add_argument("--since", default="")
    s.set_defaults(func=cmd_summary)
    st = sub.add_parser("status", help="只读查看反馈记录状态")
    st.set_defaults(func=cmd_status)
    e = sub.add_parser("export", help="导出事件（默认不含命令摘要）")
    e.add_argument("--out", required=True)
    e.add_argument("--since", default="")
    e.add_argument("--include-cmd", dest="include_cmd", action="store_true")
    e.set_defaults(func=cmd_export)
    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
