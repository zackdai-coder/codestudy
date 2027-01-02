"""工具注册表：强制「写工具默认 enabled=False」。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from schema import ToolSpec
from tools.response import ToolResponse

ToolHandler = Callable[[dict[str, Any]], ToolResponse]


@dataclass
class RegisteredTool:
    spec: ToolSpec
    handler: ToolHandler


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, spec: ToolSpec, handler: ToolHandler) -> None:
        # 治理硬规则：write 工具注册时强制关闭
        if spec.side_effect == "write":
            spec.enabled = False
        self._tools[spec.name] = RegisteredTool(spec=spec, handler=handler)

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def get_spec(self, name: str) -> ToolSpec | None:
        item = self._tools.get(name)
        return item.spec if item else None

    def all_specs(self, enabled_only: bool = False) -> list[ToolSpec]:
        specs = [item.spec for item in self._tools.values()]
        if enabled_only:
            specs = [s for s in specs if s.enabled]
        return sorted(specs, key=lambda s: (s.priority, s.name))

    def execute(self, name: str, args: dict[str, Any]) -> ToolResponse:
        item = self._tools.get(name)
        if not item:
            return ToolResponse(False, name, "", error=f"工具不存在：{name}")
        if not item.spec.enabled:
            return ToolResponse(False, name, "", error=f"工具未启用：{name}")
        try:
            return item.handler(args or {})
        except Exception as exc:  # noqa: BLE001
            return ToolResponse(False, name, "", error=f"{type(exc).__name__}: {exc}")

    def openai_tools(self, names: list[str] | None = None) -> list[dict[str, Any]]:
        specs = self.all_specs(enabled_only=True)
        if names is not None:
            allow = set(names)
            specs = [s for s in specs if s.name in allow]
        return [s.to_openai_tool() for s in specs]
