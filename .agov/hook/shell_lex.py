"""命令词法层：引号/转义感知的分段与分词，供 cmd_policy/fs_guard/gate 共用。

设计（单一真源，避免各判定各自扫描字符串导致引号语义漂移）：
- 词是 `Word(str)`：字符串值是按消费端语义解码后的文本（引号已剥离、字面转义已解码）；
  `templates` 保存 lit/var 片段供 `expand(env)` 做静态变量展开；`has_cmd_sub`、
  `has_glob`、`has_active` 记录活跃动态语法。
- 引号内是字面量：单引号内全部字面量；双引号内仅 `\\$` `` \\` `` `\\"` `\\\\`
  与换行是转义（`\\$` → 字面量 `$`，不参与变量展开）。
- bare 下反斜杠只转义特殊字符（空白、引号、`\\`、`$`、反引号、通配符、重定向与分隔符），
  其余反斜杠按字面保留，兼容 `C:\\work` / `.agov\\hook` 这类 Windows 路径写法。
- 活跃语法：bare/double 中未转义的 `$VAR` / `${...}`、`$(...)`、反引号、`<(`、`>(`；
  通配 `*` `?` 仅在 bare 未转义时生效；引号内 `*` `?` 是字面文件名。
- 重定向目标同样按词解析；写向空设备不计入写入目标。
- 引号未闭合返回 ok=False，由调用方 fail-closed。
"""
from __future__ import annotations

import re

NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
BARE_ESCAPABLE = set(" \t\n\"'\\$`*?()<>|&;,[]{}")
DOUBLE_ESCAPABLE = set('$`"\\\n')
WRITE_REDIRECTS = (">", ">>", ">|", "&>", "&>>")
NULL_TARGETS = {"/dev/null", "nul", "$null", "nul:", "con"}


class Word(str):
    """命令词：str 值已解码；附加模板与动态标记。"""

    def __new__(cls, text, templates=None, has_cmd_sub=False, has_glob=False,
                has_active=False, plain_bare=True, had_quote=False):
        obj = super().__new__(cls, text)
        if templates is None:
            templates = [("lit", text)] if text else []
        obj.templates = list(templates)
        obj.has_cmd_sub = bool(has_cmd_sub)
        obj.has_glob = bool(has_glob)
        obj.has_active = bool(has_active)
        obj.plain_bare = bool(plain_bare)
        obj.had_quote = bool(had_quote)
        return obj

    def expand(self, env=None):
        """静态变量展开；返回 (value, unresolved)。"""
        if self.has_cmd_sub or self.has_glob:
            return str(self), True
        env = env or {}
        out, unresolved = [], False
        for item in self.templates:
            if item[0] == "lit":
                out.append(item[1])
                continue
            _, name, raw = item
            if name:
                if name in env:
                    out.append(env[name])
                    continue
                if name.lower() in env:
                    out.append(env[name.lower()])
                    continue
            out.append(raw)
            unresolved = True
        return "".join(out), unresolved

    def is_dynamic(self) -> bool:
        return bool(self.has_cmd_sub or self.has_glob or self.has_active)

    def assignment(self):
        """识别 shell `NAME=value` / PowerShell `$name=value`；返回 (name, value, literal) 或 None。"""
        tmpl = self.templates
        if not tmpl:
            return None
        rest = None
        name = ""
        if tmpl[0][0] == "lit":
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", tmpl[0][1])
            if m:
                name = m.group(1)
                rest = [("lit", tmpl[0][1][m.end():])] + list(tmpl[1:])
        elif (tmpl[0][0] == "var" and len(tmpl) >= 2
              and tmpl[1][0] == "lit" and tmpl[1][1].startswith("=")):
            cand = tmpl[0][1] or ""
            if NAME_RE.fullmatch(cand):
                name = cand
                rest = [("lit", tmpl[1][1][1:])] + list(tmpl[2:])
        if rest is None:
            return None
        dyn = self.has_cmd_sub or self.has_glob
        texts = []
        for item in rest:
            if item[0] == "lit":
                texts.append(item[1])
            else:
                dyn = True
                texts.append(item[2])
        value = "".join(texts)
        literal = (not dyn) and not re.search(r"[`*?$()<>]", value)
        return name, value, literal


