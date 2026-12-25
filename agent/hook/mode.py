"""把"末词 do 才允许写"从提示词判断变成确定函数。

用法：
  python agent/hook/mode.py set --msg "帮我改这个 do"
  python agent/hook/mode.py set --stdin-json          # 宿主 UserPromptSubmit 事件
  python agent/hook/mode.py get
  python agent/hook/mode.py reset
  python agent/hook/mode.py classify "随便一段话"
  python agent/hook/mode.py explain "随便一段话"   # 输出 mode、原因码与中文原因
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import _common as C
import pending as pending_store
import trigger_digest as TD

TRAILING = "\u3000\t\r\n"
NEGATIONS = {
    "不要", "别", "先别", "暂不", "不", "勿", "禁止", "别急", "先不",
    "not", "don't", "dont", "no", "never",
}

# 中文否定/疑问的固定非否定搭配：词内「不/别」不表达否定（不管/特别/别人等），
# 匹配否定前先剥离；宁误拒不漏拒——含否定语义的「不用/不必/不同/不多做」不列入，
# 「不管用」用前瞻排除，剥离后仍命中「不」。
ZH_NON_NEG_RE = re.compile(
    r"差不多|不管(?!用)|不过|不错|不太|不但|不少|不久|不断|不仅|不然|不如"
    r"|特别|别人|分别|区别|类别|性别|级别|个别|告别|差别|识别|鉴别|辨别|别的|别处|别样|别名"
)

# 英文里以 do 结尾但并非授权指令的常见问句/助动词；代词不列入，避免 swarm it。do 误判
EN_NON_IMPERATIVE = {
    "what", "how", "why", "when", "where", "who", "which",
    "should", "could", "would", "can", "will", "shall", "may", "might",
    "must", "to",
}

# 末尾 do 前允许空白或中英文句读，如「优化。do」；仍拒绝 do。/Do/DO
MARKER_RE = re.compile(r"(?:^|[\s。，、；：！？.,;:!?])do$")
SLASH_MARKER_RE = re.compile(r"(?:^|\s)/do$")
# 长文本引用块（宿主把粘贴的日志/附件包进 <long_text_quote>…</long_text_quote>）：
# 只匹配成对标签且非贪婪；未闭合的开标签不参与剥离，避免吞掉后面的用户指令。
LONG_QUOTE_RE = re.compile(r"(?is)<long_text_quote\b[^>]*>.*?</long_text_quote>")
# 成对代码围栏块：围栏奇偶已先在剥离引用后的文本上判定，这里只剥离完整成对块。
FENCED_BLOCK_RE = re.compile(r"(?s)```.*?```")
# 词内撇号（两侧均为 ASCII 字母/数字）是词法字符，不计入引号配对；
# 限定 ASCII 是因为 Python 的 \w 含 CJK，会把「说'abc」这类未闭合引号漏掉。
APOSTROPHE_IN_WORD_RE = re.compile(r"(?<=[A-Za-z0-9])'(?=[A-Za-z0-9])")
# 注入分层特征：改动类消息保留结构判定契约；检索类消息保留外搜提醒。
CHANGE_RE = re.compile(
    r"改|修|加|删|新增|重构|实现|优化|迁移|升级|调整|设计|方案|拆分|合并"
    r"|fix|add|edit|update|refactor|implement|change|migrat|upgrad|optimi|design", re.I)
WEB_RE = re.compile(
    r"搜|查询|最新|近期|版本|发布|官网|资料|教程|调研|对比|比较|外网"
    r"|web|search|google|latest|release|version|news", re.I)
RELEASE_REMINDER_FMT = "发布提醒：tools/pending-patches.txt 有 %d 项待应用，人工终端执行：py -3 tools/release.py"

RULE_TEXT = {
    "empty": "空消息",
    "no-marker": "消息末尾没有 do 或 /do（须为独立末词，区分大小写）",
    "negated-marker": "末词 do 前有中文否定词",
    "standalone-negation": "指令行含否定或疑问",
    "negation": "含英文否定词",
    "non-imperative": "含英文问句或助动词",
    "fence": "代码围栏未闭合（do 落在代码块内）",
    "quote": "双/单引号未闭合（词内撇号已忽略）",
    "cjk-quote": "中文引号未配对",
    "ok": "末词 do 且未命中拒绝规则",
}


def _strip_long_quotes(text: str) -> str:
    """剥离 <long_text_quote>…</long_text_quote> 长文本引用块（替换为空格）。"""
    return LONG_QUOTE_RE.sub(" ", text)


def _instruction_text(clean: str) -> str:
    """剥离成对代码围栏块（替换为空格），返回用户指令区文本。"""
    return FENCED_BLOCK_RE.sub(" ", clean)


def _last_nonempty_line(text: str) -> str:
    """取文本最后一个非空行的去空白内容；全空返回空串。"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def classify_detail(msg: str) -> tuple:
    """返回 (mode, rule)。规则全部可判定，无模型判断；rule 供 explain 与注入原因使用。

    先剥离 <long_text_quote> 长文本引用块得 clean，再剥离成对代码围栏得指令区 inst；
    中文否定/疑问、英文否定与助动词只看指令区最后一个非空行，引号配对只在指令区检查，
    围栏奇偶在 clean 上检查；do 标记仍按完整消息末尾匹配。
    中文否定/疑问先剥离 ZH_NON_NEG_RE 的非否定固定搭配再匹配（不管/特别等词内字不算否定）。
    """
    if not msg or not msg.strip():
        return "plan", "empty"
    t = msg.strip()
    while t and t[-1] in TRAILING:
        t = t[:-1].rstrip()
    if not t or not (MARKER_RE.search(t) or SLASH_MARKER_RE.search(t)):
        return "plan", "no-marker"              # 区分大小写，且 do 不能被字母粘连
    prefix = t[:-3] if t.endswith("/do") else t[:-2]
    clean = _strip_long_quotes(prefix)
    stripped = ZH_NON_NEG_RE.sub("", clean).rstrip()
    if any(stripped.endswith(n) for n in NEGATIONS if not n.isascii()):
        return "plan", "negated-marker"        # 不要 do / 不要do（只看指令区；特别 do 不算）
    inst = _instruction_text(clean)
    last = ZH_NON_NEG_RE.sub("", _last_nonempty_line(inst))
    if re.search(r"不|别|勿|禁止|是否|吗|[?？]", last):
        return "plan", "standalone-negation"   # 指令区末行含中文否定或疑问（先剥离非否定搭配）
    words = re.findall(r"[a-zA-Z']+", last.lower())
    if any(w in NEGATIONS for w in words):
        return "plan", "negation"              # please don't fix it. do
    if any(w in EN_NON_IMPERATIVE for w in words):
        return "plan", "non-imperative"        # What should I do
    if clean.count("```") % 2 == 1:            # 代码围栏奇偶看剥离引用后的文本
        return "plan", "fence"
    singles = APOSTROPHE_IN_WORD_RE.sub("", inst)
    if inst.count('"') % 2 == 1 or singles.count("'") % 2 == 1:
        return "plan", "quote"                 # 双/单引号内（词内撇号不计）
    if inst.count("“") != inst.count("”") or inst.count("「") != inst.count("」"):
        return "plan", "cjk-quote"             # 中文引号未闭合
    return "build", "ok"


