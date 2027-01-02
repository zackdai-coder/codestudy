"""语料切片与增量入库（支持 MD / TXT / PDF / DOCX）。

- 对 PDF：优先用 pypdf 提取文本按页定位（P1/P2...）；未安装 pypdf 时生成可定位元数据摘要卡片。
- 对 DOCX：优先用 python-docx 提取段落；未安装时跳过正文并提示。
- 对 MianStack 题库：优先索引真实面经 + 含参考答案的高质量题目，避免一次性全量扫 6 万文件卡顿。
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from retrieval.store import RetrievalStore


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[tuple[str, str]]:
    """按行切分并带 L 起始行-结束行定位符。"""
    lines = text.splitlines()
    if not lines:
        return []
    chunks: list[tuple[str, str]] = []
    start = 0
    while start < len(lines):
        buf: list[str] = []
        size = 0
        end = start
        while end < len(lines) and (size + len(lines[end]) + 1 <= max_chars or not buf):
            buf.append(lines[end])
            size += len(lines[end]) + 1
            end += 1
        snippet = "\n".join(buf).strip()
        if snippet:
            chunks.append((f"L{start + 1}-L{end}", snippet))
        if end >= len(lines):
            break
        # 回退少量行保持重叠
        back_lines = 0
        back_chars = 0
        idx = end - 1
        while idx > start and back_chars < overlap:
            back_chars += len(lines[idx]) + 1
            back_lines += 1
            idx -= 1
        start = max(start + 1, end - max(1, back_lines))
    return chunks


def _extract_pdf_chunks(path: Path, max_pages: int = 60) -> list[tuple[str, str]]:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
    except ImportError:
        return [("P1", f"[PDF 元数据] 文件：{path.name}（大小 {path.stat().st_size // 1024} KB）。安装 pypdf 后可提取全文切片。")]
    try:
        reader = PdfReader(str(path))
        out: list[tuple[str, str]] = []
        for idx, page in enumerate(reader.pages[:max_pages], start=1):
            txt = (page.extract_text() or "").strip()
            if not txt:
                continue
            for part_i in range(0, min(len(txt), 3600), 900):
                seg = txt[part_i : part_i + 900].strip()
                if seg:
                    out.append((f"P{idx}", seg))
        return out or [("P1", f"[PDF 无法提取文本] 文件：{path.name}")]
    except Exception as exc:  # noqa: BLE001
        return [("P1", f"[PDF 解析失败] {path.name}: {exc}")]


def _extract_docx_chunks(path: Path) -> list[tuple[str, str]]:
    try:
        from docx import Document  # type: ignore[import-not-found]
    except ImportError:
        return [("D1", f"[DOCX 元数据] 文件：{path.name}。安装 python-docx 后可提取全文切片。")]
    try:
        doc = Document(str(path))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return chunk_text(text)
    except Exception as exc:  # noqa: BLE001
        return [("D1", f"[DOCX 解析失败] {path.name}: {exc}")]


def _md_title(text: str, fallback: str) -> str:
    for line in text.splitlines()[:25]:
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()[:120]
        if s.lower().startswith("title:"):
            return s.split(":", 1)[1].strip().strip('"\'')[:120]
    return fallback


_HAS_ANSWER_RE = re.compile(r"(##\s*(参考答案|回答|核心回答|答案|解析)|answer_status:\s*['\"]?ready|has_answer:\s*true)", re.I)


class CorpusIngestor:
    def __init__(self, store: RetrievalStore) -> None:
        self.store = store
        self.corpus_root = store.corpus_root

    def _index_one(self, path: Path, kind: str, max_pdf_pages: int = 40) -> bool:
        rel = path.relative_to(self.corpus_root).as_posix()
        sha = file_sha256(path)
        if self.store.get_file_hash(rel) == sha:
            return False
        suffix = path.suffix.lower()
        title = path.stem
        if suffix in (".md", ".txt"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            title = _md_title(text, path.stem)
            chunks = chunk_text(text)
        elif suffix == ".pdf":
            chunks = _extract_pdf_chunks(path, max_pages=max_pdf_pages)
            title = path.stem.replace("_", " ")
        elif suffix == ".docx":
            chunks = _extract_docx_chunks(path)
        else:
            return False
        if not chunks:
            return False
        now = datetime.now(timezone.utc).isoformat()
        self.store.replace_file(rel, sha, kind, title, chunks, now)
        return True

    def ingest_all(self, max_mianstack_questions: int = 1200, max_pdf_pages: int = 40) -> dict[str, Any]:
        updated = 0
        skipped = 0

        # 1. papers / books / custom / 网站抓取示例 / 公开文章笔记
        for sub, kind in (
            ("papers", "paper"),
            ("books", "book"),
            ("custom", "corpus"),
            ("mianstack", "interview"),
            ("articles", "article"),
        ):
            d = self.corpus_root / sub
            if not d.exists():
                continue
            for p in sorted(d.rglob("*")):
                if p.is_file() and p.suffix.lower() in (".pdf", ".docx", ".md", ".txt"):
                    if self._index_one(p, kind, max_pdf_pages=max_pdf_pages):
                        updated += 1
                    else:
                        skipped += 1

        # 2. MianStack：全部面经 + 索引 + 优先带参考答案的题目
        ms_root = self.corpus_root / "mianstack_repo"
        if ms_root.exists():
            for sub in ("interviews", "indexes"):
                sd = ms_root / sub
                if not sd.exists():
                    continue
                for p in sorted(sd.rglob("*.md")):
                    if self._index_one(p, "interview"):
                        updated += 1
                    else:
                        skipped += 1

            qdir = ms_root / "questions"
            if qdir.exists():
                indexed_q = 0
                for p in sorted(qdir.rglob("*.md")):
                    if indexed_q >= max_mianstack_questions:
                        break
                    # 快速预筛：优先收含参考答案的题目
                    head = p.read_text(encoding="utf-8", errors="ignore")[:2500]
                    if not _HAS_ANSWER_RE.search(head):
                        continue
                    if self._index_one(p, "interview"):
                        updated += 1
                    else:
                        skipped += 1
                    indexed_q += 1

        stats = self.store.refresh_stats()
        return {"updated": updated, "skipped": skipped, **stats}
