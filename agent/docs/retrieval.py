"""文档关系与知识库检索，读取 SQLite 和 Markdown 源数据。"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

try:
    from . import status_model as SM
except ImportError:
    import status_model as SM

DOC_ID = re.compile(r"(?<![A-Za-z0-9_-])[A-Z]-[0-9]{3,}(?![A-Za-z0-9_-])")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)(?:\s+#+)?\s*$")
HISTORICAL_STATUS = SM.HISTORICAL_STATUS


def prose_lines(body):
    """按行略过围栏，保留原行号以便定位提及和标题。"""
    fence = ""
    for line_number, line in enumerate(body.splitlines(), 1):
        marker = FENCE.match(line)
        if not fence and marker:
            fence = marker[1]
        elif fence and marker and marker[1].startswith(fence) and not marker[2].strip():
            fence = ""
        elif not fence:
            yield line_number, line


def mention_evidence(docs, sections):
    evidence = defaultdict(list)
    for section in sections:
        source = section["doc_id"]
        for line, text in prose_lines(section["body"]):
            for target in dict.fromkeys(DOC_ID.findall(text)):
                if target in docs and target != source:
                    evidence[source, target].append({
                        "section": section["heading"] or section["kind"],
                        "seq": section["seq"], "line": line,
                    })
    return evidence


def mention_pairs(docs, sections, links):
    """正文应写入的自动提及集合：排除手动 cites 和自引。"""
    expected = set(mention_evidence(docs, sections))
    formal = {(link["from_id"], link["to_id"]) for link in links
              if link.get("rel") == "cites" and link.get("origin", "manual") == "manual"}
    return expected - formal


def mention_persisted(links):
    """link 表中已持久化的自动提及集合。"""
    return {(link["from_id"], link["to_id"]) for link in links
            if link.get("rel") == "cites" and link.get("origin") == "mention"}


def relations(docs, sections, links):
    """显式关系读手动 link；正文提及读持久化 origin=mention 行，正文提供证据。"""
    result = {doc_id: {"outgoing": [], "incoming": [], "mentions": [],
                       "mentioned_by": [], "superseded_by": [],
                       "replacement_heads": [], "supersedes_chain": []}
              for doc_id in docs}
    for link in links:
        if link.get("origin", "manual") != "manual":
            continue
        source, target = link["from_id"], link["to_id"]
        if source in result and target in result:
            result[source]["outgoing"].append({"id": target, "rel": link["rel"], "origin": "manual"})
            result[target]["incoming"].append({"id": source, "rel": link["rel"], "origin": "manual"})
    evidence = mention_evidence(docs, sections)
    for source, target in sorted(mention_persisted(links)):
        if source not in result or target not in result or target == source:
            continue
        proof = evidence.get((source, target), [])
        result[source]["mentions"].append({"id": target, "origin": "mention", "evidence": proof})
        result[target]["mentioned_by"].append({"id": source, "origin": "mention", "evidence": proof})
    for doc_id, doc in docs.items():
        target = doc["supersedes"]
        if target in result:
            result[target]["superseded_by"].append(doc_id)
        seen = {doc_id}
        while target and target not in seen:
            result[doc_id]["supersedes_chain"].append(target)
            seen.add(target)
            target = docs[target]["supersedes"] if target in docs else None
    for doc_id in result:
        seen = {doc_id}
        pending = list(result[doc_id]["superseded_by"])
        heads = []
        while pending:
            successor = pending.pop()
            if successor in seen:
                continue
            seen.add(successor)
            children = result[successor]["superseded_by"]
            pending.extend(children)
            if not children and docs[successor]["status"] not in HISTORICAL_STATUS:
                heads.append(successor)
        result[doc_id]["replacement_heads"] = sorted(heads)
    return result


def query_words(query):
    return tuple(dict.fromkeys(query.casefold().split()))


CJK_RUN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")


def cjk_bigrams(text):
    """CJK 连续片段切二元词（单字保留单字），用于零命中时的部分匹配。"""
    grams = []
    for run in CJK_RUN.findall(str(text or "").casefold()):
        if len(run) == 1:
            grams.append(run)
        else:
            grams.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tuple(dict.fromkeys(grams))


def alias_groups(root: Path) -> list:
    """读取 triggers.json 顶层可选 aliases：{词: [别名...]}，返回别名组列表。"""
    path = Path(root) / "agent" / "knowledge" / "triggers.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    aliases = data.get("aliases") if isinstance(data, dict) else None
    if not isinstance(aliases, dict):
        return []
    groups = []
    for key, values in aliases.items():
        if not isinstance(key, str) or not key.strip():
            continue
        members = [key.strip()]
        if isinstance(values, list):
            for value in values:
                if isinstance(value, str) and value.strip():
                    members.append(value.strip())
        if len(members) > 1:
            groups.append(tuple(dict.fromkeys(x.casefold() for x in members)))
    return groups


def alias_variants(words, groups) -> list:
    """零命中时按别名组替换查询词，返回待尝试的词组合（不含原组合）。"""
    options = []
    for word in words:
        low = word.casefold()
        alts = []
        for group in groups:
            if low in group:
                alts = [member for member in group if member != low]
                break
        options.append(alts or [low])
    variants = [()]
    for opts in options:
        variants = [prefix + (opt,) for prefix in variants for opt in opts][:16]
    original = tuple(word.casefold() for word in words)
    return [variant for variant in variants if variant != original]


def suggest_words(query, vocabulary, limit=5) -> list:
    """从候选词中按包含关系与 CJK 二元/单字重合度给出相近词建议。"""
    q = str(query or "").casefold().strip()
    if not q:
        return []
    q_grams = set(cjk_bigrams(q))
    q_cjk = "".join(CJK_RUN.findall(q))
    q_chars = set(q_cjk)
    scored, seen = [], set()
    for raw in vocabulary:
        term = str(raw or "").strip()
        if not term:
            continue
        low = term.casefold()
        if low == q or low in seen:
            continue
        seen.add(low)
        score = 0
        if q in low or low in q:
            score += 10
        grams = set(cjk_bigrams(low))
        score += len(q_grams & grams) * 3
        t_cjk = "".join(CJK_RUN.findall(low))
        score += len(q_chars & set(t_cjk))
        if score >= 2:
            scored.append((-score, len(term), term))
    scored.sort()
    return [term for _, _, term in scored[:limit]]


def snippet(text, words, width=115):
    flat = " ".join(text.split())
    positions = [flat.casefold().find(word) for word in words]
    start = max(0, min((p for p in positions if p >= 0), default=0) - 24)
    return ("…" if start else "") + flat[start:start + width] + ("…" if start + width < len(flat) else "")


def knowledge_data(root: Path) -> dict:
    base = root / "agent" / "knowledge"
    files = []
    for path in sorted(base.rglob("*.md")):
        relative = path.relative_to(base)
        if (any(part.startswith(("_", ".")) for part in relative.parts)
                or path.is_symlink() or not path.resolve().is_relative_to(base.resolve())):
            continue
        text = path.read_text(encoding="utf-8-sig")
        headings = [{"line": number, "heading": match[1]}
                    for number, line in prose_lines(text) if (match := HEADING.match(line))]
        files.append({"library": relative.parts[0] if len(relative.parts) > 1 else "",
                      "path": path.relative_to(root).as_posix(), "text": text, "headings": headings})
    triggers = base / "triggers.json"
    return {"schema_version": 1, "files": files,
            "triggers_text": triggers.read_text(encoding="utf-8-sig") if triggers.is_file() else ""}


def _word_score(word, metadata, heading, text, partial=False):
    """单词匹配：精确命中沿用原权重；partial 时 CJK 二元部分命中返回较低权重。"""
    if word in heading:
        return 6
    if word in metadata:
        return 3
    if word in text:
        return 1
    if partial:
        grams = cjk_bigrams(word)
        if grams and any(g in metadata or g in text for g in grams):
            return 1
    return 0


def search_knowledge(data, words, partial=False, match_label=""):
    hits = []
    for file in data["files"]:
        lines = file["text"].splitlines()
        headings = file["headings"]
        starts = [{"line": 1, "heading": ""}] + [h for h in headings if h["line"] > 1]
        if headings and headings[0]["line"] == 1:
            starts[0] = headings[0]
        for index, section in enumerate(starts):
            start = section["line"] - 1
            end = starts[index + 1]["line"] - 1 if index + 1 < len(starts) else len(lines)
            heading = section["heading"]
            body = "\n".join(lines[start:end])
            metadata = (file["path"] + " " + heading).casefold()
            heading_low = heading.casefold()
            text = body.casefold()
            weights = [_word_score(word, metadata, heading_low, text, partial) for word in words]
            if not words or not all(weights):
                continue
            matching_line = next((n for n in range(start, end)
                                  if any(word in lines[n].casefold() for word in words)), start)
            hit = {"source": "knowledge", "library": file["library"], "path": file["path"],
                   "section": heading, "line": matching_line + 1,
                   "snippet": snippet("\n".join(lines[matching_line:end]), words)}
            if match_label:
                hit["match"] = match_label
            hits.append((sum(weights), hit))
    hits.sort(key=lambda item: (-item[0], item[1]["path"], item[1]["line"]))
    return hits
