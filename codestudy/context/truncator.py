"""工具观察结果截断器，避免长检索输出撑爆上下文窗口。"""

from __future__ import annotations


class ObservationTruncator:
    def __init__(self, max_chars: int = 3200) -> None:
        self.max_chars = max_chars

    def truncate(self, text: str) -> str:
        if len(text) <= self.max_chars:
            return text
        head = int(self.max_chars * 0.72)
        tail = int(self.max_chars * 0.2)
        omitted = len(text) - head - tail
        return f"{text[:head]}\n\n...（已按上下文预算省略 {omitted} 字符）...\n\n{text[-tail:]}"
