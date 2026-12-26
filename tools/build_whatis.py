#!/usr/bin/env python3
"""从规则真源生成对外标识页 docs/what-is-agent-governance.html。

页面内嵌的判定正则、注入文案与拦截样例全部来自 .agov/hook/mode.py 与 gate.py，
避免对外标识页与真实规则悄悄漂移。

用法：
  python tools/build_whatis.py             # 重新生成页面
  python tools/build_whatis.py --check     # 校验入库页面是否仍与真源一致（过期退出 1）
  python tools/build_whatis.py --dump-data # 打印内嵌数据（排障）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK_DIR = ROOT / ".agov" / "hook"
TEMPLATE = ROOT / "tools" / "whatis_template.html"
OUTPUT = ROOT / "docs" / "what-is-agent-governance.html"
PLACEHOLDER = "/*__WHATIS_DATA__*/null"

# 与 mode.py 逐字一致的外层文案（生成时校验 mode.py 源码确实包含这些片段）
AUTH_HOST = "授权来源：本条用户消息判定（宿主事件）；问答回复不授予写权限。"
AUTH_NO_SESSION = "授权来源：无会话/轮次身份，未绑定授权（按 plan 处理）。"
AUTH_SAME_TURN = "授权来源：沿用同轮上一轮（%s）；本条回复不授予写权限。"
SAME_TURN_REASON = ("判定原因：同轮问答/续跑回复不授予写权限（保持上一轮授权，只改变任务范围）。")
SRC_TOKENS = (
    "授权来源：本条用户消息判定（%s）；问答回复不授予写权限。",
    "授权来源：无会话/轮次身份，未绑定授权（按 plan 处理）。",
    "授权来源：沿用同轮上一轮（%s）；本条回复不授予写权限。",
    SAME_TURN_REASON,
    "is_internal_continuation",
)

PENDING_FIXTURE = (
    "挂起账本 2 项：P-901[proposed] 补全示例项目的知识库触发摘要→.agov/knowledge；"
    "P-902[proposed] 复核示例宿主工具覆盖清单→.agov/hook/README.md"
    "（完整：py -3 .agov/hook/pending.py list）"
)
BRIEF_FIXTURE = (
    "新会话摘要（来自 export/00-索引.md）：文档总数：88（非历史 86 / 历史 2） | "
    "待办 9：T-026 示例待办；T-027 示例待办…等 9 | 生效决策 50 / 规范 3 | "
    "最近：T-036 示例；D-052 示例；T-035 示例"
)

MESSAGE_SAMPLES = [
    {"id": "chat", "label": "纯问答", "msg": "帮我看一下这个函数是做什么的", "preset": True,
     "note": "没有改动类词、没有检索类词、没有路径：plan 且只留最小约束（省去结构判定契约与外搜提醒）。"},
    {"id": "path-hit", "label": "路径/文件命中", "msg": "看看 .ai/tools/entity-editor.html 是什么", "preset": False,
     "note": "命中路径/文件类型 → 改动类消息（全文扫描，不截前缀）：plan 也带结构判定契约。"},
    {"id": "change-plain", "label": "改动请求（无 do）", "msg": "帮我把登录模块重构一下", "preset": True,
     "note": "含「重构」→ 改动类消息：plan 但仍带结构判定契约。"},
    {"id": "change-do", "label": "末尾 do", "msg": "帮我把登录模块重构一下 do", "preset": True,
     "note": "末词是独立 do → build；build 恒全量注入。"},
    {"id": "slash-do", "label": "末尾 /do", "msg": "帮我把登录模块重构一下 /do", "preset": False,
     "note": "斜杠形式 /do 同样有效。"},
    {"id": "punct-do", "label": "句读后 do", "msg": "帮我修一下 README。do", "preset": False,
     "note": "do 前允许中文句读或空白。"},
    {"id": "do-dot", "label": "do。不生效", "msg": "把这个函数改一下 do。", "preset": True,
     "note": "末尾多了一个句号：do 不再是末词 → plan。"},
    {"id": "cap-do", "label": "Do 大小写", "msg": "帮我修一下 README Do", "preset": False,
     "note": "只认小写 do / /do，Do 不算 → plan。"},
    {"id": "dont-do", "label": "语义「不要 do」", "msg": "先不要 do", "preset": True,
     "note": "规则只认末词，不做语义判断：这句仍判 build。需要 plan 就把 do 去掉或别说在末尾。"},
    {"id": "web", "label": "检索类消息", "msg": "搜一下最新版本有什么变化", "preset": True,
     "note": "含「搜 / 最新 / 版本」→ web 分层：plan 额外注入外搜提醒。"},
    {"id": "fix-en", "label": "英文改动", "msg": "fix the parser bug do", "preset": False,
     "note": "Change 正则含英文 fix；同样只看末词 do。"},
    {"id": "no-space-slash", "label": "粘连 /do", "msg": "看看这个/do", "preset": False,
     "note": "斜杠前需要空白或行首：粘连的 /do 不算 → plan。"},
    {"id": "empty", "label": "空消息", "msg": "   ", "preset": False,
     "note": "空消息 → plan（empty），fail-closed。"},
]

GATE_SAMPLES = [
    {"id": "force-push", "label": "force push", "command": "git push --force origin main",
     "note": "force push 两个模式都拒绝，归人工终端。"},
    {"id": "remote-add", "label": "改远端地址", "command": "git remote add origin https://example.com/x.git",
     "note": "远端配置变更一律拒绝（prompt injection 外泄主路径之一）。"},
    {"id": "reset-hard", "label": "整仓还原", "command": "git reset --hard",
     "note": "整仓还原/历史改写归用户。"},
    {"id": "protected-write", "label": "写受保护路径", "command": "echo hi > .agov/hook/gate.py",
     "note": ".agov/hook、.agov/state 对 agent 只读，任何模式都拒绝写入。"},
    {"id": "commit-plan", "label": "plan 下提交", "command": "git commit -m \"checkpoint\"",
     "note": "commit 需要 build 授权轮；plan 只读不提交。"},
    {"id": "install-plan", "label": "plan 下装依赖", "command": "pip install requests",
     "note": "plan 下依赖安装/拉取拒绝；build 下依赖安装仍需下载授权（R-NET-NOAUTH）；资料访问默认放行。"},
    {"id": "curl-fetch", "label": "联网查资料", "command": "curl -s https://example.com/data",
     "note": "HTTP 资料访问默认放行（plan/build 都可用）；写盘/上传按写操作判定，依赖安装仍需授权。"},
    {"id": "echo-plan", "label": "plan 下写文件", "command": "echo hi > notes.txt",
     "note": "普通写操作也要等 do 授权进入 build。"},
    {"id": "status", "label": "git status", "command": "git status",
     "note": "只读命令永远放行，不输出提示。"},
    {"id": "echo-build", "label": "build 下写文件", "command": "echo hi > notes.txt",
     "note": "build 授权轮放行普通写操作（非受保护路径、目标可静态解析）。"},
]


def load_hook():
    """导入规则层真源（只读，不改任何状态）。"""
    if str(HOOK_DIR) not in sys.path:
        sys.path.insert(0, str(HOOK_DIR))
    import _common as common   # noqa: E402
    import gate                # noqa: E402
    import mode                # noqa: E402
    return common, gate, mode


def build_data() -> dict:
    common, gate, mode = load_hook()
    mode_src = (HOOK_DIR / "mode.py").read_text(encoding="utf-8")
    missing = [tok for tok in SRC_TOKENS if tok not in mode_src]
    if missing:
        raise SystemExit("mode.py 文案已变更，先同步 build_whatis.py：%s" % "；".join(missing))

    # 从 render_context 的真实输出反推固定块，保证逐字一致
    plan_min = mode.render_context("plan", change=False, web=False).splitlines()
    build_full = mode.render_context("build", change=False, web=False).splitlines()
    plan_full = mode.render_context("plan", change=True, web=True).splitlines()
    if len(plan_min) != 2 or len(build_full) != 4 or len(plan_full) != 4:
        raise SystemExit("render_context 分段结构已变（%d/%d/%d），先同步 build_whatis.py"
                         % (len(plan_min), len(build_full), len(plan_full)))
    head_plan, minimal_plan = plan_min
    head_build, principle, contract_build, web_hint = build_full
    if (plan_full[0] != head_plan or plan_full[1] != principle
            or plan_full[3] != web_hint or build_full[1] != principle
            or build_full[3] != web_hint):
        raise SystemExit("render_context 分段文案不一致，先同步 build_whatis.py")
    contract_plan = plan_full[2]

    rules = {
        "marker": mode.MARKER_RE.pattern,
        "slash": mode.SLASH_MARKER_RE.pattern,
        "change": mode.CHANGE_RE.pattern,
        "web": mode.WEB_RE.pattern,
        "path": mode.PATH_RE.pattern,
        "change_i": bool(mode.CHANGE_RE.flags & re.I),
        "web_i": bool(mode.WEB_RE.flags & re.I),
        "path_i": bool(mode.PATH_RE.flags & re.I),
        "trailing": mode.TRAILING,
    }
    allowed_marker_flags = re.I | re.UNICODE
    if (mode.MARKER_RE.flags | mode.SLASH_MARKER_RE.flags) & ~allowed_marker_flags:
        raise SystemExit("MARKER 正则新增了页面不支持的 flags，先同步 build_whatis.py")
    if (mode.CHANGE_RE.flags | mode.WEB_RE.flags | mode.PATH_RE.flags) & ~allowed_marker_flags:
        raise SystemExit("CHANGE/WEB/PATH 正则新增了页面不支持的 flags，先同步 build_whatis.py")

    samples = []
    for item in MESSAGE_SAMPLES:
        eff_mode, rule = mode.classify_detail(item["msg"])
        change, web = mode.message_profile(item["msg"])
        samples.append({
            **item,
            "expected": {"mode": eff_mode, "rule": rule, "change": bool(change), "web": bool(web)},
        })

    config = common.load_config()
    gate_rows = []
    for item in GATE_SAMPLES:
        results = {}
        for eff_mode in ("plan", "build"):
            event = {"tool": "RunCommand", "tool_input": {"command": item["command"]}}
            code, rule, reason, hint = gate.decide(event, mode=eff_mode, config=config)
            results[eff_mode] = {
                "decision": "allow" if code == common.ALLOW else "deny",
                "rule": rule,
                "reason": reason,
                "hint": hint,
            }
        gate_rows.append({**item, "results": results})

    return {
        "meta": {
            "generator": "tools/build_whatis.py",
            "source": ".agov/hook/mode.py · .agov/hook/gate.py",
            "fixtureNote": "挂起账本与首轮摘要为示例文本（实际内容由仓库状态动态生成）",
        },
        "rules": rules,
        "text": {
            "head": {"plan": head_plan, "build": head_build},
            "auth": {"host": AUTH_HOST, "noSession": AUTH_NO_SESSION, "sameTurn": AUTH_SAME_TURN},
            "contract": {"principle": principle, "minimal": minimal_plan,
                         "plan": contract_plan, "build": contract_build},
            "webHint": web_hint,
            "sameTurnReason": SAME_TURN_REASON,
            "ruleText": dict(mode.RULE_TEXT),
            "internalNote": "WorkBuddy 内部续跑（is_internal_continuation: true）：不改写模式槽，不输出任何上下文。",
        },
        "fixtures": {"pending": PENDING_FIXTURE, "brief": BRIEF_FIXTURE},
        "samples": samples,
        "gate": {"tool": "RunCommand", "samples": gate_rows},
    }


def render_html(data: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise SystemExit("模板缺少数据占位符：%s" % PLACEHOLDER)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace(PLACEHOLDER, payload, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 / 校验 what-is-agent-governance 页面")
    parser.add_argument("--check", action="store_true", help="只比对，不写文件；不一致退出 1")
    parser.add_argument("--dump-data", action="store_true", help="打印内嵌 JSON 数据")
    args = parser.parse_args()

    data = build_data()
    if args.dump_data:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    html = render_html(data)
    if args.check:
        if not OUTPUT.is_file():
            print("FAIL 缺少 %s；运行 py -3 tools/build_whatis.py 重新生成" % OUTPUT.name)
            return 1
        current = OUTPUT.read_text(encoding="utf-8", errors="replace")
        if current != html:
            print("FAIL %s 与规则真源不一致（页面过期）；运行 py -3 tools/build_whatis.py 重新生成"
                  % OUTPUT.relative_to(ROOT).as_posix())
            return 1
        print("PASS 标识页与规则真源一致（样例 %d 条，拦截样例 %d 条）"
              % (len(data["samples"]), len(data["gate"]["samples"])))
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8", newline="\n")
    print("已生成 %s（%d 字节；消息样例 %d 条，拦截样例 %d 条）"
          % (OUTPUT.relative_to(ROOT).as_posix(), len(html.encode("utf-8")),
             len(data["samples"]), len(data["gate"]["samples"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
