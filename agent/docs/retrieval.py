"""文档关系与知识库检索，读取 SQLite 和 Markdown 源数据。"""
from __future__ import annotations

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


def search_knowledge(data, words):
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
            text = body.casefold()
            if not all(word in metadata or word in text for word in words):
                continue
            matching_line = next((n for n in range(start, end)
                                  if any(word in lines[n].casefold() for word in words)), start)
            score = sum(6 if word in heading.casefold() else 3 if word in metadata else 1 for word in words)
            hits.append((score, {"source": "knowledge", "library": file["library"], "path": file["path"],
                                 "section": heading, "line": matching_line + 1,
                                 "snippet": snippet("\n".join(lines[matching_line:end]), words)}))
    hits.sort(key=lambda item: (-item[0], item[1]["path"], item[1]["line"]))
    return hits
