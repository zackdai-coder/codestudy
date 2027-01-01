"""构建/增量更新本地 SQLite BM25 语料索引（papers / books / custom / mianstack）。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from codestudy.config import Config
from codestudy.retrieval import CorpusIngestor, RetrievalStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Build CodeStudy BM25 corpus index.")
    parser.add_argument("--max-questions", type=int, default=1200, help="MianStack 带参考答案题目最大索引数")
    parser.add_argument("--max-pdf-pages", type=int, default=40, help="单个 PDF 最大提取页数")
    args = parser.parse_args()

    cfg = Config.from_env()
    store = RetrievalStore(cfg.index_db_path, cfg.corpus_root)
    ingestor = CorpusIngestor(store)
    print(f"开始增量建库：{cfg.corpus_root} -> {cfg.index_db_path}")
    stats = ingestor.ingest_all(
        max_mianstack_questions=args.max_questions,
        max_pdf_pages=args.max_pdf_pages,
    )
    print(f"建库完成：{stats}")
    print(f"分类统计：{store.index_stats()}")
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
