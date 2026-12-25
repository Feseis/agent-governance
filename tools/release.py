#!/usr/bin/env python3
"""人工终端一站式发布收尾：应用待用规则层补丁 → 校验 → 重建产物 → 更新全部宿主接线。

用法（须由用户在人工终端执行；脚本会写受保护路径、仓库外产物与本机用户级配置，agent 不直接执行）：
  py -3 tools/release.py                 # 默认 --host all：更新 Trae / Codex / WorkBuddy（全部已存在配置目录）
  py -3 tools/release.py --dry-run       # 只检查与打印计划
选项：
  --product DIR    产物目录（默认仓库同级 ../agent-kit-skill）
  --manifest FILE  待应用补丁清单（默认 tools/pending-patches.txt，每行一个相对路径）
  --skip-checks    跳过 selftest / selftest_docs / ci
  --skip-package   跳过重建产物
  --host HOST      宿主接线范围：all（默认，= trae,codex,workbuddy）、none（跳过）、或逗号子集
  --no-commit      跳过默认的自动提交本轮改动（改为在结尾指令块打印手动 git 命令）
  --commit-message MSG  自定义自动提交说明（默认 chore(release): 应用补丁并重建产物）
  --dry-run        只检查与打印计划，不写文件、不应用补丁、不跑校验/打包/安装

补丁清单约定：agent 准备规则层补丁时把相对仓库根的路径登记到清单；
本脚本逐个用 `git apply --reverse --check` 判已应用（跳过）、`git apply --check` 判可应用后应用，
应用成功的行从清单移除；无法干净应用的补丁直接失败退出（不静默跳过）。
校验顺序：selftest.py → selftest_docs.py → tools/ci.py，全部通过后才打包与更新宿主接线。
宿主更新后用产物模板逐个回读校验命令与 timeout；随后自动 `git add -A` 并提交本轮改动
（命中禁止入库文件时停止提交并报错；`--no-commit` 可改回手动提交）；结束（成功/失败/dry-run）
固定输出「【需要你输入的指令】」块，列出可直接复制的下一步命令。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
DEFAULT_PRODUCT = ROOT.parent / "agent-kit-skill"
DEFAULT_MANIFEST = ROOT / "tools" / "pending-patches.txt"
MANIFEST_HEADER = "# 待人工终端应用的规则层补丁（每行一个相对仓库根的路径；release.py 应用后自动移除）\n"
ALL_HOSTS = ("trae", "codex", "workbuddy")
WORKBUDDY_DIRS = (".workbuddy-ai", ".workbuddy")
HOST_FILES = {"trae": Path(".trae") / "hooks.json", "codex": Path(".codex") / "hooks.json"}
INSTRUCTION_HEADING = "【需要你输入的指令】"
DEFAULT_COMMIT_MESSAGE = "chore(release): 应用补丁并重建产物"
FORBIDDEN_COMMIT_PARTS = (
    "agent/docs/docs.db", "agent/docs/backup", "agent/state/", "agent/view/",
    ".env", ".pem", ".key", "settings.json.bak-", ".bak-",
)


class ReleaseError(Exception):
    """发布收尾失败（输出中文原因并停止后续步骤）。"""


def _env() -> dict:
    return dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def _run(args: list, timeout: int = 600, env: dict = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], cwd=str(ROOT), env=env or _env(),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def _tail(text: str, limit: int = 8) -> str:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return "\n".join(lines[-limit:])


def _step(label: str, args: list, timeout: int = 600) -> str:
    """执行一步并打印结果尾行；非 0 退出抛错。"""
    print("[release] %s" % label)
    proc = _run(args, timeout)
    if proc.returncode != 0:
        if proc.stdout:
            print(_tail(proc.stdout))
        if proc.stderr:
            print(_tail(proc.stderr), file=sys.stderr)
        raise ReleaseError("%s 失败（退出码 %d）" % (label, proc.returncode))
    lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
    print("  %s" % (lines[-1] if lines else "完成"))
    return proc.stdout or ""


def _git(args: list):
    return _run(["git"] + args)


def _read_manifest(path: Path) -> list:
    """返回清单条目 [(原行, 解析后的 Path)]；缺失文件视为空。"""
    if not path.is_file():
        return []
    entries = []
    for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        rel = Path(raw)
        if rel.is_absolute() or ".." in rel.parts:
            raise ReleaseError("清单第 %d 行须为仓库内相对路径：%s" % (n, raw))
        target = (ROOT / rel).resolve()
        try:
            target.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise ReleaseError("清单第 %d 行越出仓库：%s" % (n, raw)) from exc
        if target.suffix.lower() != ".patch":
            raise ReleaseError("清单第 %d 行不是 .patch 文件：%s" % (n, raw))
        if not target.is_file():
            raise ReleaseError("清单第 %d 行补丁不存在：%s" % (n, raw))
        entries.append((raw, target))
    return entries


def _rewrite_manifest(path: Path, applied_lines: list) -> None:
    """从清单移除已应用的行，保留注释与未处理行；无有效条目时保留头注释。"""
    if not applied_lines:
        return
    remaining = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip() in applied_lines:
            continue
        remaining.append(line)
    body = [ln for ln in remaining if ln.strip() and not ln.strip().startswith("#")]
    if not body:
        text = MANIFEST_HEADER
    else:
        text = "\n".join(remaining).rstrip() + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def apply_manifest(manifest: Path, dry_run: bool) -> int:
    entries = _read_manifest(manifest)
    if not entries:
        try:
            shown = manifest.relative_to(ROOT).as_posix()
        except ValueError:
            shown = str(manifest)
        print("[release] 待应用补丁：清单为空（%s）" % shown)
        return 0
    print("[release] 待应用补丁：%d 项" % len(entries))
    applied = []
    for raw, patch in entries:
        rev = _git(["apply", "--reverse", "--check", str(patch)])
        if rev.returncode == 0:
            print("  已应用，跳过：%s" % raw)
            applied.append(raw)
            continue
        fwd = _git(["apply", "--check", str(patch)])
        if fwd.returncode != 0:
            detail = _tail(fwd.stderr, 4)
            raise ReleaseError("补丁无法干净应用：%s%s" % (raw, ("\n" + detail) if detail else ""))
        if dry_run:
            print("  将应用：%s" % raw)
            continue
        _step("应用 %s" % raw, ["git", "apply", str(patch)])
        applied.append(raw)
    if applied and not dry_run:
        _rewrite_manifest(manifest, applied)
        print("  已从清单移除 %d 项" % len(applied))
    return 0


def parse_hosts(text: str) -> list:
    """解析 --host：all（默认）= 全部宿主，none = 跳过，或逗号子集。"""
    raw = (text or "").strip().lower()
    if raw in ("", "all"):
        return list(ALL_HOSTS)
    if raw == "none":
        return []
    out = []
    for part in raw.split(","):
        name = part.strip().lower()
        if not name:
            continue
        if name not in ALL_HOSTS:
            raise ReleaseError("--host 不支持：%s（可选：all、none 或 trae,codex,workbuddy）" % name)
        if name not in out:
            out.append(name)
    if not out:
        raise ReleaseError("--host 无有效宿主：%s" % text)
    return out


def host_paths(host: str) -> list:
    """宿主配置路径：trae/codex 在仓库内；workbuddy 覆盖所有已存在的用户级配置目录（AI 版与 CN 版兼更新）。"""
    if host != "workbuddy":
        return [ROOT / HOST_FILES[host]]
    home = Path.home()
    existing = [home / name / "settings.json"
                for name in WORKBUDDY_DIRS if (home / name).is_dir()]
    if existing:
        return existing
    return [home / ".workbuddy" / "settings.json"]


def verify_hosts(hosts: list, product: Path) -> None:
    """回读宿主配置，确认每个事件都写入了模板命令且 timeout 与模板一致。"""
    problems, checked = [], []
    for host in hosts:
        tpl_path = product / "assets" / "hooks" / ("%s.json" % host)
        if not tpl_path.is_file():
            problems.append("%s：产物缺少模板 %s" % (host, tpl_path))
            continue
        try:
            tpl = json.loads(tpl_path.read_text(encoding="utf-8"))
        except Exception as exc:
            problems.append("%s：模板不是合法 JSON（%s）" % (host, exc))
            continue
        for path in host_paths(host):
            if not path.is_file():
                problems.append("%s：配置不存在 %s" % (host, path))
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                problems.append("%s：%s 不是合法 JSON（%s）" % (host, path, exc))
                continue
            hooks = data.get("hooks") if isinstance(data, dict) else None
            if not isinstance(hooks, dict):
                problems.append("%s：%s 缺少 hooks 对象" % (host, path))
                continue
            ok = True
            for event, groups in tpl.get("hooks", {}).items():
                desired = groups[0]["hooks"][0]
                entries = []
                for group in hooks.get(event, []):
                    if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                        entries.extend(e for e in group["hooks"] if isinstance(e, dict))
                matches = [e for e in entries
                           if all(e.get(key) == desired.get(key)
                                  for key in ("command", "commandWindows") if key in desired)]
                if not matches:
                    problems.append("%s：%s 的 %s 未写入最新模板命令" % (host, path, event))
                    ok = False
                    continue
                if "timeout" in desired and matches[0].get("timeout") != desired["timeout"]:
                    problems.append("%s：%s 的 %s timeout=%r，应为 %r" % (
                        host, path, event, matches[0].get("timeout"), desired["timeout"]))
                    ok = False
            if ok:
                checked.append("%s：%s" % (host, path))
    if problems:
        raise ReleaseError("宿主配置校验失败：\n  " + "\n  ".join(problems))
    print("[release] 宿主配置校验通过：")
    for item in checked:
        print("  " + item)


def install_hosts(hosts: list, product: Path, dry_run: bool) -> None:
    if not hosts:
        print("[release] 宿主接线：跳过（--host none）")
        return
    if dry_run:
        print("[release] 将更新宿主接线：%s" % ", ".join(hosts))
        for host in hosts:
            for path in host_paths(host):
                print("  %s：%s" % (host, path))
        return
    installer = product / "scripts" / "install.py"
    if not installer.is_file():
        raise ReleaseError("产物中缺少 scripts/install.py：%s（先重建产物或去掉 --skip-package）" % product)
    print("[release] 更新宿主接线（%s）" % ", ".join(hosts))
    # 发布收尾要覆盖 WorkBuddy 全部已存在配置目录：清除单目录隔离变量（CI 才用 WORKBUDDY_CONFIG_DIR 隔离）。
    install_env = {k: v for k, v in _env().items() if k != "WORKBUDDY_CONFIG_DIR"}
    proc = _run([PY, installer, "--target", ROOT, "--host", ",".join(hosts),
                 "--skill-dir", product], timeout=900, env=install_env)
    if proc.returncode != 0:
        if proc.stdout:
            print(_tail(proc.stdout, 12))
        if proc.stderr:
            print(_tail(proc.stderr, 8), file=sys.stderr)
        raise ReleaseError("宿主接线更新失败（退出码 %d）" % proc.returncode)
    for line in (proc.stdout or "").splitlines():
        if any(host in line for host in hosts) or "hook 配置" in line:
            print("  " + line.strip())
    verify_hosts(hosts, product)


def run_checks() -> None:
    _step("规则自测", [PY, ROOT / "agent" / "hook" / "selftest.py"])
    _step("文档自测", [PY, ROOT / "agent" / "docs" / "selftest_docs.py"])
    _step("全量校验", [PY, ROOT / "tools" / "ci.py"], timeout=900)


def package(product: Path) -> str:
    _step("重建产物", [PY, ROOT / "tools" / "package.py", "--to", product], timeout=900)
    snap = product / "assets" / "SNAPSHOT.txt"
    if not snap.is_file():
        raise ReleaseError("产物缺少 assets/SNAPSHOT.txt：%s" % product)
    digest = hashlib.sha256(snap.read_bytes()).hexdigest()[:12]
    fingerprint = "assets/SNAPSHOT.txt sha256=%s" % digest
    print("  产物指纹：%s" % fingerprint)
    return fingerprint


def _dirty_lines() -> list:
    """返回 git status --short 的原始行（未跟踪/修改/暂存均含）。"""
    status = _git(["status", "--short"])
    if status.returncode != 0:
        raise ReleaseError("读取 git 状态失败：%s" % _tail(status.stderr, 3))
    return [ln for ln in (status.stdout or "").splitlines() if ln.strip()]


def auto_commit_changes(message: str) -> str:
    """暂存并提交当前工作区全部改动（遵守 .gitignore）；禁止入库文件命中时停止。

    返回短 commit 号；工作区干净返回空串。
    """
    dirty = _dirty_lines()
    if not dirty:
        print("[release] 自动提交：工作区干净，无需提交")
        return ""
    blocked = []
    for line in dirty:
        low = line.lower()
        if any(part in low for part in FORBIDDEN_COMMIT_PARTS):
            blocked.append(line.strip())
    if blocked:
        raise ReleaseError("检测到不应提交的文件，已停止自动提交（请先处理或加 --no-commit）：\n  "
                           + "\n  ".join(blocked))
    print("[release] 自动提交本轮改动（%d 项）" % len(dirty))
    _step("暂存改动", ["git", "add", "-A"])
    _step("提交改动", ["git", "commit", "-m", message])
    head = _git(["rev-parse", "--short", "HEAD"])
    short = (head.stdout or "").strip()
    print("  已提交：%s %s" % (short, message))
    return short


def _product_dirty(product: Path) -> list:
    """只读检查产物仓库未提交改动；非 git/无 git/异常返回空。"""
    if not (product / ".git").exists():
        return []
    try:
        proc = _run(["git", "-C", str(product), "status", "--porcelain"], timeout=8)
    except Exception:
        return []
    if proc.returncode != 0:
        return []
    return [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]


def print_final_block(hosts: list, product: Path, failed: bool = False,
                      dry_run: bool = False, commit_hash: str = "",
                      auto_commit: bool = True) -> None:
    """固定「需要你输入的指令」块：成功/失败/dry-run 都输出可直接复制的下一步命令。"""
    dirty = []
    if not failed and not dry_run and not auto_commit:
        dirty = _dirty_lines()
        if dirty:
            print("\n[release] 未提交改动：")
            for line in dirty[:25]:
                print("  " + line)
    print("\n%s" % INSTRUCTION_HEADING)
    if failed:
        print("  修复上述问题后重新执行：")
        print("    py -3 tools/release.py")
        return
    if dry_run:
        print("  确认计划后正式执行（结束时自动提交本轮改动）：")
        print("    py -3 tools/release.py")
        return
    if hosts:
        print("  1) 重启 %s（或重开新会话）使新接线/超时生效" % " / ".join(hosts))
    else:
        print("  1) 未更新宿主接线（--host none）")
    if auto_commit:
        if commit_hash:
            print("  2) 本轮改动已自动提交（%s），无需手动提交" % commit_hash)
        else:
            print("  2) 工作区无改动，无需提交")
    elif dirty:
        print("  2) 提交本轮改动：")
        print("    git add -A")
        print("    git commit -m %s" % json.dumps(DEFAULT_COMMIT_MESSAGE, ensure_ascii=False))
    else:
        print("  2) 工作区干净，无需提交")
    product_s = str(product)
    print("  3) 下游需要升级时，在目标仓库按授权执行：")
    print('    py -3 "%s\\scripts\\install.py" --skill-dir "%s" --target <目标仓库> --only hook,docs --force --host none' % (product_s, product_s))
    print('    py -3 "%s\\scripts\\install.py" --skill-dir "%s" --target <目标仓库> --host codex' % (product_s, product_s))
    print("    （其他宿主把 --host codex 换成 trae / workbuddy；升级后运行 selftest.py、selftest_docs.py、verify.py --inventory 与 doctor.py）")
    product_dirty = _product_dirty(product)
    if product_dirty:
        print("  4) 产物仓库有未提交改动（%d 项），分发前提交：" % len(product_dirty))
        print('    git -C "%s" add -A' % product_s)
        print('    git -C "%s" commit -m "chore: 同步 %s 产物"' % (product_s, time.strftime("%Y-%m-%d")))


def main() -> int:
    parser = argparse.ArgumentParser(description="agent-kit 人工终端一站式发布收尾")
    parser.add_argument("--product", default=str(DEFAULT_PRODUCT),
                        help="产物目录（默认仓库同级 ../agent-kit-skill）")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST),
                        help="待应用补丁清单（默认 tools/pending-patches.txt）")
    parser.add_argument("--skip-checks", action="store_true", help="跳过三项校验")
    parser.add_argument("--skip-package", action="store_true", help="跳过重建产物")
    parser.add_argument("--host", default="all",
                        help="宿主接线范围：all（默认，= trae,codex,workbuddy）、none 或逗号子集")
    parser.add_argument("--no-commit", action="store_true",
                        help="跳过默认的自动提交本轮改动（改在结尾指令块打印手动 git 命令）")
    parser.add_argument("--commit-message", default=DEFAULT_COMMIT_MESSAGE,
                        help="自动提交说明（默认：%s）" % DEFAULT_COMMIT_MESSAGE)
    parser.add_argument("--dry-run", action="store_true", help="只检查与打印计划，不写文件")
    args = parser.parse_args()
    product = Path(args.product).expanduser().resolve()
    manifest = Path(args.manifest).expanduser().resolve()

    try:
        print("[release] 仓库：%s" % ROOT)
        print("[release] 产物：%s%s" % (product, "（dry-run）" if args.dry_run else ""))
        apply_manifest(manifest, args.dry_run)
        hosts = parse_hosts(args.host)
        if args.dry_run:
            print("[release] 计划：校验 %s → 打包 %s → 宿主 %s → 自动提交%s" % (
                "跳过" if args.skip_checks else "selftest + selftest_docs + ci",
                "跳过" if args.skip_package else product,
                ",".join(hosts) if hosts else "跳过",
                " 跳过" if args.no_commit else ""))
            install_hosts(hosts, product, True)
            print_final_block(hosts, product, dry_run=True)
            return 0
        if not args.skip_checks:
            run_checks()
        fingerprint = ""
        if not args.skip_package:
            fingerprint = package(product)
        install_hosts(hosts, product, False)
        commit_hash = ""
        if not args.no_commit:
            commit_hash = auto_commit_changes(args.commit_message)
        print("\n[release] 完成%s" % ("（产物指纹 %s）" % fingerprint if fingerprint else ""))
        print_final_block(hosts, product, commit_hash=commit_hash,
                          auto_commit=not args.no_commit)
        return 0
    except ReleaseError as exc:
        print("\n[release] 失败：%s" % exc, file=sys.stderr)
        print_final_block([], product, failed=True)
        return 1
    except subprocess.TimeoutExpired as exc:
        print("\n[release] 失败：步骤超时（%s）" % exc, file=sys.stderr)
        print_final_block([], product, failed=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
