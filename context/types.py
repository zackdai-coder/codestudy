"""上下文工程数据结构（参考 hello-agents/context/types.py）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ContextPacket:
    kind: str       # profile | memory | skill | retrieval | history | instruction
    text: str
    score: float = 0.5
    tokens: int = 0
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextBuildResult:
    packets: list[ContextPacket]
    rendered: str
    total_tokens: int
    budget_tokens: int
    dropped_count: int = 0
    diagnostics: dict[str, Any] = field(default_factory=dict)
