"""统一检索管道：封装 RetrievalStore + Embedder + staged/fusion + Rerank。"""

from __future__ import annotations

from config import Config
from schema import Citation
from retrieval.embeddings import create_embedder
from retrieval.hybrid import staged_search
from retrieval.rerank import rerank
from retrieval.store import RetrievalStore


class RetrievalPipeline:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.store = RetrievalStore(config.index_db_path, config.corpus_root)
        self.embedder = create_embedder(config)

    def search(
        self,
        query: str,
        round_num: int = 1,
        top_k: int = 6,
        kinds: tuple[str, ...] | None = None,
    ) -> tuple[list[Citation], str]:
        hits, path = staged_search(
            self.store,
            self.embedder,
            query,
            round_num=round_num,
            mode=self.config.retrieval_mode,
            top_k=top_k * 2,
            kinds=kinds,
        )
        return rerank(query, hits, top_k=top_k), path

    def stats(self) -> dict:
        return self.store.index_stats()
