"""BaseAgent 基类（参考 hello-agents/core/agent.py）。"""

from __future__ import annotations

from schema import RunResult
from core.components import AgentComponents
from core.runtime import THIN_HARNESS_SYSTEM_PROMPT, HarnessRuntime


class BaseAgent:
    name: str = "BaseAgent"
    system_prompt: str = THIN_HARNESS_SYSTEM_PROMPT

    def __init__(self, components: AgentComponents) -> None:
        self.components = components

    def run(self, question: str, **kwargs) -> RunResult:
        raise NotImplementedError

    def run_stream(self, question: str, role: str = "learner", session_id: str | None = None, stream: bool = True):
        """默认流式入口：所有 Agent 复用 2.0 薄 Harness 运行循环。"""
        rt = HarnessRuntime(self.components)
        return rt.run_stream(
            question,
            role=role,
            session_id=session_id,
            system_prompt=self.system_prompt,
            agent_name=self.name,
            stream=stream,
        )
