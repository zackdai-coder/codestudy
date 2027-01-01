"""ReActStudyAgent：默认主学习智能体（原生 Tool Calling + ReAct 循环 + Harness 门禁）。"""

from __future__ import annotations

from ..core.agent import BaseAgent
from ..core.runtime import THIN_HARNESS_SYSTEM_PROMPT, HarnessRuntime
from ..schema import RunResult


class ReActStudyAgent(BaseAgent):
    name = "ReActStudyAgent"
    system_prompt = "你是 CodeStudy 学习助手（ReAct + 2.0 薄 Harness）。\n" + THIN_HARNESS_SYSTEM_PROMPT

    def run(self, question: str, role: str = "learner", session_id: str | None = None) -> RunResult:
        rt = HarnessRuntime(self.components)
        return rt.run(question, role=role, session_id=session_id, system_prompt=self.system_prompt, agent_name=self.name)
