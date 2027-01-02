"""Skills 知识卡片加载工具。"""

from __future__ import annotations

from schema import Citation, ToolSpec
from tools.registry import ToolRegistry
from tools.response import ToolResponse


def register_skill_tool(registry: ToolRegistry, skills_loader) -> None:
    spec = ToolSpec(
        name="load_skill",
        description="按主题加载内置学习方法论/拆解模板 Skill。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Skill 名称或学习主题"},
            },
            "required": ["query"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="skill",
        priority=20,
    )

    def _run(args: dict) -> ToolResponse:
        query = str(args.get("query", "")).strip()
        skill = skills_loader.get(query)
        matched = [skill] if skill else skills_loader.match(query, limit=2)
        if not matched:
            return ToolResponse(True, spec.name, "未匹配到对应学习 Skill。", citations=[])
        cites = [
            Citation(
                source=f"skill:{s.name}",
                locator=s.path or s.name,
                snippet=s.body[:360],
                score=1.0,
                title=s.title,
                kind="skill",
            )
            for s in matched
        ]
        text = "\n\n".join(f"### Skill: {s.title}\n{s.body}" for s in matched)
        return ToolResponse(True, spec.name, text, citations=cites)

    registry.register(spec, _run)
