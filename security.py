"""出口脱敏、敏感信息识别与安全路径校验。"""

from __future__ import annotations

import re
from pathlib import Path

SENSITIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}")),
    ("phone_cn", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("id_card_cn", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("secret_assign", re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|access_token)\s*[:=]\s*['\"]?[^\s'\"]{8,}")),
]


def detect_sensitive(text: str) -> list[str]:
    if not text:
        return []
    hits = []
    for name, pat in SENSITIVE_PATTERNS:
        if pat.search(text):
            hits.append(name)
    return hits


def mask_text(text: str) -> str:
    """对出口文本做确定性脱敏，不改原始语料与索引。"""
    if not text:
        return text
    out = text
    out = re.sub(r"\bsk-[A-Za-z0-9_-]{16,}\b", "sk-***REDACTED***", out)
    out = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}", "Bearer ***REDACTED***", out)
    out = re.sub(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)", r"\1****\2", out)
    out = re.sub(r"(?<!\d)(\d{4})\d{10}([\dXx]{4})(?!\d)", r"\1**********\2", out)
    out = re.sub(
        r"\b([A-Za-z0-9._%+-]{2})[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b",
        r"\1***\2",
        out,
    )
    out = re.sub(
        r"(?i)(\b(?:api[_-]?key|secret|password|passwd|access_token)\s*[:=]\s*['\"]?)[^\s'\"]{8,}",
        r"\1***REDACTED***",
        out,
    )
    return out


def is_safe_subpath(root: Path, target: Path) -> bool:
    """防止目录穿越：target 必须严格位于 root 内。"""
    try:
        root_r = root.resolve()
        target_r = target.resolve()
        target_r.relative_to(root_r)
        return True
    except (ValueError, OSError):
        return False
