"""检索索引、增量更新、RRF 融合与路径安全测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from codestudy.retrieval.embeddings import LocalTfidfEmbedder
from codestudy.retrieval.hybrid import staged_search
from codestudy.retrieval.ingest import CorpusIngestor
from codestudy.retrieval.store import RetrievalStore
from codestudy.schema import Citation


class TestRetrieval(unittest.TestCase):
    def test_ingest_incremental_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            corpus = Path(td) / "corpus"
            (corpus / "books").mkdir(parents=True)
            doc = corpus / "books" / "rag_notes.md"
            doc.write_text("# RAG 核心原理\n混合检索结合 BM25 与向量召回，并使用 RRF 融合排序。\n", encoding="utf-8")

            store = RetrievalStore(Path(td) / "idx.sqlite", corpus)
            ing = CorpusIngestor(store)
            s1 = ing.ingest_all()
            self.assertEqual(s1["updated"], 1)
            s2 = ing.ingest_all()
            self.assertEqual(s2["updated"], 0)
            self.assertEqual(s2["skipped"], 1)

            hits, path = staged_search(store, LocalTfidfEmbedder(), "RRF 融合排序", round_num=1, mode="staged")
            self.assertTrue(hits)
            self.assertTrue(store.resolve(hits[0]))
            self.assertIn("bm25+keyword", path)

            # 路径穿越必须拒绝
            traversal = Citation(source="../secret.txt", locator="L1", snippet="x")
            self.assertFalse(store.resolve(traversal))
            store.close()


if __name__ == "__main__":
    unittest.main()
