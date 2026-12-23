"""进程生命周期：记录启动的进程，收尾时报告残留。

状态机：
  running（运行中）→ exited（pid 确认退出）| stale（无 pid 且超过 TTL，默认忽略）
  无 pid 且未超 TTL：待人工确认（needs_confirm），默认只提示不拦；--strict 计入残留
  坏记录 / 缺 ts：fail-closed 归待确认，不冒充已退出

用法：
  python agent/hook/proc_guard.py record --cmd "gradlew lwjgl3:run" [--pid 1234]
  python agent/hook/proc_guard.py check      # 列出仍未结束的进程
  python agent/hook/proc_guard.py check --read-only  # 只检查，不写状态文件
  python agent/hook/proc_guard.py check --strict [--ignore-stale]
  python agent/hook/proc_guard.py clear [--stale | --exited]  # 无参=全部清空（含运行中）
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import datetime

import _common as C

LONG_RUNNING = [
    r"\bgradlew?(\.bat)?\s+.*\b(run|bootrun|serve)\b",
    r"\bpython[0-9.]*\s+-m\s+http\.server\b",
    r"\b(npm|pnpm|yarn)\s+(run\s+)?(dev|start|serve)\b",
    r"\b(node|java|uvicorn|gunicorn|flask|django)\b.*\b(run|serve|start)\b",
    r"\bdocker\s+(run|compose\s+up)\b",
    r"\bssh\s+.*-n\b",
]
DEFAULT_STALE_HOURS = 2
DEFAULT_RETENTION_DAYS = 30


def _cfg() -> dict:
    return C.load_config()


def _stale_hours() -> float:
    try:
        return float(_cfg().get("proc_nopid_stale_hours") or DEFAULT_STALE_HOURS)
    except Exception:
        return float(DEFAULT_STALE_HOURS)


def _retention_days() -> float:
    try:
        return float(_cfg().get("proc_retention_days") or DEFAULT_RETENTION_DAYS)
    except Exception:
        return float(DEFAULT_RETENTION_DAYS)


def _procs_path():
    return C.state_dir(create=False) / C.PROCS_NAME


def _parse_ts(ts) -> float:
    """把记录的 ISO 时间转成 epoch；缺失/非法返回 0（调用方按待确认处理）。"""
    try:
        return datetime.strptime(str(ts), "%Y-%m-%dT%H:%M:%S").timestamp()
    except Exception:
        return 0.0


def _age_hours(ts) -> float:
    epoch = _parse_ts(ts)
    if epoch <= 0:
        return -1.0
    return max(0.0, (time.time() - epoch) / 3600.0)


def _load():
    """读取登记；文件不存在返回 []，内容损坏返回 None（fail-closed）。"""
    path = _procs_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    return [x for x in data if isinstance(x, dict)]


def _prune(items: list) -> list:
    days = _retention_days()
    keep = []
    for it in items:
        st = it.get("status")
        if st in ("exited", "stale"):
            age = _age_hours(it.get("ts"))
            if age >= 0 and age > days * 24:
                continue
        keep.append(it)
    return keep


def _save(items: list) -> None:
    C.save_json(C.state_dir() / C.PROCS_NAME, _prune(items))


def _alive(pid: int):
    """仅有明确退出证据时返回 False，权限不足和探测错误留待确认。"""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    try:
        if os.name == "nt":
            probe = subprocess.run(
                ["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"],
                capture_output=True, text=True, errors="replace", timeout=10)
            if probe.returncode or not probe.stdout.strip():
                return None
            return any(len(row) > 1 and row[1] == str(pid)
                       for row in csv.reader(probe.stdout.splitlines()))
        try:
            os.kill(pid, 0)
            return True
        except PermissionError:
            return True
        except ProcessLookupError:
            return False
    except (OSError, subprocess.SubprocessError, csv.Error):
        return None


def is_long_running(cmd: str) -> bool:
    return C.matches_any(cmd, LONG_RUNNING)


def record(cmd: str, pid: int = 0) -> dict:
    items = _load()
    if items is None:
        # 坏文件不静默覆盖：先改名保留，再重建
        try:
            bad = _procs_path()
            bad.replace(bad.with_name(bad.name + ".corrupt-%d" % int(time.time())))
        except OSError:
            pass
        items = []
    # 登记新进程时顺手清理已过期/已标 stale 的无 pid 历史记录（待确认记录不自动清）
    threshold = _stale_hours()
    kept = []
    for it in items:
        st = it.get("status")
        if st == "stale":
            continue
        try:
            ipid = int(it.get("pid") or 0)
        except Exception:
            ipid = 0
        if (st == "running" and ipid == 0
                and _age_hours(it.get("ts")) > threshold):
            continue
        kept.append(it)
    items = kept
    item = {"cmd": cmd, "pid": int(pid or 0),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "status": "running"}
    items.append(item)
    _save(items)
    return item


def pending(save: bool = True, stale_hours: float = None) -> list:
    """列出未结束登记。

    - pid>0：探活，死了置 exited；
    - pid=0：超 TTL 标 stale（save 时状态置 stale，不再当运行中）；
      未超 TTL 或缺/坏 ts 标 needs_confirm（fail-closed 待确认）；
    - 文件损坏：返回一条 corrupt 待确认记录，不谎报为空。
    """
    items = _load()
    if items is None:
        return [{"cmd": "procs.json 无法解析", "pid": 0, "ts": "",
                 "status": "unknown", "alive": None, "needs_confirm": True,
                 "corrupt": True}]
    threshold = _stale_hours() if stale_hours is None else float(stale_hours)
    out = []
    for it in items:
        if it.get("status") != "running":
            continue
        try:
            pid = int(it.get("pid") or 0)
        except Exception:
            pid = 0
        if pid > 0:
            alive = _alive(pid)
            it["alive"] = alive
            if alive is False:
                it["status"] = "exited"
            if alive is None:
                it["needs_confirm"] = True
            else:
                it.pop("needs_confirm", None)
            out.append(it)
            continue
        it["alive"] = None
        age = _age_hours(it.get("ts"))
        if age < 0:
            it["needs_confirm"] = True        # 缺 ts/坏 ts：无法证明过期
        elif age > threshold:
            it["stale"] = True
            if save:
                it["status"] = "stale"
        else:
            it["needs_confirm"] = True
        out.append(it)
    if save:
        _save(items)
    return out


def clear_scope(stale: bool = False, exited: bool = False) -> int:
    """清理登记：无参数清全部（含运行中）；--stale/--exited 只清对应状态。"""
    items = _load()
    if items is None:
        items = []
    if not stale and not exited:
        removed = len(items)
        _save([])
        return removed
    threshold = _stale_hours()
    keep, removed = [], 0
    for it in items:
        st = it.get("status")
        try:
            pid = int(it.get("pid") or 0)
        except Exception:
            pid = 0
        is_stale = st == "stale" or (
            st == "running" and pid == 0 and _age_hours(it.get("ts")) > threshold)
        is_exited = st == "exited"
        if (stale and is_stale) or (exited and is_exited):
            removed += 1
            continue
        keep.append(it)
    _save(keep)
    return removed


def _pid_from_event(event: dict) -> int:
    sources = [C.tool_input(event), event or {}]
    for src in sources:
        if not isinstance(src, dict):
            continue
        for k in ("pid", "process_id", "processId"):
            try:
                return int(src.get(k))
            except Exception:
                continue
    return 0


def check(event: dict) -> tuple:
    """hook 入口：只记录，不拒绝。"""
    cmd = C.extract_command(event)
    if cmd and is_long_running(cmd):
        record(cmd, _pid_from_event(event))
        return (C.ALLOW, "R-PROC-RECORD", "已登记长时进程，任务结束前需关闭", "")
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="process lifecycle guard",
                                allow_abbrev=False)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("record", allow_abbrev=False)
    r.add_argument("--cmd", dest="record_cmd", required=True)
    r.add_argument("--pid", type=int, default=0)

    c = sub.add_parser("check", allow_abbrev=False)
    c.add_argument("--strict", action="store_true",
                   help="待确认与 stale 都计入残留（返回拒绝）")
    c.add_argument("--read-only", action="store_true",
                   help="只检查，不写 procs.json（plan 模式下唯一放行形式）")
    c.add_argument("--ignore-stale", dest="ignore_stale", action="store_true",
                   help="即使 --strict 也忽略 stale 登记")

    cl = sub.add_parser("clear", allow_abbrev=False)
    cl.add_argument("--stale", action="store_true", help="只清过期无 pid 登记")
    cl.add_argument("--exited", action="store_true", help="只清已确认退出的登记")
    return p


def main() -> int:
    args = build_parser().parse_args()
    if args.cmd == "record":
        print(json.dumps(record(args.record_cmd, args.pid), ensure_ascii=False))
        return C.ALLOW
    if args.cmd == "clear":
        removed = clear_scope(stale=bool(args.stale), exited=bool(args.exited))
        print("cleared %d" % removed)
        return C.ALLOW
    items = pending(save=not args.read_only)
    print(json.dumps(items, ensure_ascii=False, indent=2))
    running = [i for i in items if i.get("alive") is True]
    unknown = [i for i in items if i.get("alive") is None and not i.get("stale")]
    stale = [i for i in items if i.get("stale")]
    if running:
        print("[agent-hook] 仍有 %d 个进程在运行，任务结束前需关闭" % len(running),
              file=sys.stderr)
        return C.DENY
    if args.strict:
        residual = []
        if unknown:
            residual.append("%d 个进程登记待人工确认" % len(unknown))
        if stale and not args.ignore_stale:
            residual.append("%d 个过期无 pid 登记（stale）" % len(stale))
        if residual:
            print("[agent-hook] strict 计入残留：" + "；".join(residual),
                  file=sys.stderr)
            return C.DENY
        return C.ALLOW
    if unknown:
        print("[agent-hook] %d 个进程登记待人工确认（--strict 计入残留）" % len(unknown),
              file=sys.stderr)
    return C.ALLOW


if __name__ == "__main__":
    sys.exit(main())
