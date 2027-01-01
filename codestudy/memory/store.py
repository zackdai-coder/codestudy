"""四类学习记忆（working / episodic / semantic / sensory）SQLite 持久化。"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..storage import init_app_db

MEMORY_KINDS = ("working", "episodic", "semantic", "sensory")


class MemoryStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        init_app_db(db_path).close()

    def add(self, kind: str, content: str, topic: str = "", tags: str = "", importance: float = 0.5) -> int:
        if kind not in MEMORY_KINDS:
            raise ValueError(f"未知记忆类型：{kind}")
        now = datetime.now(timezone.utc).isoformat()
        conn = init_app_db(self.db_path)
        cur = conn.execute(
            "INSERT INTO memories(kind, topic, content, tags, importance, created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
            (kind, topic.strip(), content.strip(), tags.strip(), float(importance), now, now),
        )
        conn.commit()
        mid = int(cur.lastrowid)
        conn.close()
        return mid

    def list_recent(self, limit: int = 20, kind: str | None = None) -> list[dict[str, Any]]:
        conn = init_app_db(self.db_path)
        if kind:
            rows = conn.execute(
                "SELECT * FROM memories WHERE kind=? ORDER BY updated_at DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def all(self) -> list[dict[str, Any]]:
        conn = init_app_db(self.db_path)
        rows = conn.execute("SELECT * FROM memories ORDER BY importance DESC, updated_at DESC").fetchall()
        conn.close()
        return [dict(r) for r in rows]
