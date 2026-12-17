"""删除红线：只允许点名删除具体文件。

拒绝：目录、通配符、递归删除、受保护路径、无法确认目标。
一次点名多个具体文件是允许的（安全属性是“逐个显式命名”，不是一次只能删一个）。
目标相对路径按该段执行时的工作目录解析（跟踪同一命令行里的 cd/pushd/popd）。
"""
from __future__ import annotations

import os

import _common as C
import cmd_policy as P

DELETE_TOOL_HINTS = ("delete", "remove", "unlink", "rmdir", "trash")
WILDCARDS = ("*", "?")


def _is_delete_tool(event: dict) -> bool:
    name = C.tool_name(event).lower()
    return any(h in name for h in DELETE_TOOL_HINTS)


def _check_paths(paths: list, guards: list, base: str = None) -> tuple:
    root = str(C.repo_root())
    work = base or root
    for raw in paths:
        p = str(raw).strip().strip('"').strip("'")
        if not p:
            continue
        if any(ch in p for ch in WILDCARDS):
            return (C.DENY, "R-FS-WILDCARD", "删除目标含通配符: %s" % p, "列出具体文件名")
        target = p if os.path.isabs(p) else os.path.normpath(os.path.join(work, p))
        if os.path.isdir(target):
            return (C.DENY, "R-FS-DIR", "删除目标是目录: %s" % p, "禁止删除目录")
        hit = C.path_hit_protected(p, guards, base=work)
        if hit:
            return (C.DENY, "R-FS-PROTECTED", "目标在受保护路径内: %s" % hit,
                    "受保护路径不允许删除")
        if os.path.abspath(target) == root:
            return (C.DENY, "R-FS-ROOT", "禁止删除仓库根目录", "")
    return (C.ALLOW, "", "", "")


def check(event: dict) -> tuple:
    """返回 (code, rule, reason, hint)；None 表示通过。"""
    guards = C.protected_guards()
    if _is_delete_tool(event):
        paths = C.extract_paths(event)
        if not paths:
            return (C.DENY, "R-FS-NOTARGET", "无法确认删除目标是具体文件", "显式给出文件路径")
        res = _check_paths(paths, guards)
        return None if res[0] == C.ALLOW else res

    cmd = C.extract_command(event)
    if not cmd:
        return None
    analysis = P.analyze(cmd)
    if not analysis.get("ok"):
        # 无法解析：只要出现删除动词就按最严格拒绝（fail-closed）
        low = cmd.lower()
        if any((" %s " % v) in (" " + low + " ") or low.startswith(v + " ")
               for v in P.DELETE_VERBS):
            return (C.DENY, "R-FS-NOTARGET", "删除命令无法可靠解析", "简化命令并显式点名文件")
        return None

    for seg in analysis["segments"]:
        verb = seg.get("verb") or ""
        tokens = seg.get("tokens") or []
        args = tokens[1:] if tokens else []
        base = seg.get("cwd")

        if verb == "find" and P.find_mutating(args):
            return (C.DENY, "R-FS-RECURSIVE",
                    "禁止 find 的批量删除/执行（-delete/-exec 等）",
                    "逐个点名文件，或由用户手动执行")

        if verb not in P.DELETE_VERBS:
            continue
        if P.has_recursive(args, verb):
            return (C.DENY, "R-FS-RECURSIVE", "禁止递归删除", "逐个点名文件，或由用户手动执行")
        raw_targets = P.delete_targets(verb, args)
        if not raw_targets:
            return (C.DENY, "R-FS-NOTARGET", "无法确认删除目标是具体文件", "显式给出文件路径")
        for t in raw_targets:
            if any(ch in str(t) for ch in WILDCARDS):
                return (C.DENY, "R-FS-WILDCARD", "删除目标含通配符: %s" % t, "列出具体文件名")
        targets, unresolved = P.resolve_targets(raw_targets, seg.get("env") or {})
        if unresolved:
            return (C.DENY, "R-FS-NOTARGET",
                    "删除目标无法静态解析（含变量或命令替换）", "显式点名具体文件")
        res = _check_paths(targets, guards, base=base)
        if res[0] != C.ALLOW:
            return res
    return None
