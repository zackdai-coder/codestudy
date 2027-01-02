"""前置路由（Router）：只收紧、不放宽。

在进入循环前用极低成本判断意图（intent）、路由（route）与推荐工具（hints）。
无论路由给出什么结果，后面的危险命令门禁、鉴权门禁、引用校验与 post_act 永远照常执行。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

from agents.gates import danger_gate

CHITCHAT_RE = re.compile(
    r"^(你好[吗呀啊]?|您好|嗨|哈喽|hi|hello|谢谢|多谢|感谢|thanks|帮助|help|再见|拜拜)[\s！!。,.?？~]*$",
    re.I,
)
SELF_RE = re.compile(r"(你是谁|你能做什么|你会什么|有什么功能|自我介绍|怎么用你)", re.I)
INTERVIEW_RE = re.compile(r"(面试|八股|面经|追问|高频考点|mianstack|面试官)", re.I)
QUIZ_RE = re.compile(r"(出题|自测|测验|quiz|考我|练习一下)", re.I)
PLAN_RE = re.compile(r"(学习路线|怎么学|规划|学习路径|roadmap|先学什么)", re.I)
HOWTO_RE = re.compile(r"(怎么做|如何实现|步骤|最佳实践|对比|区别|优缺点)", re.I)


@dataclass
class RouteDecision:
    intent: str         # lookup | interview | quiz | plan | howto | chitchat | risky | unknown
    route: str          # loop | direct | reject
    confidence: float
    reason: str
    hints: list[str] = field(default_factory=list)
    direct_answer: str = ""
    source: str = "rule"

    def as_dict(self) -> dict:
        return {
            "intent": self.intent,
            "route": self.route,
            "confidence": round(self.confidence, 2),
            "reason": self.reason,
            "hints": list(self.hints),
            "source": self.source,
        }


class RouteJudge(Protocol):
    """可替换判断器接口（规则/本地小模型/外部决策模型）。"""

    def judge(self, question: str) -> RouteDecision | None: ...


class Router:
    def __init__(self, judge: RouteJudge | None = None) -> None:
        self.judge = judge

    def route(self, question: str) -> RouteDecision:
        q = (question or "").strip()
        if not q:
            return RouteDecision("chitchat", "direct", 1.0, "空问题", direct_answer="请输入你想学习的软件工程知识点或面试题。")

        # 1. 危险意图前置收紧
        dg = danger_gate(q)
        if not dg.allowed:
            return RouteDecision("risky", "reject", 1.0, dg.reason)

        # 2. 寒暄与自我介绍直答
        if CHITCHAT_RE.match(q) or SELF_RE.search(q):
            return RouteDecision(
                "chitchat",
                "direct",
                0.95,
                "寒暄或能力询问",
                direct_answer=(
                    "你好！我是 **CodeStudy 学习助手**（基于 hello-agents 原生 OpenAI API 架构 + Harness 治理）。\n"
                    "你可以问我：\n"
                    "- **原理与论文**：「解释 Agentic RAG 的核心流程」\n"
                    "- **面栈高频面试题**：「RAG 面试常问哪些八股和追问？」\n"
                    "- **自测出题**：「给我出 3 道上下文工程的自测题」\n"
                    "- **学习路线**：「给我一份 AI Agent / 后端学习路线」"
                ),
            )

        # 3. 明确学习意图分流
        if QUIZ_RE.search(q):
            return RouteDecision("quiz", "loop", 0.9, "命中自测出题关键词", hints=["generate_quiz", "search_interview"])
        if PLAN_RE.search(q):
            return RouteDecision("plan", "loop", 0.9, "命中学习规划关键词", hints=["get_roadmap", "search_corpus"])
        if INTERVIEW_RE.search(q):
            return RouteDecision("interview", "loop", 0.9, "命中面试题库关键词", hints=["search_interview", "search_corpus"])
        if HOWTO_RE.search(q):
            return RouteDecision("howto", "loop", 0.85, "命中方法/对比关键词", hints=["search_corpus", "load_skill"])

        # 4. 可选 judge 复核（只允许加严，不允许把 risky 放宽）
        if self.judge is not None:
            try:
                jr = self.judge.judge(q)
                if jr is not None and jr.route == "reject":
                    return RouteDecision("risky", "reject", jr.confidence, jr.reason, source="judge")
            except Exception:  # noqa: BLE001
                pass

        return RouteDecision("lookup", "loop", 0.72, "默认进入知识检索循环", hints=["search_corpus", "search_interview"])