class _Builder:
    __slots__ = ("chars", "templates", "lit", "has_cmd_sub", "has_glob",
                 "has_active", "had_quote", "started")

    def __init__(self):
        self.chars = []
        self.templates = []
        self.lit = []
        self.has_cmd_sub = False
        self.has_glob = False
        self.has_active = False
        self.had_quote = False
        self.started = False

    def add_lit(self, text):
        if not text:
            return
        self.started = True
        self.chars.append(text)
        self.lit.append(text)

    def _flush(self):
        if self.lit:
            self.templates.append(("lit", "".join(self.lit)))
            self.lit = []

    def add_var(self, name, raw):
        self.started = True
        self._flush()
        self.chars.append(raw)
        self.templates.append(("var", name, raw))
        self.has_active = True

    def add_cmdsub(self, raw):
        self.started = True
        self.has_cmd_sub = True
        self.add_lit(raw)

    def add_glob(self, ch):
        self.started = True
        self.has_glob = True
        self.add_lit(ch)

    def finalize(self):
        self._flush()
        return Word("".join(self.chars), self.templates, self.has_cmd_sub,
                    self.has_glob, self.has_active,
                    plain_bare=not self.had_quote, had_quote=self.had_quote)


def _read_dollar(s: str, i: int, n: int, b: _Builder):
    """解析 bare/double 中未转义的 `$`；返回新的下标。"""
    if i + 1 < n and s[i + 1] == "(":
        b.add_cmdsub("$(")
        return i + 2
    if i + 1 < n and s[i + 1] == "{":
        end = s.find("}", i + 2)
        if end != -1:
            inner = s[i + 2:end]
            raw = s[i:end + 1]
            if NAME_RE.fullmatch(inner):
                b.add_var(inner, raw)
            else:
                b.add_var(None, raw)
            return end + 1
        b.add_var(None, "${")
        return i + 2
    m = NAME_RE.match(s, i + 1)
    if m:
        name = m.group(0)
        b.add_var(name, "$" + name)
        return m.end()
    b.add_var(None, "$")
    return i + 1


def _read_word(s: str, i: int):
    """从 i 读取一个词；返回 (Word|None, new_i, ok)。"""
    n = len(s)
    b = _Builder()
    quote = None
    while i < n:
        ch = s[i]
        if quote == "'":
            if ch == "'":
                quote = None
                i += 1
                continue
            b.add_lit(ch)
            i += 1
            continue
        if quote == '"':
            if ch == '"':
                quote = None
                i += 1
                continue
            if ch == "\\" and i + 1 < n:
                nxt = s[i + 1]
                if nxt in DOUBLE_ESCAPABLE:
                    if nxt == "\n":
                        i += 2
                        continue
                    b.add_lit(nxt)
                    i += 2
                    continue
                b.add_lit("\\")
                i += 1
                continue
            if ch == "$":
                i = _read_dollar(s, i, n, b)
                continue
            if ch == "`":
                b.add_cmdsub("`")
                i += 1
                continue
            b.add_lit(ch)
            i += 1
            continue
        # bare
        if ch in "<>" and i + 1 < n and s[i + 1] == "(":
            b.add_cmdsub(ch + "(")
            i += 2
            continue
        if ch.isspace() or ch in "<>" or ch in ";|&":
            break
        if ch in ("'", '"'):
            quote = ch
            b.had_quote = True
            b.started = True
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt in BARE_ESCAPABLE:
                if nxt == "\n":
                    i += 2
                    continue
                b.add_lit(nxt)
                i += 2
                continue
            b.add_lit("\\")
            i += 1
            continue
        if ch == "$":
            i = _read_dollar(s, i, n, b)
            continue
        if ch == "`":
            b.add_cmdsub("`")
            i += 1
            continue
        if ch in "*?":
            b.add_glob(ch)
            i += 1
            continue
        b.add_lit(ch)
        i += 1
    if quote:
        return None, n, False
    if not b.started:
        return None, i, True
    return b.finalize(), i, True


def _is_null_target(word) -> bool:
    t = str(word or "").replace("\\", "/").lower()
    return t in NULL_TARGETS or t.endswith("/dev/null")


def has_glob(value) -> bool:
    if isinstance(value, Word):
        return value.has_glob
    return any(ch in str(value or "") for ch in "*?")