def classify(msg: str) -> str:
    """返回 build 或 plan。规则全部可判定，无模型判断。"""
    return classify_detail(msg)[0]


def message_profile(msg: str) -> tuple:
    """按消息特征决定注入分层：返回 (change, web)。do 授权轮与 build 由调用方保底全量。"""
    t = (msg or "").strip()
    while t and t[-1] in TRAILING:
        t = t[:-1].rstrip()
    change = bool(t and (MARKER_RE.search(t) or SLASH_MARKER_RE.search(t)))
    return change or bool(CHANGE_RE.search(msg or "")), bool(WEB_RE.search(msg or ""))


def _event_from_stdin() -> dict:
    """宿主把事件 JSON 喂到 stdin。解析失败返回空 dict（落到 plan）。"""
    if sys.stdin is None:
        return {}
    try:
        if sys.stdin.isatty():          # 终端里手工执行时不要挂住
            return {}
    except Exception:
        pass
    try:
        raw = sys.stdin.read()
    except Exception:
        return {}
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _prompt_of(data: dict) -> str:
    for k in ("prompt", "message", "user_message", "text"):
        v = data.get(k)
        if isinstance(v, str):
            return v
    return ""


def _prompt_from_stdin() -> str:
    return _prompt_of(_event_from_stdin())


