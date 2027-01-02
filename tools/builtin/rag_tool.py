"""RAG 资料库混合检索工具。"""

from __future__ import annotations

from schema import ToolSpec
from tools.registry import ToolRegistry
from tools.response import ToolResponse


def register_rag_tool(registry: ToolRegistry, retrieval) -> None:
    spec = ToolSpec(
        name="search_corpus",
        description="检索本地书籍、前沿论文（PDF）与技术资料，返回带文件与行号/页码的引用片段。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要查询的技术概念、关键词或问题"},
                "top_k": {"type": "integer", "description": "返回条数，默认 5", "default": 5},
                "round_num": {"type": "integer", "description": "当前轮次（决定 staged 检索级别）", "default": 1},
            },
            "required": ["query"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="rag",
        priority=10,
        triggers=("原理", "论文", "书", "架构", "rag", "agent", "llm", "transformer"),
    )

    def _run(args: dict) -> ToolResponse:
        query = str(args.get("query", "")).strip()
        top_k = max(1, min(10, int(args.get("top_k", 5))))
        round_num = max(1, int(args.get("round_num", 1)))
        if not query:
            return ToolResponse(False, spec.name, "", error="query 不能为空")
        hits, path = retrieval.search(query, round_num=round_num, top_k=top_k)
        if not hits:
            return ToolResponse(True, spec.name, "未检索到相关资料。", citations=[], meta={"path": path})
        lines = [f"[{i}] {c.title} ({c.source}#{c.locator}):\n{c.snippet}" for i, c in enumerate(hits, 1)]
        return ToolResponse(True, spec.name, "\n\n".join(lines), citations=hits, meta={"path": path})

    registry.register(spec, _run)