def _mask_line_data(line: str):
    """扫描一行顶层语法：识别 heredoc 起始与 PowerShell here-string 起始。

    返回 (替换后的行, 待跳过数据区列表)。here-string 起始 `@'` / `@"` 在行尾时
    替换为字面量 `''`，正文行由调用方跳过；heredoc 起始保留原样，正文行由调用方跳过。
    """
    out, pending = [], []
    i, n = 0, len(line)
    quote = None
    while i < n:
        ch = line[i]
        if quote:
            out.append(ch)
            if quote == "'":
                if ch == "'":
                    quote = None
                i += 1
                continue
            if ch == "\\" and i + 1 < n:
                out.append(line[i + 1])
                i += 2
                continue
            if ch == '"':
                quote = None
            i += 1
            continue
        if ch == "@" and i + 1 < n and line[i + 1] in ("'", '"'):
            q = line[i + 1]
            if not line[i + 2:].strip():
                out.append("''")
                pending.append(("herestring", q + "@", False))
                i = n
                continue
        if ch == "<" and i + 1 < n and line[i + 1] == "<" and not line.startswith("<<<", i):
            j = i + 2
            strip_tabs = False
            if j < n and line[j] == "-":
                strip_tabs = True
                j += 1
            while j < n and line[j] in " \t":
                j += 1
            if j < n and line[j] in ("'", '"'):
                q = line[j]
                j += 1
                start = j
                while j < n and line[j] != q:
                    j += 1
                delim = line[start:j]
                if j < n:
                    j += 1
            else:
                start = j
                while j < n and line[j] not in " \t\r\n;|&<>()":
                    j += 1
                delim = line[start:j]
            if delim:
                pending.append(("heredoc", delim, strip_tabs))
            out.append(line[i:j])
            i = j
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            out.append(ch)
            out.append(line[i + 1])
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out), pending


def _mask_data_regions(text: str) -> str:
    """把 heredoc 正文与 PowerShell here-string 正文替换成空行。

    数据区内容不是 shell 命令：避免正文里的 `>` / `|` / 换行被当作重定向或新命令。
    """
    if not text or ("<<" not in text and "@'" not in text and '@"' not in text):
        return text
    lines = text.splitlines(keepends=True)
    out, pending = [], []
    for line in lines:
        nl = "\n" if line.endswith("\n") else ""
        body = line[:-1] if line.endswith("\n") else line
        if body.endswith("\r"):
            body = body[:-1]
        if pending:
            kind, delim, strip_tabs = pending[0]
            if kind == "heredoc":
                cmp = body.lstrip("\t") if strip_tabs else body
                if cmp == delim:
                    pending.pop(0)
            elif body.lstrip().startswith(delim):
                pending.pop(0)
            out.append(nl)
            continue
        masked, found = _mask_line_data(body)
        out.append(masked + nl)
        pending.extend(found)
    return "".join(out)