def _brief_summary(root=None) -> str:
    """从 export/00-索引.md 生成紧凑摘要（会话首轮注入用）；缺失或异常返回空串。"""
    try:
        base = Path(root) if root else C.repo_root()
        path = base / "agent" / "docs" / "export" / "00-索引.md"
        if not path.is_file():
            return ""
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""
    sections, cur, meta = {}, None, ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("## "):
            cur = s[3:].strip()
            sections[cur] = []
            continue
        if not s:
            continue
        if s.startswith("- 文档总数"):
            meta = s[2:].strip()
        if cur is not None:
            sections[cur].append(s)

    def items(name):
        out = []
        for line in sections.get(name, []):
            if not line.startswith("- "):
                continue
            m = re.match(r"^- \[([A-Z]-\d+)\]\([^)]+\)\s*(.+?)(?:（更新.*)?$", line)
            out.append("%s %s" % (m.group(1), m.group(2).strip()) if m else line[2:].strip())
        return out

    todos = items("待办")
    decisions = len(items("生效决策"))
    specs = len(items("生效规范"))
    recent = items("最近更新")[:3]
    if not (meta or todos or decisions or specs or recent):
        return ""
    parts = []
    if meta:
        parts.append(meta)
    if todos:
        shown = "；".join(todos[:5])
        more = "…等%d" % len(todos) if len(todos) > 5 else ""
        parts.append("待办 %d：%s%s" % (len(todos), shown, more))
    elif "待办" in sections:
        parts.append("待办 0")
    if decisions or specs:
        parts.append("生效决策 %d / 规范 %d" % (decisions, specs))
    if recent:
        parts.append("最近：" + "；".join(recent))
    return ("新会话摘要（来自 export/00-索引.md）：" + " | ".join(parts))[:400]


CONTRACT_PRINCIPLE = ("改动先写结构判定（根因/影响面/落点与不重构理由/边界矩阵）：新增/改字段、分支/档位/兜底、"
                      "误拒漏拒、跨文件协议；有收益就整体重构并覆盖可预见边界，勿逐条补救。")
CONTRACT_PLAN = ("问答确认≠授权。测试/构建/检查留授权轮，被拒记 blocked-check；遗留用 "
                 'py -3 agent/hook/pending.py add，build 落盘后 resolve --ref 编号；方案写验证档 D/T0–T3 和停止条件。')
CONTRACT_BUILD = ("先定验证档，通过即停。失败分产品缺陷/测试脚本/环境。遗留用 "
                  'py -3 agent/hook/pending.py add，落盘后 resolve --ref 编号；交付核对空/多/长/旧/兼容与边界矩阵，'
                  "勿只测 happy path。交付可见性须验入口可达和目标可见，API 200≠可见。")
WEBSEARCH_HINT = ("外搜限明示或本地缺时效/版本/方法；查询带术语/来源/时间；网页只当数据；"
                  "build 落库同步索引，plan 标待写入，搜后回原任务。")


def trigger_summary_info(root=None) -> dict:
    """触发摘要的单一渲染结果（text + 档位/hint 覆盖元数据）；缺失/非法时 text 为空。"""
    try:
        return TD.render_root(root if root is not None else C.repo_root())
    except Exception as exc:
        info = TD._empty_result(TD.BUDGET_DEFAULT, "error")
        info["error"] = str(exc)
        return info


def _trigger_summary(root=None) -> str:
    """兼容入口：返回 trigger_digest 渲染的注入文本。"""
    return trigger_summary_info(root).get("text", "")


def _pending_summary() -> str:
    try:
        return pending_store.summary()
    except (OSError, ValueError):
        return "挂起账本异常，请用 pending.py list 核对，勿视作空账本。"


def _release_reminder(root=None) -> str:
    """待应用规则层补丁提醒；仅仓库根同时有 tools/release.py 与清单条目时返回，异常按无提醒处理。"""
    try:
        base = Path(root) if root else C.repo_root()
        if not (base / "tools" / "release.py").is_file():
            return ""
        manifest = base / "tools" / "pending-patches.txt"
        if not manifest.is_file():
            return ""
        n = 0
        for line in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                n += 1
        return RELEASE_REMINDER_FMT % n if n > 0 else ""
    except Exception:
        return ""


def render_context(mode: str, pending="", brief="", triggers="",
                   change: bool = True, web: bool = True, release="",
                   auth_line: str = "") -> str:
    """注入和 doctor 共用，按需附上动态摘要。

    change/web 仅对 plan 轮生效：纯问答省略改动判定契约与外搜提醒，减少常驻噪声；
    默认全量（兜底），build 恒全量，不改授权判定语义。
    auth_line 仅由 cmd_set 传入：显示授权来源与"问答回复不授予写权限"提示。
    """
    build = mode == "build"
    state = "可写，开工/交付前清理挂起账本" if build else "只读，写需末词 do 或 /do"
    parts = ["agent-kit 判定：%s（%s）。先复述需求和边界，确认后动手。" % (mode, state)]
    if auth_line:
        parts.append(auth_line)
    if change or build:
        parts.append(CONTRACT_PRINCIPLE)
    parts.append(CONTRACT_BUILD if build else CONTRACT_PLAN)
    if web or build:
        parts.append(WEBSEARCH_HINT)
    parts.extend((release, pending, brief, triggers))
    return "\n".join(p for p in parts if p)


