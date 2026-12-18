"""命令行能力分析：把 shell 命令拆成段、识别动词、能力与真实写入目标。

供 gate / fs_guard 共用，替代原先“整条命令正则白名单 + 整串子串匹配受保护路径”。

设计：
- 判定按结构化解析（分段 → 去引号与重定向 → 动词 + 参数），不再靠单个大正则；
- 每段给出能力：read / write / delete / state / exec / eval / unknown；
- 只读按“动词 + 子命令 + 参数约束”判定；只读动词若带写出口
  （`sort -o`、`uniq <in> <out>`、`xxd in outfile`、`git --output`）按 write 处理；
- 已知治理脚本按“子命令 + 参数实例”声明效果：读输入 / 真实写目标 / 状态写 / 未知；
  解释器脚本路径只对白名单脚本作只读输入豁免，未知脚本与 `-c/-m` 维持全量 fail-closed；
- 写目标统一做静态变量展开：同命令内 `VAR=字面量`（含 PowerShell `$var = 字面量`）可传播；
  动态展开、通配、命令替换无法静态解析 → `unresolved_writes`，由 gate / fs_guard fail-closed；
- 解析失败（引号未闭合）返回 ok=False，调用方按非只读、fail-closed 处理。
"""
from __future__ import annotations

import os
import re

import _common as C
import script_effects as E
from script_effects import expand_target, literal_value, resolve_targets, strip_quotes

READ_SIMPLE = {
    "ls", "dir", "pwd", "tree", "where", "which", "whoami", "hostname",
    "cd", "set-location", "sl", "pushd", "popd", "chdir",
    "cat", "type", "head", "tail", "more", "less", "wc", "file", "stat",
    "grep", "rg", "findstr", "select-string",
    "diff", "cmp", "comm", "cut", "tr", "nl", "tac", "rev",
    "od", "strings", "sha256sum", "md5sum", "shasum",
    "echo", "printf", "write-output", "out-string", "out-null",
    "get-childitem", "gci", "get-content", "gc", "get-item", "get-location",
    "test-path", "resolve-path", "get-filehash", "get-command", "get-process",
    "select-object", "sort-object", "where-object", "measure-object",
    "format-table", "format-list", "convertto-json",
    "date", "get-date",
    "true", "false", ":",
}

DELETE_VERBS = {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri",
                "unlink", "trash-put"}

WRITE_VERBS = {
    "mv", "move", "move-item", "cp", "copy", "copy-item", "robocopy", "xcopy",
    "rename-item", "ren", "touch", "mkdir", "md", "new-item", "ln",
    "tee", "tee-object", "set-content", "out-file", "add-content", "clear-content",
    "chmod", "chown", "truncate", "mknod",
}

EXEC_VERBS = {"python", "python3", "py", "node", "ruby", "perl", "php",
              "bash", "sh", "zsh", "pwsh", "powershell", "cmd",
              "invoke-expression", "iex"}

GIT_READ_SUBCMDS = {"status", "log", "diff", "show", "describe", "rev-parse",
                    "ls-files", "blame"}

SHELL_EVAL_PATTERNS = [
    r"\$\(",
    r"`",
    r"<\(",
    r">\(",
]

CONTROL_FLOW_WORDS = {
    "for", "while", "until", "if", "case", "select", "function",
    "do", "done", "then", "fi", "elif", "else", "esac",
}

NULL_TARGETS = {"/dev/null", "nul", "$null", "nul:", "con"}

ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PY_FLAG_RE = re.compile(r"^-?3(\.\d+)?$")


def _is_null_target(path: str) -> bool:
    t = strip_quotes(path).replace("\\", "/").lower()
    return t in NULL_TARGETS or t.endswith("/dev/null")