def split_segments(cmd: str):
    """引号/转义感知地按顶层 ; | & && || 换行拆分（括号内不拆）；引号未闭合返回 None。

    heredoc 正文与 PowerShell here-string 正文作为数据区留在当前分段里，不按
    换行/管道再拆分；parse_segment 解析时会屏蔽数据区，gate 的 plan 检查仍按
    数据区 fail-closed。
    """
    segs, cur = [], []
    quote = None
    depth = 0
    text = cmd or ""
    i, n = 0, len(text)
    pending = []

    def flush():
        nonlocal cur
        seg = "".join(cur).strip()
        if seg:
            segs.append(seg)
        cur = []

    while i < n:
        if pending:
            j = text.find("\n", i)
            end = j if j != -1 else n
            line = text[i:end]
            cur.append(text[i:j + 1] if j != -1 else text[i:end])
            kind, delim, strip_tabs = pending[0]
            body = line[:-1] if line.endswith("\r") else line
            if kind == "heredoc":
                cmp = body.lstrip("\t") if strip_tabs else body
                matched = (cmp == delim)
            else:
                matched = body.lstrip().startswith(delim)
            if matched:
                pending.pop(0)
            i = j + 1 if j != -1 else n
            if not pending and matched:
                flush()
            continue
        ch = text[i]
        if quote:
            cur.append(ch)
            if quote == "'":
                if ch == "'":
                    quote = None
                i += 1
                continue
            if ch == "\\" and i + 1 < n:
                cur.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                quote = None
            i += 1
            continue
        if ch == "@" and i + 1 < n and text[i + 1] in ("'", '"'):
            j = text.find("\n", i)
            tail = text[i + 2:(j if j != -1 else n)]
            if not tail.strip():
                cur.append(text[i:i + 2])
                pending.append(("herestring", text[i + 1] + "@", False))
                i += 2
                if i < n and text[i] == "\n":
                    cur.append("\n")
                    i += 1
                continue
        if ch == "<" and i + 1 < n and text[i + 1] == "<" and not text.startswith("<<<", i):
            j = i + 2
            strip_tabs = False
            if j < n and text[j] == "-":
                strip_tabs = True
                j += 1
            while j < n and text[j] in " \t":
                j += 1
            if j < n and text[j] in ("'", '"'):
                q = text[j]
                j += 1
                start = j
                while j < n and text[j] not in (q, "\n"):
                    j += 1
                delim = text[start:j]
                if j < n and text[j] == q:
                    j += 1
            else:
                start = j
                while j < n and text[j] not in " \t\r\n;|&<>()":
                    j += 1
                delim = text[start:j]
            cur.append(text[i:j])
            if delim:
                pending.append(("heredoc", delim, strip_tabs))
            i = j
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
            cur.append(ch)
            i += 1
            continue
        if ch == "(":
            depth += 1
            cur.append(ch)
            i += 1
            continue
        if ch == ")" and depth > 0:
            depth -= 1
            cur.append(ch)
            i += 1
            continue
        if ch in ("\n", ";", "|", "&"):
            if depth > 0:
                cur.append(ch)
                i += 1
                continue
            if ch == "\n" and pending:
                cur.append(ch)
                i += 1
                continue
            flush()
            if ch in ("|", "&") and i + 1 < n and text[i + 1] == ch:
                i += 2
            else:
                i += 1
            continue
        cur.append(ch)
        i += 1
    if quote:
        return None
    flush()
    return segs


def parse_segment(seg: str) -> dict:
    """解析一段命令：返回 tokens / writes / redirects / has_cmd_sub / ok。"""
    raw_seg = seg
    seg = _mask_data_regions(seg)
    has_data_region = seg != raw_seg
    words, writes, redirects = [], [], []
    has_cmd_sub = False
    i, n = 0, len(seg)
    last_word_end = -1
    ok = True
    while i < n:
        ch = seg[i]
        if ch.isspace():
            i += 1
            continue
        if ch in "<>":
            if i + 1 < n and seg[i + 1] == "(":
                w, j, ok = _read_word(seg, i)
                if not ok:
                    break
                if w is None:
                    i += 1
                    continue
                words.append(w)
                if w.has_cmd_sub:
                    has_cmd_sub = True
                last_word_end = j
                i = j
                continue
            if (words and words[-1].isdigit() and words[-1].plain_bare
                    and last_word_end == i):
                words.pop()
            op = ch
            i += 1
            if i < n and seg[i] in (">", "|", "&", "<"):
                op += seg[i]
                i += 1
                if op == "<<" and i < n and seg[i] in ("-", "<"):
                    op += seg[i]
                    i += 1
            while i < n and seg[i].isspace():
                i += 1
            if i < n and seg[i] not in "<>":
                tw, j, ok = _read_word(seg, i)
                if not ok:
                    break
                if tw is not None:
                    redirects.append((op, tw))
                    if tw.has_cmd_sub:
                        has_cmd_sub = True
                    if op in WRITE_REDIRECTS and str(tw) and not _is_null_target(tw):
                        writes.append(tw)
                    i = j
            continue
        w, j, ok = _read_word(seg, i)
        if not ok:
            break
        if w is None:
            i = max(j, i + 1)
            continue
        words.append(w)
        if w.has_cmd_sub:
            has_cmd_sub = True
        last_word_end = j
        i = j
    return {"ok": ok, "tokens": words, "writes": writes,
            "redirects": redirects, "has_cmd_sub": has_cmd_sub,
            "has_data_region": has_data_region}
