"""SQLite BM25 倒排索引 + 语料引用可定位校验（内容哈希增量，零外部依赖）。"""

from __future__ import annotations

import math
import re
import sqlite3
from pathlib import Path
from typing import Any

from ..schema import Citation
from ..security import is_safe_subpath

TOKEN_RE = re.compile(r"[a-zA-Z0-9_+#.-]{2,}|[\u4e00-\u9fff]{2,}")
SINGLE_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS files (
    rel_path TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    chunk_count INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rel_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    title TEXT NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chunks_path ON chunks(rel_path);

CREATE TABLE IF NOT EXISTS postings (
    term TEXT NOT NULL,
    chunk_id INTEGER NOT NULL,
    tf INTEGER NOT NULL,
    PRIMARY KEY (term, chunk_id)
);

CREATE INDEX IF NOT EXISTS idx_postings_term ON postings(term);

CREATE TABLE IF NOT EXISTS stats (
    key TEXT PRIMARY KEY,
    value REAL NOT NULL
);
"""


def tokenize(text: str) -> list[str]:
    """混合中英文分词：英文标识符/单词 + 中文 2-gram 与短词。"""
    if not text:
        return []
    low = text.lower()
    terms: list[str] = []
    for m in TOKEN_RE.finditer(low):
        tok = m.group(0)
        if SINGLE_CJK_RE.match(tok[0]):
            if len(tok) <= 4:
                terms.append(tok)
            for i in range(len(tok) - 1):
                terms.append(tok[i : i + 2])
        else:
            terms.append(tok)
    return terms


class RetrievalStore:
    def __init__(self, db_path: Path, corpus_root: Path) -> None:
        self.db_path = db_path
        self.corpus_root = corpus_root
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), timeout=15.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def get_file_hash(self, rel_path: str) -> str | None:
        row = self._conn.execute("SELECT sha256 FROM files WHERE rel_path=?", (rel_path,)).fetchone()
        return str(row["sha256"]) if row else None

    def replace_file(
        self,
        rel_path: str,
        sha256: str,
        kind: str,
        title: str,
        chunks: list[tuple[str, str]],
        updated_at: str,
    ) -> None:
        """原子替换单个文件的切片与倒排项。chunks = [(locator, content), ...]."""
        cur = self._conn.cursor()
        old_ids = [r["id"] for r in cur.execute("SELECT id FROM chunks WHERE rel_path=?", (rel_path,)).fetchall()]
        if old_ids:
            placeholders = ",".join("?" for _ in old_ids)
            cur.execute(f"DELETE FROM postings WHERE chunk_id IN ({placeholders})", old_ids)
            cur.execute("DELETE FROM chunks WHERE rel_path=?", (rel_path,))

        for locator, content in chunks:
            tokens = tokenize(title + " " + content)
            cur.execute(
                "INSERT INTO chunks(rel_path, locator, title, kind, content, token_count) VALUES(?,?,?,?,?,?)",
                (rel_path, locator, title, kind, content, max(1, len(tokens))),
            )
            chunk_id = cur.lastrowid
            tf_map: dict[str, int] = {}
            for t in tokens:
                tf_map[t] = tf_map.get(t, 0) + 1
            cur.executemany(
                "INSERT OR REPLACE INTO postings(term, chunk_id, tf) VALUES(?,?,?)",
                [(t, chunk_id, tf) for t, tf in tf_map.items()],
            )

        cur.execute(
            "INSERT OR REPLACE INTO files(rel_path, sha256, kind, title, chunk_count, updated_at) VALUES(?,?,?,?,?,?)",
            (rel_path, sha256, kind, title, len(chunks), updated_at),
        )
        self._conn.commit()

    def refresh_stats(self) -> dict[str, Any]:
        cur = self._conn.cursor()
        row = cur.execute("SELECT COUNT(*) AS n, COALESCE(AVG(token_count), 1.0) AS avgdl FROM chunks").fetchone()
        files_n = cur.execute("SELECT COUNT(*) AS n FROM files").fetchone()["n"]
        cur.execute("INSERT OR REPLACE INTO stats(key, value) VALUES('num_docs', ?)", (float(row["n"]),))
        cur.execute("INSERT OR REPLACE INTO stats(key, value) VALUES('avgdl', ?)", (float(row["avgdl"]),))
        self._conn.commit()
        return {"files": int(files_n), "chunks": int(row["n"]), "avgdl": round(float(row["avgdl"]), 1)}

    def index_stats(self) -> dict[str, Any]:
        files_n = self._conn.execute("SELECT COUNT(*) AS n FROM files").fetchone()["n"]
        chunks_n = self._conn.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()["n"]
        by_kind = {
            r["kind"]: int(r["c"])
            for r in self._conn.execute("SELECT kind, COUNT(*) AS c FROM files GROUP BY kind").fetchall()
        }
        return {"files": int(files_n), "chunks": int(chunks_n), "by_kind": by_kind}

    def bm25_search(self, query: str, top_k: int = 6, kinds: tuple[str, ...] | None = None) -> list[Citation]:
        terms = list(dict.fromkeys(tokenize(query)))
        if not terms:
            return []
        stat_rows = {r["key"]: float(r["value"]) for r in self._conn.execute("SELECT key, value FROM stats").fetchall()}
        num_docs = stat_rows.get("num_docs", 0.0)
        avgdl = max(1.0, stat_rows.get("avgdl", 100.0))
        if num_docs <= 0:
            return []

        k1, b = 1.5, 0.75
        scores: dict[int, float] = {}
        for term in terms:
            df_row = self._conn.execute("SELECT COUNT(*) AS c FROM postings WHERE term=?", (term,)).fetchone()
            df = int(df_row["c"]) if df_row else 0
            if df == 0:
                continue
            idf = math.log(1.0 + (num_docs - df + 0.5) / (df + 0.5))
            rows = self._conn.execute(
                """
                SELECT p.chunk_id, p.tf, c.token_count, c.kind
                FROM postings p JOIN chunks c ON c.id = p.chunk_id
                WHERE p.term=?
                ORDER BY p.tf DESC
                LIMIT 200
                """,
                (term,),
            ).fetchall()
            for r in rows:
                if kinds and r["kind"] not in kinds:
                    continue
                tf = float(r["tf"])
                dl = float(r["token_count"])
                denom = tf + k1 * (1.0 - b + b * dl / avgdl)
                scores[int(r["chunk_id"])] = scores.get(int(r["chunk_id"]), 0.0) + idf * (tf * (k1 + 1.0)) / denom

        if not scores:
            return []
        ranked = sorted(scores.items(), key=lambda x: -x[1])[:top_k]
        ids = [cid for cid, _ in ranked]
        placeholders = ",".join("?" for _ in ids)
        meta_rows = {
            int(r["id"]): dict(r)
            for r in self._conn.execute(
                f"SELECT id, rel_path, locator, title, kind, content FROM chunks WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
        }
        citations: list[Citation] = []
        for cid, sc in ranked:
            row = meta_rows.get(cid)
            if not row:
                continue
            citations.append(
                Citation(
                    source=row["rel_path"],
                    locator=row["locator"],
                    snippet=row["content"].strip()[:360],
                    score=sc,
                    title=row["title"],
                    kind=row["kind"],
                )
            )
        return citations

    def keyword_search(self, query: str, top_k: int = 6, kinds: tuple[str, ...] | None = None) -> list[Citation]:
        """精确短语/子串兜底搜索，擅长找标识符与面试原题。"""
        q = query.strip()
        if not q:
            return []
        kws = [k for k in re.split(r"[\s，,。？！?!、/]+", q) if len(k) >= 2][:4]
        if not kws:
            kws = [q[:20]]
        clauses = " OR ".join("content LIKE ? OR title LIKE ?" for _ in kws)
        params: list[Any] = []
        for kw in kws:
            like = f"%{kw}%"
            params.extend([like, like])
        kind_sql = ""
        if kinds:
            kind_sql = f" AND kind IN ({','.join('?' for _ in kinds)})"
            params.extend(kinds)
        params.append(top_k * 2)
        rows = self._conn.execute(
            f"SELECT rel_path, locator, title, kind, content FROM chunks WHERE ({clauses}){kind_sql} LIMIT ?",
            params,
        ).fetchall()
        out: list[Citation] = []
        qlow = q.lower()
        for r in rows:
            hay = (r["title"] + " " + r["content"]).lower()
            hits = sum(1 for kw in kws if kw.lower() in hay)
            if qlow in hay:
                hits += 2
            out.append(
                Citation(
                    source=r["rel_path"],
                    locator=r["locator"],
                    snippet=r["content"].strip()[:360],
                    score=float(hits),
                    title=r["title"],
                    kind=r["kind"],
                )
            )
        out.sort(key=lambda c: -c.score)
        return out[:top_k]

    def resolve(self, citation: Citation) -> bool:
        """校验引用是否能定位到 corpus_root 下真实存在的文件（防目录穿越）。"""
        if not citation.source:
            return False
        target = self.corpus_root / citation.source
        if not is_safe_subpath(self.corpus_root, target):
            return False
        return target.exists() and target.is_file()
