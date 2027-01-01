"""ReflectionAgent：针对学习理解或错题复盘进行自我反思修正。"""

from __future__ import annotations

from ..core.agent import BaseAgent
from ..core.runtime import HarnessRuntime
from ..schema import RunResult


class ReflectionAgent(BaseAgent):
    name = "ReflectionAgent"
    system_prompt = (
        "你是 CodeStudy 复盘教练。先依据检索资料给出解答，"
        "再自检：是否遗漏边界条件、常见陷阱、面试官追问点，最后给出更精炼的修订版。"
    )

    def run(self, question: str, role: str = "learner", session_id: str | None = None) -> RunResult:
        rt = HarnessRuntime(self.components)
        return rt.run(question, role=role, session_id=session_id, system_prompt=self.system_prompt, agent_name=self.name)
