"""轻量重排协议：默认按标题命中 + 关键词覆盖度微调。"""

from __future__ import annotations

from schema import Citation
from retrieval.store import tokenize


def rerank(query: str, citations: list[Citation], top_k: int = 6) -> list[Citation]:
    qt = set(tokenize(query))
    if not qt or not citations:
        return citations[:top_k]
    rescored: list[tuple[float, Citation]] = []
    for c in citations:
        title_t = set(tokenize(c.title))
        title_bonus = 0.01 * len(qt & title_t)
        rescored.append((c.score + title_bonus, c))
    rescored.sort(key=lambda x: -x[0])
    return [c for _, c in rescored[:top_k]]
