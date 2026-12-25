#!/usr/bin/env python3
"""tools 共用的 git 小工具：产物仓库提交与「commit 后直接 push」（package.py / release.py 复用）。"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path


class GitOpError(RuntimeError):
    """git 提交/读取失败。"""


def _env() -> dict:
    return dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def _run(args: list, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], env=_env(), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def _tail(text: str, limit: int = 6) -> str:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return "\n".join(lines[-limit:])


def git_in(repo: Path, args: list, timeout: int = 120) -> subprocess.CompletedProcess:
    return _run(["git", "-C", str(repo)] + args, timeout=timeout)


def dirty_lines(repo: Path) -> list:
    """仓库未提交改动（git status --short 行）；非仓库或失败抛 GitOpError。"""
    st = git_in(repo, ["status", "--short"], timeout=15)
    if st.returncode != 0:
        raise GitOpError("读取 git 状态失败：%s" % _tail(st.stderr or st.stdout, 3))
    return [ln for ln in (st.stdout or "").splitlines() if ln.strip()]


def commit_all(repo: Path, message: str) -> str:
    """对仓库 add -A + commit；工作区干净返回空串，否则返回短 commit 号；失败抛 GitOpError。"""
    if not dirty_lines(repo):
        return ""
    for args in (["add", "-A"], ["commit", "-m", message]):
        proc = git_in(repo, args, timeout=300)
        if proc.returncode != 0:
            detail = _tail((proc.stdout or "") + "\n" + (proc.stderr or ""), 6)
            raise GitOpError("git %s 失败：%s" % (" ".join(args), detail))
    head = git_in(repo, ["rev-parse", "--short", "HEAD"], timeout=15)
    return (head.stdout or "").strip()


def push_repo(repo: Path, label: str, skip: bool = False, prefix: str = "[release]") -> dict:
    """提交后推送仓库（commit 后直接 push 口径）；失败不抛错，返回结果交调用方报告。

    有上游 → git push；无上游但有 origin → git push -u origin HEAD；无远端/非 git 跳过；
    detached HEAD 或推送失败记失败（不 force、不改远端）。
    返回 {"label", "status": ok|skip|fail, "ref", "detail"}。
    """
    res = {"label": label, "status": "skip", "ref": "", "detail": ""}
    if skip:
        res["detail"] = "跳过（调用方指定）"
        print("%s %s推送：跳过" % (prefix, label))
        return res
    if not (repo / ".git").exists():
        res["detail"] = "非 git 仓库"
        print("%s %s推送：跳过（非 git 仓库）" % (prefix, label))
        return res
    try:
        remotes = git_in(repo, ["remote"], timeout=15)
        names = [ln.strip() for ln in (remotes.stdout or "").splitlines() if ln.strip()]
        if remotes.returncode != 0 or not names:
            res["detail"] = "无远端"
            print("%s %s推送：跳过（无远端）" % (prefix, label))
            return res
        branch = git_in(repo, ["symbolic-ref", "--quiet", "--short", "HEAD"], timeout=15)
        branch_name = (branch.stdout or "").strip()
        if branch.returncode != 0 or not branch_name:
            res["status"] = "fail"
            res["detail"] = "当前不在分支上（detached HEAD），无法自动推送"
            print("%s %s推送失败：%s" % (prefix, label, res["detail"]))
            return res
        upstream = git_in(repo, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
                          timeout=15)
        if upstream.returncode == 0 and (upstream.stdout or "").strip():
            cmd = ["push"]
            ref = (upstream.stdout or "").strip()
        elif "origin" in names:
            cmd = ["push", "-u", "origin", "HEAD"]
            ref = "origin/%s（新建跟踪）" % branch_name
        else:
            res["status"] = "fail"
            res["detail"] = "当前分支无上游，且无 origin 远端可建立跟踪"
            print("%s %s推送失败：%s" % (prefix, label, res["detail"]))
            return res
        proc = git_in(repo, cmd, timeout=120)
    except subprocess.TimeoutExpired:
        res["status"] = "fail"
        res["detail"] = "git push 超时"
        print("%s %s推送失败：%s" % (prefix, label, res["detail"]))
        return res
    if proc.returncode == 0:
        res["status"] = "ok"
        res["ref"] = ref
        lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
        res["detail"] = lines[-1] if lines else "完成"
        print("%s %s推送：%s" % (prefix, label, ref))
        print("  %s" % res["detail"])
    else:
        res["status"] = "fail"
        res["detail"] = _tail((proc.stderr or "") + "\n" + (proc.stdout or ""), 4)
        print("%s %s推送失败（未 force、未改远端；修复后手动 git push）" % (prefix, label))
        print("  %s" % res["detail"])
    return res