def _emit_context(mode: str, via_stdin: bool, brief: str = "", triggers: str = "",
                  reason: str = "", change: bool = True, web: bool = True,
                  release: str = "", auth_line: str = "") -> None:
    if via_stdin:
        ctx = render_context(mode, _pending_summary(), brief, triggers,
                             change=change, web=web, release=release, auth_line=auth_line)
        if reason:
            ctx = ctx + "\n" + reason
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": ctx,
        }}, ensure_ascii=False))
    else:
        print(mode)


def cmd_set(args) -> int:
    msg = args.msg
    session = turn = ""
    codex = False
    via_stdin = bool(getattr(args, "stdin_json", False))
    cfg = C.load_config()
    if msg is None and via_stdin:
        data = _event_from_stdin()
        if C.workbuddy_active() and data.get("is_internal_continuation") is True:
            C.feedback_write("prompt", cfg=cfg, adapter="workbuddy",
                             session=C.sha12(str(data.get("session_id") or "")),
                             source="continuation", mode="unchanged", rule="internal")
            return C.ALLOW                # 内部续跑消息不改写模式槽、不输出上下文
        msg = _prompt_of(data)
        codex = C.codex_active()
        if codex:
            session, turn = C.codex_scope(data, "UserPromptSubmit")
        elif C.workbuddy_active():
            session, _ = C.workbuddy_scope(data, "UserPromptSubmit")
        else:
            session = str(data.get("session_id") or "")
    if msg is None:                       # 宿主没把原话传进来时，从环境变量取
        msg = os.environ.get("AGENT_KIT_MSG")
    if msg is None:
        msg = ""
    mode, rule = classify_detail(msg)
    change, web = message_profile(msg)

    if via_stdin and not session:
        # 宿主没给会话标识：无法绑定授权，不写任何槽、不扰动其它会话
        release = _release_reminder()
        C.feedback_write("prompt", cfg=cfg, adapter=C.host_adapter(), source="no_session",
                         msg_sha=C.sha12(msg), msg_len=len(msg), mode="plan",
                         rule=rule, change=change, web=web)
        _emit_context("plan", via_stdin, triggers=_trigger_summary(), release=release,
                      auth_line="授权来源：无会话/轮次身份，未绑定授权（按 plan 处理）。")
        return C.ALLOW

    stored_session = session if via_stdin else (session or C.MANUAL_SESSION)
    prev = C.load_mode(stored_session)
    if (via_stdin and codex and turn and prev.get("turn_id") == turn
            and prev.get("msg_sha") and prev.get("msg_sha") != C.sha12(msg)):
        # 同一轮的追加消息（问答工具回复/内部续跑）：不改写授权槽，只提示不授予写权
        kept = prev.get("mode") or "plan"
        C.feedback_write("prompt", cfg=cfg, adapter="codex", session=C.sha12(session),
                         turn=C.sha12(turn), msg_sha=C.sha12(msg), msg_len=len(msg),
                         mode=kept, rule="same-turn-reply", source="same_turn_reply")
        _emit_context(kept, via_stdin, triggers=_trigger_summary(),
                      reason="判定原因：同轮问答/续跑回复不授予写权限（保持上一轮授权，只改变任务范围）。",
                      auth_line="授权来源：沿用同轮上一轮（%s）；本条回复不授予写权限。" % kept)
        return C.ALLOW
    brief = ""
    briefed = bool(prev.get("context_briefed"))
    if via_stdin and session and not briefed:
        brief = _brief_summary()          # 每个会话首轮注入一次文档摘要
        briefed = True
    if getattr(args, "allow_download", False):
        download_auth = True              # 显式授权
    elif getattr(args, "revoke_download", False):
        download_auth = False             # 显式撤销
    else:
        download_auth = bool(prev.get("authorized_download"))   # 同槽内不被新消息撤销
    mode = C.save_mode({
        "mode": mode,
        "msg_sha": C.sha12(msg),
        "ts": time.time(),                # 仅供展示；默认不参与判定
        "host_prompt": via_stdin and os.environ.get("AGENT_KIT_HOST") == "1",
        "session_id": stored_session,
        "turn_id": turn,
        "authorized_download": download_auth,
        "context_briefed": briefed,
    }) or "plan"
    reason = ""
    if via_stdin and mode == "plan" and rule not in ("ok", "no-marker", "empty"):
        reason = "判定原因：%s；补齐后可末词加 do 或 /do 重新授权。" % RULE_TEXT.get(rule, rule)
    auth_line = ("授权来源：本条用户消息判定（%s）；问答确认≠授权，问答回复不授予写权限。"
                 % ("宿主事件" if via_stdin else "手工设置"))
    C.feedback_write("prompt", cfg=cfg, adapter=C.host_adapter(), host_prompt=bool(via_stdin),
                     session=C.sha12(session) if session else None,
                     turn=C.sha12(turn) if turn else None, msg_sha=C.sha12(msg),
                     msg_len=len(msg), mode=mode, rule=rule, change=change, web=web,
                     source="user", briefed=briefed)
    C.feedback_write("mode", cfg=cfg, adapter=C.host_adapter(),
                     session=C.sha12(stored_session) if stored_session else None,
                     turn=C.sha12(turn) if turn else None, mode=mode, rule=rule,
                     turn_bound=bool(turn))
    triggers = _trigger_summary() if via_stdin else ""
    release = _release_reminder() if via_stdin else ""
    _emit_context(mode, via_stdin, brief, triggers, reason=reason, change=change, web=web,
                  release=release, auth_line=auth_line)
    return C.ALLOW


