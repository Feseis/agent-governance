"""网络红线：未经显式授权不发起下载或依赖拉取。"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

import _common as C

HTTP_PATTERNS = [
    r"\b(curl|wget)\b",
    r"\binvoke-webrequest\b",
    r"\binvoke-restmethod\b",
    r"\biwr\b",
    r"\birm\b",
    r"\b(start-bitstransfer)\b",
]

INSTALL_PATTERNS = [
    r"\bpip3?\s+install\b",
    r"\bpython[0-9.]*\s+-m\s+pip\s+install\b",
    r"\b(uv|poetry|conda)\s+(pip\s+)?(install|add|sync)\b",
    r"\b(npm|pnpm|yarn)\s+(i|install|add)\b",
    r"\bgit\s+(clone|fetch|pull|submodule)\b",
    r"\bdocker\s+(pull|run|build)\b",
    r"\b(apt|apt-get|brew|choco|winget|scoop)\s+(install|upgrade|update)\b",
    r"\bgradlew?(\.bat)?\s+.*\bdependencies\b",
    r"\bmvn\s+dependency",
]

NET_PATTERNS = HTTP_PATTERNS + INSTALL_PATTERNS

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
URL_RE = re.compile(r"\bhttps?://[^\s'\"<>|]+", re.I)


def loopback_target(cmd: str) -> bool:
    """命令里的 http(s) 目标全部指向本机回环，且不含 userinfo 伪装。"""
    urls = URL_RE.findall(cmd or "")
    if not urls:
        return False
    for url in urls:
        try:
            parts = urlsplit(url)
        except Exception:
            return False
        if "@" in parts.netloc:
            return False
        if (parts.hostname or "").lower() not in LOOPBACK_HOSTS:
            return False
    return True


def authorized(event: dict = None) -> bool:
    sess = str((event or {}).get("session_id") or "")
    if C.download_allowed(sess):
        return True
    return bool(C.load_config().get("allow_network"))


def check(event: dict) -> tuple:
    """返回 (code, rule, reason, hint)；None 表示通过。"""
    cmd = C.extract_command(event)
    if not cmd or not C.matches_any(cmd, NET_PATTERNS):
        return None
    try:
        import cmd_policy as P
        if P.analyze(cmd).get("all_read"):
            return None                    # 只读命令（如 grep "curl" 文档）不发起下载
    except Exception:
        pass
    if authorized(event):
        return None
    if (C.matches_any(cmd, HTTP_PATTERNS)
            and not C.matches_any(cmd, INSTALL_PATTERNS)
            and loopback_target(cmd)):
        return None
    return (C.DENY, "R-NET-NOAUTH",
            "未授权的网络/依赖下载",
            "本机回环(127.0.0.1/localhost) HTTP 已放行；外网或依赖下载需授权：执行 mode.py set --msg '... do' --allow-download，或改 config.json 的 allow_network")
