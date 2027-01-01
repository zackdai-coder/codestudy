"""异步生命周期辅助（预热索引、优雅关闭钩子）。"""

from __future__ import annotations

from typing import Callable


class LifecycleHooks:
    def __init__(self) -> None:
        self._startup: list[Callable[[], None]] = []
        self._shutdown: list[Callable[[], None]] = []

    def on_startup(self, fn: Callable[[], None]) -> None:
        self._startup.append(fn)

    def on_shutdown(self, fn: Callable[[], None]) -> None:
        self._shutdown.append(fn)

    def start(self) -> None:
        for fn in self._startup:
            fn()

    def stop(self) -> None:
        for fn in self._shutdown:
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
