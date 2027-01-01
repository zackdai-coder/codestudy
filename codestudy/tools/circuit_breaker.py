"""工具熔断器：连续失败达到阈值后临时熔断，防止循环空转。"""

from __future__ import annotations

import threading
import time


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}
        self._lock = threading.Lock()

    def allow(self, tool_name: str) -> bool:
        with self._lock:
            opened = self._opened_at.get(tool_name)
            if opened is None:
                return True
            if time.monotonic() - opened >= self.recovery_seconds:
                self._opened_at.pop(tool_name, None)
                self._failures[tool_name] = 0
                return True
            return False

    def record_success(self, tool_name: str) -> None:
        with self._lock:
            self._failures[tool_name] = 0
            self._opened_at.pop(tool_name, None)

    def record_failure(self, tool_name: str) -> None:
        with self._lock:
            cnt = self._failures.get(tool_name, 0) + 1
            self._failures[tool_name] = cnt
            if cnt >= self.failure_threshold:
                self._opened_at[tool_name] = time.monotonic()
