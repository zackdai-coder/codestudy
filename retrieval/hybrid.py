"""多路排名融合（RRF）与 staged 分级检索（参照 box_harness_agent §9/§12）。"""

from __future__ import annotations

from schema import Citation
from retrieval.embeddings import EmbeddingProvider, cosine_sim
from retrieval.store import RetrievalStore


def rrf_merge(lists: list[list[Citation]], top_k: int = 6, k: int = 60) -> list[Citation]:
    """Reciprocal Rank Fusion：无需分数归一化，直接按名次融合。"""
    scores: dict[tuple[str, str], float] = {}
    best: dict[tuple[str, str], Citation] = {}
    for lst in lists:
        for rank, c in enumerate(lst, start=1):
            key = (c.source, c.locator)
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            if key not in best or c.score > best[key].score:
                best[key] = c
    ranked = sorted(scores.items(), key=lambda x: -x[1])[:top_k]
    out: list[Citation] = []
    for key, sc in ranked:
        c = best[key]
        out.append(Citation(source=c.source, locator=c.locator, snippet=c.snippet, score=sc, title=c.title, kind=c.kind))
    return out


def staged_search(
    store: RetrievalStore,
    embedder: EmbeddingProvider,
    query: str,
    round_num: int = 1,
    mode: str = "staged",
    top_k: int = 6,
    kinds: tuple[str, ...] | None = None,
) -> tuple[list[Citation], str]:
    """staged: 前 2 轮走 BM25 + 关键词；召回不足或第 3 轮起启用向量重排融合。"""
    bm25_hits = store.bm25_search(query, top_k=top_k * 2, kinds=kinds)
    kw_hits = store.keyword_search(query, top_k=top_k, kinds=kinds)

    use_vector = (mode == "fusion") or (mode == "staged" and (round_num >= 3 or len(bm25_hits) < 3))
    if not use_vector:
        return rrf_merge([bm25_hits, kw_hits], top_k=top_k), "bm25+keyword"

    candidates = rrf_merge([bm25_hits, kw_hits], top_k=top_k * 3)
    if not candidates:
        return [], "vector_empty"
    q_vec = embedder.embed([query])[0]
    c_vecs = embedder.embed([f"{c.title}\n{c.snippet}" for c in candidates])
    vec_ranked = sorted(
        zip(candidates, (cosine_sim(q_vec, cv) for cv in c_vecs)),
        key=lambda x: -x[1],
    )
    vec_hits = [
        Citation(source=c.source, locator=c.locator, snippet=c.snippet, score=sc, title=c.title, kind=c.kind)
        for c, sc in vec_ranked
    ]
    return rrf_merge([bm25_hits, kw_hits, vec_hits], top_k=top_k), "bm25+keyword+vector"
