"""内置学习工具一键注册入口。"""

from __future__ import annotations

from ..registry import ToolRegistry
from .file_tool import register_file_tool
from .interview_tool import register_interview_tool
from .memory_tool import register_memory_tools
from .quiz_tool import register_quiz_tool
from .rag_tool import register_rag_tool
from .roadmap_tool import register_roadmap_tool
from .skill_tool import register_skill_tool


def register_builtin_tools(registry: ToolRegistry, retrieval, memory_store, profile_store, skills_loader) -> None:
    register_rag_tool(registry, retrieval)
    register_interview_tool(registry, retrieval)
    register_skill_tool(registry, skills_loader)
    register_quiz_tool(registry, retrieval)
    register_roadmap_tool(registry)
    register_memory_tools(registry, memory_store, profile_store)
    register_file_tool(registry, retrieval.store.corpus_root)
