"""可注册门禁流水线：pre_decide → pre_act → post_act（顺序固定、拦截即短路）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from schema import GateResult

STAGES = ("pre_decide", "pre_act", "post_act")


@dataclass
class GateContext:
    question: str
    role: str
    config: Any
    decision: dict[str, Any] = field(default_factory=dict)
    tool_name: str | None = None
    tool_args: dict[str, Any] = field(default_factory=dict)
    spec: Any = None
    answer: str = ""
    citations: list[Any] = field(default_factory=list)


GateFn = Callable[[GateContext], GateResult]


class GatePipeline:
    def __init__(self) -> None:
        self._stages: dict[str, list[tuple[str, GateFn]]] = {s: [] for s in STAGES}

    def add(self, stage: str, name: str, fn: GateFn) -> "GatePipeline":
        if stage not in self._stages:
            raise ValueError(f"未知阶段：{stage}")
        self._stages[stage].append((name, fn))
        return self

    def run(self, stage: str, ctx: GateContext) -> tuple[GateResult, list[dict[str, Any]]]:
        records: list[dict[str, Any]] = []
        last = GateResult(True, stage, "ok", "无门禁", "continue")
        for name, fn in self._stages[stage]:
            res = fn(ctx)
            records.append({"gate": name, **res.as_dict()})
            last = res
            if not res.allowed:
                return res, records
        return last, records

    def describe(self) -> dict[str, list[str]]:
        return {stage: [name for name, _ in items] for stage, items in self._stages.items()}


def default_pipeline() -> GatePipeline:
    from agents.gates import auth_gate, danger_gate, format_gate, grounding_gate, pii_gate

    pipe = GatePipeline()
    pipe.add("pre_decide", "danger", lambda c: danger_gate(c.question, c.decision))
    pipe.add(
        "pre_act",
        "auth",
        lambda c: auth_gate(c.question, c.tool_name, c.tool_args, c.role, c.config, c.spec),
    )
    pipe.add("post_act", "grounding", lambda c: grounding_gate(c.answer, c.citations, c.question))
    pipe.add("post_act", "format", lambda c: format_gate(c.answer))
    pipe.add("post_act", "pii", lambda c: pii_gate(c.answer))
    return pipe
