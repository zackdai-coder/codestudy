"""可替换 Embedding 接口：默认零依赖本地 TF-IDF 语义特征，可选 OpenAI 兼容 Embedding API。"""

from __future__ import annotations

import json
import math
import urllib.request
from typing import Protocol

from config import Config
from retrieval.store import tokenize


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class LocalTfidfEmbedder:
    """零依赖轻量哈希向量（供离线演示与 RRF 第三路融合）。"""

    def __init__(self, dims: int = 128) -> None:
        self.dims = dims

    def embed(self, texts: list[str]) -> list[list[float]]:
        vecs: list[list[float]] = []
        for txt in texts:
            v = [0.0] * self.dims
            for t in tokenize(txt):
                idx = hash(t) % self.dims
                v[idx] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            vecs.append([x / norm for x in v])
        return vecs


class OpenAIEmbedder:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = json.dumps({"model": self.model, "input": texts}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/embeddings",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [item["embedding"] for item in data["data"]]


def cosine_sim(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def create_embedder(config: Config) -> EmbeddingProvider:
    if config.vector_backend in ("openai", "qdrant") and config.embedding_base_url and config.embedding_api_key:
        return OpenAIEmbedder(
            base_url=config.embedding_base_url,
            api_key=config.embedding_api_key,
            model=config.embedding_model,
        )
    return LocalTfidfEmbedder()
