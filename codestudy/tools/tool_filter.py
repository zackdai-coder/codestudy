"""按角色与路由提示过滤本轮可提供给模型的工具清单。"""

from __future__ import annotations

from ..schema import ToolSpec


def filter_tools(specs: list[ToolSpec], role: str, hints: list[str] | None = None) -> list[ToolSpec]:
    allowed = [s for s in specs if s.enabled and role in s.roles]
    if not hints:
        return allowed
    hint_set = set(hints)
    preferred = [s for s in allowed if s.name in hint_set]
    others = [s for s in allowed if s.name not in hint_set]
    return preferred + others
