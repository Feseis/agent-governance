#!/usr/bin/env python3
"""人工终端一站式发布收尾：补丁应用/清理 → 校验 → 重建产物 → 更新全部宿主接线 → 提交并推送源仓库与产物仓库 → 输出 fall 安装指令。

用法（须由用户在人工终端执行；脚本会写仓库外产物与本机用户级配置，agent 不直接执行）：
  py -3 tools/release.py                 # 默认 --host all 更新 Trae / Codex / WorkBuddy（全部已存在配置目录）
  py -3 tools/release.py --dry-run       # 只检查与打印计划
选项：
  --product DIR    产物目录（默认仓库同级 ../agent-kit-skill）
  --target DIR     下游仓库（默认仓库同级 ../fall；none 关闭）；结束指令块输出在该目录执行的安装全流程
  --apply-target   由本脚本顺带执行下游安装与校验（默认只输出指令，由你在下游终端执行）
  --skip-checks    跳过 selftest / selftest_docs / ci
  --skip-package   跳过重建产物
  --skip-product-commit  跳过产物仓库自动提交
  --host HOST      宿主接线范围：all（默认，= trae,codex,workbuddy）、none（跳过）、或逗号子集
  --no-commit      跳过默认的自动提交本轮改动（改为在结尾指令块打印手动 git 命令）
  --no-push        跳过提交后的自动推送（源仓库与有远端的产物仓库）
  --commit-message MSG  自定义自动提交说明（默认 chore(release): 校验并重建产物）
  --dry-run        只检查与打印计划，不写文件、不跑校验/打包/安装

规则层补丁：启动时自动扫描 tools/*.patch 逐个 `git apply`，已应用的自动识别并清理，应用失败即停并报文件与 git 输出。
校验顺序：selftest.py → selftest_docs.py → tools/ci.py，全部通过后才打包与更新宿主接线。
宿主更新后用产物模板逐个回读校验命令与 timeout；随后自动 `git add -A` 并提交本轮改动
（命中禁止入库文件时停止提交并报错；`--no-commit` 可改回手动提交），再提交有改动的产物仓库；
提交后按「commit 后直接 push」口径推送：源仓库与有远端的产物仓库有上游直接 push，无上游但有 origin 时
`git push -u origin HEAD`，无远端则跳过；推送失败不 force、不改远端，照常报告并在结束码返回 1（`--no-push` 跳过）。
结束（成功/失败/dry-run）固定输出「【需要你输入的指令】」块，成功时含 fall 目录安装全流程（全宿主）。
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
ALL_HOSTS = ("trae", "codex", "workbuddy")
WORKBUDDY_DIRS = (".workbuddy-ai", ".workbuddy")
HOST_FILES = {"trae": Path(".trae") / "hooks.json", "codex": Path(".codex") / "hooks.json"}
INSTRUCTION_HEADING = "【需要你输入的指令】"
DEFAULT_COMMIT_MESSAGE = "chore(release): 校验并重建产物"
TARGET_FILE = ROOT / ".release-target"


def default_target() -> Path:
    """下游仓库默认值：环境变量 AGENT_KIT_DOWNSTREAM > 仓库根 .release-target 首行 > 仓库同级 ../fall。"""
    env = (os.environ.get("AGENT_KIT_DOWNSTREAM") or "").strip()
    if env:
        return Path(env)
    if TARGET_FILE.is_file():
        try:
            lines = [ln.strip() for ln in TARGET_FILE.read_text(encoding="utf-8").splitlines()
                     if ln.strip() and not ln.strip().startswith("#")]
        except OSError:
            lines = []
        if lines:
            return Path(lines[0])
    return ROOT.parent / "fall"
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


def apply_patches(dry_run: bool = False) -> list:
    """扫描 tools/*.patch：未应用则 git apply 后删除；已应用则清理；失败即停并报文件。"""
    patches = sorted((ROOT / "tools").glob("*.patch"))
    if not patches:
        print("[release] 规则层补丁：无（tools/*.patch 为空）")
        return []
    done = []
    for p in patches:
        rel = p.relative_to(ROOT).as_posix()
        check = _git(["apply", "--check", rel])
        if check.returncode == 0:
            if dry_run:
                print("[release] 将应用并清理补丁：%s" % rel)
                done.append(rel)
                continue
            proc = _git(["apply", rel])
            if proc.returncode != 0:
                raise ReleaseError("补丁应用失败：%s\n%s" % (
                    rel, _tail(proc.stderr or proc.stdout, 8)))
            p.unlink()
            done.append(rel)
            print("[release] 已应用并清理补丁：%s" % rel)
            continue
        rev = _git(["apply", "--reverse", "--check", rel])
        if rev.returncode == 0:
            if dry_run:
                print("[release] 补丁已应用，将清理：%s" % rel)
            else:
                p.unlink()
                print("[release] 补丁已应用，已清理：%s" % rel)
            continue
        raise ReleaseError("补丁无法应用（上下文不匹配，可能已过时或目标已改动）：%s\n%s" % (
            rel, _tail(check.stderr or check.stdout, 8)))
    return done


def resolve_target(text: str):
    """下游仓库路径：none/空 → None；相对路径按仓库根解析；目录不存在返回 None。"""
    raw = (text or "").strip()
    if raw.lower() in ("", "none", "off"):
        return None
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = (ROOT / p).resolve()
    return p if p.is_dir() else None


def commit_product(product: Path, message: str, skip: bool = False) -> str:
    """产物仓库有未提交改动时自动提交；非 git 仓库/干净则跳过。"""
    if skip:
        print("[release] 产物仓库提交：跳过（--skip-product-commit）")
        return ""
    if not (product / ".git").exists():
        print("[release] 产物仓库：非 git 仓库，跳过提交")
        return ""
    dirty = _product_dirty(product)
    if not dirty:
        print("[release] 产物仓库：工作区干净，无需提交")
        return ""
    print("[release] 提交产物仓库（%d 项）" % len(dirty))
    for args in (["add", "-A"], ["commit", "-m", message]):
        proc = _run(["git", "-C", str(product)] + args)
        if proc.returncode != 0:
            if proc.stdout:
                print(_tail(proc.stdout, 8))
            if proc.stderr:
                print(_tail(proc.stderr, 8), file=sys.stderr)
            raise ReleaseError("产物仓库提交失败：git %s" % " ".join(args))
    head = _run(["git", "-C", str(product), "rev-parse", "--short", "HEAD"])
    short = (head.stdout or "").strip()
    print("  产物已提交：%s %s" % (short, message))
    return short


def _git_in(repo: Path, args: list, timeout: int = 120):
    return _run(["git", "-C", str(repo)] + args, timeout=timeout)


def push_repo(repo: Path, label: str, skip: bool = False) -> dict:
    """提交后推送仓库（commit 后直接 push 口径）；失败不抛错，返回结果交调用方报告。

    有上游 → git push；无上游但有 origin → git push -u origin HEAD；无远端跳过；detached HEAD 记失败。
    返回 {"label", "status": ok|skip|fail, "ref", "detail"}。
    """
    res = {"label": label, "status": "skip", "ref": "", "detail": ""}
    if skip:
        res["detail"] = "--no-push"
        print("[release] %s推送：跳过（--no-push）" % label)
        return res
    if not (repo / ".git").exists():
        res["detail"] = "非 git 仓库"
        print("[release] %s推送：跳过（非 git 仓库）" % label)
        return res
    remotes = _git_in(repo, ["remote"], timeout=15)
    names = [ln.strip() for ln in (remotes.stdout or "").splitlines() if ln.strip()]
    if remotes.returncode != 0 or not names:
        res["detail"] = "无远端"
        print("[release] %s推送：跳过（无远端）" % label)
        return res
    branch = _git_in(repo, ["symbolic-ref", "--quiet", "--short", "HEAD"], timeout=15)
    branch_name = (branch.stdout or "").strip()
    if branch.returncode != 0 or not branch_name:
        res["status"] = "fail"
        res["detail"] = "当前不在分支上（detached HEAD），无法自动推送"
        print("[release] %s推送失败：%s" % (label, res["detail"]), file=sys.stderr)
        return res
    upstream = _git_in(repo, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], timeout=15)
    if upstream.returncode == 0 and (upstream.stdout or "").strip():
        cmd = ["push"]
        ref = (upstream.stdout or "").strip()
    elif "origin" in names:
        cmd = ["push", "-u", "origin", "HEAD"]
        ref = "origin/%s（新建跟踪）" % branch_name
    else:
        res["status"] = "fail"
        res["detail"] = "当前分支无上游，且无 origin 远端可建立跟踪"
        print("[release] %s推送失败：%s" % (label, res["detail"]), file=sys.stderr)
        return res
    proc = _git_in(repo, cmd, timeout=120)
    if proc.returncode == 0:
        res["status"] = "ok"
        res["ref"] = ref
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
        res["detail"] = lines[-1] if lines else "完成"
        print("[release] %s推送：%s" % (label, ref))
        print("  %s" % res["detail"])
    else:
        res["status"] = "fail"
        res["detail"] = _tail((proc.stderr or "") + "\n" + (proc.stdout or ""), 4)
        print("[release] %s推送失败（未 force、未改远端；修复后手动 git push）" % label,
              file=sys.stderr)
        print("  %s" % res["detail"], file=sys.stderr)
    return res


def apply_target(target: Path, product: Path, hosts: list) -> None:
    """由本脚本顺带执行下游安装与校验（--apply-target）；任一步失败即停并报目标。"""
    installer = product / "scripts" / "install.py"
    if not installer.is_file():
        raise ReleaseError("产物中缺少 scripts/install.py：%s" % product)
    host_arg = ",".join(hosts) if hosts else ",".join(ALL_HOSTS)
    steps = [
        ("下游安装文件", [PY, str(installer), "--skill-dir", str(product), "--target", str(target),
                          "--only", "hook,docs", "--force", "--host", "none"]),
        ("下游宿主接线", [PY, str(installer), "--skill-dir", str(product), "--target", str(target),
                          "--host", host_arg]),
        ("下游规则自测", [PY, str(target / "agent" / "hook" / "selftest.py")]),
        ("下游文档自测", [PY, str(target / "agent" / "docs" / "selftest_docs.py")]),
        ("下游产物核对", [PY, str(product / "scripts" / "verify.py"), "--target", str(target),
                          "--inventory"]),
    ]
    for label, cmd in steps:
        print("[release] %s" % label)
        proc = subprocess.run([str(a) for a in cmd], cwd=str(target), env=_env(),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
        if proc.returncode != 0:
            if proc.stdout:
                print(_tail(proc.stdout, 10))
            if proc.stderr:
                print(_tail(proc.stderr, 8), file=sys.stderr)
            raise ReleaseError("%s 失败（目标 %s，退出码 %d）；修复后重跑：py -3 tools/release.py --target \"%s\" --apply-target" % (
                label, target, proc.returncode, target))
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
        print("  %s" % (lines[-1] if lines else "完成"))


def _print_downstream_block(target: Path, product: Path, hosts: list) -> None:
    """fall 目录安装全流程指令块（固定全宿主）。"""
    product_s = str(product)
    host_arg = ",".join(hosts) if hosts else ",".join(ALL_HOSTS)
    print("  3) 在 fall 目录执行（目标：%s，宿主：%s 全装）：" % (target, host_arg))
    print('    cd "%s"' % target)
    print('    py -3 "%s\\scripts\\install.py" --skill-dir "%s" --target . --only hook,docs --force --host none' % (
        product_s, product_s))
    print('    py -3 "%s\\scripts\\install.py" --skill-dir "%s" --target . --host %s' % (
        product_s, product_s, host_arg))
    print('    py -3 agent/hook/selftest.py')
    print('    py -3 agent/docs/selftest_docs.py')
    print('    py -3 "%s\\scripts\\verify.py" --target . --inventory' % product_s)
    print('    py -3 agent/hook/doctor.py')
    print('    （提交：按 install.py 输出的 git 交接命令执行，勿带入 fall 业务改动）')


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
                      auto_commit: bool = True, target: Path = None,
                      product_commit: str = "", pushes: dict = None,
                      no_push: bool = False) -> None:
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
        print("  确认计划后正式执行（结束时自动提交%s源仓库与产物仓库）：" % (
            "" if no_push else "并推送"))
        print("    py -3 tools/release.py")
        if target is not None:
            _print_downstream_block(target, product, hosts)
        return
    if hosts:
        print("  1) 重启 %s（或重开新会话）使新接线/超时生效" % " / ".join(hosts))
    else:
        print("  1) 未更新宿主接线（--host none）")
    if auto_commit:
        if commit_hash:
            print("  2) 源仓库改动已自动提交（%s）" % commit_hash)
        else:
            print("  2) 源仓库工作区无改动")
    elif dirty:
        print("  2) 提交本轮改动：")
        print("    git add -A")
        print("    git commit -m %s" % json.dumps(DEFAULT_COMMIT_MESSAGE, ensure_ascii=False))
    else:
        print("  2) 源仓库工作区干净，无需提交")
    if product_commit:
        print("     产物仓库已提交（%s）" % product_commit)
    if pushes:
        for key, label in (("source", "源仓库"), ("product", "产物仓库")):
            res = pushes.get(key)
            if not res:
                continue
            status = res.get("status")
            if status == "ok":
                print("     %s已推送（%s）" % (label, res.get("ref") or "upstream"))
            elif status == "skip":
                print("     %s未推送（%s）" % (label, res.get("detail") or "跳过"))
            else:
                print("     %s推送失败（%s）；修复后手动 git push" % (label, res.get("detail") or "未知错误"))
    if target is not None:
        _print_downstream_block(target, product, hosts)
    else:
        print("  3) 下游升级：用 --target <目标仓库> 指定后重跑，或按 CHANGELOG 在目标仓库执行 install.py")


def main() -> int:
    parser = argparse.ArgumentParser(description="agent-kit 人工终端一站式发布收尾")
    parser.add_argument("--product", default=str(DEFAULT_PRODUCT),
                        help="产物目录（默认仓库同级 ../agent-kit-skill）")
    parser.add_argument("--target", default=None,
                        help="下游仓库（默认读仓库根 .release-target、环境变量 AGENT_KIT_DOWNSTREAM 或 ../fall；none 关闭）；结束指令块输出在该目录执行的安装全流程")
    parser.add_argument("--apply-target", action="store_true",
                        help="由本脚本顺带执行下游安装与校验（默认只输出指令）")
    parser.add_argument("--skip-checks", action="store_true", help="跳过三项校验")
    parser.add_argument("--skip-package", action="store_true", help="跳过重建产物")
    parser.add_argument("--skip-product-commit", action="store_true",
                        help="跳过产物仓库自动提交")
    parser.add_argument("--host", default="all",
                        help="宿主接线范围：all（默认，= trae,codex,workbuddy）、none 或逗号子集")
    parser.add_argument("--no-commit", action="store_true",
                        help="跳过默认的自动提交本轮改动（改在结尾指令块打印手动 git 命令）")
    parser.add_argument("--no-push", action="store_true",
                        help="跳过提交后的自动推送（源仓库与有远端的产物仓库）")
    parser.add_argument("--commit-message", default=DEFAULT_COMMIT_MESSAGE,
                        help="自动提交说明（默认：%s）" % DEFAULT_COMMIT_MESSAGE)
    parser.add_argument("--dry-run", action="store_true", help="只检查与打印计划，不写文件")
    args = parser.parse_args()
    product = Path(args.product).expanduser().resolve()
    target_text = args.target if args.target is not None else str(default_target())
    target = resolve_target(target_text)

    try:
        print("[release] 仓库：%s" % ROOT)
        print("[release] 产物：%s%s" % (product, "（dry-run）" if args.dry_run else ""))
        print("[release] 下游：%s%s" % (
            target if target is not None else "未指定/不存在（--target none 关闭）",
            "（--apply-target）" if args.apply_target and target is not None else ""))
        hosts = parse_hosts(args.host)
        if args.dry_run:
            print("[release] 计划：补丁 tools/*.patch → 校验 %s → 打包 %s → 宿主 %s → 提交源仓库%s → 提交产物仓库%s → 推送 %s → 下游%s" % (
                "跳过" if args.skip_checks else "selftest + selftest_docs + ci",
                "跳过" if args.skip_package else product,
                ",".join(hosts) if hosts else "跳过",
                " 跳过" if args.no_commit else "",
                " 跳过" if args.skip_product_commit else "",
                "跳过" if args.no_push else "源仓库 + 产物仓库（有远端时）",
                "执行" if args.apply_target and target is not None else "仅输出指令"))
            apply_patches(dry_run=True)
            install_hosts(hosts, product, True)
            print_final_block(hosts, product, dry_run=True, target=target, no_push=args.no_push)
            return 0
        apply_patches(False)
        if not args.skip_checks:
            run_checks()
        fingerprint = ""
        if not args.skip_package:
            fingerprint = package(product)
        install_hosts(hosts, product, False)
        commit_hash = ""
        if not args.no_commit:
            commit_hash = auto_commit_changes(args.commit_message)
        product_commit = ""
        if not args.skip_product_commit:
            product_commit = commit_product(product, "chore: 同步 %s 产物" % time.strftime("%Y-%m-%d"))
        push_src = push_repo(ROOT, "源仓库", skip=args.no_push)
        push_prod = push_repo(product, "产物仓库", skip=args.no_push)
        push_failed = any(r.get("status") == "fail" for r in (push_src, push_prod))
        if args.apply_target and target is not None:
            apply_target(target, product, hosts)
        summary_status = {"ok": "已推送", "skip": "跳过", "fail": "失败"}
        push_note = ""
        if push_src or push_prod:
            push_note = "｜源推送 %s｜产物推送 %s" % (
                summary_status.get(push_src.get("status"), push_src.get("status")),
                summary_status.get(push_prod.get("status"), push_prod.get("status")))
        print("\n[release] 完成%s%s%s%s" % (
            ("：产物指纹 %s" % fingerprint) if fingerprint else "",
            ("｜源提交 %s" % commit_hash) if commit_hash else "",
            ("｜产物提交 %s" % product_commit) if product_commit else "",
            push_note))
        print_final_block(hosts, product, commit_hash=commit_hash,
                          auto_commit=not args.no_commit, target=target,
                          product_commit=product_commit,
                          pushes={"source": push_src, "product": push_prod},
                          no_push=args.no_push)
        return 1 if push_failed else 0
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
