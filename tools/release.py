#!/usr/bin/env python3
"""人工终端一站式发布收尾：应用待用规则层补丁 → 校验 → 重建产物 → 可选重装宿主接线。

用法（须由用户在人工终端执行；脚本会写受保护路径与仓库外产物，agent 不直接执行本脚本）：
  py -3 tools/release.py --host workbuddy
  py -3 tools/release.py --dry-run
选项：
  --product DIR    产物目录（默认仓库同级 ../agent-kit-skill）
  --manifest FILE  待应用补丁清单（默认 tools/pending-patches.txt，每行一个相对路径）
  --skip-checks    跳过 selftest / selftest_docs / ci
  --skip-package   跳过重建产物
  --host HOST      打包后用产物 install.py 重装本机宿主接线：trae/codex/workbuddy（默认不重装）
  --dry-run        只检查与打印计划，不写文件、不应用补丁、不跑校验/打包/安装

补丁清单约定：agent 准备规则层补丁时把相对仓库根的路径登记到清单；
本脚本逐个用 `git apply --reverse --check` 判已应用（跳过）、`git apply --check` 判可应用后应用，
应用成功的行从清单移除；无法干净应用的补丁直接失败退出（不静默跳过）。
校验顺序：selftest.py → selftest_docs.py → tools/ci.py，全部通过后才打包与重装接线。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
DEFAULT_PRODUCT = ROOT.parent / "agent-kit-skill"
DEFAULT_MANIFEST = ROOT / "tools" / "pending-patches.txt"
MANIFEST_HEADER = "# 待人工终端应用的规则层补丁（每行一个相对仓库根的路径；release.py 应用后自动移除）\n"


class ReleaseError(Exception):
    """发布收尾失败（输出中文原因并停止后续步骤）。"""


def _env() -> dict:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return env


def _run(args: list, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], cwd=str(ROOT), env=_env(),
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


def install_host(host: str, product: Path) -> None:
    if not host:
        return
    installer = product / "scripts" / "install.py"
    if not installer.is_file():
        raise ReleaseError("产物中缺少 scripts/install.py：%s（先重建产物或加 --skip-package）" % product)
    _step("重装宿主接线（%s）" % host,
          [PY, installer, "--target", ROOT, "--host", host, "--skill-dir", product])


def print_next_steps(host: str, product: Path) -> None:
    print("\n[release] 后续")
    status = _git(["status", "--short"])
    dirty = [ln for ln in (status.stdout or "").splitlines() if ln.strip()]
    if dirty:
        print("  仓库改动尚未提交（受保护路径与安装生成物由人工终端提交）：")
        for line in dirty[:20]:
            print("    " + line)
    else:
        print("  工作区干净")
    product_s = str(product)
    print("  下游升级（在目标仓库按授权执行）：")
    print('    py -3 "%s\\scripts\\install.py" --skill-dir "%s" --target <目标仓库> --only hook,docs --force --host none' % (product_s, product_s))
    print('    py -3 "%s\\scripts\\install.py" --skill-dir "%s" --target <目标仓库> --host codex' % (product_s, product_s))
    print("    然后运行 selftest.py / selftest_docs.py / verify.py --inventory 与 doctor.py")
    if not host:
        print("  本次未重装本机宿主接线；需要时加 --host workbuddy|codex|trae（重装后重启或开新会话）")


def main() -> int:
    parser = argparse.ArgumentParser(description="agent-kit 人工终端一站式发布收尾")
    parser.add_argument("--product", default=str(DEFAULT_PRODUCT),
                        help="产物目录（默认仓库同级 ../agent-kit-skill）")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST),
                        help="待应用补丁清单（默认 tools/pending-patches.txt）")
    parser.add_argument("--skip-checks", action="store_true", help="跳过三项校验")
    parser.add_argument("--skip-package", action="store_true", help="跳过重建产物")
    parser.add_argument("--host", default="", choices=["", "trae", "codex", "workbuddy"],
                        help="打包后重装本机宿主接线（默认跳过）")
    parser.add_argument("--dry-run", action="store_true", help="只检查与打印计划，不写文件")
    args = parser.parse_args()
    product = Path(args.product).expanduser().resolve()
    manifest = Path(args.manifest).expanduser().resolve()

    try:
        print("[release] 仓库：%s" % ROOT)
        print("[release] 产物：%s%s" % (product, "（dry-run）" if args.dry_run else ""))
        apply_manifest(manifest, args.dry_run)
        if args.dry_run:
            print("[release] 计划：校验 %s → 打包 %s%s" % (
                "跳过" if args.skip_checks else "selftest + selftest_docs + ci",
                "跳过" if args.skip_package else product,
                "" if not args.host else " → 重装宿主 %s" % args.host))
            return 0
        if not args.skip_checks:
            run_checks()
        fingerprint = ""
        if not args.skip_package:
            fingerprint = package(product)
        if args.host:
            install_host(args.host, product)
        print("\n[release] 完成%s" % ("（产物指纹 %s）" % fingerprint if fingerprint else ""))
        print_next_steps(args.host, product)
        return 0
    except ReleaseError as exc:
        print("\n[release] 失败：%s" % exc, file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired as exc:
        print("\n[release] 失败：步骤超时（%s）" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
