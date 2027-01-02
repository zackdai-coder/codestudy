"""记忆关键词 + 重要性混合召回。"""

from __future__ import annotations

import re
from typing import Any

from memory.store import MemoryStore


def _terms(text: str) -> set[str]:
    low = text.lower()
    latin = set(re.findall(r"[a-z0-9_+#.-]{2,}", low))
    cjk = set(re.findall(r"[\u4e00-\u9fff]{2,}", low))
    return latin | cjk


def search_memories(store: MemoryStore, query: str, limit: int = 5) -> list[dict[str, Any]]:
    qt = _terms(query)
    if not qt:
        return store.list_recent(limit=limit)
    scored: list[tuple[float, dict[str, Any]]] = []
    for item in store.all():
        hay = f"{item.get('topic', '')} {item.get('tags', '')} {item.get('content', '')}"
        ht = _terms(hay)
        overlap = sum(1 for t in qt if t in ht or t in hay.lower())
        if overlap > 0:
            score = overlap + float(item.get("importance", 0.5)) * 0.5
            scored.append((score, item))
    scored.sort(key=lambda x: -x[0])
    return [item for _, item in scored[:limit]]
