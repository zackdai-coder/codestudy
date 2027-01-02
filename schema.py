"""统一输出契约与核心数据结构（对齐 AGENTS.md §6）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Citation:
    source: str
    locator: str
    snippet: str
    score: float = 0.0
    title: str = ""
    kind: str = "corpus"  # corpus | interview | paper | book | skill | memory | profile

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "locator": self.locator,
            "snippet": self.snippet,
            "score": round(float(self.score), 4),
            "title": self.title,
            "kind": self.kind,
        }


@dataclass
class GateResult:
    allowed: bool
    stage: str
    code: str
    reason: str
    fallback: str = "block"  # continue | retry | degrade | block

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    side_effect: str = "read"      # read | write
    risk: str = "low"              # low | medium | high
    enabled: bool = True
    roles: tuple[str, ...] = ("learner", "author")
    domain: str = "general"
    priority: int = 50
    triggers: tuple[str, ...] = ()

    def to_openai_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class RunResult:
    answer: str
    citations: list[Citation] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    status: str = "completed"  # completed | degraded | blocked | failed
    run_id: str = ""
    route: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
    gates: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    agent_name: str = "ReActStudyAgent"

    def as_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "citations": [c.as_dict() for c in self.citations],
            "pending": list(self.pending),
            "status": self.status,
            "run_id": self.run_id,
            "route": dict(self.route),
            "trace": list(self.trace),
            "gates": dict(self.gates),
            "metrics": dict(self.metrics),
            "agent_name": self.agent_name,
        }
