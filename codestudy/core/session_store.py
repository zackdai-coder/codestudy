"""SQLite 会话与消息持久化。"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..security import mask_text
from ..storage import init_app_db


class SessionStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        init_app_db(db_path).close()

    def ensure_session(self, session_id: str | None = None, owner: str = "local", title: str = "") -> str:
        sid = session_id or f"s_{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc).isoformat()
        conn = init_app_db(self.db_path)
        row = conn.execute("SELECT session_id FROM sessions WHERE session_id=?", (sid,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO sessions(session_id, owner, title, created_at, updated_at) VALUES(?,?,?,?,?)",
                (sid, owner, title[:80], now, now),
            )
            conn.commit()
        conn.close()
        return sid

    def append(self, session_id: str, role: str, content: str, run_id: str = "", meta: dict[str, Any] | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        conn = init_app_db(self.db_path)
        conn.execute(
            "INSERT INTO messages(session_id, role, content, run_id, meta_json, created_at) VALUES(?,?,?,?,?,?)",
            (session_id, role, mask_text(content), run_id, json.dumps(meta or {}, ensure_ascii=False), now),
        )
        conn.execute("UPDATE sessions SET updated_at=? WHERE session_id=?", (now, session_id))
        if role == "user":
            conn.execute(
                "UPDATE sessions SET title=? WHERE session_id=? AND (title='' OR title IS NULL)",
                (mask_text(content)[:40], session_id),
            )
        conn.commit()
        conn.close()

    def list_sessions(self, limit: int = 30) -> list[dict[str, Any]]:
        conn = init_app_db(self.db_path)
        rows = conn.execute(
            "SELECT session_id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def rename_session(self, session_id: str, title: str) -> bool:
        title = mask_text(str(title or "").strip())[:80]
        if not title:
            return False
        conn = init_app_db(self.db_path)
        cur = conn.execute(
            "UPDATE sessions SET title=?, updated_at=? WHERE session_id=?",
            (title, datetime.now(timezone.utc).isoformat(), session_id),
        )
        changed = cur.rowcount > 0
        conn.commit()
        conn.close()
        return changed

    def delete_session(self, session_id: str) -> bool:
        conn = init_app_db(self.db_path)
        row = conn.execute("SELECT 1 FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if not row:
            conn.close()
            return False
        conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))
        conn.commit()
        conn.close()
        return True

    def history_pairs(self, session_id: str, limit: int = 4) -> list[dict[str, str]]:
        conn = init_app_db(self.db_path)
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit * 2 + 2),
        ).fetchall()
        conn.close()
        msgs = list(reversed([dict(r) for r in rows]))
        pairs: list[dict[str, str]] = []
        pending_q = ""
        for m in msgs:
            if m["role"] == "user":
                pending_q = m["content"]
            elif m["role"] == "assistant" and pending_q:
                pairs.append({"q": pending_q, "a": m["content"]})
                pending_q = ""
        return pairs[-limit:]

    def get_messages(self, session_id: str) -> list[dict[str, Any]]:
        conn = init_app_db(self.db_path)
        rows = conn.execute(
            "SELECT id, role, content, run_id, meta_json, created_at FROM messages WHERE session_id=? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        conn.close()
        out = []
        for r in rows:
            item = dict(r)
            try:
                item["meta"] = json.loads(item.pop("meta_json", "{}") or "{}")
            except Exception:  # noqa: BLE001
                item["meta"] = {}
            out.append(item)
        return out
