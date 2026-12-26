#!/usr/bin/env python3
"""跨文档协议一致性守卫：防止同一协议文本在多份文档间漂移。零依赖。

用法：
  python tools/check_consistency.py [--root <仓库根>]
退出码：0 一致 / 1 有不一致

检查三类：
  1. 动态计数：统计 selftest 与 selftest_docs 的 @case 数，核对当前文档声明的 N/N；
  2. 必需关键词：回执四行/审查场景、自动本地提交与 commit 后直接 push、triggers.json 出现在约定文件组；
  3. 过期短语：扫描当前有效文档（排除 CHANGELOG、历史 export、evaluation）残留旧说法。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RECEIPT_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/SKILL.md", "skill/references/03-文档资产.md",
)
COMMIT_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/SKILL.md",
    "skill/references/06-版本控制与提交.md", "README.md",
)
TRIGGER_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/SKILL.md", "skill/references/03-文档资产.md",
    "README.md", ".agov/knowledge/README.md",
)
COUNT_HOOK_FILES = (
    "AGENTS.md", "docs/使用说明书.md", "skill/SKILL.md", "README.md",
    "skill/references/02-宿主接入.md", "skill/references/04-排障与验收.md",
    "prompts/03-误判.md",
)
ACCEPT_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/references/01-模型与边界.md",
)
ACCEPT_PHRASE = "默认视为验收通过"
COUNT_DOCS_FILES = ("AGENTS.md", "docs/使用说明书.md", "skill/references/04-排障与验收.md")
COMMIT_RE = re.compile(r"自动本地[^\n]{0,6}(提交|commit)", re.I)
PUSH_DIRECT_RE = re.compile(r"直接\s*(?:`?git\s+)?(?:push|推送)", re.I)
PUSH_DIRECT_ERR = "缺少「commit 后直接 push」口径"
PUSH_KEEP_RE = re.compile(r"force", re.I)
PASS_COUNT_RE = re.compile(r"(?<!\d)(\d+)/\1\s*通过")
# 过期计数不只出现在 “N/N 通过” 里：「（N/N）」与「文档回归 N」同样要盯。
PAREN_COUNT_RE = re.compile(r"[（(](\d+)/\1[）)]")
DOCS_REGRESSION_RE = re.compile(r"文档回归\s*(\d+)")
HOST_DOC_FILES = (
    "skill/references/02-宿主接入.md", "skill/references/05-宿主权限兜底.md",
    "docs/使用说明书.md", "README.md", "skill/SKILL.md",
)
ALL_HOST_FILES = (
    "AGENTS.md", "docs/使用说明书.md", "skill/SKILL.md", "README.md",
    "skill/references/02-宿主接入.md",
)
ZIPAPP_FILES = (
    "AGENTS.md", "README.md", "docs/使用说明书.md", "skill/SKILL.md",
    "skill/assets/installer-README.md",
)
ZIPAPP_URL_FILES = ("README.md", "docs/使用说明书.md", "skill/SKILL.md")
ZIPAPP_URL = "releases/latest/download/agov.pyz"
STALE_PHRASES = (
    "三行回执", "回执固定三行", "回执三行", "不主动 `commit`", "不主动 commit",
    "没有匹配就跳过", "68/68 通过", "66/66 通过", "65/65 通过",
    "机器触发以", "≤300 字的触发摘要",
    "≤100 行", "100 行上限", "不得新增行", "目标 ≤90 行", "上限不配置化",
    "默认不推送，用户 do 授权后可普通 git push", "默认不推送，授权后可推送",
    "默认不推送：`git push`", "默认不推送并保留人工闸门", "默认不推送（plan 拒绝）",
    "push 归用户", "默认不推送；用户消息末词 do 授权后可普通",
    "无需人工终端指令", "固定给「【需要你输入的指令】」代码块",
    "禁只写无需沉淀", "plan 基础每轮", "每次用户消息注入触发摘要",
)
CHECK_ALL_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "docs/使用说明书.md",
    "skill/SKILL.md", "skill/references/03-文档资产.md", "skill/scripts/check_all.py",
)
READONLY_FILES = (
    "skill/references/01-模型与边界.md",
    "skill/references/04-排障与验收.md", "docs/使用说明书.md",
)
INJECTION_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/references/01-模型与边界.md",
    "skill/references/03-文档资产.md", "skill/SKILL.md",
)
AGENTS_BUDGET_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/SKILL.md", "skill/references/03-文档资产.md",
)
NOTE_FILES = (
    ".agov/knowledge/README.md", "skill/references/03-文档资产.md",
    "docs/使用说明书.md",
)
EXEC_CHECK_FILES = (
    ".agov/knowledge/_template/00-使用说明.md", ".agov/knowledge/README.md",
    "skill/references/03-文档资产.md", "docs/使用说明书.md", "skill/SKILL.md",
)
VERIFY_RISK_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/references/01-模型与边界.md",
)
VERIFY_TIER_WORDS = ("验证档", "通过即停", "测试脚本", "交付可见性")
MIGRATION_FILES = (
    "skill/references/03-文档资产.md", ".agov/knowledge/README.md",
    ".agov/knowledge/_template/00-使用说明.md", "docs/使用说明书.md",
    "skill/SKILL.md",
)
PRINCIPLE_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/references/01-模型与边界.md", "skill/SKILL.md",
)
PENDING_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/SKILL.md", "skill/references/03-文档资产.md",
)
TODO_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/SKILL.md", "skill/references/03-文档资产.md",
)
BLOCKED_CHECK_FILES = (
    "AGENTS.md.template", "skill/assets/example-AGENTS.md", "AGENTS.md",
    "docs/使用说明书.md", "skill/references/01-模型与边界.md",
    "skill/references/03-文档资产.md", "skill/SKILL.md",
    ".agov/knowledge/README.md", ".agov/knowledge/_template/00-使用说明.md",
)
FEEDBACK_PROMPT = "prompts/06-反馈.md"
FEEDBACK_PROMPT_WORDS = (
    "只读", "A 使用概况", "G 建议与总评", "未使用/未遇到",
    "证据缺口", "pending.py add --kind defect", "规则指纹", "升级前", "占位",
    "事件专报", "项目侧", "交付可见性", "legacy",
)
FEEDBACK_SYNC_FILES = ("AGENTS.md", "skill/references/03-文档资产.md")
AUDIT_EVIDENCE_FILES = (
    ".agov/hook/README.md", "skill/references/04-排障与验收.md",
    "docs/使用说明书.md",
)
HINT_FILES = (
    ".agov/knowledge/README.md", "skill/references/03-文档资产.md",
    "docs/使用说明书.md", "skill/SKILL.md",
)
TOOL_DOC_FILES = (
    ".agov/hook/README.md", "skill/references/04-排障与验收.md",
    "docs/使用说明书.md",
)
DIGEST_DOC_FILES = (
    ".agov/hook/README.md", "skill/references/03-文档资产.md",
    "docs/使用说明书.md",
)
SEARCH_FILES = (
    ".agov/knowledge/README.md", ".agov/knowledge/_template/00-使用说明.md",
    "skill/SKILL.md", "skill/references/03-文档资产.md",
    "docs/使用说明书.md", "AGENTS.md.template",
    "skill/assets/example-AGENTS.md", "AGENTS.md", "README.md",
)
UPSTREAM_TEMPLATE = "skill/assets/UPSTREAM.md.template"
UPSTREAM_WORDS = ("上游", "下游", "单向", "只读", "项目自有", "升级", "反馈")
UPSTREAM_DOC_FILES = (
    "docs/使用说明书.md", "skill/SKILL.md", "skill/references/03-文档资产.md",
)
PACKAGING_FILES = ("AGENTS.md", "docs/使用说明书.md", "skill/SKILL.md")
PACKAGING_WORDS = ("自动", "agent-governance-installer", "CHANGELOG")
BOOTSTRAP_FILES = (
    "AGENTS.md", "AGENTS.md.template", "skill/assets/example-AGENTS.md",
    "docs/使用说明书.md", "skill/references/01-模型与边界.md", "skill/SKILL.md",
    ".agov/hook/README.md",
)
BOOTSTRAP_WORDS = ("自举", "人工终端")
TOOL_AIM_FILES = (
    "README.md", "skill/SKILL.md", "docs/使用说明书.md",
    "skill/references/01-模型与边界.md", "AGENTS.md.template",
    "skill/assets/example-AGENTS.md", "AGENTS.md",
)
TOOL_AIM_WORDS = ("工具设计宗旨", "往返")
HOOK_README = ".agov/hook/README.md"
HOOK_README_WORDS = (
    "feedback.py", "feedback_enabled", "feedback_retention_days",
    "feedback_max_mb", "feedback_capture_cmd", "readonly_tools",
    "delegate_readonly_adapters",
)


def count_cases(path: Path) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    return len(re.findall(r"(?m)^@case\(", text))


def doc_files(root: Path) -> list:
    """当前有效文档（排除历史记录、导出镜像与评估材料）。"""
    out = []
    for name in ("AGENTS.md", "AGENTS.md.template", "README.md"):
        p = root / name
        if p.is_file():
            out.append(p)
    for pat in ("docs/*.md", "skill/SKILL.md", "skill/assets/*.md",
                "skill/references/*.md", "prompts/*.md",
                ".agov/knowledge/README.md", ".agov/knowledge/_template/*.md",
                ".agov/hook/README.md"):
        out.extend(sorted(root.glob(pat)))
    return out


def line_with(text: str, prefix: str) -> str:
    for line in text.splitlines():
        if line.strip().startswith(prefix):
            return line.strip()
    return ""


def check(root: Path) -> list:
    errors = []
    hook_n = count_cases(root / ".agov" / "hook" / "selftest.py")
    docs_n = count_cases(root / ".agov" / "docs" / "selftest_docs.py")
    hook_nn = "%d/%d" % (hook_n, hook_n)
    docs_nn = "%d/%d" % (docs_n, docs_n)

    def require_file(path: Path):
        if not path.is_file():
            errors.append("缺少文件：%s" % path.relative_to(root).as_posix())
            return None
        return path.read_text(encoding="utf-8", errors="replace")

    for rel in RECEIPT_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "回执" not in text or "审查/场景" not in text:
            errors.append("%s 缺少回执口径（需含「回执」与「审查/场景」）" % rel)
        if "有内容才写" not in text or "省略" not in text:
            errors.append("%s 缺少「回执有内容才写、全无则省略」口径" % rel)
        if "【需要你输入的指令】" not in text or "整块省略" not in text:
            errors.append("%s 缺少「按需指令块、没有就整块省略」口径" % rel)

    for rel in COMMIT_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if not COMMIT_RE.search(text):
            errors.append("%s 缺少「自动本地提交/commit」口径" % rel)
        if not PUSH_DIRECT_RE.search(text):
            errors.append("%s %s" % (rel, PUSH_DIRECT_ERR))
        if not PUSH_KEEP_RE.search(text):
            errors.append("%s 缺少「force/远端/整仓还原仍归用户」口径" % rel)

    for rel in TRIGGER_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "triggers.json" not in text:
            errors.append("%s 未提及 triggers.json 触发清单" % rel)
        if "仅提示" not in text:
            errors.append("%s 未标明触发清单「仅提示，不强制拦截」" % rel)

    for rel in NOTE_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "note" not in text or "不注入" not in text:
            errors.append("%s 未说明 note 仅人读、不注入摘要" % rel)

    for rel in EXEC_CHECK_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "可执行检查" not in text:
            errors.append("%s 缺少「可执行检查」约定" % rel)

    for rel in ACCEPT_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if ACCEPT_PHRASE not in text:
            errors.append("%s 缺少验收偏好口径（需含「%s」）" % (rel, ACCEPT_PHRASE))

    for rel in VERIFY_RISK_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "风险分层" not in text:
            errors.append("%s 缺少验证力度风险分层口径（需含「风险分层」）" % rel)
        for word in VERIFY_TIER_WORDS:
            if word not in text:
                errors.append("%s 缺少验证分级/停止条件口径（需含「%s」）" % (rel, word))

    for rel in MIGRATION_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("职责迁移", "legacy"):
            if word not in text:
                errors.append("%s 缺少职责迁移/旧脚本废弃清单口径（需含「%s」）" % (rel, word))

    for rel in PRINCIPLE_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("根因", "重构", "可预见", "结构判定", "边界矩阵", "补救"):
            if word not in text:
                errors.append("%s 缺少根因/重构/预判原则（需含「%s」）" % (rel, word))

    for rel in PENDING_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("挂起账本", "pending.py"):
            if word not in text:
                errors.append("%s 缺少挂起账本口径（需含「%s」）" % (rel, word))

    for rel in TODO_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("遗留项", "发现即记"):
            if word not in text:
                errors.append("%s 缺少收尾遗留项口径（需含「%s」）" % (rel, word))

    for rel in BLOCKED_CHECK_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "blocked-check" not in text:
            errors.append("%s 缺少 blocked-check 验证口径" % rel)

    for rel in COUNT_HOOK_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if hook_nn not in text:
            errors.append("%s 缺少当前 selftest 计数 %s（实际 @case 数 %d）" % (
                rel, hook_nn, hook_n))

    prompt_text = require_file(root / FEEDBACK_PROMPT)
    if prompt_text is not None:
        for word in FEEDBACK_PROMPT_WORDS:
            if word not in prompt_text:
                errors.append("%s 缺少下游反馈提示词必备口径「%s」" % (
                    FEEDBACK_PROMPT, word))
    for rel in FEEDBACK_SYNC_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "06-反馈.md" not in text:
            errors.append("%s 未登记下游反馈提示词同步约定（需含「06-反馈.md」）" % rel)

    for rel in AUDIT_EVIDENCE_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("规则指纹", "cmd_len"):
            if word not in text:
                errors.append("%s 缺少规则层审计证据口径（需含「%s」）" % (rel, word))

    for rel in HINT_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "hint" not in text:
            errors.append("%s 缺少触发清单 hint 口径" % rel)
    for rel in SEARCH_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("外部检索", "检索日期"):
            if word not in text:
                errors.append("%s 缺少外部检索入库协议口径（需含「%s」）" % (rel, word))
    for rel in AGENTS_BUDGET_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "字符预算" not in text:
            errors.append("%s 缺少 AGENTS.md 字符预算口径（需含「字符预算」）" % rel)
    for rel in TOOL_DOC_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("sqlite_ro.py", "--since", "--denies"):
            if word not in text:
                errors.append("%s 缺少只读查询/doctor 过滤口径（需含「%s」）" % (rel, word))
    for rel in DIGEST_DOC_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "trigger_digest.py" not in text:
            errors.append("%s 缺少触发摘要单一渲染器口径（需含「trigger_digest.py」）" % rel)
    for rel in COUNT_DOCS_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if docs_nn not in text:
            errors.append("%s 缺少当前 selftest_docs 计数 %s（实际 @case 数 %d）" % (
                rel, docs_nn, docs_n))
    hook_readme = require_file(root / ".agov" / "hook" / "README.md")
    if hook_readme is not None and ("%d 组" % hook_n) not in hook_readme:
        errors.append(".agov/hook/README.md 缺少当前用例数 %d 组" % hook_n)
    changelog = require_file(root / "skill" / "CHANGELOG.md")
    if changelog is not None:
        header = changelog.partition("\n---\n")[0]
        if "当前 %s" % hook_nn not in header:
            errors.append("skill/CHANGELOG.md 版本说明需更新规则自测计数为 %s" % hook_nn)

    allowed_pass = {hook_nn, docs_nn}
    for rel in COUNT_HOOK_FILES:
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in PASS_COUNT_RE.finditer(text):
            if m.group(0).replace(" ", "")[:len(m.group(1)) * 2 + 1] not in allowed_pass:
                errors.append("%s 出现过期通过计数：%s" % (rel, m.group(0)))
        for m in PAREN_COUNT_RE.finditer(text):
            if "%s/%s" % (m.group(1), m.group(1)) not in allowed_pass:
                errors.append("%s 出现过期括号计数：%s" % (rel, m.group(0)))
        for m in DOCS_REGRESSION_RE.finditer(text):
            if m.group(1) != str(docs_n):
                errors.append("%s 的文档回归计数过期：%s（实际 %d）" % (rel, m.group(0), docs_n))
    for rel in HOST_DOC_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if ".pi/extensions" not in text:
            errors.append("%s 缺少 pi 宿主接线口径（需含「.pi/extensions」）" % rel)
    for rel in ALL_HOST_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "全宿主" not in text:
            errors.append("%s 缺少全宿主统一更新口径（需含「全宿主」）" % rel)
    for rel in ZIPAPP_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if "agov.pyz" not in text:
            errors.append("%s 缺少单文件安装器口径（需含「agov.pyz」）" % rel)
    for rel in ZIPAPP_URL_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if ZIPAPP_URL not in text:
            errors.append("%s 缺少 agov.pyz 下载链接口径（需含 %s）" % (rel, ZIPAPP_URL))
    upstream_tpl = require_file(root / "skill" / "assets" / "UPSTREAM.md.template")
    if upstream_tpl is not None and "{{CHANGE_NOTE}}" not in upstream_tpl:
        errors.append("skill/assets/UPSTREAM.md.template 缺少本次更新占位符 {{CHANGE_NOTE}}")

    upstream_text = require_file(root / UPSTREAM_TEMPLATE)
    if upstream_text is not None:
        for word in UPSTREAM_WORDS:
            if word not in upstream_text:
                errors.append("%s 缺少上游/下游边界口径（需含「%s」）" % (
                    UPSTREAM_TEMPLATE, word))
    for rel in UPSTREAM_DOC_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        if ".agov/UPSTREAM.md" not in text:
            errors.append("%s 未说明接入清单 .agov/UPSTREAM.md" % rel)
    for rel in PACKAGING_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in PACKAGING_WORDS:
            if word not in text:
                errors.append("%s 缺少自动重建产物/fall 自主同步口径（需含「%s」）" % (rel, word))
    for rel in BOOTSTRAP_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in BOOTSTRAP_WORDS:
            if word not in text:
                errors.append("%s 缺少自举/升级人工终端契约口径（需含「%s」）" % (rel, word))

    hook_readme_text = require_file(root / HOOK_README)
    if hook_readme_text is not None:
        for module in sorted((root / ".agov" / "hook").glob("*.py")):
            if module.name not in hook_readme_text:
                errors.append("%s 缺少脚本模块说明：%s" % (HOOK_README, module.name))
        for word in HOOK_README_WORDS:
            if word not in hook_readme_text:
                errors.append("%s 缺少自反馈/只读工具扩展口径（需含「%s」）" % (
                    HOOK_README, word))

    for rel in TOOL_AIM_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in TOOL_AIM_WORDS:
            if word not in text:
                errors.append("%s 缺少工具设计宗旨口径（需含「%s」）" % (rel, word))

    for rel in CHECK_ALL_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("checks.json", "--verify"):
            if word not in text:
                errors.append("%s 缺少统一校验入口口径（需含「%s」）" % (rel, word))

    for rel in READONLY_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("py_analysis", "sqlite_ro.py"):
            if word not in text:
                errors.append("%s 缺少只读能力口径（需含「%s」）" % (rel, word))

    for rel in INJECTION_FILES:
        text = require_file(root / rel)
        if text is None:
            continue
        for word in ("宿主默认模式", "轻量改动"):
            if word not in text:
                errors.append("%s 缺少注入/轻量档口径（需含「%s」）" % (rel, word))

    for prefix, label in (("- 自动本地提交：", "提交行"),
                          ("- 收尾回执四行", "回执行"),
                          ("- 推送：", "推送行")):
        base = line_with(require_file(root / "AGENTS.md.template") or "", prefix)
        other = line_with(
            require_file(root / "skill" / "assets" / "example-AGENTS.md") or "",
            prefix)
        if not base or base != other:
            errors.append("AGENTS.md.template 与 example-AGENTS.md 的%s不一致" % label)

    for rel in ("docs/what-is-agent-governance.html", "tools/build_whatis.py",
                "tools/whatis_template.html"):
        if not (root / rel).is_file():
            errors.append("缺少对外标识页资产：%s" % rel)

    stale = []
    for path in doc_files(root):
        text = path.read_text(encoding="utf-8", errors="replace")
        for phrase in STALE_PHRASES:
            if phrase in text:
                stale.append("%s 含过期短语「%s」" % (
                    path.relative_to(root).as_posix(), phrase))
    errors.extend(stale)
    return errors


def main() -> int:
    p = argparse.ArgumentParser(description="check cross-document consistency",
                                allow_abbrev=False)
    p.add_argument("--root", default="", help="仓库根（默认源仓库）")
    args = p.parse_args()
    root = Path(args.root).resolve() if args.root else ROOT
    errors = check(root)
    if errors:
        print("FAIL 文档协议一致性（%d 项）：" % len(errors))
        for item in errors:
            print("  - %s" % item)
        print("按 skill/references/03「协议同步清单」修正后重跑。")
        return 1
    print("PASS 文档协议一致性")
    return 0


if __name__ == "__main__":
    sys.exit(main())