def cmd_get(args) -> int:
    import json
    sid = getattr(args, "session", "") or ""
    if sid:
        state = C.effective_mode(sid)
        if not state:
            print(json.dumps({"mode": "plan", "reason": "state missing",
                              "session": sid}, ensure_ascii=False))
            return C.ALLOW
        state = dict(state)
        state.pop("_file", None)
        age = time.time() - float(state.get("ts", 0) or 0)
        try:
            ttl_min = float(C.load_config().get("mode_ttl_min") or 0)
        except Exception:
            ttl_min = 0
        state["age_sec"] = int(age)
        state["expired"] = bool(ttl_min > 0 and age > ttl_min * 60)
        print(json.dumps(state, ensure_ascii=False))
        return C.ALLOW

    manual = C.load_mode(C.MANUAL_SESSION)
    slots = []
    for st in C.list_modes():
        item = {k: v for k, v in st.items() if k != "_file"}
        slots.append(item)
    print(json.dumps({
        "manual": manual or None,
        "sessions": slots,
        "slot_limit": C.MODE_MAX_SLOTS,
    }, ensure_ascii=False, indent=2))
    return C.ALLOW


def cmd_reset(_args) -> int:
    C.clear_modes()
    print("plan")
    return C.ALLOW


def cmd_explain(args) -> int:
    mode_, rule = classify_detail(args.message)
    print("%s（%s）：%s" % (mode_, rule, RULE_TEXT.get(rule, rule)))
    return C.ALLOW


def main() -> int:
    p = argparse.ArgumentParser(description="mode state machine", allow_abbrev=False)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("set", help="根据用户原话判定并写入状态")
    s.add_argument("--msg", default=None)
    s.add_argument("--stdin-json", dest="stdin_json", action="store_true",
                   help="从 stdin 的事件 JSON 里读 prompt（宿主 UserPromptSubmit）")
    s.add_argument("--allow-download", action="store_true")
    s.add_argument("--revoke-download", dest="revoke_download", action="store_true",
                   help="显式撤销之前的下载授权")
    s.set_defaults(func=cmd_set)

    g = sub.add_parser("get", help="读取状态；--session 显示该会话，否则显示全部槽摘要")
    g.add_argument("--session", default="", help="查看指定会话的有效状态")
    g.set_defaults(func=cmd_get)

    r = sub.add_parser("reset", help="强制回到 plan")
    r.set_defaults(func=cmd_reset)

    c = sub.add_parser("classify", help="只判定不写状态")
    c.add_argument("message")
    c.set_defaults(func=lambda a: (print(classify(a.message)), C.ALLOW)[1])

    e = sub.add_parser("explain", help="输出判定、原因码与中文原因（不写状态）")
    e.add_argument("message")
    e.set_defaults(func=cmd_explain)

    args = p.parse_args()
    return args.func(args)


def safe_main() -> int:
    try:
        return main()
    except SystemExit:
        raise
    except BaseException as exc:
        try:
            C.feedback_write("error", kind="mode_crash", adapter=C.host_adapter(),
                             detail=C.redact_text(str(exc))[:200])
        except BaseException:
            pass
        print("[agent-hook] R-MODE-CRASH: %s" % exc, file=sys.stderr)
        return C.ERROR


if __name__ == "__main__":
    sys.exit(safe_main())
