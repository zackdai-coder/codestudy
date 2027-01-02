"""可选 Qdrant 向量索引封装：本地模式惰性初始化，缺失依赖时优雅退回 TF-IDF/BM25。"""

from __future__ import annotations

from pathlib import Path
from typing import Any


class QdrantAdapter:
    def __init__(self, storage_dir: Path, collection: str = "codestudy_chunks") -> None:
        self.storage_dir = storage_dir
        self.collection = collection
        self._available = False
        self._status = "uninitialized"
        self._client: Any = None

    def probe(self) -> tuple[bool, str]:
        try:
            import qdrant_client  # type: ignore[import-not-found]  # noqa: F401
        except ImportError:
            self._available = False
            self._status = "qdrant-client not installed (fallback to tfidf/bm25)"
            return False, self._status
        self._available = True
        self._status = "ready"
        return True, self._status

    @property
    def status(self) -> str:
        return self._status
