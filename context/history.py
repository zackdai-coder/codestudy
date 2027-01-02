"""会话历史压缩管理器：按轮次裁剪并标注「仅用于理解指代，不作为事实依据」。"""

from __future__ import annotations

from typing import Any


class HistoryManager:
    def __init__(self, max_turns: int = 4, max_chars: int = 2400) -> None:
        self.max_turns = max_turns
        self.max_chars = max_chars

    def compress(self, pairs: list[dict[str, str]]) -> str:
        if not pairs:
            return ""
        selected = pairs[-self.max_turns :]
        lines = ["[历史对话参考（仅用于理解指代，不作为引用依据）]"]
        used = len(lines[0])
        for p in selected:
            q = str(p.get("q", "")).strip()[:220]
            a = str(p.get("a", "")).strip()[:500]
            block = f"Q: {q}\nA: {a}"
            if used + len(block) > self.max_chars:
                break
            lines.append(block)
            used += len(block)
        return "\n".join(lines) if len(lines) > 1 else ""

    def format_openai_messages(self, pairs: list[dict[str, Any]]) -> list[dict[str, str]]:
        msgs: list[dict[str, str]] = []
        for p in pairs[-self.max_turns :]:
            if p.get("q"):
                msgs.append({"role": "user", "content": str(p["q"])})
            if p.get("a"):
                msgs.append({"role": "assistant", "content": str(p["a"])})
        return msgs
