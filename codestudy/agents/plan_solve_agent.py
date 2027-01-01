"""PlanSolveAgent：适合学习路线规划与复杂系统设计拆解。"""

from __future__ import annotations

from ..core.agent import BaseAgent
from ..core.runtime import HarnessRuntime
from ..schema import RunResult


class PlanSolveAgent(BaseAgent):
    name = "PlanSolveAgent"
    system_prompt = (
        "你是 CodeStudy 学习规划师。先调用路线或检索工具拆解目标，"
        "按「前置基础 → 核心阶段 → 实战项目 → 自测验收」输出可执行计划。"
    )

    def run(self, question: str, role: str = "learner", session_id: str | None = None) -> RunResult:
        rt = HarnessRuntime(self.components)
        return rt.run(question, role=role, session_id=session_id, system_prompt=self.system_prompt, agent_name=self.name)
