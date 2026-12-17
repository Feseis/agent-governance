#!/usr/bin/env python3
"""校验 agent/knowledge 各库的索引引用与条目元数据。零依赖。

用法：
  python scripts/check_knowledge.py --target <repo> [--stale-days 180] [--strict]
退出码：0 全过（可带告警；--strict 时告警也算失败）/ 1 有校验失败

索引契约（可选，写在 00-索引.md 头部、第一个 `## ` 之前）：
  - 条目映射：编号|章节    显式声明映射方式；不写则自动推断
  - 条目编号：1–90        显式声明条目编号全集（支持范围与逗号）
检查项（仅针对 `_` 开头目录之外的正式库）：
 正向（失败，退出码 1）：
  1. 00-索引.md 存在；
  2. 索引里反引号包裹的 `*.md` 文件引用能解析到存在的文件；
  3. 索引里的 `§N` / `§N.M` / `§N.M.K` 章节号在目标文档标题中存在；
  4. 表格数字单元格（含 `1–9` 范围与逗号混合）与项目符号数字引用
     在库内 `## Item N` / `## N` 标题中存在（范围内逐号校验）；
  5. 条目头 `验证依据：<路径>[; <路径>...]` 中的路径存在（相对仓库根）。
 反向（告警，不阻断；--strict 时阻断）：
  6. 主题文件未被 00-索引.md 引用；
  7. 条目编号未被索引引用（仅条目映射模式；纯章节/文件映射跳过并输出 note）；
  8. 条目头 `验证日期：YYYY-MM-DD` 距今天数超过阈值（默认 180 天）。
解析不到目标的引用跳过并提示，不判失败，避免误报。
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

MD_REF_RE = re.compile(r"`([^`\n]+?\.md)`")
SECTION_RE = re.compile(r"§\s*(\d+(?:\.\d+)*)")
HEAD_NUM_RE = re.compile(r"^#{2,6}\s+(?:Item\s+)?(\d+(?:\.\d+)?)(?=[.、:：\s]|$)")
NUM_TOKEN_RE = re.compile(r"^(\d+)(?:\s*[–—\-~]\s*(\d+))?$")
NUM_CELL_RE = re.compile(
    r"^\d+(?:\s*[–—\-~]\s*\d+)?(?:\s*[,，、]\s*\d+(?:\s*[–—\-~]\s*\d+)?)*$")
BULLET_REF_RE = re.compile(
    r"\d+(?:\s*[–—\-~]\s*\d+)?(?:\s*[,，、]\s*\d+(?:\s*[–—\-~]\s*\d+)?)+"
    r"|\d+\s*[–—\-~]\s*\d+")
MAP_RE = re.compile(r"^\s*[-*]\s*条目映射\s*[:：]\s*(编号|章节)\s*$")
IDS_RE = re.compile(r"^\s*[-*]\s*条目编号\s*[:：]\s*(.+?)\s*$")
BASIS_RE = re.compile(r"^\s*[-*]?\s*验证依据\s*[:：]\s*(.+)$")
VDATE_RE = re.compile(r"^\s*[-*]?\s*验证日期\s*[:：]\s*(.+)$")
MAX_RANGE_SPAN = 1000


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def headings(path: Path) -> list:
    return [ln.strip() for ln in read(path).splitlines() if ln.lstrip().startswith("#")]


def heading_numbers(path: Path) -> set:
    nums = set()
    for line in headings(path):
        m = HEAD_NUM_RE.match(line)
        if m:
            nums.add(m.group(1))
    return nums


def entry_blocks(path: Path) -> list:
    """按 `## ` 标题切分，返回 [(条目编号, 条目文本)]；只保留带数字编号的条目。"""
    out, cur_num, buf = [], None, []
    for line in read(path).splitlines():
        if line.lstrip().startswith("## "):
            if cur_num is not None:
                out.append((cur_num, "\n".join(buf)))
            m = HEAD_NUM_RE.match(line.strip())
            cur_num = m.group(1) if m else None
            buf = [line]
        elif cur_num is not None:
            buf.append(line)
    if cur_num is not None:
        out.append((cur_num, "\n".join(buf)))
    return out


def resolve_md(target: Path, lib_dir: Path, ref: str):
    ref = ref.strip().replace("\\", "/")
    candidates = []
    if ref.startswith("agent/"):
        candidates.append(target / ref)
    else:
        candidates.append(lib_dir / ref)
        candidates.append(target / "agent" / "knowledge" / ref)
        candidates.append(target / ref)
    for c in candidates:
        if c.is_file():
            return c
    return None


def default_target(lib_dir: Path, index_text: str):
    m = re.search(r"主体[:：]\s*`([^`]+?\.md)`", index_text)
    if m:
        cand = lib_dir / m.group(1).strip()
        if cand.is_file():
            return cand
    skill = lib_dir / "SKILL.md"
    if skill.is_file():
        return skill
    others = [p for p in sorted(lib_dir.glob("*.md"))
              if not p.name.startswith("00-")]
    if len(others) == 1:
        return others[0]
    return None


def _num_covered(num: str, refs: set) -> bool:
    if num in refs:
        return True
    for r in refs:
        if num.startswith(r + ".") or r.startswith(num + "."):
            return True
    return False


def check_metadata(target: Path, lib_dir: Path, topic_files: list,
                   stale_days: int) -> tuple:
    """检查条目头元数据：验证依据路径必须存在（失败），验证日期超期告警。"""
    issues, warns = [], []
    today = date.today()
    for path in topic_files:
        for num, block in entry_blocks(path):
            for line in block.splitlines():
                m = BASIS_RE.match(line)
                if m:
                    raw = m.group(1).strip()
                    parts = [x.strip().strip("`").strip()
                             for x in re.split(r"[;；]", raw) if x.strip()]
                    for part in parts:
                        if not part:
                            continue
                        cand = Path(part)
                        if not cand.is_absolute():
                            cand = target / part
                        if not cand.exists():
                            issues.append("%s 条目 %s 验证依据路径不存在：%s" % (
                                path.name, num, part))
                    continue
                m = VDATE_RE.match(line)
                if m:
                    raw = m.group(1).strip().strip("`").strip()
                    try:
                        d = date.fromisoformat(raw)
                    except ValueError:
                        issues.append("%s 条目 %s 验证日期格式非法（应为 YYYY-MM-DD）：%s" % (
                            path.name, num, raw))
                        continue
                    age = (today - d).days
                    if age > stale_days:
                        warns.append("%s 条目 %s 验证日期已过 %d 天（阈值 %d 天），请复核" % (
                            path.name, num, age, stale_days))
    return issues, warns


def check_lib(target: Path, lib_dir: Path, stale_days: int = 180) -> tuple:
    """返回 (issues, warns, notes, checked_count)。"""
    issues, warns, notes = [], [], []
    idx = lib_dir / "00-索引.md"
    if not idx.is_file():
        issues.append("缺少 00-索引.md")
        return issues, warns, notes, 0
    text = read(idx)
    fallback = default_target(lib_dir, text)
    checked = 0
    skipped = 0
    has_entry_mapping = False
    num_cache = {}

    def nums_of(path: Path) -> set:
        if path not in num_cache:
            num_cache[path] = heading_numbers(path)
        return num_cache[path]

    topic_files = sorted(p for p in lib_dir.glob("*.md")
                         if not p.name.startswith("00-"))
    entry_ok = set()
    for p in topic_files:
        entry_ok |= heading_numbers(p)
    referenced_files = set()
    referenced_nums = set()

    # 头部契约
    mapping_mode = None
    ids_raw, ids_lineno = None, 0
    for lineno, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("## "):
            break
        m = MAP_RE.match(line)
        if m:
            mapping_mode = m.group(1)
            continue
        m = IDS_RE.match(line)
        if m:
            ids_raw, ids_lineno = m.group(1), lineno
            continue

    def check_token(tok: str, lineno: int):
        nonlocal has_entry_mapping, checked
        tok = tok.strip()
        if not tok:
            return
        m = NUM_TOKEN_RE.match(tok)
        if not m:
            issues.append("第 %d 行索引条目格式非法：%s" % (lineno, tok))
            return
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else None
        if b is None:
            has_entry_mapping = True
            checked += 1
            referenced_nums.add(str(a))
            if str(a) not in entry_ok:
                issues.append("第 %d 行索引条目 %s 无对应标题" % (lineno, a))
            return
        if a > b:
            issues.append("第 %d 行索引条目范围逆序：%s" % (lineno, tok))
            return
        if b - a > MAX_RANGE_SPAN:
            issues.append("第 %d 行索引条目范围跨度过大：%s" % (lineno, tok))
            return
        has_entry_mapping = True
        for n in range(a, b + 1):
            checked += 1
            referenced_nums.add(str(n))
            if str(n) not in entry_ok:
                issues.append("第 %d 行索引条目 %s 无对应标题" % (lineno, n))

    if ids_raw is not None:
        for tok in re.split(r"[,，、]", ids_raw):
            check_token(tok, ids_lineno)

    for lineno, line in enumerate(text.splitlines(), 1):
        refs = MD_REF_RE.findall(line)
        resolved = {}
        for ref in refs:
            hit = resolve_md(target, lib_dir, ref)
            checked += 1
            if hit is None:
                issues.append("第 %d 行引用的文件不存在：%s" % (lineno, ref))
            else:
                resolved[ref] = hit
                referenced_files.add(hit.resolve())

        # §N 章节引用：支持多目标与三段编号
        if "§" in line:
            targets = [resolved[ref] for ref in refs if ref in resolved]
            if not targets and fallback is not None:
                targets = [fallback]
            if not targets:
                skipped += len(SECTION_RE.findall(line))
            else:
                for num in SECTION_RE.findall(line):
                    checked += 1
                    referenced_nums.add(num)
                    if "." in num:
                        referenced_nums.add(num.split(".", 1)[0])
                    ok = any(
                        num in nums_of(t) or any(h.startswith(num + ".") for h in nums_of(t))
                        for t in targets)
                    if not ok:
                        issues.append("第 %d 行 §%s 在 %s 的标题中不存在" % (
                            lineno, num, "、".join(t.name for t in targets)))

        # 表格数字单元格（范围 + 逗号混合）
        if line.strip().startswith("|"):
            for cell in line.split("|"):
                cell = cell.strip()
                if not cell or not NUM_CELL_RE.match(cell):
                    continue
                for tok in re.split(r"[,，、]", cell):
                    check_token(tok, lineno)
            continue

        # 项目符号数字引用（含 条/强度/编号/条目 的列表行；先剔除计数与节号）
        stripped = line.lstrip()
        if stripped.startswith(("-", "*")) and any(
                k in line for k in ("条", "强度", "编号", "条目")):
            body = line
            if "：" in line:
                body = line.split("：", 1)[1]
            elif ":" in line:
                body = line.split(":", 1)[1]
            body = re.sub(r"\d+(?:\s*[–—\-~]\s*\d+)?\s*条", " ", body)
            body = re.sub(r"第\s*\d+(?:\.\d+)*\s*[节章]", " ", body)
            body = re.sub(r"\d+\s*天", " ", body)
            for mm in BULLET_REF_RE.finditer(body):
                for tok in re.split(r"[,，、]", mm.group(0)):
                    check_token(tok, lineno)

    if fallback is not None:
        referenced_files.add(fallback.resolve())

    # 反向：文件孤儿
    for p in topic_files:
        if p.resolve() not in referenced_files:
            warns.append("主题文件未被 00-索引.md 引用：%s" % p.name)

    # 反向：条目孤儿（仅条目映射模式）
    if mapping_mode == "章节":
        entry_mode = False
    elif mapping_mode == "编号":
        entry_mode = True
    elif ids_raw is not None:
        entry_mode = True
    else:
        entry_mode = has_entry_mapping
    if entry_mode:
        for p in topic_files:
            for num, _block in entry_blocks(p):
                if not _num_covered(num, referenced_nums):
                    warns.append("%s 条目 %s 未被 00-索引.md 引用" % (p.name, num))
    else:
        notes.append("索引按章节/文件映射，跳过条目级反向检查（严格检查可在头部声明 条目映射：编号 与 条目编号）")

    # 元数据
    meta_issues, meta_warns = check_metadata(target, lib_dir, topic_files, stale_days)
    issues.extend(meta_issues)
    warns.extend(meta_warns)

    if skipped:
        notes.append("跳过 %d 处无法定位目标文档的章节引用" % skipped)
    return issues, warns, notes, checked


def main() -> int:
    p = argparse.ArgumentParser(description="check agent/knowledge index references",
                                allow_abbrev=False)
    p.add_argument("--target", required=True, help="目标仓库根目录")
    p.add_argument("--stale-days", type=int, default=180,
                   help="验证日期超期告警阈值（天，默认 180）")
    p.add_argument("--strict", action="store_true", help="把告警也视为失败（退出码 1）")
    args = p.parse_args()

    target = Path(args.target).expanduser().resolve()
    kdir = target / "agent" / "knowledge"
    if not kdir.is_dir():
        print("未找到 agent/knowledge：%s" % kdir)
        return 0

    libs = [d for d in sorted(kdir.iterdir()) if d.is_dir() and not d.name.startswith("_")]
    if not libs:
        print("没有正式知识库（跳过）")
        return 0

    total_issues, total_warns = 0, 0
    for lib in libs:
        issues, warns, notes, checked = check_lib(target, lib, args.stale_days)
        total_warns += len(warns)
        if issues:
            total_issues += len(issues)
            print("FAIL  %s" % lib.name)
            for item in issues:
                print("      - %s" % item)
        else:
            print("PASS  %s（校验 %d 项引用）" % (lib.name, checked))
        for note in notes:
            print("      · %s" % note)
        for w in warns:
            print("      ! %s" % w)

    if total_issues:
        print("\n%d 处校验失败，请修正 00-索引.md、补齐条目或更新验证依据" % total_issues)
        return 1
    if total_warns and args.strict:
        print("\n%d 条告警（--strict 视为失败）" % total_warns)
        return 1
    if total_warns:
        print("\n全部通过（%d 条告警，请人工复核）" % total_warns)
    else:
        print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
