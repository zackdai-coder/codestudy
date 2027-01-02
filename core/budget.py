"""调用预算控制器：限制单次运行的模型调用次数、Token 与耗时。"""

from __future__ import annotations

import time


class CallBudget:
    def __init__(self, max_calls: int = 12, max_tokens: int = 8000, timeout_seconds: float = 45.0) -> None:
        self.max_calls = max_calls
        self.max_tokens = max_tokens
        self.timeout_seconds = timeout_seconds
        self.calls = 0
        self.tokens = 0
        self._t0 = time.monotonic()

    def record_call(self, tokens: int = 0) -> None:
        self.calls += 1
        self.tokens += max(0, int(tokens))

    def exhausted(self) -> tuple[bool, str]:
        if self.calls >= self.max_calls:
            return True, f"模型调用次数达到上限 ({self.calls}/{self.max_calls})"
        if time.monotonic() - self._t0 >= self.timeout_seconds:
            return True, f"运行耗时超过硬上限 ({self.timeout_seconds}s)"
        return False, ""

    def elapsed_ms(self) -> float:
        return round((time.monotonic() - self._t0) * 1000, 1)
