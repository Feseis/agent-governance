"""把"末词 do 才允许写"从提示词判断变成确定函数。

用法：
  python agent/hook/mode.py set --msg "帮我改这个 do"
  python agent/hook/mode.py set --stdin-json          # 宿主 UserPromptSubmit 事件
  python agent/hook/mode.py get
  python agent/hook/mode.py reset
  python agent/hook/mode.py classify "随便一段话"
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

TRAILING = "\u3000\t\r\n"
NEGATIONS = {
    "不要", "别", "先别", "暂不", "不", "勿", "禁止", "别急", "先不",
    "not", "don't", "dont", "no", "never",
}

# 英文里以 do 结尾但并非授权指令的常见问句/助动词；代词不列入，避免 swarm it。do 误判
EN_NON_IMPERATIVE = {
    "what", "how", "why", "when", "where", "who", "which",
    "should", "could", "would", "can", "will", "shall", "may", "might",
    "must", "to",
}

# 末尾 do 前允许空白或中英文句读，如「优化。do」；仍拒绝 do。/Do/DO
MARKER_RE = re.compile(r"(?:^|[\s。，、；：！？.,;:!?])do$")
SLASH_MARKER_RE = re.compile(r"(?:^|\s)/do$")


def classify(msg: str) -> str:
    """返回 build 或 plan。规则全部可判定，无模型判断。"""
    if not msg or not msg.strip():
        return "plan"
    t = msg.strip()
    while t and t[-1] in TRAILING:
        t = t[:-1].rstrip()
    if not t or not (MARKER_RE.search(t) or SLASH_MARKER_RE.search(t)):
        return "plan"                          # 区分大小写，且 do 不能被字母粘连
    pos = len(t) - 2
    prefix = t[:pos]
    stripped = prefix.rstrip()
    if any(stripped.endswith(n) for n in NEGATIONS if not n.isascii()):
        return "plan"                          # 不要 do / 不要do
    words = re.findall(r"[a-zA-Z']+", prefix.lower())
    if words and (words[-1] in NEGATIONS
                  or any(w in EN_NON_IMPERATIVE for w in words)):
        return "plan"                          # do not do / What should I do
    if prefix.count("```") % 2 == 1:           # 代码块内
        return "plan"
    if prefix.count('"') % 2 == 1 or prefix.count("'") % 2 == 1:
        return "plan"                          # 双/单引号内
    if prefix.count("“") != prefix.count("”") or prefix.count("「") != prefix.count("」"):
        return "plan"                          # 中文引号未闭合
    return "build"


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


TRIGGER_PREFIX = "知识库触发提示（triggers.json）："
TRIGGER_ACTIONS_NOTE = "；actions 需自查，不自动判定"
TRIGGER_TAIL = "；确无匹配写明依据，不得静默跳过（仅提示，非强制拦截）"

CONTRACT_PRINCIPLE = "问题处理：先查根因；能从结构或机制上解决就整体重构，并覆盖可预见情形，不做逐条补救式修改。"
CONTRACT_PLAN = "问答确认≠授权；项目测试/构建/自定义检查留授权轮，被拒记 blocked-check 挂起项。"
PENDING_HINT = ("挂起项登记：py -3 agent/hook/pending.py add --kind "
                "todo|deferred|placeholder|limit|defect|blocked-check --text \"…\""
                "（list 查看；build 落盘后 resolve --ref <编号>）。")


def _short_scope(scope: str) -> str:
    """把 scope glob 压缩成用于 L2 保底的短关键词。"""
    s = str(scope or "").replace("\\", "/").strip().strip("/")
    changed = True
    while changed:
        changed = False
        for pre in ("**/", "*/"):
            if s.startswith(pre):
                s = s[len(pre):]
                changed = True
    changed = True
    while changed:
        changed = False
        for suf in ("/**", "/*"):
            if s.endswith(suf):
                s = s[:-len(suf)]
                changed = True
    if not s or s in ("*", "**"):
        return ""
    if "/" in s:
        s = s.rsplit("/", 1)[-1]
    return s


def _trigger_summary(root=None) -> str:
    """从 agent/knowledge/triggers.json 生成触发摘要（每次用户消息注入用）；缺失或异常返回空串。

    无损降级：按 id 排序；完整格式 >300 字则改紧凑格式；仍超则优先全部库 id + 每库短 hint（无 hint 用短 scope 关键词）；
    再放不下退回短 scope 关键词，最后只保留全部库 id + 清单路径。任何库 id 都不丢失，不整串截断。
    `hint` 是可注入的结构化短约束；`note` 仅人读、不注入。
    """
    try:
        base = Path(root) if root else C.repo_root()
        path = base / "agent" / "knowledge" / "triggers.json"
        if not path.is_file():
            return ""
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1:
            return ""
        libs = data.get("libraries")
        if not isinstance(libs, list):
            return ""
    except Exception:
        return ""
    entries = []
    for item in libs:
        if not isinstance(item, dict):
            continue
        lib_id = str(item.get("id") or "").strip()
        if not lib_id:
            continue
        scopes = [str(s).strip() for s in (item.get("scope") or [])
                  if isinstance(s, str) and s.strip()]
        actions = [str(a).strip() for a in (item.get("actions") or [])
                   if isinstance(a, str) and a.strip()]
        entry = [Path(str(e).strip()).name for e in (item.get("entry") or [])
                 if isinstance(e, str) and e.strip()]
        raw_hint = item.get("hint")
        hint = ""
        if isinstance(raw_hint, str):
            hint = re.sub(r"\s+", " ", raw_hint).strip()[:60]
        if not scopes and not actions:
            continue
        entries.append((lib_id, scopes, actions, entry, hint))
    if not entries:
        return ""
    entries.sort(key=lambda x: x[0])

    # L0 完整格式
    parts = []
    for lib_id, scopes, actions, entry, hint in entries:
        targets = []
        if scopes:
            targets.append("写 " + "、".join(scopes))
        if actions:
            targets.append("动作 " + "/".join(actions) + "（需自查）")
        seg = "%s → %s" % ("；".join(targets), lib_id)
        suffix = []
        if entry:
            suffix.append("先读 " + "、".join(entry) + "，列 3–8 条候选")
        if hint:
            suffix.append("约束：" + hint)
        if suffix:
            seg += "（" + "；".join(suffix) + "）"
        parts.append(seg)
    full = TRIGGER_PREFIX + "；".join(parts) + TRIGGER_TAIL
    if len(full) <= 300:
        return full

    # L1 紧凑格式（去套话与入口文件名）
    compact_parts = []
    for lib_id, scopes, actions, entry, hint in entries:
        bits = []
        if scopes:
            bits.append(",".join(scopes))
        if actions:
            bits.append("动作:" + "/".join(actions))
        if hint:
            bits.append("约束:" + hint)
        compact_parts.append("%s[%s]" % (lib_id, ";".join(bits)))
    compact = (TRIGGER_PREFIX + "；".join(compact_parts) +
               "；命中先读 00-使用说明.md 与 00-索引.md，列 3–8 条候选" +
               TRIGGER_ACTIONS_NOTE + TRIGGER_TAIL)
    if len(compact) <= 300:
        return compact

    # L2 保底：优先全部库 id + 每库 hint（无 hint 用短 scope 关键词），再退回短 scope 关键词，最后只留 id
    base_tail = ("；详见 agent/knowledge/triggers.json，命中先读 00-使用说明.md 与 00-索引.md，列 3–8 条候选" +
                 TRIGGER_ACTIONS_NOTE + TRIGGER_TAIL)

    def _tagged(one_only: bool, use_hint: bool = False) -> str:
        pieces = []
        for lib_id, scopes, actions, _entry, hint in entries:
            tags = []
            if use_hint and hint:
                tags = [hint]
            else:
                for s in scopes:
                    kw = _short_scope(s)
                    if kw and kw not in tags:
                        tags.append(kw)
                if not tags and actions:
                    tags = ["动作:" + "/".join(actions)]
                if one_only and len(tags) > 1:
                    tags = [min(tags, key=lambda x: (len(x), x))]
            pieces.append("%s[%s]" % (lib_id, ",".join(tags)) if tags else lib_id)
        return TRIGGER_PREFIX + "全部库：" + "、".join(pieces) + base_tail

    tiers = []
    if any(item[4] for item in entries):
        tiers.extend([(False, True), (True, True)])
    tiers.extend([(False, False), (True, False)])
    for one_only, use_hint in tiers:
        cand = _tagged(one_only, use_hint)
        if len(cand) <= 300:
            return cand

    ids = "、".join(lib_id for lib_id, _, _, _, _ in entries)
    return TRIGGER_PREFIX + "全部库：" + ids + base_tail


def _pending_summary() -> str:
    try:
        return pending_store.summary()
    except Exception:
        return ""


def _emit_context(mode: str, via_stdin: bool, brief: str = "", triggers: str = "") -> None:
    if via_stdin:                        # 作为附加上下文告诉模型当前阶段
        if mode == "build":
            state_line = "可写；先复述需求理解与边界，确认后再动手；开工/交付前先 drain 挂起账本"
        else:
            state_line = "只读，改动需消息末词为 do 或 /do；先复述需求理解与边界，确认后再动手"
        ctx = "agent-kit 判定：%s（%s）\n%s" % (mode, state_line, CONTRACT_PRINCIPLE)
        if mode == "plan":
            ctx += "\n" + CONTRACT_PLAN
        ctx += "\n" + PENDING_HINT
        pending_text = _pending_summary()
        if pending_text:
            ctx += "\n" + pending_text
        if brief:
            ctx += "\n" + brief
        if triggers:
            ctx += "\n" + triggers
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": ctx,
        }}, ensure_ascii=False))
    else:
        print(mode)


def cmd_set(args) -> int:
    msg = args.msg
    session = ""
    via_stdin = bool(getattr(args, "stdin_json", False))
    if msg is None and via_stdin:
        data = _event_from_stdin()
        msg = _prompt_of(data)
        session = str(data.get("session_id") or "")
    if msg is None:                       # 宿主没把原话传进来时，从环境变量取
        msg = os.environ.get("AGENT_KIT_MSG")
    if msg is None:
        msg = ""
    mode = classify(msg)

    if via_stdin and not session:
        # 宿主没给会话标识：无法绑定授权，不写任何槽、不扰动其它会话
        _emit_context("plan", via_stdin, triggers=_trigger_summary())
        return C.ALLOW

    stored_session = session if via_stdin else (session or C.MANUAL_SESSION)
    prev = C.load_mode(stored_session)
    brief = ""
    briefed = bool(prev.get("context_briefed"))
    if via_stdin and session and not briefed:
        brief = _brief_summary()          # 每个会话首轮注入一次文档摘要
        briefed = True
    if getattr(args, "allow_download", False):
        auth = True                       # 显式授权
    elif getattr(args, "revoke_download", False):
        auth = False                      # 显式撤销
    else:
        auth = bool(prev.get("authorized_download"))   # 同槽内不被新消息撤销

    C.save_mode({
        "mode": mode,
        "msg_sha": C.sha12(msg),
        "ts": time.time(),                # 仅供展示；默认不参与判定
        "tail": msg.strip()[-40:],
        "session_id": stored_session,
        "authorized_download": auth,
        "context_briefed": briefed,
    })
    triggers = _trigger_summary() if via_stdin else ""
    _emit_context(mode, via_stdin, brief, triggers)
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

    args = p.parse_args()
    return args.func(args)


def safe_main() -> int:
    try:
        return main()
    except SystemExit:
        raise
    except BaseException as exc:
        print("[agent-hook] R-MODE-CRASH: %s" % exc, file=sys.stderr)
        return C.ERROR


if __name__ == "__main__":
    sys.exit(safe_main())
