"""ContextBuilder：Gather → Select(MMR 去重) → Structure → Budget（预留 15% 输出空间）。"""

from __future__ import annotations

import re

from context.token_counter import TokenCounter
from context.types import ContextBuildResult, ContextPacket


def _word_set(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", text.lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class ContextBuilder:
    def __init__(self, max_tokens: int = 8000, reserve_ratio: float = 0.15) -> None:
        self.max_tokens = max_tokens
        self.budget = int(max_tokens * (1.0 - reserve_ratio))
        self.counter = TokenCounter()

    def build(self, packets: list[ContextPacket]) -> ContextBuildResult:
        if not packets:
            return ContextBuildResult([], "", 0, self.budget, 0, {"packet_count": 0})

        # MMR 风格去重与排序
        remaining = list(packets)
        selected: list[ContextPacket] = []
        selected_sets: list[set[str]] = []
        used = 0
        dropped = 0

        while remaining:
            best_idx = 0
            best_val = -1e9
            for i, p in enumerate(remaining):
                ws = _word_set(p.text)
                sim = max((_jaccard(ws, s) for s in selected_sets), default=0.0)
                val = p.score - 0.35 * sim
                if val > best_val:
                    best_val = val
                    best_idx = i
            cand = remaining.pop(best_idx)
            toks = self.counter.count(cand.text)
            cand.tokens = toks
            if used + toks > self.budget:
                dropped += 1
                continue
            selected.append(cand)
            selected_sets.append(_word_set(cand.text))
            used += toks

        order = {"profile": 0, "skill": 1, "memory": 2, "retrieval": 3, "history": 4}
        selected.sort(key=lambda p: order.get(p.kind, 9))
        rendered = "\n\n".join(p.text for p in selected)
        return ContextBuildResult(
            packets=selected,
            rendered=rendered,
            total_tokens=used,
            budget_tokens=self.budget,
            dropped_count=dropped,
            diagnostics={
                "packet_count": len(selected),
                "dropped_count": dropped,
                "utilization": round(used / max(1, self.budget), 3),
            },
        )
