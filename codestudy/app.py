"""应用组装工厂：一键装配 AgentComponents 与全部 Agent。"""

from __future__ import annotations

from .agents import PlanSolveAgent, ReActStudyAgent, ReflectionAgent, SimpleStudyAgent
from .config import Config
from .core import AgentComponents, SessionStore, create_llm
from .memory import LearnerProfileStore, MemoryStore
from .retrieval import RetrievalPipeline
from .skills import SkillLoader
from .tools import CircuitBreaker, ToolRegistry
from .tools.builtin import register_builtin_tools


def build_app(config: Config | None = None) -> tuple[AgentComponents, dict[str, object]]:
    cfg = config or Config.from_env()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)

    llm = create_llm(cfg)
    retrieval = RetrievalPipeline(cfg)
    memory = MemoryStore(cfg.app_db_path)
    profile = LearnerProfileStore(cfg.app_db_path)
    skills = SkillLoader(cfg.skills_dir)
    sessions = SessionStore(cfg.app_db_path)
    registry = ToolRegistry()
    breaker = CircuitBreaker()
    register_builtin_tools(registry, retrieval, memory, profile, skills)

    components = AgentComponents(
        config=cfg,
        llm=llm,
        retrieval=retrieval,
        tools=registry,
        circuit_breaker=breaker,
        memory=memory,
        profile=profile,
        skills=skills,
        sessions=sessions,
    )
    agents = {
        "react": ReActStudyAgent(components),
        "simple": SimpleStudyAgent(components),
        "reflection": ReflectionAgent(components),
        "plan_solve": PlanSolveAgent(components),
    }
    return components, agents
