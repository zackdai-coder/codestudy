"""知识点自测出题工具（基于检索到的真实资料生成自测提示）。"""

from __future__ import annotations

from schema import ToolSpec
from tools.registry import ToolRegistry
from tools.response import ToolResponse


def register_quiz_tool(registry: ToolRegistry, retrieval) -> None:
    spec = ToolSpec(
        name="generate_quiz",
        description="针对指定知识点检索真实资料/面栈题库，返回适合自测的核心题目与核对要点。",
        parameters={
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "要自测的主题"},
                "count": {"type": "integer", "description": "题目数量，默认 3", "default": 3},
            },
            "required": ["topic"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="quiz",
        priority=25,
        triggers=("出题", "自测", "测验", "quiz", "考我", "练习"),
    )

    def _run(args: dict) -> ToolResponse:
        topic = str(args.get("topic", "")).strip()
        count = max(1, min(5, int(args.get("count", 3))))
        hits, path = retrieval.search(topic, round_num=1, top_k=count)
        if not hits:
            return ToolResponse(True, spec.name, f"语料中暂未找到「{topic}」相关题目素材。", citations=[], meta={"path": path})
        items = [f"{i}. 结合《{c.title}》（{c.source}#{c.locator}）解释：{c.snippet[:120]}..." for i, c in enumerate(hits, 1)]
        return ToolResponse(True, spec.name, "自测素材：\n" + "\n".join(items), citations=hits, meta={"path": path})

    registry.register(spec, _run)