def split_segments(cmd: str):
    """引号感知地按 ; | & && || 换行 拆分；引号未闭合返回 None。"""
    segs, cur = [], []
    quote = None
    text = cmd or ""
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            cur.append(ch)
            cur.append(text[i + 1])
            i += 2
            continue
        if ch == "&" and cur and cur[-1] == ">":
            cur.append(ch)                   # 2>&1 不是命令分隔符
            i += 1
            continue
        if ch in ("\n", ";", "|", "&"):
            flush = "".join(cur).strip()
            if flush:
                segs.append(flush)
            cur = []
            if ch in ("|", "&") and i + 1 < n and text[i + 1] == ch:
                i += 2                       # 跳过 || / &&
            else:
                i += 1                       # 单 | / 单 & 也作为分隔符
            continue
        cur.append(ch)
        i += 1
    if quote:
        return None
    flush = "".join(cur).strip()
    if flush:
        segs.append(flush)
    return segs


def tokenize(seg: str) -> tuple:
    """把一段命令拆成 (tokens, write_targets)。

    引号内的符号不拆；重定向目标单独收集，写往空设备（/dev/null、nul）的不计。
    """
    tokens, writes = [], []
    cur, quote = [], None
    i, n = 0, len(seg)

    def flush():
        if cur:
            tokens.append(strip_quotes("".join(cur)))
            cur.clear()

    while i < n:
        ch = seg[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                cur.append(seg[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if ch.isspace():
            flush()
            i += 1
            continue
        if ch in (">", "<"):
            flush()
            op = ch
            if i + 1 < n and seg[i + 1] in (">", "|", "&"):
                op += seg[i + 1]
                i += 2
            else:
                i += 1
            if tokens and op.startswith(">") and tokens[-1].isdigit():
                tokens.pop()                 # 2> 的文件描述符前缀
            while i < n and seg[i].isspace():
                i += 1
            target = []
            q2 = None
            while i < n:
                c2 = seg[i]
                if q2:
                    target.append(c2)
                    if c2 == q2:
                        q2 = None
                    i += 1
                    continue
                if c2 in ("'", '"'):
                    q2 = c2
                    target.append(c2)
                    i += 1
                    continue
                if c2.isspace() or c2 in (";", "|", "&", ">"):
                    break
                target.append(c2)
                i += 1
            tgt = strip_quotes("".join(target))
            if op in (">", ">>", ">|") and tgt and not _is_null_target(tgt):
                writes.append(tgt)
            continue
        cur.append(ch)
        i += 1
    flush()
    return tokens, writes


def verb_of(token: str) -> str:
    t = strip_quotes(token).replace("\\", "/").strip()
    t = t.rsplit("/", 1)[-1].lower()
    for suf in (".exe", ".bat", ".cmd", ".ps1"):
        if t.endswith(suf):
            t = t[:-len(suf)]
    return t


# ---------------------------------------------------------------- 变量展开

def _extract_assignments(tokens: list) -> tuple:
    """剥离开头的赋值语句，返回 (剩余 tokens, 字面量赋值表)。

    支持 shell `NAME=value`、`NAME="a b"` 与 PowerShell `$name=value` / `$name = value`。
    """
    toks = list(tokens)
    assigns = {}
    while toks:
        t = toks[0]
        if ASSIGN_RE.match(t) and "=" in t:
            name, value = t.split("=", 1)
            if literal_value(value):
                assigns[name] = value
            toks.pop(0)
            continue
        m = re.match(r"^\$([A-Za-z_][A-Za-z0-9_]*)=(.*)$", t)
        if m:
            if literal_value(m.group(2)):
                assigns[m.group(1).lower()] = m.group(2)
            toks.pop(0)
            continue
        break
    if (len(toks) >= 3
            and re.match(r"^\$[A-Za-z_][A-Za-z0-9_]*$", toks[0])
            and toks[1] == "="):
        name, value = toks[0][1:], toks[2]
        if literal_value(value):
            assigns[name.lower()] = value
        toks = toks[3:]
    return toks, assigns


# ---------------------------------------------------------------- 脚本效果表

def _python_exec_spec(args: list, cwd: str = None, env: dict = None) -> dict:
    """解释器调用：脚本路径与 `python -m` 模块都解析到 script_effects 单一真源。"""
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-V", "--version"):
            return {"cap": "read"}
        if PY_FLAG_RE.match(a):
            i += 1
            continue
        if a == "-m":
            if i + 1 >= len(args):
                return {"cap": "exec"}
            rel = E.resolve_module(args[i + 1], cwd)
            if not rel:
                return {"cap": "exec"}
            rest = [strip_quotes(x) for x in args[i + 2:]]
            return E.dispatch(rel, rest, env or {}) or {"cap": "exec"}
        if a in ("-c", "-e") or a.startswith("-"):
            return {"cap": "exec"}
        break
    if i >= len(args):
        return {"cap": "exec"}                  # 裸解释器进 REPL
    script = args[i]
    rest = [strip_quotes(x) for x in args[i + 1:]]
    rel = E.resolve_script(script, cwd)
    if not rel:
        return {"cap": "exec"}
    return E.dispatch(rel, rest, env or {}) or {"cap": "exec"}


def _is_python(verb: str) -> bool:
    return verb in ("python", "python3", "py") or bool(
        re.match(r"^python\d+(?:\.\d+)?$", verb))


def _powershell_cap(args: list, cwd: str = None, env: dict = None) -> str:
    """PowerShell `-Command` 包装器：仅当内层脚本全为只读时才判 read。

    - 只认 `-Command` / `-c`，其余（-EncodedCommand/-File 等）维持 exec；
    - 内层含嵌套 powershell/pwsh 时不递归，直接 exec（fail-closed）；
    - 内层含写/删/未知命令/命令替换 → analyze 不会给 all_read，仍为 exec。
    """
    lowered = [strip_quotes(a).lower() for a in args]
    script = None
    for i, a in enumerate(lowered):
        if a in ("-command", "-c"):
            script = " ".join(strip_quotes(x) for x in args[i + 1:])
            break
        if a.startswith("-encodedcommand") or a in ("-ec", "-e", "-file", "-f"):
            return "exec"
    if not script or not script.strip():
        return "exec"
    low = script.lower()
    if "powershell" in low or "pwsh" in low:
        return "exec"
    inner = analyze(script)
    if inner.get("ok") and inner.get("all_read"):
        return "read"
    return "exec"


# ---------------------------------------------------------------- 动词细节

def _git_cap(args: list, env: dict) -> dict:
    for i, a in enumerate(args):
        if a == "--output" or a.startswith("--output="):
            if "=" in a:
                raw = a.split("=", 1)[1]
            else:
                raw = args[i + 1] if i + 1 < len(args) else ""
            if not str(raw).strip():
                return {"cap": "write", "targets": [""], "unresolved": True}
            val, unres = expand_target(raw, env or {})
            return {"cap": "write", "targets": [val], "unresolved": unres}
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-C", "-c", "--git-dir", "--work-tree"):
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        rest = args[i:]
        break
    if not rest:
        return {"cap": "unknown", "subcmd": ""}
    sub, tail = rest[0], rest[1:]
    low = sub.lower()
    if sub in GIT_READ_SUBCMDS:
        return {"cap": "read", "subcmd": low}
    if sub == "branch":
        if not tail:
            return {"cap": "read", "subcmd": low}
        allowed = {"-a", "-r", "-v", "--all", "--list", "--show-current"}
        return {"cap": "read" if all(x in allowed for x in tail) else "unknown",
                "subcmd": low}
    if sub == "remote":
        action = ""
        for t in tail:
            if not str(t).startswith("-"):
                action = str(t).lower()
                break
        subcmd = ("remote " + action) if action else "remote"
        if not tail:
            return {"cap": "read", "subcmd": subcmd}
        if tail[0] in ("-v", "--verbose", "show", "get-url"):
            return {"cap": "read", "subcmd": subcmd}
        return {"cap": "unknown", "subcmd": subcmd}
    if sub == "config":
        return {"cap": "read" if len(tail) >= 2 and tail[0] == "--get" else "unknown",
                "subcmd": low}
    return {"cap": "unknown", "subcmd": low}


def _sed_cap(args: list) -> str:
    if any(a in ("-i", "--in-place") or a.startswith("--in-place=")
           or re.match(r"^-[A-Za-z]*i", a) for a in args):
        return "write"
    if any(a in ("-f", "--file") or a.startswith("--file=")
           or re.match(r"^-[A-Za-z]*f", a) for a in args):
        return "unknown"                        # 脚本内容来自文件，无法静态判定
    scripts = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-e", "--expression"):
            if i + 1 < len(args):
                scripts.append(args[i + 1])
            i += 2
            continue
        if a.startswith("--expression="):
            scripts.append(a.split("=", 1)[1])
            i += 1
            continue
        if a.startswith("-"):
            i += 1
            continue
        scripts.append(a)
        break
    for s in scripts:
        if re.search(r"(?:^|[;\n}])\s*(?:[0-9$,]+!?)?\s*[wWe](?:\s|$|/)", s):
            return "unknown"
        if re.search(r"s(.).*?\1[^\s;]*[wWe](?:\s|$)", s):
            return "unknown"
    return "read"


def _split_operands(args: list, value_flags: tuple = ()) -> list:
    ops = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in value_flags:
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        ops.append(a)
        i += 1
    return ops


def _sort_spec(args: list, env: dict) -> dict:
    raw, found, missing = None, False, False
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-o", "--output"):
            found = True
            if i + 1 < len(args):
                raw = args[i + 1]
            else:
                missing = True
            break
        if a.startswith("--output="):
            found = True
            raw = a.split("=", 1)[1]
            break
        if a.startswith("-o") and len(a) > 2:
            found = True
            raw = a[2:]
            break
        i += 1
    if not found:
        return {"cap": "read"}
    if missing or not str(raw or "").strip():
        return {"cap": "write", "targets": [""], "unresolved": True}
    val, unres = expand_target(raw, env or {})
    return {"cap": "write", "targets": [val], "unresolved": unres}


def find_mutating(args: list) -> bool:
    return any(
        a in ("-delete", "-exec", "-execdir", "-ok", "-okdir",
              "-fprint", "-fprint0", "-fprintf", "-fls")
        for a in args
    )


CD_VERBS = ("cd", "set-location", "sl", "chdir", "pushd")
POPD_VERBS = ("popd",)


def _cd_dest(verb: str, args: list, cwd: str) -> str:
    targets = [a for a in args if not a.startswith("-") and not a.startswith("/")]
    targets = [a for a in targets if a not in ("/d",)]
    if not targets:
        return cwd
    dest = strip_quotes(targets[-1]).replace("\\", "/")
    if os.path.isabs(dest):
        return os.path.normpath(dest)
    return os.path.normpath(os.path.join(cwd, dest))


def _finalize_targets(info: dict, env: dict) -> None:
    """汇总该段真实写/删目标，并做静态变量展开。"""
    cap = info.get("cap")
    if cap not in ("write", "delete"):
        info["targets"] = []
        return
    verb = info.get("verb") or ""
    tokens = info.get("tokens") or []
    args = tokens[1:] if tokens else []
    raw_targets = []
    raw_targets.extend(info.get("writes") or [])
    raw_targets.extend(info.get("declared_targets") or [])
    if verb in DELETE_VERBS:
        raw_targets.extend(delete_targets(verb, args))
    elif verb == "find":
        raw_targets.extend(_operands(args))
    elif verb in ("mv", "move", "move-item", "rename-item", "ren"):
        raw_targets.extend(_operands(args))           # 源与目标都算（移动会移走源）
    elif verb in ("cp", "copy", "copy-item", "xcopy", "robocopy"):
        ops = _operands(args)
        if len(ops) >= 2:
            raw_targets.append(ops[-1])               # 复制只关心落点
    elif verb == "sed":
        raw_targets.extend(_operands(args))
    elif verb in WRITE_VERBS:
        raw_targets.extend(_operands(args))
    final = []
    unresolved = bool(info.get("unresolved_writes"))
    for t in raw_targets:
        if not str(t or "").strip():
            continue
        val, unres = expand_target(t, env)
        if unres:
            unresolved = True
        final.append(val)
    info["targets"] = final
    info["unresolved_writes"] = unresolved


def classify_segment(seg: str, cwd: str = None, env: dict = None) -> dict:
    tokens, writes = tokenize(seg)
    raw_tokens = list(tokens)
    env = dict(env or {})
    tokens, assigns = _extract_assignments(tokens)
    for k, v in assigns.items():
        env[k] = v
        env[k.lower()] = v
    info = {
        "raw": seg,
        "verb": "",
        "cap": "unknown",
        "tokens": tokens,
        "all_tokens": raw_tokens,
        "writes": writes,
        "assigns": assigns,
        "script": "",
        "subcmd": "",
        "declared_targets": [],
        "targets": [],
        "unresolved_writes": False,
        "env": env,
    }
    if any(re.search(p, seg) for p in SHELL_EVAL_PATTERNS):
        info["cap"] = "eval"
        return info
    if not tokens:
        if writes:
            info["cap"] = "write"
        else:
            info["cap"] = "read" if assigns else "unknown"
        _finalize_targets(info, env)
        return info
    verb = verb_of(tokens[0])
    args = tokens[1:]
    info["verb"] = verb
    cap = "unknown"
    declared, unresolved, subcmd = None, False, ""
    if verb in DELETE_VERBS:
        cap = "delete"
    elif verb in WRITE_VERBS:
        cap = "write"
    elif verb == "sed":
        cap = _sed_cap(args)
    elif verb == "find":
        cap = "delete" if find_mutating(args) else "read"
    elif verb == "git":
        spec = _git_cap([strip_quotes(a) for a in args], env)
        cap, declared, unresolved = spec.get("cap", "unknown"), spec.get("targets"), spec.get("unresolved", False)
        subcmd = spec.get("subcmd", "")
    elif verb in ("powershell", "pwsh"):
        cap = _powershell_cap(args, cwd, env)
    elif _is_python(verb) or verb in EXEC_VERBS:
        if _is_python(verb):
            spec = _python_exec_spec(args, cwd, env)
        else:
            spec = {"cap": "exec"}
        cap = spec.get("cap", "exec")
        declared = spec.get("targets")
        unresolved = spec.get("unresolved", False)
        info["script"] = spec.get("script", "")
        subcmd = spec.get("subcmd", "")
    elif verb == "uniq":
        ops = _split_operands(args, ("-f", "--skip-fields", "-s", "--skip-chars",
                                     "-w", "--check-chars"))
        if len(ops) >= 2:
            cap, declared = "write", [ops[1]]
        else:
            cap = "read"
    elif verb == "xxd":
        ops = _split_operands(args, ("-c", "-g", "-l", "-s", "-n", "-o",
                                     "-cols", "-groupsize", "-len", "-seek",
                                     "-name", "-offset"))
        if len(ops) >= 2:
            cap, declared = "write", [ops[1]]
        else:
            cap = "read"
    elif verb == "sort":
        spec = _sort_spec(args, env)
        cap, declared, unresolved = spec.get("cap", "read"), spec.get("targets"), spec.get("unresolved", False)
    elif verb == "date":
        if any(a in ("-s", "--set") or a.startswith("--set=") for a in args):
            cap = "write"                      # 设置系统时间不算只读
        else:
            cap = "read"
    elif verb in READ_SIMPLE:
        cap = "read"
    else:
        cap = "unknown"

    if writes and cap in ("read", "unknown"):
        cap = "write"
    info["cap"] = cap
    info["subcmd"] = subcmd
    info["declared_targets"] = declared or []
    info["unresolved_writes"] = bool(unresolved)
    _finalize_targets(info, env)
    return info


def analyze(cmd: str) -> dict:
    """解析整条命令；为每个分段附带执行时的有效工作目录与静态变量环境。

    `cd agent/hook && ...` 这类写法后续分段的相对路径按切换后的目录解析，
    避免相对路径绕过受保护判定。popd 用简单栈恢复。
    """
    segs = split_segments(cmd)
    if segs is None:
        return {"ok": False, "segments": [], "all_read": False}
    cwd = str(C.repo_root())
    env = {}
    stack = []
    segments = []
    for s in segs:
        seg = classify_segment(s, cwd=cwd, env=env)
        seg["cwd"] = cwd
        for k, v in (seg.get("assigns") or {}).items():
            env[k] = v
            env[k.lower()] = v
        verb = seg.get("verb") or ""
        tokens = seg.get("tokens") or []
        args = [strip_quotes(a) for a in tokens[1:]]
        if verb in CD_VERBS:
            dest = _cd_dest(verb, args, cwd)
            if verb == "pushd":
                stack.append(cwd)
            cwd = dest
        elif verb in POPD_VERBS:
            cwd = stack.pop() if stack else cwd
        segments.append(seg)
    return {
        "ok": True,
        "segments": segments,
        "all_read": bool(segments) and all(s["cap"] == "read" for s in segments),
    }


def has_recursive(args: list, verb: str) -> bool:
    for a in args:
        low = a.lower()
        if low in ("--recursive", "-recurse"):
            return True
        if re.match(r"^-[a-z]*r[a-z]*$", low) and verb in ("rm", "rd", "rmdir", "ri"):
            return True
        if low in ("/s",) and verb in ("del", "rd", "rmdir", "erase"):
            return True
    return False


def delete_targets(verb: str, args: list) -> list:
    """提取删除命令的显式目标；跳过选项与 PowerShell 参数名。"""
    out = []
    for a in args:
        low = a.lower()
        if low in ("-path", "-literalpath") and verb in ("remove-item", "ri"):
            continue
        if a.startswith("-"):
            continue
        if a.startswith("/") and verb in ("del", "erase", "rd", "rmdir") and "/" not in a[1:]:
            continue
        if "," in a:
            out.extend(x.strip() for x in a.split(",") if x.strip())
        else:
            out.append(a)
    return [x for x in out if x]


def _operands(args: list) -> list:
    """非选项参数（PowerShell 风格选项以 - 开头，cmd 受保护开关以 / 开头）。"""
    out = []
    for a in args:
        if a.startswith("-"):
            continue
        if a.startswith("/") and "/" not in a[1:] and len(a) == 2:
            continue
        out.append(a)
    return out


def mutation_targets(seg: dict) -> list:
    """该段真正会被写/删/移走的路径（受保护路径检查用）。"""
    if "targets" in seg:
        return list(seg.get("targets") or [])
    verb = seg.get("verb") or ""
    tokens = seg.get("tokens") or []
    args = tokens[1:] if tokens else []
    targets = list(seg.get("writes") or [])
    targets.extend(seg.get("declared_targets") or [])
    if verb in DELETE_VERBS:
        targets.extend(delete_targets(verb, args))
    elif verb == "find":
        targets.extend(_operands(args))
    elif verb in ("mv", "move", "move-item", "rename-item", "ren"):
        targets.extend(_operands(args))
    elif verb in ("cp", "copy", "copy-item", "xcopy", "robocopy"):
        ops = _operands(args)
        if len(ops) >= 2:
            targets.append(ops[-1])
    elif verb == "sed":
        targets.extend(_operands(args))
    elif verb in WRITE_VERBS:
        targets.extend(_operands(args))
    return [t for t in targets if t]
