"""触发清单摘要的单一预算渲染器：mode.py / doctor.py / check_knowledge.py 共用。

设计：
- 内容模型：每个库 = 强制项 id + 可选组件（约束 hint > scope > actions > entry）。
- 渲染：固定骨架（前缀 + 全部库 id + 精简尾注）后，剩余预算按优先级分配；
  hint 先做均衡水位分配（超出按字符截断并带 `…`），剩余预算再逐级填充 scope/actions/entry；
  任何库的 id 都不丢，总长默认 ≤300 字（仅当库 id 骨架本身超预算时超长并标记 over_budget）。
- 结果元数据显式报告 hint 的完整/截断/省略数量与库 id；没有任何字段被静默丢弃。
"""
from __future__ import annotations

import json
from pathlib import Path

BUDGET_DEFAULT = 300
MIN_HINT_CHARS = 4
PREFIX = "知识库触发（triggers.json）全部库："
TAIL = ("；详见 triggers.json，先读说明/索引，列 3–8 候选；"
        "无匹配写明依据；actions 需自查；仅提示非强制")
HINT_LABEL = "约束:"
ACTION_LABEL = "动作:"
ENTRY_LABEL = "读:"


def _empty_result(budget: int, detail: str) -> dict:
    return {
        "text": "",
        "length": 0,
        "budget": int(budget),
        "detail": detail,
        "over_budget": False,
        "hint_total": 0,
        "hint_full": 0,
        "hint_truncated": 0,
        "hint_omitted": 0,
        "hint_full_ids": [],
        "hint_truncated_ids": [],
        "hint_omitted_ids": [],
    }


def _short_scope(scope: str) -> str:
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


def _clean_list(value) -> list:
    if not isinstance(value, list):
        return []
    out = []
    for x in value:
        if isinstance(x, str) and x.strip():
            out.append(x.strip())
    return out


def prepare_entries(data):
    """把 triggers.json 对象归一为按 id 排序的条目；非法结构返回 None。"""
    if not isinstance(data, dict) or data.get("version") != 1:
        return None
    libs = data.get("libraries")
    if not isinstance(libs, list):
        return None
    entries = []
    for item in libs:
        if not isinstance(item, dict):
            continue
        lib_id = str(item.get("id") or "").strip()
        if not lib_id:
            continue
        scopes = _clean_list(item.get("scope"))
        actions = _clean_list(item.get("actions"))
        raw_entry = _clean_list(item.get("entry"))
        entry = [e.replace("\\", "/").rsplit("/", 1)[-1] for e in raw_entry]
        raw_hint = item.get("hint")
        hint = " ".join(raw_hint.split()) if isinstance(raw_hint, str) else ""
        if not scopes and not actions:
            continue
        entries.append({
            "id": lib_id,
            "scopes": scopes,
            "actions": actions,
            "entries": entry,
            "hint": hint,
        })
    entries.sort(key=lambda e: e["id"])
    return entries


