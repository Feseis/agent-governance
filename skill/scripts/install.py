#!/usr/bin/env python3
"""把 agent-kit 装进目标仓库。零依赖，可重复执行。

用法：
  python scripts/install.py --target <repo> [--dry-run]
  python scripts/install.py --target <repo> --force        # 覆盖已存在的 agent/ 文件
  python scripts/install.py --target <repo> --host none    # 只拷代码，不写 hook 配置
  python scripts/install.py --target <repo> --host codex   # 只写 .codex/hooks.json
  python scripts/install.py --target <repo> --only hook    # 只更新 agent/hook，不动 hooks.json/.gitignore/AGENTS.md
  python scripts/install.py --target <repo> --only hook,docs  # 只更新指定组件（hook/docs/knowledge）
  python scripts/install.py --target <repo> --append-agents  # 向已有 AGENTS.md 追加缺失章节
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402
import _installation as installation

HERE = Path(__file__).resolve().parents[1]
ASSETS = HERE / "assets"
SKILL_PLACEHOLDER = "<agent-kit-skill>"

# 宿主 → hook 配置文件（模板来自 assets/hooks/<host>.json）
HOST_FILES = installation.HOST_FILES
HOST_COMMAND_FIELDS = {
    "trae": ("command",),
    "codex": ("command", "commandWindows"),
    "workbuddy": ("command",),
}
LEGACY_HOOK_SCRIPTS = {
    "UserPromptSubmit": "agent/hook/mode.py set --stdin-json",
    "PreToolUse": "agent/hook/gate.py",
}


def workbuddy_v1_command(event: str) -> str:
    """上一版 WorkBuddy 模板命令：从 cwd 的 Git 根定位脚本（hook 子进程 cwd 非仓库根，已弃用）。"""
    script, tail = (("agent/hook/mode.py", " set --stdin-json")
                    if event == "UserPromptSubmit" else ("agent/hook/gate.py", ""))
    return (
        'root=$(git rev-parse --show-toplevel 2>/dev/null || pwd); '
        '[ -f "$root/%s" ] || exit 0; '
        'py=; for p in python3 python; do c=$(command -v "$p" 2>/dev/null); '
        'case "$c" in ""|*[Ww]indows[Aa]pps*) ;; *) py="$c"; break;; esac; done; '
        'if [ -n "$py" ]; then AGENT_KIT_HOST=1 AGENT_KIT_ADAPTER=workbuddy '
        '"$py" -X utf8 "$root/%s"%s; else AGENT_KIT_HOST=1 AGENT_KIT_ADAPTER=workbuddy '
        'py -3 -X utf8 "$root/%s"%s; fi'
    ) % (script, script, tail, script, tail)


LEGACY_HOOK_COMMANDS = {
    "trae": {
        event: {"$env:AGENT_KIT_HOST='1'; py -3 " + script}
        for event, script in LEGACY_HOOK_SCRIPTS.items()
    },
    "codex": {
        event: {"AGENT_KIT_HOST=1 py -3 " + script,
                "$env:AGENT_KIT_HOST='1'; py -3 " + script}
        for event, script in LEGACY_HOOK_SCRIPTS.items()
    },
    "workbuddy": {
        event: {"AGENT_KIT_HOST=1 AGENT_KIT_ADAPTER=workbuddy py -3 " + script,
                "AGENT_KIT_HOST=1 py -3 " + script,
                workbuddy_v1_command(event)}
        for event, script in LEGACY_HOOK_SCRIPTS.items()
    },
}
DEFAULT_HOSTS = "trae,codex,workbuddy"


def say(msg: str) -> None:
    print(msg)


def _changelog_date(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "未知"
    m = re.search(r"(?m)^##\s+(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else "未知"


def _selftest_baseline(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "未知"
    n = len(re.findall(r"(?m)^@case\(", text))
    return ("%d/%d" % (n, n)) if n else "未知"


def _snapshot_digest(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return "未提供（缺少 assets/SNAPSHOT.txt）"
    return "assets/SNAPSHOT.txt sha256=%s" % hashlib.sha256(data).hexdigest()[:12]


def relative_skill_dir(target: Path) -> str:
    """技能包相对目标仓库根的 POSIX 路径；跨盘/无法计算返回空串（保留占位）。"""
    try:
        rel = os.path.relpath(HERE, target)
    except ValueError:
        return ""
    if not rel or rel == ".":
        return ""
    return rel.replace("\\", "/")


def fill_skill_placeholder(text: str, target: Path) -> str:
    """把模板里的 <agent-kit-skill> 回填为相对本仓库的技能包路径（幂等，不写绝对路径）。"""
    rel = relative_skill_dir(target)
    if not rel:
        return text
    return text.replace(SKILL_PLACEHOLDER, rel)


def render_upstream(text: str, assets: Path) -> str:
    """填充接入说明模板：只取产物内稳定信息，不写本机绝对路径或当前时间。"""
    values = {
        "{{VERSION}}": _changelog_date(assets / "agent" / "CHANGELOG.md"),
        "{{SELFTEST}}": _selftest_baseline(assets / "agent" / "hook" / "selftest.py"),
        "{{SNAPSHOT}}": _snapshot_digest(assets / "SNAPSHOT.txt"),
    }
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def put_file(target, path, data, dry, publication=None):
    if publication is not None:
        publication.put(path.relative_to(target), data)
    elif not dry:
        installation.replace(path, data)


def ensure_upstream(target: Path, dry: bool, publication=None) -> tuple:
    """生成/刷新 agent/UPSTREAM.md（接入清单）；返回 (结果说明, 是否有变化)。"""
    src = ASSETS / "UPSTREAM.md.template"
    if not src.is_file():
        return "缺少模板 assets/UPSTREAM.md.template（请用重新打包的产物）", False
    text = render_upstream(src.read_text(encoding="utf-8"), ASSETS)
    text = fill_skill_placeholder(text, target)
    dst = target / "agent" / "UPSTREAM.md"
    old = dst.read_text(encoding="utf-8", errors="replace") if dst.is_file() else None
    if old == text:
        return "已存在，未改动", False
    put_file(target, dst, text.encode("utf-8"), dry, publication)
    return ("已生成" if old is None else "已刷新"), True


def copy_agent(target: Path, dry: bool, force: bool, only=None, publication=None) -> tuple:
    """only: 组件名列表（hook/docs/knowledge）；None 表示全量复制 agent/。"""
    src_root = ASSETS / "agent"
    dst = target / "agent"
    copied, skipped = [], []
    files = []
    if only:
        top_changelog = src_root / "CHANGELOG.md"
        if top_changelog.is_file():
            files.append(top_changelog)          # 组件升级也同步更新日志
        for name in only:
            comp = src_root / name
            if comp.is_dir():
                files.extend(sorted(p for p in comp.rglob("*") if p.is_file()))
    else:
        files = sorted(p for p in src_root.rglob("*") if p.is_file())
    for f in files:
        if "__pycache__" in f.parts or f.suffix.lower() == ".pyc":
            continue                         # 不把运行缓存复制进目标仓库
        rel = f.relative_to(src_root)
        out = dst / rel
        if out.exists() and not force:
            skipped.append(str(rel))
            continue
        copied.append(str(rel))
        put_file(target, out, f.read_bytes(), dry, publication)
    return copied, skipped


def merge_one_settings(path: Path, target: Path, host: str, ours: dict, dry: bool, publication=None) -> tuple:
    """把模板 hooks 合并进单个配置文件，返回 (状态说明, 是否写入)。"""
    external = host not in HOST_FILES
    if path.exists():
        try:
            cur = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return "目标 %s 不是合法 JSON，已跳过（请手动合并 assets/hooks/%s.json）" % (
                path.name, host), False
        if not isinstance(cur, dict):
            return "目标 %s 结构异常，已跳过" % path.name, False
        if host == "trae":
            cur.setdefault("version", 1)
        cur.setdefault("hooks", {})
        if not isinstance(cur["hooks"], dict) or any(
                not isinstance(cur["hooks"].get(event, []), list) for event in ours["hooks"]):
            return "目标 %s 事件结构异常，已跳过" % path.name, False
        changed = False
        for event, groups in ours["hooks"].items():
            bucket = cur["hooks"].setdefault(event, [])
            for group in groups:
                changed |= merge_host_hook(host, event, bucket, group)
        if not changed:
            return "已存在，未改动", False
        data = cur
    else:
        data = ours

    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if external:
        old = installation.content(path)
        if old is not None and not dry:
            backup = path.with_name(path.name + ".bak-" + installation.digest(old)[:12])
            if not backup.exists():
                installation.replace(backup, old)
        if not dry:
            installation.replace(path, encoded)
        return str(path), True
    put_file(target, path, encoded, dry, publication)
    return str(path), True


def merge_hooks(target: Path, dry: bool, host: str = "trae", publication=None) -> str:
    src = ASSETS / "hooks" / ("%s.json" % host)
    external = host not in HOST_FILES
    if not src.is_file():
        return "缺少模板 assets/hooks/%s.json（请用打包产物执行）" % host
    ours = json.loads(src.read_text(encoding="utf-8"))
    if external:
        paths = installation.workbuddy_settings_paths()
    else:
        paths = [target / HOST_FILES[host]]
    written, messages = [], []
    for path in paths:
        result, did_write = merge_one_settings(path, target, host, ours, dry, publication)
        if did_write:
            written.append(result)
        else:
            messages.append(result)
    if written:
        if len(written) == 1:
            return written[0]
        return "已写入：" + "、".join(written)
    if messages and all(msg == "已存在，未改动" for msg in messages):
        return "已存在，未改动"
    return "；".join(messages) if messages else "已存在，未改动"


def _strip_adapter(cmd: str) -> str:
    """去掉命令里的 AGENT_KIT_ADAPTER 声明，用于匹配旧版未声明 adapter 的分发命令。"""
    text = str(cmd or "")
    text = re.sub(r"AGENT_KIT_ADAPTER=\S+\s+", "", text)
    text = re.sub(r"\$env:AGENT_KIT_ADAPTER\s*=\s*'[^']*';\s*", "", text)
    return text


def merge_host_hook(host: str, event: str, bucket: list, group: dict) -> bool:
    """原位升级已分发的命令，保留同组的其他 hook 和用户配置；重复的旧分发条目收敛为一条。"""
    desired = group["hooks"][0]
    known_commands = LEGACY_HOOK_COMMANDS[host].get(event, set()) | {desired["command"]}
    known_norm = {_strip_adapter(c) for c in known_commands}
    fields = HOST_COMMAND_FIELDS[host]
    matched = None
    changed = False
    kept_groups = []
    for existing_group in bucket:
        if not isinstance(existing_group, dict) or not isinstance(
                existing_group.get("hooks"), list):
            kept_groups.append(existing_group)
            continue
        entries = existing_group["hooks"]
        kept_entries = []
        for entry in entries:
            if (isinstance(entry, dict) and entry.get("type") == "command"
                    and (entry.get("command") in known_commands
                         or _strip_adapter(entry.get("command")) in known_norm)):
                if matched is None:
                    matched = entry
                    kept_entries.append(entry)
                else:
                    changed = True
                continue
            kept_entries.append(entry)
        if entries and not kept_entries:
            changed = True
            continue
        if len(kept_entries) != len(entries):
            existing_group = dict(existing_group)
            existing_group["hooks"] = kept_entries
        kept_groups.append(existing_group)
    if changed:
        bucket[:] = kept_groups
    if matched is None:
        bucket.append(group)
        return True
    # 同步已分发条目的模板字段：命令字段与 timeout 等由模板维护的字段（保留用户自定义字段）。
    sync_keys = list(fields) + (["timeout"] if "timeout" in desired else [])
    updates = {key: desired[key] for key in sync_keys if key in desired}
    if any(matched.get(key) != value for key, value in updates.items()):
        matched.update(updates)
        changed = True
    return changed


def split_sections(md: str) -> list:
    parts, cur = [], []
    for line in md.splitlines(keepends=True):
        if line.startswith("## "):
            parts.append("".join(cur))
            cur = [line]
        else:
            cur.append(line)
    parts.append("".join(cur))
    return [p for p in parts if p.strip()]


def ensure_agents(target: Path, dry: bool, append: bool = False, publication=None) -> str:
    src = ASSETS / "AGENTS.md.template"
    dst = target / "AGENTS.md"
    tpl = fill_skill_placeholder(src.read_text(encoding="utf-8"), target)

    if not dst.exists():
        put_file(target, dst, tpl.encode("utf-8"), dry, publication)
        return "已生成（含 {{占位符}}，需要人填）"

    text = dst.read_text(encoding="utf-8", errors="replace")
    have = {m.group(1).strip() for m in
            (re.match(r"^##\s+(.+)$", ln) for ln in text.splitlines()) if m}
    missing = []
    for block in split_sections(tpl):
        head = block.splitlines()[0] if block.strip() else ""
        if not head.startswith("## "):
            continue
        name = head[3:].strip()
        if name not in have:
            missing.append(block.rstrip() + "\n")

    if not missing:
        return "已存在，章节齐全，未改动"

    names = "、".join(block.splitlines()[0][3:].strip() for block in missing)
    if not append:
        return ("已存在，未改动；缺少章节：%s（需追加请加 --append-agents，会先备份）" % names)

    old = dst.read_bytes()
    stamp = installation.digest(old)[:12]
    put_file(target, dst.with_name(dst.name + ".bak-" + stamp), old, dry, publication)
    put_file(target, dst, old + ("\n" + "\n".join(missing)).encode("utf-8"), dry, publication)
    return "已追加 %d 个缺失章节（%s；原文件备份为 .bak-%s）" % (len(missing), names, stamp)


def ensure_gitignore(target: Path, dry: bool, publication=None) -> str:
    src = ASSETS / "gitignore.append"
    wanted = [ln.rstrip() for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]
    dst = target / ".gitignore"
    existing = dst.read_text(encoding="utf-8", errors="replace").splitlines() if dst.exists() else []
    have = {ln.strip() for ln in existing}
    add = [ln for ln in wanted if ln not in have]
    if not add:
        return "已包含，未改动"
    old = installation.content(dst) or b""
    prefix = b"\n" if old and not old.endswith(b"\n\n") else b""
    prefix += b"\n" if old and not old.endswith(b"\n") else b""
    put_file(target, dst, old + prefix + ("\n".join(add) + "\n").encode("utf-8"), dry, publication)
    return "追加 %d 行（首次记录）" % len(add)


def parse_hosts(text: str):
    """逗号分隔的宿主列表；none 表示只拷代码。非法值返回 None。"""
    items = [x.strip().lower() for x in (text or "").split(",") if x.strip()]
    if not items:
        return []
    bad = [x for x in items if x not in HOST_FILES
           and x != installation.WORKBUDDY_HOST and x != "none"]
    if bad:
        return None
    if "none" in items:
        return []
    hosts = []
    for x in items:
        if x not in hosts:
            hosts.append(x)
    return hosts


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="install agent-kit into a repo",
                                allow_abbrev=False)
    p.add_argument("--target", required=True, help="目标仓库根目录")
    p.add_argument("--host", default=DEFAULT_HOSTS,
                   help="宿主配置（逗号分隔）：trae 写 .trae/hooks.json、"
                        "codex 写 .codex/hooks.json、workbuddy 写用户级 "
                        "settings.json（$WORKBUDDY_CONFIG_DIR 优先；否则写入已存在的 "
                        "~/.workbuddy-ai 与 ~/.workbuddy）、"
                        "none 只拷代码；默认 %s" % DEFAULT_HOSTS)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--rollback", action="store_true", help="在人工终端恢复未完成安装的文件")
    p.add_argument("--force", action="store_true", help="覆盖已存在的 agent/ 文件")
    p.add_argument("--only", default="",
                   help="只更新指定组件（逗号分隔：hook,docs,knowledge）；"
                        "跳过 hooks.json/.gitignore/AGENTS.md 与自检")
    p.add_argument("--append-agents", action="store_true",
                   help="已存在 AGENTS.md 时追加缺失章节（默认不改原文）")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("--skill-dir", default="",
                   help="技能包根目录（默认取 AGENT_KIT_SKILL_DIR 或本脚本所在包）")
    return p


def main() -> int:
    args = build_parser().parse_args()
    global HERE, ASSETS
    HERE = _paths.skill_root(getattr(args, "skill_dir", ""))
    ASSETS = HERE / "assets"

    target = Path(args.target).expanduser().resolve()
    if not target.is_dir():
        say("目标目录不存在：%s" % target)
        return 2
    if args.rollback:
        if args.dry_run or args.only or args.force or args.append_agents:
            say("--rollback 只能单独用于恢复目标仓库")
            return 2
        installation.Publication(target).rollback()
        say("已恢复未完成安装的文件")
        return 0

    only = [x.strip() for x in (args.only or "").split(",") if x.strip()]
    valid_only = {"hook", "docs", "knowledge"}
    bad = [x for x in only if x not in valid_only]
    if bad:
        say("--only 不支持：%s（可选：hook,docs,knowledge）" % ",".join(bad))
        return 2

    hosts = parse_hosts(args.host)
    if hosts is None:
        say("--host 不支持：%s（可选：trae,codex,workbuddy,none）" % args.host)
        return 2

    src_agent = ASSETS / "agent"
    if not src_agent.is_dir():
        say("安装源缺失：%s" % src_agent)
        say("  这是源仓库的 skill/scripts/install.py，尚未打包，无法直接安装。")
        say("  请先打包：py -3 tools/package.py --to ..\\agent-kit-skill")
        say("  再用产物目录执行：py -3 ..\\agent-kit-skill\\scripts\\install.py --target <repo> ...")
        return 2

    say("目标：%s%s" % (target, "（dry-run，不落盘）" if args.dry_run else ""))
    if only:
        say("模式：--only %s（只更新这些组件，跳过 hooks.json/.gitignore/AGENTS.md，仍刷新 agent/UPSTREAM.md）" % ",".join(only))
    plan = installation.Publication(target)
    copied, skipped = copy_agent(target, args.dry_run, args.force, only or None, plan)
    say("\n[1/5] agent/")
    say("  复制 %d 个文件" % len(copied))
    for rel in copied:
        say("    + %s" % rel)
    if not copied and not skipped:
        say("  没有复制任何文件：安装源 %s 下没有匹配的组件（%s）"
            % (src_agent, ",".join(only) if only else "全部"))
        say("  请确认使用的是已重新打包的产物，而不是源仓库或旧快照。")
        return 2
    if skipped:
        say("  跳过 %d 个已存在文件（--force 可覆盖）" % len(skipped))

    say("\n[2/5] 接入清单 agent/UPSTREAM.md")
    upstream_result, upstream_changed = ensure_upstream(target, args.dry_run, plan)
    say("  %s" % upstream_result)

    hook_results = []
    external_written = []
    gitignore_result = ""
    agents_result = ""
    if only:
        say("\n[3/5] hook 配置 已跳过（--only 模式）")
        say("[4/5] .gitignore 已跳过（--only 模式）")
        say("[5/5] AGENTS.md 已跳过（--only 模式）")
    else:
        say("\n[3/5] hook 配置")
        if not hosts:
            say("  已跳过（--host none）；其他宿主请参考 assets/hooks/trae.json、codex.json 与 workbuddy.json")
        else:
            for host in hosts:
                result = merge_hooks(target, args.dry_run, host, plan)
                hook_results.append((host, result))
                say("  %s：%s" % (host, result))

        say("\n[4/5] .gitignore")
        gitignore_result = ensure_gitignore(target, args.dry_run, plan)
        say("  %s" % gitignore_result)

        say("\n[5/5] AGENTS.md")
        agents_result = ensure_agents(target, args.dry_run, args.append_agents, plan)
        say("  %s" % agents_result)

    changed = []
    if only:
        for rel in copied:
            parts = rel.replace("\\", "/").split("/")
            if parts[0] in ("hook", "docs", "knowledge"):
                path = "agent/" + parts[0]
            elif rel == "CHANGELOG.md":
                path = "agent/CHANGELOG.md"
            else:
                path = "agent/" + rel
            if path not in changed:
                changed.append(path)
    else:
        if copied:
            changed.append("agent")
        for host, result in hook_results:
            if host not in HOST_FILES:
                if result and not result.startswith(("已存在", "已跳过", "缺少")):
                    external_written.append((host, result))
                continue
            if result and not result.startswith(("已存在", "已跳过", "缺少")):
                path = HOST_FILES[host].as_posix()
                if path not in changed:
                    changed.append(path)
        if gitignore_result.startswith("追加"):
            changed.append(".gitignore")
        if agents_result.startswith(("已生成", "已追加")):
            changed.append("AGENTS.md")

    if upstream_changed and "agent" not in changed and "agent/UPSTREAM.md" not in changed:
        changed.append("agent" if (not only and copied) else "agent/UPSTREAM.md")

    source = _snapshot_digest(ASSETS / "SNAPSHOT.txt")
    host_actions = {}
    for host, result in hook_results:
        if host in HOST_FILES:
            host_actions[host] = "已写入" if HOST_FILES[host] in plan.files else result
        else:
            host_actions[host] = ("已写入" if result and not result.startswith(
                ("已存在", "已跳过", "缺少")) else result)
    record = installation.inventory(plan, ASSETS, only or installation.COMPONENTS, source, host_actions)
    plan.put(installation.INVENTORY, installation.encode(record))
    if installation.INVENTORY in plan.files and "agent" not in changed:
        changed.append(installation.INVENTORY.as_posix())
    if not args.dry_run:
        plan.apply({"package": source, "only": sorted(only), "hosts": sorted(hosts),
                    "force": args.force, "append_agents": args.append_agents})

    for host, result in external_written:
        detail = result if result.startswith("已写入：") else "已写入 %s" % result
        if args.dry_run:
            say("\n用户级配置（dry-run，未写入）：%s -> %s" % (host, detail))
        else:
            say("\n用户级配置：%s %s（不在目标仓库内，无需 git add；原设置已保留并备份为 .bak-*）" % (host, detail))

    if changed:
        script = Path(__file__).resolve()
        rerun = 'py -3 "%s" --target "%s"' % (script, target)
        if only:
            rerun += " --only %s --force --host none" % ",".join(only)
        msg = ("chore(agent-kit): 同步 %s 组件" % ",".join(only)) if only else \
            "chore(agent-kit): 安装或升级 agent-kit"
        say("\n人工终端交接（复制执行）：")
        say("  # 重新执行安装（本次已执行完成）：")
        say("  " + rerun)
        say('  git -C "%s" add %s' % (target, " ".join(changed)))
        say('  git -C "%s" commit -m "%s"' % (target, msg))

    if only:
        say("\n下一步：")
        say("  1. 更新 hook 后跑 python agent/hook/selftest.py 与 doctor.py 确认")
        say("  2. 按 agent/CHANGELOG.md 当前条目完成 AGENTS.md 等手工同步"
            "（--force 时 CHANGELOG.md 已同步）")
        say("  3. 按上方人工终端交接命令提交受保护路径改动（agent 不提交受保护路径）")
        return 0

    say("\n下一步：")
    say("  1. 在宿主里启用并信任 Hook：Trae「设置 > Hooks」；Codex 用 /hooks 浏览并信任（命令改动后需重新信任）；WorkBuddy 确认用户级 settings.json 的 hooks 已加载（CLI 用 /hooks 审核；配置改动后重启 WorkBuddy 或开新会话确认）")
    say("  2. 填 AGENTS.md 的 {{占位符}}，只写命令与非常规约定")
    say("  3. 跑 python agent/hook/selftest.py 与 doctor.py")
    say("  4. 按上方人工终端交接命令提交改动（agent 不提交受保护路径）")

    if args.dry_run or args.no_verify:
        return 0

    selftest = target / "agent" / "hook" / "selftest.py"
    if selftest.exists():
        say("\n自检：")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        proc = subprocess.run([sys.executable, str(selftest)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=env)
        tail = (proc.stdout or "").strip().splitlines()
        say("  " + (tail[-1] if tail else "无输出"))
        if proc.returncode != 0:
            say("  自检未通过，安装可能不完整；可按上面的 + 列表手工回滚")
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print("安装未完成：%s" % exc, file=sys.stderr)
        sys.exit(2)
