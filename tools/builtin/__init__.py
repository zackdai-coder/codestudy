"""内置学习工具一键注册入口。"""

from __future__ import annotations

from tools.registry import ToolRegistry
from tools.builtin.file_tool import register_file_tool
from tools.builtin.interview_tool import register_interview_tool
from tools.builtin.memory_tool import register_memory_tools
from tools.builtin.quiz_tool import register_quiz_tool
from tools.builtin.rag_tool import register_rag_tool
from tools.builtin.roadmap_tool import register_roadmap_tool
from tools.builtin.skill_tool import register_skill_tool


def register_builtin_tools(registry: ToolRegistry, retrieval, memory_store, profile_store, skills_loader) -> None:
    register_rag_tool(registry, retrieval)
    register_interview_tool(registry, retrieval)
    register_skill_tool(registry, skills_loader)
    register_quiz_tool(registry, retrieval)
    register_roadmap_tool(registry)
    register_memory_tools(registry, memory_store, profile_store)
    register_file_tool(registry, retrieval.store.corpus_root)
