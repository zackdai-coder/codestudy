"""AgentComponents 依赖注入容器（参考 hello-agents/core/components.py）。"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import Config
from ..memory import LearnerProfileStore, MemoryStore
from ..retrieval import RetrievalPipeline
from ..skills import SkillLoader
from ..tools import CircuitBreaker, ToolRegistry
from .llm import BaseLLM
from .session_store import SessionStore


@dataclass
class AgentComponents:
    config: Config
    llm: BaseLLM
    retrieval: RetrievalPipeline
    tools: ToolRegistry
    circuit_breaker: CircuitBreaker
    memory: MemoryStore
    profile: LearnerProfileStore
    skills: SkillLoader
    sessions: SessionStore
