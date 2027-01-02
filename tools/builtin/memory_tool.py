"""学习记忆与掌握度工具（读工具启用，写工具遵循 AGENTS.md 默认 enabled=False）。"""

from __future__ import annotations

from memory.search import search_memories
from schema import Citation, ToolSpec
from tools.registry import ToolRegistry
from tools.response import ToolResponse


def register_memory_tools(registry: ToolRegistry, memory_store, profile_store) -> None:
    read_spec = ToolSpec(
        name="recall_memory",
        description="召回用户过往学习记忆与薄弱知识点画像。",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "主题关键词"},
            },
            "required": ["query"],
        },
        side_effect="read",
        risk="low",
        enabled=True,
        domain="memory",
        priority=40,
    )

    def _read(args: dict) -> ToolResponse:
        query = str(args.get("query", "")).strip()
        items = search_memories(memory_store, query, limit=4)
        profile_txt = profile_store.summary_text()
        cites: list[Citation] = []
        parts: list[str] = []
        if profile_txt:
            parts.append(profile_txt)
            cites.append(Citation(source="profile:learner", locator="summary", snippet=profile_txt[:300], score=0.9, title="学习画像", kind="profile"))
        for m in items:
            parts.append(f"[{m['kind']}] {m['topic']}: {m['content']}")
            cites.append(Citation(source=f"memory:{m['id']}", locator=m["kind"], snippet=m["content"][:300], score=0.85, title=m["topic"] or "学习记忆", kind="memory"))
        if not parts:
            return ToolResponse(True, read_spec.name, "暂无相关学习记忆。", citations=[])
        return ToolResponse(True, read_spec.name, "\n".join(parts), citations=cites)

    registry.register(read_spec, _read)

    # 写工具占位：注册表会强制 enabled=False，调用将被门禁拒绝
    write_spec = ToolSpec(
        name="save_study_note",
        description="保存一条学习笔记到个人记忆库（写操作默认关闭，需显式授权）。",
        parameters={
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["topic", "content"],
        },
        side_effect="write",
        risk="medium",
        enabled=False,
        roles=("author",),
        domain="memory",
        priority=90,
    )

    def _write(args: dict) -> ToolResponse:
        mid = memory_store.add("semantic", str(args.get("content", "")), topic=str(args.get("topic", "")))
        return ToolResponse(True, write_spec.name, f"已写入学习记忆 #{mid}")

    registry.register(write_spec, _write)
