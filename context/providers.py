"""上下文收集器：从画像、记忆、技能与历史中组装候选 ContextPacket。"""

from __future__ import annotations

from memory.search import search_memories
from schema import Citation
from context.history import HistoryManager
from context.types import ContextPacket


def gather_packets(
    question: str,
    profile_store=None,
    memory_store=None,
    skills_loader=None,
    citations: list[Citation] | None = None,
    history_pairs: list[dict[str, str]] | None = None,
) -> list[ContextPacket]:
    packets: list[ContextPacket] = []

    if profile_store is not None:
        summary = profile_store.summary_text()
        if summary:
            packets.append(ContextPacket(kind="profile", text=summary, score=0.75))

    if memory_store is not None:
        mems = search_memories(memory_store, question, limit=3)
        for m in mems:
            packets.append(
                ContextPacket(
                    kind="memory",
                    text=f"[记忆·{m['kind']}] {m['topic']}: {m['content']}",
                    score=0.68,
                    meta={"id": m["id"]},
                )
            )

    if skills_loader is not None:
        for s in skills_loader.match(question, limit=2):
            packets.append(
                ContextPacket(
                    kind="skill",
                    text=f"[学习方法·{s.title}]\n{s.body}",
                    score=0.82,
                    meta={"skill": s.name},
                )
            )

    if citations:
        for c in citations:
            packets.append(
                ContextPacket(
                    kind="retrieval",
                    text=f"[引用 {c.source}#{c.locator}] {c.title}\n{c.snippet}",
                    score=max(0.4, min(1.0, float(c.score))),
                    meta={"source": c.source, "locator": c.locator},
                )
            )

    if history_pairs:
        hist_txt = HistoryManager().compress(history_pairs)
        if hist_txt:
            packets.append(ContextPacket(kind="history", text=hist_txt, score=0.55))

    return packets
