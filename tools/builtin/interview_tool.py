"""面栈（MianStack）面试题库与真实面经检索工具。"""

from __future__ import annotations

from schema import ToolSpec
from tools.registry import ToolRegistry
from tools.response import ToolResponse


def register_interview_tool(registry: ToolRegistry, retrieval) -> None:
    spec = ToolSpec(
        name="search_interview",
        description="检索面栈（MianStack）开源面试题库与真实面经，返回核心考点、参考回答与追问线索。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "面试题主题或关键词"},
                "top_k": {"type": "integer", "description": "返回条数，默认 5", "default": 5},
            },
            "required": ["query"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="interview",
        priority=15,
        triggers=("面试", "八股", "面经", "追问", "mianstack", "考点"),
    )

    def _run(args: dict) -> ToolResponse:
        query = str(args.get("query", "")).strip()
        top_k = max(1, min(10, int(args.get("top_k", 5))))
        if not query:
            return ToolResponse(False, spec.name, "", error="query 不能为空")
        hits, path = retrieval.search(query, round_num=1, top_k=top_k, kinds=("interview",))
        if not hits:
            return ToolResponse(True, spec.name, "面栈题库中暂未命中相关题目。", citations=[], meta={"path": path})
        lines = [f"[{i}] {c.title} ({c.source}#{c.locator}):\n{c.snippet}" for i, c in enumerate(hits, 1)]
        return ToolResponse(True, spec.name, "\n\n".join(lines), citations=hits, meta={"path": path})

    registry.register(spec, _run)
