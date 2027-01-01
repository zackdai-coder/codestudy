"""全局配置加载：从环境变量与根目录 .env 读取，提供安全的默认离线口径。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ROLES = ("learner", "author")
ROLE_LABELS = {
    "learner": "学习者",
    "author": "作者/维护者",
}


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _env_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int, lo: int | None = None, hi: int | None = None) -> int:
    try:
        v = int(os.getenv(name, str(default)))
    except ValueError:
        v = default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


@dataclass
class Config:
    # 路径
    project_root: Path = field(default_factory=lambda: PROJECT_ROOT)
    corpus_root: Path = field(default_factory=lambda: PROJECT_ROOT / "corpus")
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    skills_dir: Path = field(default_factory=lambda: Path(__file__).resolve().parent / "skills" / "catalog")

    # 模型（OpenAI 原生协议）
    allow_model: bool = False
    llm_provider: str = "openai"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    reasoning_effort: str = ""
    temperature: float = 0.2
    timeout: float = 30.0
    native_tools: bool = True

    # Harness 治理
    read_only: bool = True
    allow_write: bool = False
    max_rounds: int = 5
    max_tokens: int = 8000
    budget_calls: int = 12
    request_timeout: float = 45.0

    # 检索
    retrieval_mode: str = "staged"   # staged | fusion | bm25
    vector_backend: str = "tfidf"    # tfidf | openai | qdrant
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"

    # Web 服务
    host: str = "127.0.0.1"
    port: int = 8787

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Config":
        _load_dotenv(env_file or (PROJECT_ROOT / ".env"))
        corpus_override = os.getenv("CODESTUDY_CORPUS_ROOT", "").strip()
        data_override = os.getenv("CODESTUDY_DATA_DIR", "").strip()
        return cls(
            project_root=PROJECT_ROOT,
            corpus_root=Path(corpus_override) if corpus_override else PROJECT_ROOT / "corpus",
            data_dir=Path(data_override) if data_override else PROJECT_ROOT / "data",
            allow_model=_env_bool("CODESTUDY_ALLOW_MODEL", False),
            llm_provider=os.getenv("CODESTUDY_LLM_PROVIDER", "openai").strip().lower(),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
            model=os.getenv("CODESTUDY_MODEL", "gpt-4o-mini").strip(),
            reasoning_effort=os.getenv("CODESTUDY_REASONING_EFFORT", "").strip(),
            temperature=_env_float("CODESTUDY_TEMPERATURE", 0.2),
            timeout=_env_float("CODESTUDY_TIMEOUT", 30.0),
            native_tools=_env_bool("CODESTUDY_NATIVE_TOOLS", True),
            read_only=_env_bool("CODESTUDY_READ_ONLY", True),
            allow_write=_env_bool("CODESTUDY_ALLOW_WRITE", False),
            max_rounds=_env_int("CODESTUDY_MAX_ROUNDS", 5, lo=1, hi=8),
            max_tokens=_env_int("CODESTUDY_MAX_TOKENS", 8000, lo=1024, hi=128000),
            budget_calls=_env_int("CODESTUDY_BUDGET_CALLS", 12, lo=1, hi=64),
            request_timeout=_env_float("CODESTUDY_REQUEST_TIMEOUT", 45.0),
            retrieval_mode=os.getenv("CODESTUDY_RETRIEVAL_MODE", "staged").strip().lower(),
            vector_backend=os.getenv("CODESTUDY_VECTOR_BACKEND", "tfidf").strip().lower(),
            embedding_base_url=os.getenv("EMBEDDING_BASE_URL", "").strip().rstrip("/"),
            embedding_api_key=os.getenv("EMBEDDING_API_KEY", "").strip(),
            embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small").strip(),
            host=os.getenv("CODESTUDY_HOST", "127.0.0.1").strip(),
            port=_env_int("CODESTUDY_PORT", 8787, lo=1, hi=65535),
        )

    @property
    def model_ready(self) -> bool:
        return bool(self.allow_model and self.openai_api_key and self.openai_base_url)

    @property
    def index_db_path(self) -> Path:
        return self.data_dir / "retrieval.sqlite"

    @property
    def app_db_path(self) -> Path:
        return self.data_dir / "codestudy.sqlite"

    @property
    def trace_log_path(self) -> Path:
        return self.data_dir / "traces.jsonl"
