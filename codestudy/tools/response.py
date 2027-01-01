"""统一 ToolResponse 协议（参考 hello-agents/tools/response.py）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..schema import Citation


@dataclass
class ToolResponse:
    ok: bool
    tool_name: str
    content: str
    citations: list[Citation] = field(default_factory=list)
    error: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "tool_name": self.tool_name,
            "content": self.content,
            "citations": [c.as_dict() for c in self.citations],
            "error": self.error,
            "meta": self.meta,
        }
