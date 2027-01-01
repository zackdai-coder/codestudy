"""SimpleStudyAgent：轻量单轮/直答智能体。"""

from __future__ import annotations

from ..core.agent import BaseAgent
from ..core.runtime import HarnessRuntime
from ..schema import RunResult


class SimpleStudyAgent(BaseAgent):
    name = "SimpleStudyAgent"
    system_prompt = "你是 CodeStudy 简洁答疑助手，先给核心结论再给关键引用。"

    def run(self, question: str, role: str = "learner", session_id: str | None = None) -> RunResult:
        rt = HarnessRuntime(self.components)
        return rt.run(question, role=role, session_id=session_id, system_prompt=self.system_prompt, agent_name=self.name)