def render_manifest(data, budget: int = BUDGET_DEFAULT) -> dict:
    """渲染 triggers.json 对象；返回 text/元数据，绝不静默丢库或丢 hint。"""
    budget = int(budget)
    entries = prepare_entries(data)
    if entries is None:
        return _empty_result(budget, "invalid")
    if not entries:
        return _empty_result(budget, "empty")

    hint_indices = [i for i, e in enumerate(entries) if e["hint"]]
    hint_total = len(hint_indices)
    skeleton = PREFIX + "、".join(e["id"] for e in entries) + TAIL
    result = _empty_result(budget, "ids")
    if len(skeleton) > budget:
        result.update(
            text=skeleton,
            length=len(skeleton),
            over_budget=True,
            hint_total=hint_total,
            hint_omitted=hint_total,
            hint_omitted_ids=[entries[i]["id"] for i in hint_indices],
        )
        return result

    remaining = budget - len(skeleton)
    parts = [[] for _ in entries]
    tagged = [False] * len(entries)
    degraded = False
    full_ids, trunc_ids, omit_ids = [], [], []

    # 1) hint：均衡水位分配，全部尽量保留；放不下最小预算才整体省略并记录
    if hint_total:
        fixed = hint_total * (2 + len(HINT_LABEL))          # 方括号 + 标签
        avail = remaining - fixed
        if avail >= MIN_HINT_CHARS * hint_total:
            lengths = sorted((len(entries[i]["hint"]), i) for i in hint_indices)
            alloc = {}
            rem = avail
            for pos, (hlen, i) in enumerate(lengths):
                share = rem // (hint_total - pos)
                take = min(hlen, share)
                alloc[i] = take
                rem -= take
            remaining -= fixed + sum(alloc.values())
            for i in hint_indices:
                hint = entries[i]["hint"]
                take = alloc[i]
                if take >= len(hint):
                    shown = hint
                    full_ids.append(entries[i]["id"])
                else:
                    shown = hint[:max(1, take - 1)] + "…"
                    trunc_ids.append(entries[i]["id"])
                parts[i].append(HINT_LABEL + shown)
                tagged[i] = True
            degraded = bool(trunc_ids)
        else:
            omit_ids = [entries[i]["id"] for i in hint_indices]
            degraded = True

    def comp_cost(i, text):
        return len(text) + (1 if tagged[i] else 2)

    def add(i, text):
        nonlocal remaining
        cost = comp_cost(i, text)
        if cost > remaining:
            return False
        parts[i].append(text)
        tagged[i] = True
        remaining -= cost
        return True

    # 2) scope：优先全量 glob；放不下整批改短关键词；再不行按 id 尽量填
    scope_idxs = [i for i, e in enumerate(entries) if e["scopes"]]
    if scope_idxs:
        def full_scope(i):
            return ",".join(entries[i]["scopes"])

        def short_scope(i):
            kws = []
            for s in entries[i]["scopes"]:
                kw = _short_scope(s)
                if kw and kw not in kws:
                    kws.append(kw)
            return ",".join(kws)

        full_total = sum(comp_cost(i, full_scope(i)) for i in scope_idxs)
        if full_total <= remaining:
            for i in scope_idxs:
                add(i, full_scope(i))
        else:
            degraded = True
            short_map = {i: short_scope(i) for i in scope_idxs}
            short_idxs = [i for i in scope_idxs if short_map[i]]
            short_total = sum(comp_cost(i, short_map[i]) for i in short_idxs)
            if short_idxs and short_total <= remaining and short_total < full_total:
                for i in short_idxs:
                    add(i, short_map[i])
            else:
                for i in scope_idxs:
                    if add(i, full_scope(i)):
                        continue
                    if short_map[i]:
                        add(i, short_map[i])

    # 3) actions
    action_idxs = [i for i, e in enumerate(entries) if e["actions"]]
    if action_idxs:
        def action_text(i):
            return ACTION_LABEL + "/".join(entries[i]["actions"])

        total = sum(comp_cost(i, action_text(i)) for i in action_idxs)
        if total <= remaining:
            for i in action_idxs:
                add(i, action_text(i))
        else:
            degraded = True
            for i in action_idxs:
                add(i, action_text(i))

    # 4) entry：最低优先级，只吃剩余预算
    entry_idxs = [i for i, e in enumerate(entries) if e["entries"]]
    if entry_idxs:
        def entry_text(i):
            return ENTRY_LABEL + "/".join(entries[i]["entries"])

        total = sum(comp_cost(i, entry_text(i)) for i in entry_idxs)
        if total <= remaining:
            for i in entry_idxs:
                add(i, entry_text(i))
        else:
            degraded = True
            for i in entry_idxs:
                add(i, entry_text(i))

    pieces = []
    for i, e in enumerate(entries):
        if parts[i]:
            pieces.append("%s[%s]" % (e["id"], ";".join(parts[i])))
        else:
            pieces.append(e["id"])
    text = PREFIX + "、".join(pieces) + TAIL
    detail = "ids" if not any(parts) else ("budget" if degraded else "full")
    result.update({
        "text": text,
        "length": len(text),
        "detail": detail,
        "over_budget": len(text) > budget,
        "hint_total": hint_total,
        "hint_full": len(full_ids),
        "hint_truncated": len(trunc_ids),
        "hint_omitted": len(omit_ids),
        "hint_full_ids": full_ids,
        "hint_truncated_ids": trunc_ids,
        "hint_omitted_ids": omit_ids,
    })
    return result


def render_root(root=None, budget: int = BUDGET_DEFAULT) -> dict:
    """读取 <root>/.agov/knowledge/triggers.json 并渲染；缺失/非法返回空 text + detail。"""
    budget = int(budget)
    if root is None:
        return _empty_result(budget, "missing")
    path = Path(root) / ".agov" / "knowledge" / "triggers.json"
    if not path.is_file():
        return _empty_result(budget, "missing")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _empty_result(budget, "invalid")
    info = render_manifest(data, budget)
    info["path"] = str(path)
    return info
